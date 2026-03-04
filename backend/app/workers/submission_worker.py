"""
Celery tasks for claim submission and ERA processing.
"""
import asyncio
import logging
from datetime import datetime
from typing import Any, Dict, List
from uuid import UUID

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
    name="app.workers.submission_worker.submit_approved_claim",
    max_retries=3,
    default_retry_delay=300,
)
def submit_approved_claim(self, claim_id: str) -> Dict[str, Any]:
    """
    Submit an approved claim to the clearinghouse (Waystar).
    Generates 837 EDI and transmits to payer.

    Args:
        claim_id: UUID string of the approved Claim

    Returns:
        Dict with submission_id and status
    """
    logger.info("Submitting claim %s to clearinghouse", claim_id)

    async def _run():
        from sqlalchemy import select
        from app.core.database import async_session_factory
        from app.models.claim import Claim, ClaimStatus
        from app.services.clearinghouse import WaystarClient

        async with async_session_factory() as db:
            from sqlalchemy.orm import selectinload
            result = await db.execute(
                select(Claim)
                .options(selectinload(Claim.patient))
                .where(Claim.id == UUID(claim_id))
            )
            claim = result.scalar_one_or_none()

            if not claim:
                raise ValueError(f"Claim {claim_id} not found")

            if claim.status != ClaimStatus.APPROVED:
                logger.warning(
                    "Claim %s is not in APPROVED status (current: %s), skipping submission",
                    claim_id, claim.status,
                )
                return {"status": "skipped", "reason": f"status is {claim.status}"}

            clearinghouse = WaystarClient()

            try:
                submission_id = await clearinghouse.submit_claim(claim)
                claim.clearinghouse_id = submission_id
                claim.status = ClaimStatus.SUBMITTED
                claim.submitted_at = datetime.utcnow()
                await db.commit()

                logger.info(
                    "Claim %s submitted successfully, clearinghouse_id=%s",
                    claim_id, submission_id,
                )
                return {
                    "claim_id": claim_id,
                    "clearinghouse_id": submission_id,
                    "status": "submitted",
                    "submitted_at": datetime.utcnow().isoformat(),
                }

            except Exception as e:
                logger.error("Clearinghouse submission failed for claim %s: %s", claim_id, e)
                raise

    try:
        return run_async(_run())
    except Exception as exc:
        logger.error("Submit claim task failed for %s: %s", claim_id, exc)
        raise self.retry(exc=exc, countdown=300)


@celery_app.task(
    bind=True,
    name="app.workers.submission_worker.check_claim_statuses",
)
def check_claim_statuses() -> Dict[str, Any]:
    """
    Periodic task to check status of submitted claims from Waystar.
    Runs hourly via Celery Beat.
    Updates claim status based on clearinghouse responses.

    Returns:
        Dict with counts of updated claims
    """
    logger.info("Checking claim statuses from clearinghouse")

    async def _run():
        from sqlalchemy import select, and_
        from app.core.database import async_session_factory
        from app.models.claim import Claim, ClaimStatus
        from app.services.clearinghouse import WaystarClient

        async with async_session_factory() as db:
            result = await db.execute(
                select(Claim).where(
                    and_(
                        Claim.status == ClaimStatus.SUBMITTED,
                        Claim.clearinghouse_id.isnot(None),
                    )
                ).limit(50)
            )
            submitted_claims = result.scalars().all()

            clearinghouse = WaystarClient()
            updated_count = 0
            error_count = 0

            for claim in submitted_claims:
                try:
                    status_data = await clearinghouse.check_status(claim.clearinghouse_id)
                    payer_status = status_data.get("status", "").lower()

                    if payer_status in ["accepted", "acknowledged"]:
                        claim.status = ClaimStatus.ACKNOWLEDGED
                        updated_count += 1
                    elif payer_status == "paid":
                        claim.status = ClaimStatus.PAID
                        claim.paid_amount = status_data.get("paid_amount")
                        updated_count += 1
                    elif payer_status == "denied":
                        claim.status = ClaimStatus.DENIED
                        claim.payer_response = status_data
                        updated_count += 1
                    # else: still pending, no update

                except Exception as e:
                    logger.error(
                        "Status check failed for claim %s (clearinghouse_id=%s): %s",
                        claim.id, claim.clearinghouse_id, e,
                    )
                    error_count += 1

            await db.commit()

            return {
                "claims_checked": len(submitted_claims),
                "updated": updated_count,
                "errors": error_count,
            }

    try:
        return run_async(_run())
    except Exception as exc:
        logger.error("check_claim_statuses failed: %s", exc)
        return {"error": str(exc)}


@celery_app.task(
    bind=True,
    name="app.workers.submission_worker.process_eras",
)
def process_eras() -> Dict[str, Any]:
    """
    Process Electronic Remittance Advice (835 ERA) files from S3.
    Runs daily at 6 AM UTC via Celery Beat.
    Downloads new ERA files and updates claim payment data.

    Returns:
        Dict with processing summary
    """
    logger.info("Processing ERA files from S3")

    async def _run():
        import boto3
        from sqlalchemy import select
        from app.config import settings
        from app.core.database import async_session_factory
        from app.models.claim import Claim, ClaimStatus
        from app.services.clearinghouse import WaystarClient

        s3 = boto3.client(
            "s3",
            region_name=settings.AWS_REGION,
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        )

        clearinghouse = WaystarClient()
        processed_files = 0
        updated_claims = 0
        errors = []

        try:
            response = s3.list_objects_v2(
                Bucket=settings.S3_BUCKET_ERA,
                Prefix="incoming/",
            )
            era_files = response.get("Contents", [])
        except Exception as e:
            logger.warning("S3 ERA bucket access failed: %s", e)
            era_files = []

        async with async_session_factory() as db:
            for era_file in era_files:
                s3_key = era_file["Key"]
                try:
                    obj = s3.get_object(Bucket=settings.S3_BUCKET_ERA, Key=s3_key)
                    era_content = obj["Body"].read()

                    remittances = await clearinghouse.parse_era(era_content)

                    for remittance in remittances:
                        # Try to match remittance to a claim
                        if not remittance.patient_control_number:
                            continue

                        try:
                            claim_uuid = UUID(remittance.patient_control_number)
                        except ValueError:
                            continue

                        claim_result = await db.execute(
                            select(Claim).where(Claim.id == claim_uuid)
                        )
                        claim = claim_result.scalar_one_or_none()

                        if claim:
                            # Update payment data
                            claim.paid_amount = remittance.paid_amount
                            claim.allowed_amount = remittance.allowed_amount
                            claim.payer_response = {
                                "check_number": remittance.check_number,
                                "check_date": remittance.check_date,
                                "paid_amount": remittance.paid_amount,
                                "allowed_amount": remittance.allowed_amount,
                                "adjustments": [
                                    {
                                        "group": adj.adjustment_group_code,
                                        "code": adj.reason_code,
                                        "amount": adj.amount,
                                        "description": adj.description,
                                    }
                                    for adj in remittance.adjustments
                                ],
                                "era_file_key": s3_key,
                            }

                            if remittance.claim_status == "paid":
                                claim.status = ClaimStatus.PAID
                            elif remittance.claim_status == "denied":
                                claim.status = ClaimStatus.DENIED
                            elif remittance.claim_status == "partial":
                                claim.status = ClaimStatus.PARTIAL_PAID

                            updated_claims += 1

                    await db.commit()

                    # Move processed file to archive
                    archive_key = s3_key.replace("incoming/", "processed/")
                    s3.copy_object(
                        Bucket=settings.S3_BUCKET_ERA,
                        CopySource={"Bucket": settings.S3_BUCKET_ERA, "Key": s3_key},
                        Key=archive_key,
                    )
                    s3.delete_object(Bucket=settings.S3_BUCKET_ERA, Key=s3_key)
                    processed_files += 1

                except Exception as e:
                    logger.error("Failed to process ERA file %s: %s", s3_key, e)
                    errors.append({"file": s3_key, "error": str(e)})

        return {
            "era_files_processed": processed_files,
            "claims_updated": updated_claims,
            "errors": len(errors),
            "processed_at": datetime.utcnow().isoformat(),
        }

    try:
        return run_async(_run())
    except Exception as exc:
        logger.error("process_eras failed: %s", exc)
        return {"error": str(exc)}
