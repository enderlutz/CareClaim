"""
Pydantic schemas for Claim request/response serialization.
"""
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.models.claim import ClaimStatus


# ── Code Schemas ──────────────────────────────────────────────────────────

class ICD10Code(BaseModel):
    code: str = Field(..., description="ICD-10-CM code (e.g., I10)")
    description: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    is_primary: bool = False
    supporting_text: Optional[str] = None
    source_document_id: Optional[UUID] = None


class CPTCode(BaseModel):
    code: str = Field(..., description="CPT procedure code")
    description: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    units: int = Field(default=1, ge=1)
    supporting_text: Optional[str] = None
    source_document_id: Optional[UUID] = None


class HCPCSCode(BaseModel):
    code: str = Field(..., description="HCPCS Level II code")
    description: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    quantity: Optional[int] = None
    supporting_text: Optional[str] = None
    source_document_id: Optional[UUID] = None


class DenialRiskReason(BaseModel):
    reason: str
    severity: str = Field(..., pattern="^(low|medium|high|critical)$")
    suggested_fix: Optional[str] = None


class SuggestedCode(BaseModel):
    """
    A low-confidence code the AI considered but scored below the assignment threshold.
    Shown in the Suggested Codes panel in the verification queue for one-click addition.
    """
    code: str
    code_type: str = Field(..., description="icd10 | cpt | hcpcs")
    description: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    supporting_text: Optional[str] = None


class PDGMInfo(BaseModel):
    hipps_code: Optional[str] = None
    clinical_group: Optional[str] = None
    functional_level: Optional[str] = None
    comorbidity_adj: Optional[str] = None
    episode_payment_amount: Optional[float] = None


# ── Base Claim Schemas ────────────────────────────────────────────────────

class ClaimBase(BaseModel):
    patient_id: UUID
    agency_id: UUID
    episode_start_date: Optional[datetime] = None
    episode_end_date: Optional[datetime] = None
    billing_period_start: Optional[datetime] = None
    billing_period_end: Optional[datetime] = None
    claim_type: str = "837P"
    payer_id: Optional[str] = None
    payer_name: Optional[str] = None


class ClaimCreate(ClaimBase):
    """Schema for creating a new claim (typically from coding pipeline)."""
    icd10_codes: Optional[List[Dict[str, Any]]] = None
    cpt_codes: Optional[List[Dict[str, Any]]] = None
    hcpcs_codes: Optional[List[Dict[str, Any]]] = None
    source_document_ids: Optional[List[str]] = None


class ClaimUpdate(BaseModel):
    """Schema for partial claim updates (reviewer edits)."""
    status: Optional[ClaimStatus] = None
    icd10_codes: Optional[List[Dict[str, Any]]] = None
    cpt_codes: Optional[List[Dict[str, Any]]] = None
    hcpcs_codes: Optional[List[Dict[str, Any]]] = None
    reviewer_notes: Optional[str] = None
    rejection_reason: Optional[str] = None
    billed_amount: Optional[float] = None


class ClaimRead(ClaimBase):
    """Full claim schema for API responses."""
    id: UUID
    status: ClaimStatus
    icd10_codes: Optional[List[Dict[str, Any]]] = None
    cpt_codes: Optional[List[Dict[str, Any]]] = None
    hcpcs_codes: Optional[List[Dict[str, Any]]] = None
    coding_confidence: Optional[float] = None
    completeness_score: Optional[float] = None
    denial_risk_score: Optional[float] = None
    denial_risk_reasons: Optional[List[Dict[str, Any]]] = None
    pdgm_hipps_code: Optional[str] = None
    pdgm_clinical_group: Optional[str] = None
    episode_payment_amount: Optional[float] = None
    reviewer_id: Optional[str] = None
    reviewer_notes: Optional[str] = None
    approved_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    clearinghouse_id: Optional[str] = None
    submitted_at: Optional[datetime] = None
    payer_response: Optional[Dict[str, Any]] = None
    billed_amount: Optional[float] = None
    paid_amount: Optional[float] = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ClaimWithCodes(ClaimRead):
    """Enriched claim schema with parsed code objects and patient info."""
    icd10_parsed: List[ICD10Code] = []
    cpt_parsed: List[CPTCode] = []
    hcpcs_parsed: List[HCPCSCode] = []
    denial_risk_parsed: List[DenialRiskReason] = []
    pdgm_info: Optional[PDGMInfo] = None

    model_config = {"from_attributes": True}


# ── Verification Queue Schema ─────────────────────────────────────────────

class DocumentExcerpt(BaseModel):
    """A snippet from a clinical document supporting a code assignment."""
    document_id: UUID
    document_type: str
    service_date: Optional[datetime] = None
    excerpt: str = Field(..., description="Relevant text excerpt from the document")
    relevance_score: float = Field(..., ge=0.0, le=1.0)


class VerificationQueueItem(BaseModel):
    """
    Full data package for a claim in the human verification queue.
    Includes AI-suggested codes, confidence scores, supporting excerpts,
    and denial risk analysis — everything a coder needs to review.
    """
    claim_id: UUID
    patient_name: str
    patient_dob: Optional[str] = None
    patient_mrn: Optional[str] = None
    payer_name: Optional[str] = None
    payer_id: Optional[str] = None
    episode_start_date: Optional[datetime] = None
    episode_end_date: Optional[datetime] = None

    # AI-coded codes with confidence
    icd10_codes: List[ICD10Code] = []
    cpt_codes: List[CPTCode] = []
    hcpcs_codes: List[HCPCSCode] = []

    # Overall quality scores
    coding_confidence: float = Field(..., ge=0.0, le=1.0, description="Average code confidence")
    completeness_score: float = Field(..., ge=0.0, le=1.0, description="Documentation completeness")

    # Denial risk
    denial_risk_score: float = Field(..., ge=0.0, le=1.0)
    denial_risk_level: str = Field(..., description="low | medium | high | critical")
    denial_risk_reasons: List[DenialRiskReason] = []

    # PDGM
    pdgm_info: Optional[PDGMInfo] = None
    episode_payment_amount: Optional[float] = None

    # Supporting document excerpts
    supporting_excerpts: List[DocumentExcerpt] = []

    # FR-053: low-confidence codes AI considered but didn't fully assign
    suggested_additional_codes: List[SuggestedCode] = []

    # Queue metadata
    queued_at: datetime
    priority: str = Field(default="normal", description="urgent | high | normal | low")
    source_document_count: int = 0

    model_config = {"from_attributes": True}


class ClaimApprovalRequest(BaseModel):
    """Request body for approving a claim with optional code edits."""
    reviewer_notes: Optional[str] = None
    icd10_codes: Optional[List[Dict[str, Any]]] = None
    cpt_codes: Optional[List[Dict[str, Any]]] = None
    hcpcs_codes: Optional[List[Dict[str, Any]]] = None


class ClaimRejectionRequest(BaseModel):
    """Request body for rejecting a claim."""
    rejection_reason: str = Field(..., min_length=10)
    reviewer_notes: Optional[str] = None


class ClaimListResponse(BaseModel):
    """Paginated claim list response."""
    items: List[ClaimRead]
    total: int
    page: int
    page_size: int
    total_pages: int
