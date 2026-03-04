"""
Celery tasks for data ingestion — FHIR pulls, file uploads, and coding pipeline.
"""
import asyncio
import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from celery import current_task
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def run_async(coro):
    """Run async coroutine in sync Celery context."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


@celery_app.task(
    bind=True,
    name="app.workers.ingestion_worker.process_fhir_pull",
    max_retries=3,
    default_retry_delay=120,
)
def process_fhir_pull(self, agency_id: str) -> Dict[str, Any]:
    """
    Pull FHIR data from an agency's EHR and create patients/documents in ARIA.

    Fetches:
    - Patient demographics
    - Home health encounters
    - DocumentReferences (clinical notes, OASIS)
    - Conditions (diagnoses)
    - Procedures

    Args:
        agency_id: UUID string of the agency to pull data for

    Returns:
        Dict with counts of created/updated records
    """
    logger.info("Starting FHIR pull for agency %s", agency_id)
    self.update_state(state="STARTED", meta={"agency_id": agency_id, "phase": "connecting"})

    async def _run():
        from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
        from app.config import settings
        from app.core.database import async_session_factory
        from app.models.agency import Agency
        from app.models.patient import Patient
        from app.models.document import ClinicalDocument
        from app.services.fhir_client import FHIRClient

        stats = {
            "patients_created": 0,
            "patients_updated": 0,
            "documents_created": 0,
            "errors": [],
        }

        async with async_session_factory() as db:
            # Fetch agency
            result = await db.execute(select(Agency).where(Agency.id == UUID(agency_id)))
            agency = result.scalar_one_or_none()
            if not agency:
                raise ValueError(f"Agency {agency_id} not found")

            if not agency.fhir_url:
                raise ValueError(f"Agency {agency_id} has no FHIR URL configured")

            fhir = FHIRClient(
                fhir_base_url=agency.fhir_url,
                client_id=agency.fhir_client_id or settings.FHIR_CLIENT_ID,
                client_secret=agency.fhir_client_secret_enc or settings.FHIR_CLIENT_SECRET,
                token_url=settings.FHIR_TOKEN_URL,
            )

            # Pull patients
            fhir_patients = await fhir.pull_patients()
            logger.info("Fetched %d FHIR patients for agency %s", len(fhir_patients), agency_id)

            for fhir_pt in fhir_patients:
                patient_data = fhir.extract_patient_data(fhir_pt)
                fhir_id = patient_data.get("fhir_patient_id")

                # Check if patient already exists
                existing = None
                if fhir_id:
                    existing_result = await db.execute(
                        select(Patient).where(
                            Patient.agency_id == UUID(agency_id),
                            Patient.fhir_patient_id == fhir_id,
                        )
                    )
                    existing = existing_result.scalar_one_or_none()

                if existing:
                    # Update demographics
                    for k, v in patient_data.items():
                        if v is not None:
                            setattr(existing, k, v)
                    stats["patients_updated"] += 1
                else:
                    # Create new patient
                    patient = Patient(
                        agency_id=UUID(agency_id),
                        **{k: v for k, v in patient_data.items() if v is not None},
                    )
                    db.add(patient)
                    stats["patients_created"] += 1

            await db.commit()

            # Pull and store documents — fetch full clinical note text for NLP
            fhir_docs = await fhir.pull_documents()
            for doc in fhir_docs:
                doc_id = doc.get("id")
                if not doc_id:
                    continue

                existing_result = await db.execute(
                    select(ClinicalDocument).where(
                        ClinicalDocument.fhir_document_id == doc_id,
                        ClinicalDocument.agency_id == UUID(agency_id),
                    )
                )
                existing_doc = existing_result.scalar_one_or_none()
                if not existing_doc:
                    # Fetch actual document content from attachment (base64 or URL)
                    doc_text = await fhir.fetch_document_content(doc)

                    # Resolve patient ID from DocumentReference.subject.reference
                    patient_id = None
                    subject_ref = doc.get("subject", {}).get("reference", "")
                    if subject_ref:
                        fhir_pid = subject_ref.split("/")[-1]
                        pat_result = await db.execute(
                            select(Patient).where(
                                Patient.fhir_patient_id == fhir_pid,
                                Patient.agency_id == UUID(agency_id),
                            )
                        )
                        pat = pat_result.scalar_one_or_none()
                        if pat:
                            patient_id = pat.id

                    # Infer document type from LOINC type coding
                    doc_type = "visit_note"
                    type_coding = doc.get("type", {}).get("coding", [])
                    if type_coding:
                        loinc = type_coding[0].get("code", "")
                        if loinc in ("74213-0", "85049-8"):
                            doc_type = "oasis"
                        elif loinc in ("57016-8", "11490-0"):
                            doc_type = "physician_order"

                    new_doc = ClinicalDocument(
                        agency_id=UUID(agency_id),
                        patient_id=patient_id,
                        document_type=doc_type,
                        fhir_document_id=doc_id,
                        fhir_resource_type=doc.get("resourceType", "DocumentReference"),
                        raw_text=doc_text,
                        processing_status="pending" if doc_text else "failed",
                        processing_error=None if doc_text else "No text content in FHIR attachment",
                    )
                    db.add(new_doc)
                    stats["documents_created"] += 1

            await db.commit()

            # Queue coding pipeline after commit so DB rows are visible to workers
            for doc in fhir_docs:
                doc_id = doc.get("id")
                if not doc_id:
                    continue
                doc_result = await db.execute(
                    select(ClinicalDocument).where(
                        ClinicalDocument.fhir_document_id == doc_id,
                        ClinicalDocument.agency_id == UUID(agency_id),
                        ClinicalDocument.processing_status == "pending",
                    )
                )
                queued_doc = doc_result.scalar_one_or_none()
                if queued_doc and queued_doc.raw_text:
                    run_coding_pipeline.delay(str(queued_doc.id))

        return stats

    try:
        result = run_async(_run())
        logger.info("FHIR pull complete for agency %s: %s", agency_id, result)
        return result
    except Exception as exc:
        logger.error("FHIR pull failed for agency %s: %s", agency_id, exc)
        raise self.retry(exc=exc, countdown=120)


@celery_app.task(
    bind=True,
    name="app.workers.ingestion_worker.process_file_upload",
    max_retries=2,
    default_retry_delay=60,
)
def process_file_upload(self, upload_id: str) -> Dict[str, Any]:
    """
    Process an uploaded file (CSV/Excel/PDF) and create patient/document records.

    Args:
        upload_id: UUID string of the FileUpload record

    Returns:
        Dict with processing statistics
    """
    logger.info("Processing file upload %s", upload_id)
    self.update_state(state="STARTED", meta={"upload_id": upload_id, "phase": "downloading"})

    async def _run():
        import boto3
        from app.config import settings
        from app.core.database import async_session_factory
        from app.models.upload import FileUpload
        from app.models.patient import Patient
        from app.models.document import ClinicalDocument
        from app.services.file_processor import FileProcessor
        from datetime import datetime

        async with async_session_factory() as db:
            result = await db.execute(
                select(FileUpload).where(FileUpload.id == UUID(upload_id))
            )
            upload = result.scalar_one_or_none()
            if not upload:
                raise ValueError(f"Upload {upload_id} not found")

            upload.status = "processing"
            upload.processing_started_at = datetime.utcnow()
            await db.commit()

            # Download file from S3
            file_content = b""
            try:
                s3 = boto3.client(
                    "s3",
                    region_name=settings.AWS_REGION,
                    aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                    aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                )
                obj = s3.get_object(Bucket=settings.S3_BUCKET, Key=upload.s3_key)
                file_content = obj["Body"].read()
            except Exception as e:
                logger.warning("S3 download failed (local dev?): %s", e)
                upload.status = "failed"
                upload.processing_error = f"S3 download failed: {e}"
                await db.commit()
                return {"status": "failed", "error": str(e)}

            # Process file based on type
            processor = FileProcessor()
            records = []
            errors = []

            if upload.file_type == "csv":
                records, errors = processor.process_csv(file_content, upload.original_filename)
            elif upload.file_type in ["xlsx", "xls"]:
                records, errors = processor.process_excel(file_content)
            elif upload.file_type == "pdf":
                records, errors = processor.process_pdf(file_content)

            upload.total_records = len(records)
            upload.validation_errors = errors[:100] if errors else []

            # Create patient and document records
            patient_ids = []
            doc_ids = []

            for record in records:
                # Find or create patient — dedup by MBI → MRN → last_name+dob
                patient = None

                if record.patient_mbi:
                    result = await db.execute(
                        select(Patient).where(
                            Patient.agency_id == upload.agency_id,
                            Patient.mbi == record.patient_mbi,
                        )
                    )
                    patient = result.scalar_one_or_none()

                if patient is None and record.patient_mrn:
                    result = await db.execute(
                        select(Patient).where(
                            Patient.agency_id == upload.agency_id,
                            Patient.mrn == record.patient_mrn,
                        )
                    )
                    patient = result.scalar_one_or_none()

                if patient is None and record.patient_last_name and record.patient_dob:
                    result = await db.execute(
                        select(Patient).where(
                            Patient.agency_id == upload.agency_id,
                            Patient.last_name == record.patient_last_name,
                            Patient.dob == record.patient_dob,
                        )
                    )
                    patient = result.scalar_one_or_none()

                if patient is None:
                    patient = Patient(
                        agency_id=upload.agency_id,
                        first_name=record.patient_first_name or "Unknown",
                        last_name=record.patient_last_name or "Unknown",
                        dob=record.patient_dob,
                        mrn=record.patient_mrn,
                        mbi=record.patient_mbi,
                    )
                    db.add(patient)
                    await db.flush()

                patient_ids.append(str(patient.id))

                # Create clinical document if notes exist
                if record.notes or record.diagnosis_codes:
                    doc = ClinicalDocument(
                        agency_id=upload.agency_id,
                        patient_id=patient.id,
                        document_type=record.visit_type or "visit_note",
                        raw_text=record.notes,
                        upload_id=upload.id,
                        processing_status="pending",
                        structured_data={
                            "diagnosis_codes": record.diagnosis_codes,
                            "visit_type": record.visit_type,
                            "visit_date": record.visit_date.isoformat() if record.visit_date else None,
                        },
                    )
                    db.add(doc)
                    await db.flush()
                    doc_ids.append(str(doc.id))

                    # Queue NLP coding pipeline for this document
                    run_coding_pipeline.delay(str(doc.id))

            upload.processed_records = len(records)
            upload.failed_records = len(errors)
            upload.created_patient_ids = patient_ids
            upload.created_document_ids = doc_ids
            upload.status = "completed" if not errors else "partial"
            upload.processing_completed_at = datetime.utcnow()

            await db.commit()

            return {
                "upload_id": upload_id,
                "total_records": len(records),
                "processed": len(records),
                "failed": len(errors),
                "patients_created": len(patient_ids),
                "documents_created": len(doc_ids),
            }

    try:
        result = run_async(_run())
        logger.info("File upload %s processed: %s", upload_id, result)
        return result
    except Exception as exc:
        logger.error("File upload processing failed for %s: %s", upload_id, exc)
        raise self.retry(exc=exc, countdown=60)


@celery_app.task(
    bind=True,
    name="app.workers.ingestion_worker.run_coding_pipeline",
    max_retries=2,
    default_retry_delay=30,
    rate_limit="10/m",
)
def run_coding_pipeline(self, document_id: str) -> Dict[str, Any]:
    """
    Run the full AI coding pipeline for a clinical document:
    1. Extract clinical entities (NLP)
    2. Assign ICD-10/CPT/HCPCS codes (Claude)
    3. Apply PDGM logic
    4. Score denial risk
    5. Create/update claim record

    Args:
        document_id: UUID string of the ClinicalDocument to process

    Returns:
        Dict with coding results and claim ID
    """
    logger.info("Running coding pipeline for document %s", document_id)
    self.update_state(state="STARTED", meta={"document_id": document_id, "phase": "nlp"})

    async def _run():
        from datetime import datetime
        from app.core.database import async_session_factory
        from app.models.document import ClinicalDocument
        from app.models.claim import Claim, ClaimStatus
        from app.services.nlp_engine import NLPEngine
        from app.services.coding_engine import CodingEngine
        from app.services.denial_predictor import DenialPredictor

        async with async_session_factory() as db:
            result = await db.execute(
                select(ClinicalDocument).where(ClinicalDocument.id == UUID(document_id))
            )
            doc = result.scalar_one_or_none()
            if not doc:
                raise ValueError(f"Document {document_id} not found")

            if not doc.raw_text:
                logger.warning("Document %s has no text to process", document_id)
                doc.processing_status = "failed"
                doc.processing_error = "No text content to process"
                await db.commit()
                return {"status": "skipped", "reason": "no_text"}

            doc.processing_status = "processing"
            await db.commit()

            # Step 1: Extract clinical entities
            nlp = NLPEngine()
            entities = await nlp.extract_clinical_entities(
                doc.raw_text,
                document_type=doc.document_type,
            )

            # Step 2: Assign medical codes
            coding = CodingEngine()
            assignment = await coding.assign_codes(
                clinical_entities=entities,
                document_text=doc.raw_text,
                document_type=doc.document_type,
            )

            # Update document with extracted data
            doc.structured_data = {
                "entities": entities,
                "extraction_model": "claude-sonnet-4-6",
                "extraction_version": "1.0",
            }
            doc.processing_status = "completed"
            doc.processed_at = datetime.utcnow()
            await db.flush()

            # Step 3: Create claim record
            existing_claim_result = await db.execute(
                select(Claim).where(
                    Claim.patient_id == doc.patient_id,
                    Claim.agency_id == doc.agency_id,
                    Claim.status == ClaimStatus.DRAFT,
                )
            )
            claim = existing_claim_result.scalar_one_or_none()

            icd10_list = [
                {
                    "code": c.code,
                    "description": c.description,
                    "confidence": c.confidence,
                    "is_primary": c.is_primary,
                    "supporting_text": c.supporting_text,
                    "source_document_id": document_id,
                }
                for c in assignment.icd10_codes
            ]
            cpt_list = [
                {
                    "code": c.code,
                    "description": c.description,
                    "confidence": c.confidence,
                    "units": c.units,
                    "modifier": c.modifier,
                    "supporting_text": c.supporting_text,
                    "source_document_id": document_id,
                }
                for c in assignment.cpt_codes
            ]
            hcpcs_list = [
                {
                    "code": c.code,
                    "description": c.description,
                    "confidence": c.confidence,
                    "quantity": c.units,
                    "supporting_text": c.supporting_text,
                    "source_document_id": document_id,
                }
                for c in assignment.hcpcs_codes
            ]

            if not claim:
                claim = Claim(
                    patient_id=doc.patient_id,
                    agency_id=doc.agency_id,
                    status=ClaimStatus.DRAFT,
                    icd10_codes=icd10_list,
                    cpt_codes=cpt_list,
                    hcpcs_codes=hcpcs_list,
                    coding_confidence=assignment.overall_confidence,
                    completeness_score=assignment.completeness_score,
                    pdgm_hipps_code=assignment.pdgm_hipps_code,
                    pdgm_clinical_group=assignment.pdgm_clinical_group,
                    pdgm_functional_level=assignment.pdgm_functional_level,
                    pdgm_comorbidity_adj=assignment.pdgm_comorbidity_adj,
                    episode_payment_amount=assignment.episode_payment_amount,
                    source_document_ids=[document_id],
                )
                db.add(claim)
            else:
                # Merge codes from this document into existing claim
                existing_icd = claim.icd10_codes or []
                existing_cpt = claim.cpt_codes or []
                existing_hcpcs = claim.hcpcs_codes or []

                # Add new codes not already present
                existing_icd_codes = {c["code"] for c in existing_icd}
                for c in icd10_list:
                    if c["code"] not in existing_icd_codes:
                        existing_icd.append(c)

                claim.icd10_codes = existing_icd
                claim.cpt_codes = existing_cpt + [c for c in cpt_list if c["code"] not in {x["code"] for x in existing_cpt}]
                claim.hcpcs_codes = existing_hcpcs
                claim.coding_confidence = assignment.overall_confidence
                docs = list(claim.source_document_ids or [])
                if document_id not in docs:
                    docs.append(document_id)
                claim.source_document_ids = docs

            await db.flush()

            # Step 4: Score denial risk
            predictor = DenialPredictor()
            risk = await predictor.score_claim(claim)

            denial_reasons = [
                {
                    "reason": r.reason,
                    "severity": r.severity,
                    "suggested_fix": r.suggested_fix,
                    "category": r.category,
                }
                for r in risk.reasons
            ]

            # Step 4b: OASIS-E cross-validation (FR-021) — augment denial risk reasons
            if document.document_type == "oasis" and document.structured_data:
                from app.services.oasis_validator import run_oasis_cross_validation
                oasis_findings = run_oasis_cross_validation(document.structured_data, claim)
                denial_reasons.extend(oasis_findings)

            claim.denial_risk_score = risk.score
            claim.denial_risk_reasons = denial_reasons
            claim.denial_risk_assessed_at = datetime.utcnow()

            # Move to review queue if confidence is sufficient
            if assignment.overall_confidence >= 0.60:
                claim.status = ClaimStatus.PENDING_REVIEW

            await db.commit()
            await db.refresh(claim)

            return {
                "document_id": document_id,
                "claim_id": str(claim.id),
                "icd10_count": len(icd10_list),
                "cpt_count": len(cpt_list),
                "hcpcs_count": len(hcpcs_list),
                "coding_confidence": assignment.overall_confidence,
                "denial_risk": risk.score,
                "status": claim.status.value,
            }

    try:
        result = run_async(_run())
        logger.info("Coding pipeline complete for document %s: %s", document_id, result)
        return result
    except Exception as exc:
        logger.error("Coding pipeline failed for document %s: %s", document_id, exc)
        raise self.retry(exc=exc, countdown=30)


@celery_app.task(
    bind=True,
    name="app.workers.ingestion_worker.process_all_fhir_agencies",
    max_retries=1,
)
def process_all_fhir_agencies(self) -> Dict[str, Any]:
    """
    Celery Beat task — triggered every 4 hours.
    Queues a process_fhir_pull task for each active agency configured for FHIR ingestion.
    """
    async def _run():
        from app.core.database import AsyncSessionLocal
        from app.models.agency import Agency
        from sqlalchemy import select

        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(Agency).where(
                    Agency.active == True,
                    Agency.ingestion_mode == "fhir",
                    Agency.fhir_url.isnot(None),
                )
            )
            agencies = result.scalars().all()

        queued = []
        for agency in agencies:
            process_fhir_pull.delay(str(agency.id))
            queued.append(str(agency.id))
            logger.info("Queued FHIR pull for agency %s", agency.id)

        return {"queued_agencies": len(queued), "agency_ids": queued}

    try:
        result = run_async(_run())
        logger.info("FHIR pull sweep complete: %s", result)
        return result
    except Exception as exc:
        logger.error("FHIR pull sweep failed: %s", exc)
        raise self.retry(exc=exc, countdown=300)


@celery_app.task(
    bind=True,
    name="app.workers.ingestion_worker.check_upload_reminders",
    max_retries=1,
)
def check_upload_reminders(self) -> Dict[str, Any]:
    """
    Celery Beat task — triggered daily at 9 AM UTC.
    Emails agencies that use file_upload ingestion if they haven't uploaded
    within their configured reminder window (default 48 hours).

    Sends via AWS SES to the agency's contact_email.
    """
    async def _run():
        import boto3
        from datetime import datetime, timedelta
        from app.core.database import AsyncSessionLocal
        from app.models.agency import Agency
        from app.models.upload import FileUpload
        from app.config import settings
        from sqlalchemy import select, func

        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(Agency).where(
                    Agency.active == True,
                    Agency.ingestion_mode == "file_upload",
                    Agency.contact_email.isnot(None),
                )
            )
            agencies = result.scalars().all()

        reminders_sent = []
        now = datetime.utcnow()

        for agency in agencies:
            reminder_hours = getattr(agency, "upload_reminder_hours", None) or 48
            cutoff = now - timedelta(hours=reminder_hours)

            async with AsyncSessionLocal() as db:
                last_upload = await db.execute(
                    select(FileUpload.created_at)
                    .where(FileUpload.agency_id == agency.id)
                    .order_by(FileUpload.created_at.desc())
                    .limit(1)
                )
                last_upload_time = last_upload.scalar_one_or_none()

            if last_upload_time is None or last_upload_time < cutoff:
                hours_since = (
                    int((now - last_upload_time).total_seconds() / 3600)
                    if last_upload_time
                    else None
                )
                subject = f"ARIA: Upload reminder for {agency.name}"
                body = (
                    f"Hello {agency.contact_name or 'Team'},\n\n"
                    f"Your ARIA account for {agency.name} has not received a data upload "
                    f"in the past {hours_since or reminder_hours} hours.\n\n"
                    f"Please log in and upload your latest visit data to keep your billing pipeline current:\n"
                    f"https://app.aria.careclaim.ai/dashboard/upload\n\n"
                    f"If you have questions, contact support@careclaim.ai.\n\n"
                    f"— The ARIA Team"
                )

                try:
                    ses = boto3.client("ses", region_name=settings.AWS_REGION)
                    ses.send_email(
                        Source="noreply@careclaim.ai",
                        Destination={"ToAddresses": [agency.contact_email]},
                        Message={
                            "Subject": {"Data": subject},
                            "Body": {"Text": {"Data": body}},
                        },
                    )
                    reminders_sent.append(str(agency.id))
                    logger.info(
                        "Upload reminder sent to agency %s (%s)",
                        agency.id,
                        agency.contact_email,
                    )
                except Exception as e:
                    logger.error(
                        "Failed to send upload reminder to agency %s: %s",
                        agency.id,
                        e,
                    )

        return {"reminders_sent": len(reminders_sent), "agency_ids": reminders_sent}

    try:
        result = run_async(_run())
        logger.info("Upload reminder check complete: %s", result)
        return result
    except Exception as exc:
        logger.error("Upload reminder check failed: %s", exc)
        raise self.retry(exc=exc, countdown=300)
