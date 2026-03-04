"""
Appeals endpoints — create, list, and retrieve claim appeals.
"""
import logging
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, get_user_context, require_role
from app.core.security import Roles
from app.models.appeal import Appeal, AppealStatus
from app.models.claim import Claim, ClaimStatus

logger = logging.getLogger(__name__)
router = APIRouter()


class AppealRequest(BaseModel):
    denial_reason: str
    denial_code: Optional[str] = None
    additional_context: Optional[str] = None
    auto_submit: bool = False


class AppealResponse(BaseModel):
    appeal_id: str
    claim_id: str
    status: str
    appeal_letter_preview: str
    generated_at: str
    submitted_at: Optional[str] = None


class AppealDetailResponse(BaseModel):
    appeal_id: str
    claim_id: str
    agency_id: str
    denial_code: Optional[str]
    denial_reason: str
    status: str
    appeal_reference: Optional[str]
    letter_preview: str
    submitted_at: Optional[str]
    response_received_at: Optional[str]
    created_at: str


@router.post("/{claim_id}", response_model=AppealResponse, status_code=status.HTTP_201_CREATED)
async def create_appeal(
    claim_id: UUID,
    payload: AppealRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role(Roles.ADMIN, Roles.CODER, Roles.BILLING)),
):
    """
    Generate and optionally submit an appeal for a denied claim.
    Uses Claude AI to draft a professional, evidence-based appeal letter.
    Persists the letter to the appeals table.
    """
    result = await db.execute(select(Claim).where(Claim.id == claim_id))
    claim = result.scalar_one_or_none()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    if not current_user.can_access_agency(str(claim.agency_id)):
        raise HTTPException(status_code=403, detail="Access denied")

    if claim.status not in [ClaimStatus.DENIED, ClaimStatus.PARTIAL_PAID]:
        raise HTTPException(
            status_code=400,
            detail=f"Appeals can only be created for DENIED claims. Current status: {claim.status}",
        )

    # Generate appeal letter using Claude
    from app.services.appeals import AppealService
    appeal_service = AppealService()

    try:
        letter = await appeal_service.generate_appeal_letter(
            claim=claim,
            denial_reason=payload.denial_reason,
            denial_code=payload.denial_code,
            additional_context=payload.additional_context,
        )
    except Exception as e:
        logger.error(f"Appeal generation failed for claim {claim_id}: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate appeal letter")

    # Persist the appeal record
    appeal = Appeal(
        claim_id=claim_id,
        agency_id=claim.agency_id,
        denial_code=payload.denial_code,
        denial_reason=payload.denial_reason,
        additional_context=payload.additional_context,
        letter_text=letter,
        status=AppealStatus.GENERATED,
        created_by=current_user.sub,
    )
    db.add(appeal)
    await db.flush()

    if payload.auto_submit:
        try:
            submission = await appeal_service.submit_appeal(str(claim_id), letter)
            claim.status = ClaimStatus.APPEALING
            appeal.status = AppealStatus.SUBMITTED
            appeal.submitted_at = datetime.utcnow()
            appeal.appeal_reference = submission.get("appeal_reference")
            logger.info(f"Appeal {appeal.id} auto-submitted for claim {claim_id}")
        except Exception as e:
            logger.error(f"Appeal submission failed: {e}")
            appeal.status = AppealStatus.SUBMISSION_FAILED

    await db.commit()

    return AppealResponse(
        appeal_id=str(appeal.id),
        claim_id=str(claim_id),
        status=appeal.status.value,
        appeal_letter_preview=letter[:1000] + "..." if len(letter) > 1000 else letter,
        generated_at=appeal.created_at.isoformat(),
        submitted_at=appeal.submitted_at.isoformat() if appeal.submitted_at else None,
    )


@router.get("/", response_model=List[dict])
async def list_appeals(
    agency_id: Optional[UUID] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_user_context),
):
    """
    List all appeals with their persisted status.
    """
    query = select(Appeal)

    if not current_user.is_admin and current_user.agency_id:
        query = query.where(Appeal.agency_id == current_user.agency_id)
    elif agency_id:
        if not current_user.can_access_agency(str(agency_id)):
            raise HTTPException(status_code=403, detail="Access denied")
        query = query.where(Appeal.agency_id == agency_id)

    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size).order_by(Appeal.created_at.desc())
    result = await db.execute(query)
    appeals = result.scalars().all()

    return [
        {
            "appeal_id": str(a.id),
            "claim_id": str(a.claim_id),
            "agency_id": str(a.agency_id),
            "denial_code": a.denial_code,
            "denial_reason": a.denial_reason,
            "status": a.status.value,
            "appeal_reference": a.appeal_reference,
            "submitted_at": a.submitted_at.isoformat() if a.submitted_at else None,
            "created_at": a.created_at.isoformat(),
        }
        for a in appeals
    ]


@router.get("/{appeal_id}", response_model=AppealDetailResponse)
async def get_appeal(
    appeal_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_user_context),
):
    """Get full details of a specific appeal including the letter text preview."""
    result = await db.execute(select(Appeal).where(Appeal.id == appeal_id))
    appeal = result.scalar_one_or_none()
    if not appeal:
        raise HTTPException(status_code=404, detail="Appeal not found")

    if not current_user.can_access_agency(str(appeal.agency_id)):
        raise HTTPException(status_code=403, detail="Access denied")

    letter = appeal.letter_text or ""
    return AppealDetailResponse(
        appeal_id=str(appeal.id),
        claim_id=str(appeal.claim_id),
        agency_id=str(appeal.agency_id),
        denial_code=appeal.denial_code,
        denial_reason=appeal.denial_reason,
        status=appeal.status.value,
        appeal_reference=appeal.appeal_reference,
        letter_preview=letter[:2000] + "..." if len(letter) > 2000 else letter,
        submitted_at=appeal.submitted_at.isoformat() if appeal.submitted_at else None,
        response_received_at=appeal.response_received_at.isoformat() if appeal.response_received_at else None,
        created_at=appeal.created_at.isoformat(),
    )
