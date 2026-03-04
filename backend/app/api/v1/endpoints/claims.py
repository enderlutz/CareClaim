"""
Claims endpoints — list, retrieve, approve, reject, and verification queue.
"""
import logging
from datetime import datetime
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import get_audit_logger, get_db, get_user_context, require_role
from app.core.security import Roles
from app.models.audit_log import AuditAction
from app.services.audit_logger import AuditLogger
from app.models.claim import Claim, ClaimStatus
from app.models.patient import Patient
from app.models.reviewer_override import ReviewerOverride
from app.schemas.claim import (
    ClaimApprovalRequest,
    ClaimListResponse,
    ClaimRead,
    ClaimRejectionRequest,
    ClaimUpdate,
    VerificationQueueItem,
    ICD10Code,
    CPTCode,
    HCPCSCode,
    DenialRiskReason,
    DocumentExcerpt,
    PDGMInfo,
    SuggestedCode,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/", response_model=ClaimListResponse)
async def list_claims(
    agency_id: Optional[UUID] = Query(default=None),
    status: Optional[ClaimStatus] = Query(default=None),
    payer_id: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_user_context),
    audit: AuditLogger = Depends(get_audit_logger),
):
    """
    List claims with optional filters by agency, status, and payer.
    Non-admin users are automatically scoped to their agency.
    """
    query = select(Claim)
    conditions = []

    # Scope to user's agency if not admin
    if not current_user.is_admin and current_user.agency_id:
        conditions.append(Claim.agency_id == current_user.agency_id)
    elif agency_id:
        if not current_user.can_access_agency(str(agency_id)):
            raise HTTPException(status_code=403, detail="Access denied")
        conditions.append(Claim.agency_id == agency_id)

    if status:
        conditions.append(Claim.status == status)
    if payer_id:
        conditions.append(Claim.payer_id == payer_id)

    if conditions:
        query = query.where(and_(*conditions))

    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    # Paginate
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size).order_by(Claim.created_at.desc())
    result = await db.execute(query)
    claims = result.scalars().all()

    await audit.log(
        action=AuditAction.LIST,
        resource_type="claim",
        actor_id=current_user.sub,
        actor_email=current_user.email,
        agency_id=current_user.agency_id,
        metadata={"page": page, "page_size": page_size, "result_count": len(claims)},
    )
    return ClaimListResponse(
        items=claims,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=(total + page_size - 1) // page_size,
    )


@router.get("/queue", response_model=List[VerificationQueueItem])
async def get_verification_queue(
    agency_id: Optional[UUID] = Query(default=None),
    priority: Optional[str] = Query(default=None, description="urgent|high|normal|low"),
    limit: int = Query(default=20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role(Roles.ADMIN, Roles.CODER, Roles.REVIEWER)),
    audit: AuditLogger = Depends(get_audit_logger),
):
    """
    Get the human verification queue — claims awaiting coder review.
    Returns enriched claim data with codes, confidence scores, denial risk, and doc excerpts.
    """
    query = (
        select(Claim)
        .where(Claim.status == ClaimStatus.PENDING_REVIEW)
        .options(selectinload(Claim.patient))
    )

    # Agency scoping
    if not current_user.is_admin:
        if current_user.agency_id:
            query = query.where(Claim.agency_id == current_user.agency_id)
    elif agency_id:
        query = query.where(Claim.agency_id == agency_id)

    # Priority ordering: high denial risk first
    query = query.order_by(Claim.denial_risk_score.desc().nullslast(), Claim.created_at.asc())
    query = query.limit(limit)

    result = await db.execute(query)
    claims = result.scalars().all()

    queue_items = []
    for claim in claims:
        patient = claim.patient

        # Parse stored JSONB code arrays into Pydantic models.
        # Codes with confidence < 0.65 go to the Suggested Codes panel (FR-053).
        SUGGESTION_THRESHOLD = 0.65

        all_icd10_raw = [c for c in (claim.icd10_codes or []) if c.get("code")]
        all_cpt_raw = [c for c in (claim.cpt_codes or []) if c.get("code")]
        all_hcpcs_raw = [c for c in (claim.hcpcs_codes or []) if c.get("code")]

        icd10 = [ICD10Code(**c) for c in all_icd10_raw if c.get("confidence", 1.0) >= SUGGESTION_THRESHOLD]
        cpt = [CPTCode(**c) for c in all_cpt_raw if c.get("confidence", 1.0) >= SUGGESTION_THRESHOLD]
        hcpcs = [HCPCSCode(**c) for c in all_hcpcs_raw if c.get("confidence", 1.0) >= SUGGESTION_THRESHOLD]

        suggested = []
        for c in all_icd10_raw:
            if c.get("confidence", 1.0) < SUGGESTION_THRESHOLD:
                suggested.append(SuggestedCode(
                    code=c["code"], code_type="icd10",
                    description=c.get("description", ""),
                    confidence=c.get("confidence", 0.0),
                    supporting_text=c.get("supporting_text"),
                ))
        for c in all_cpt_raw:
            if c.get("confidence", 1.0) < SUGGESTION_THRESHOLD:
                suggested.append(SuggestedCode(
                    code=c["code"], code_type="cpt",
                    description=c.get("description", ""),
                    confidence=c.get("confidence", 0.0),
                    supporting_text=c.get("supporting_text"),
                ))
        for c in all_hcpcs_raw:
            if c.get("confidence", 1.0) < SUGGESTION_THRESHOLD:
                suggested.append(SuggestedCode(
                    code=c["code"], code_type="hcpcs",
                    description=c.get("description", ""),
                    confidence=c.get("confidence", 0.0),
                    supporting_text=c.get("supporting_text"),
                ))

        denial_reasons = [DenialRiskReason(**r) for r in (claim.denial_risk_reasons or []) if r.get("reason")]

        # Calculate denial risk level
        risk_score = claim.denial_risk_score or 0.0
        if risk_score >= 0.75:
            risk_level = "critical"
        elif risk_score >= 0.5:
            risk_level = "high"
        elif risk_score >= 0.25:
            risk_level = "medium"
        else:
            risk_level = "low"

        # Compute claim priority
        if risk_score >= 0.75 or (claim.episode_payment_amount or 0) > 3000:
            claim_priority = "urgent"
        elif risk_score >= 0.5:
            claim_priority = "high"
        else:
            claim_priority = "normal"

        # Build supporting excerpts from code supporting_text fields
        excerpts: List[DocumentExcerpt] = []
        seen_docs = set()
        for code_item in icd10[:3] + cpt[:2]:
            if code_item.supporting_text and code_item.source_document_id:
                doc_key = str(code_item.source_document_id)
                if doc_key not in seen_docs:
                    seen_docs.add(doc_key)
                    excerpts.append(
                        DocumentExcerpt(
                            document_id=code_item.source_document_id,
                            document_type="clinical_note",
                            excerpt=code_item.supporting_text[:500],
                            relevance_score=code_item.confidence,
                        )
                    )

        pdgm_info = None
        if claim.pdgm_hipps_code:
            pdgm_info = PDGMInfo(
                hipps_code=claim.pdgm_hipps_code,
                clinical_group=claim.pdgm_clinical_group,
                functional_level=claim.pdgm_functional_level,
                comorbidity_adj=claim.pdgm_comorbidity_adj,
                episode_payment_amount=claim.episode_payment_amount,
            )

        item = VerificationQueueItem(
            claim_id=claim.id,
            patient_name=patient.full_name if patient else "Unknown",
            patient_dob=patient.dob.isoformat() if patient and patient.dob else None,
            patient_mrn=patient.mrn if patient else None,
            payer_name=claim.payer_name,
            payer_id=claim.payer_id,
            episode_start_date=claim.episode_start_date,
            episode_end_date=claim.episode_end_date,
            icd10_codes=icd10,
            cpt_codes=cpt,
            hcpcs_codes=hcpcs,
            coding_confidence=claim.coding_confidence or 0.0,
            completeness_score=claim.completeness_score or 0.0,
            denial_risk_score=risk_score,
            denial_risk_level=risk_level,
            denial_risk_reasons=denial_reasons,
            pdgm_info=pdgm_info,
            episode_payment_amount=claim.episode_payment_amount,
            supporting_excerpts=excerpts,
            suggested_additional_codes=suggested,
            queued_at=claim.updated_at,
            priority=claim_priority,
            source_document_count=len(claim.source_document_ids or []),
        )
        queue_items.append(item)

    await audit.log(
        action=AuditAction.LIST,
        resource_type="verification_queue",
        actor_id=current_user.sub,
        actor_email=current_user.email,
        agency_id=current_user.agency_id,
        metadata={"result_count": len(queue_items)},
    )
    return queue_items


@router.get("/{claim_id}", response_model=ClaimRead)
async def get_claim(
    claim_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_user_context),
    audit: AuditLogger = Depends(get_audit_logger),
):
    """Get a single claim by ID."""
    result = await db.execute(select(Claim).where(Claim.id == claim_id))
    claim = result.scalar_one_or_none()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    if not current_user.can_access_agency(str(claim.agency_id)):
        await audit.log_access_denied(
            actor_id=current_user.sub,
            resource_type="claim",
            resource_id=str(claim_id),
            reason="agency_mismatch",
        )
        raise HTTPException(status_code=403, detail="Access denied")

    await audit.log(
        action=AuditAction.READ,
        resource_type="claim",
        resource_id=str(claim_id),
        actor_id=current_user.sub,
        actor_email=current_user.email,
        agency_id=current_user.agency_id,
    )
    return claim


@router.patch("/{claim_id}/approve", response_model=ClaimRead)
async def approve_claim(
    claim_id: UUID,
    payload: ClaimApprovalRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role(Roles.ADMIN, Roles.CODER, Roles.REVIEWER)),
    audit: AuditLogger = Depends(get_audit_logger),
):
    """
    Approve a claim in the verification queue.
    Optionally update codes before approval.
    Triggers async submission to clearinghouse.
    """
    result = await db.execute(select(Claim).where(Claim.id == claim_id))
    claim = result.scalar_one_or_none()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    if claim.status != ClaimStatus.PENDING_REVIEW:
        raise HTTPException(
            status_code=400,
            detail=f"Claim cannot be approved from status {claim.status}",
        )

    if not current_user.can_access_agency(str(claim.agency_id)):
        raise HTTPException(status_code=403, detail="Access denied")

    # Track reviewer overrides (Phase 2 — FR-055 learning loop)
    original_icd10 = {c["code"]: c for c in (claim.icd10_codes or []) if c.get("code")}
    original_cpt = {c["code"]: c for c in (claim.cpt_codes or []) if c.get("code")}
    original_hcpcs = {c["code"]: c for c in (claim.hcpcs_codes or []) if c.get("code")}

    # Apply any code edits from reviewer
    if payload.icd10_codes is not None:
        claim.icd10_codes = payload.icd10_codes
    if payload.cpt_codes is not None:
        claim.cpt_codes = payload.cpt_codes
    if payload.hcpcs_codes is not None:
        claim.hcpcs_codes = payload.hcpcs_codes

    # Compute and persist diffs
    def _record_overrides(original: dict, final_codes: list | None, code_type: str):
        if final_codes is None:
            return
        final = {c["code"]: c for c in final_codes if c.get("code")}
        # Removed
        for code, orig_c in original.items():
            if code not in final:
                db.add(ReviewerOverride(
                    agency_id=claim.agency_id, claim_id=claim.id,
                    reviewer_id=current_user.sub, code=code, code_type=code_type,
                    action="removed", original_confidence=orig_c.get("confidence"),
                ))
        # Added
        for code, new_c in final.items():
            if code not in original:
                db.add(ReviewerOverride(
                    agency_id=claim.agency_id, claim_id=claim.id,
                    reviewer_id=current_user.sub, code=code, code_type=code_type,
                    action="added", original_confidence=None,
                ))
            else:
                # Kept (in both original and final)
                db.add(ReviewerOverride(
                    agency_id=claim.agency_id, claim_id=claim.id,
                    reviewer_id=current_user.sub, code=code, code_type=code_type,
                    action="kept", original_confidence=original[code].get("confidence"),
                ))

    _record_overrides(original_icd10, payload.icd10_codes, "icd10")
    _record_overrides(original_cpt, payload.cpt_codes, "cpt")
    _record_overrides(original_hcpcs, payload.hcpcs_codes, "hcpcs")

    claim.status = ClaimStatus.APPROVED
    claim.reviewer_id = current_user.sub
    claim.reviewer_notes = payload.reviewer_notes
    claim.approved_at = datetime.utcnow()

    await db.commit()
    await db.refresh(claim)

    # Trigger async clearinghouse submission if auto-submit is enabled
    from app.config import settings
    if settings.ENABLE_AUTO_SUBMISSION:
        from app.workers.submission_worker import submit_approved_claim
        submit_approved_claim.delay(str(claim_id))

    await audit.log(
        action=AuditAction.APPROVE,
        resource_type="claim",
        resource_id=str(claim_id),
        actor_id=current_user.sub,
        actor_email=current_user.email,
        agency_id=str(claim.agency_id),
        metadata={"reviewer_notes": payload.reviewer_notes},
    )
    logger.info(f"Claim {claim_id} approved by {current_user.sub}")
    return claim


@router.patch("/{claim_id}/reject", response_model=ClaimRead)
async def reject_claim(
    claim_id: UUID,
    payload: ClaimRejectionRequest,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role(Roles.ADMIN, Roles.CODER, Roles.REVIEWER)),
    audit: AuditLogger = Depends(get_audit_logger),
):
    """
    Reject a claim from the verification queue.
    Sends the claim back to DRAFT status with rejection reason.
    """
    result = await db.execute(select(Claim).where(Claim.id == claim_id))
    claim = result.scalar_one_or_none()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    if not current_user.can_access_agency(str(claim.agency_id)):
        raise HTTPException(status_code=403, detail="Access denied")

    claim.status = ClaimStatus.DRAFT
    claim.rejection_reason = payload.rejection_reason
    claim.reviewer_notes = payload.reviewer_notes
    claim.reviewer_id = current_user.sub
    claim.rejected_at = datetime.utcnow()

    await db.commit()
    await db.refresh(claim)

    await audit.log(
        action=AuditAction.REJECT,
        resource_type="claim",
        resource_id=str(claim_id),
        actor_id=current_user.sub,
        actor_email=current_user.email,
        agency_id=str(claim.agency_id),
        metadata={"rejection_reason": payload.rejection_reason, "reviewer_notes": payload.reviewer_notes},
    )
    logger.info(f"Claim {claim_id} rejected by {current_user.sub}: {payload.rejection_reason[:100]}")
    return claim


@router.patch("/{claim_id}", response_model=ClaimRead)
async def update_claim(
    claim_id: UUID,
    payload: ClaimUpdate,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(require_role(Roles.ADMIN, Roles.CODER)),
):
    """General-purpose claim update for admin/coder edits."""
    result = await db.execute(select(Claim).where(Claim.id == claim_id))
    claim = result.scalar_one_or_none()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    if not current_user.can_access_agency(str(claim.agency_id)):
        raise HTTPException(status_code=403, detail="Access denied")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(claim, field, value)

    await db.commit()
    await db.refresh(claim)
    return claim
