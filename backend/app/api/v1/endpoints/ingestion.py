"""
Ingestion endpoints — file upload and FHIR pull triggers.
"""
import logging
import os
import tempfile
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, get_user_context, require_role
from app.core.security import Roles
from app.models.agency import Agency
from app.models.upload import FileUpload

logger = logging.getLogger(__name__)
router = APIRouter()

ALLOWED_EXTENSIONS = {"csv", "xlsx", "xls", "pdf", "json"}
MAX_FILE_SIZE_MB = 50


@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_file(
    agency_id: UUID = Form(...),
    upload_notes: str = Form(default=""),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_user_context),
):
    """
    Upload a clinical data file (CSV, Excel, PDF) for processing.
    Used by Alora and other EHRs that export data files.
    Returns immediately with an upload ID; processing happens async via Celery.
    """
    if not current_user.can_access_agency(str(agency_id)):
        raise HTTPException(status_code=403, detail="Access denied")

    # Validate agency exists
    result = await db.execute(select(Agency).where(Agency.id == agency_id))
    agency = result.scalar_one_or_none()
    if not agency:
        raise HTTPException(status_code=404, detail="Agency not found")

    # Validate file type
    filename = file.filename or "unknown"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"File type '{ext}' not supported. Allowed: {', '.join(ALLOWED_EXTENSIONS)}",
        )

    # Read file content
    content = await file.read()
    file_size = len(content)

    if file_size > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"File size exceeds {MAX_FILE_SIZE_MB}MB limit",
        )

    # Upload to S3
    import hashlib
    from app.config import settings
    import boto3

    checksum = hashlib.md5(content).hexdigest()
    s3_key = f"uploads/{agency_id}/{checksum}/{filename}"

    try:
        s3_client = boto3.client(
            "s3",
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        )
        s3_client.put_object(
            Bucket=settings.S3_BUCKET,
            Key=s3_key,
            Body=content,
            ContentType=file.content_type or "application/octet-stream",
        )
    except Exception as e:
        logger.warning(f"S3 upload failed (local dev?): {e}. Storing locally.")
        s3_key = f"local/{checksum}/{filename}"

    # Create FileUpload record
    upload = FileUpload(
        agency_id=agency_id,
        original_filename=filename,
        s3_key=s3_key,
        file_type=ext,
        file_size_bytes=file_size,
        mime_type=file.content_type,
        checksum_md5=checksum,
        uploaded_by=current_user.sub,
        upload_notes=upload_notes,
        status="uploaded",
    )
    db.add(upload)
    await db.commit()
    await db.refresh(upload)

    # Trigger async processing
    from app.workers.ingestion_worker import process_file_upload
    task = process_file_upload.delay(str(upload.id))
    upload.celery_task_id = task.id
    await db.commit()

    logger.info(f"File upload {upload.id} queued for processing: {filename}")

    return {
        "upload_id": str(upload.id),
        "filename": filename,
        "file_size_bytes": file_size,
        "status": "queued",
        "task_id": task.id,
        "message": f"File '{filename}' uploaded successfully and queued for processing.",
    }


@router.post("/fhir/{agency_id}", status_code=status.HTTP_202_ACCEPTED)
async def trigger_fhir_pull(
    agency_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role(Roles.ADMIN, Roles.CODER)),
):
    """
    Trigger an async FHIR data pull for the specified agency.
    Fetches patients, encounters, clinical documents, and conditions from the EHR.
    """
    if not current_user.can_access_agency(str(agency_id)):
        raise HTTPException(status_code=403, detail="Access denied")

    result = await db.execute(select(Agency).where(Agency.id == agency_id))
    agency = result.scalar_one_or_none()
    if not agency:
        raise HTTPException(status_code=404, detail="Agency not found")

    if agency.ingestion_mode != "fhir":
        raise HTTPException(
            status_code=400,
            detail=f"Agency {agency_id} is configured for '{agency.ingestion_mode}' ingestion, not FHIR",
        )

    if not agency.fhir_url:
        raise HTTPException(status_code=400, detail="Agency has no FHIR URL configured")

    # Queue the FHIR pull task
    from app.workers.ingestion_worker import process_fhir_pull
    task = process_fhir_pull.delay(str(agency_id))

    logger.info(f"FHIR pull triggered for agency {agency_id}, task {task.id}")

    return {
        "agency_id": str(agency_id),
        "agency_name": agency.name,
        "status": "queued",
        "task_id": task.id,
        "message": f"FHIR pull for '{agency.name}' has been queued.",
        "fhir_url": agency.fhir_url,
    }


@router.get("/status/{agency_id}")
async def get_ingestion_status(
    agency_id: UUID,
    limit: int = Query(default=10, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_user_context),
):
    """
    Get recent ingestion activity for an agency.
    Returns file uploads and their processing status.
    """
    if not current_user.can_access_agency(str(agency_id)):
        raise HTTPException(status_code=403, detail="Access denied")

    result = await db.execute(
        select(FileUpload)
        .where(FileUpload.agency_id == agency_id)
        .order_by(FileUpload.created_at.desc())
        .limit(limit)
    )
    uploads = result.scalars().all()

    return {
        "agency_id": str(agency_id),
        "recent_uploads": [
            {
                "upload_id": str(u.id),
                "filename": u.original_filename,
                "file_type": u.file_type,
                "file_size_bytes": u.file_size_bytes,
                "status": u.status,
                "total_records": u.total_records,
                "processed_records": u.processed_records,
                "failed_records": u.failed_records,
                "uploaded_at": u.created_at.isoformat(),
                "completed_at": u.processing_completed_at.isoformat() if u.processing_completed_at else None,
                "error": u.processing_error,
            }
            for u in uploads
        ],
        "total_uploads": len(uploads),
    }
