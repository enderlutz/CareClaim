"""
Claim model — the central entity representing a home health billing claim.
Tracks the full lifecycle from AI coding through submission and payment.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class ClaimStatus(str, enum.Enum):
    """Claim lifecycle status enum."""
    DRAFT = "DRAFT"                     # AI coded, not yet in review queue
    PENDING_REVIEW = "PENDING_REVIEW"   # In human verification queue
    APPROVED = "APPROVED"               # Coder-approved, ready for submission
    SUBMITTED = "SUBMITTED"             # Sent to clearinghouse
    ACKNOWLEDGED = "ACKNOWLEDGED"       # Clearinghouse acknowledged receipt
    PAID = "PAID"                       # Payment received (ERA processed)
    PARTIAL_PAID = "PARTIAL_PAID"       # Partial payment received
    DENIED = "DENIED"                   # Payer denied the claim
    APPEALING = "APPEALING"             # Appeal submitted
    APPEAL_APPROVED = "APPEAL_APPROVED" # Appeal won
    VOIDED = "VOIDED"                   # Claim voided/cancelled


class Claim(Base):
    """
    Home health billing claim with AI-generated coding and risk assessment.
    Links patient episodes to ICD-10, CPT, and HCPCS codes for submission.
    """

    __tablename__ = "claims"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    patient_id = Column(
        UUID(as_uuid=True),
        ForeignKey("patients.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    agency_id = Column(
        UUID(as_uuid=True),
        ForeignKey("agencies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Episode / billing period
    episode_start_date = Column(DateTime(timezone=True), nullable=True)
    episode_end_date = Column(DateTime(timezone=True), nullable=True)
    billing_period_start = Column(DateTime(timezone=True), nullable=True)
    billing_period_end = Column(DateTime(timezone=True), nullable=True)

    # Claim status
    status = Column(
        Enum(ClaimStatus),
        nullable=False,
        default=ClaimStatus.DRAFT,
        index=True,
    )

    # AI-generated medical codes with confidence scores
    icd10_codes = Column(
        JSONB,
        nullable=True,
        comment="""
        [
          {
            "code": "I10",
            "description": "Essential (primary) hypertension",
            "confidence": 0.97,
            "is_primary": true,
            "supporting_text": "Patient has history of hypertension...",
            "source_document_id": "uuid"
          }
        ]
        """,
    )
    cpt_codes = Column(
        JSONB,
        nullable=True,
        comment="""
        [
          {
            "code": "97110",
            "description": "Therapeutic exercises",
            "confidence": 0.92,
            "units": 2,
            "supporting_text": "PT performed strengthening exercises...",
            "source_document_id": "uuid"
          }
        ]
        """,
    )
    hcpcs_codes = Column(
        JSONB,
        nullable=True,
        comment="""
        [
          {
            "code": "A6216",
            "description": "Gauze, non-impregnated, non-sterile, pad size 16 sq. in. or less",
            "confidence": 0.88,
            "quantity": 10,
            "supporting_text": "Wound care supplies used...",
            "source_document_id": "uuid"
          }
        ]
        """,
    )

    # PDGM grouper results
    pdgm_hipps_code = Column(String(5), nullable=True, comment="PDGM HIPPS code for Medicare payment")
    pdgm_clinical_group = Column(String(50), nullable=True)
    pdgm_functional_level = Column(String(50), nullable=True)
    pdgm_comorbidity_adj = Column(String(50), nullable=True)
    episode_payment_amount = Column(Float, nullable=True, comment="Expected PDGM payment amount")

    # AI quality scores
    coding_confidence = Column(Float, nullable=True, comment="Overall coding confidence 0.0-1.0")
    completeness_score = Column(Float, nullable=True, comment="Documentation completeness 0.0-1.0")

    # Denial risk prediction
    denial_risk_score = Column(Float, nullable=True, comment="Denial probability 0.0-1.0")
    denial_risk_reasons = Column(
        JSONB,
        nullable=True,
        comment="""
        [
          {
            "reason": "Missing physician signature on plan of care",
            "severity": "high",
            "suggested_fix": "Obtain physician signature before submission"
          }
        ]
        """,
    )
    denial_risk_assessed_at = Column(DateTime(timezone=True), nullable=True)

    # Source documents used for coding
    source_document_ids = Column(JSONB, nullable=True, comment="List of document UUIDs used for coding")

    # Reviewer / approval
    reviewer_id = Column(String(255), nullable=True, comment="Auth0 sub of approving coder")
    reviewer_notes = Column(Text, nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    rejected_at = Column(DateTime(timezone=True), nullable=True)
    rejection_reason = Column(Text, nullable=True)

    # Clearinghouse submission
    clearinghouse_id = Column(String(255), nullable=True, index=True, comment="Waystar claim ID")
    clearinghouse_trace_number = Column(String(50), nullable=True)
    edi_837_file = Column(String(500), nullable=True, comment="S3 key of generated 837 EDI file")
    submitted_at = Column(DateTime(timezone=True), nullable=True)

    # Payer response (835 ERA data)
    payer_response = Column(
        JSONB,
        nullable=True,
        comment="""
        {
          "payer_name": "Aetna",
          "payer_id": "60054",
          "check_number": "123456",
          "check_date": "2024-01-15",
          "paid_amount": 1842.50,
          "adjustment_codes": [
            {"code": "CO-45", "amount": 200.00, "description": "Charge exceeds fee schedule"}
          ],
          "denial_codes": [],
          "era_file_key": "s3://..."
        }
        """,
    )

    # Financial
    billed_amount = Column(Float, nullable=True)
    allowed_amount = Column(Float, nullable=True)
    paid_amount = Column(Float, nullable=True)
    adjustment_amount = Column(Float, nullable=True)

    # Payer info
    payer_id = Column(String(50), nullable=True, index=True)
    payer_name = Column(String(255), nullable=True)
    claim_type = Column(String(10), default="837P", comment="837P | 837I")

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    patient = relationship("Patient", back_populates="claims")
    agency = relationship("Agency", back_populates="claims")

    def __repr__(self) -> str:
        return f"<Claim id={self.id} status={self.status} patient={self.patient_id}>"
