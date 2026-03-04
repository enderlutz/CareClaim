"""
Appeal model — persists AI-generated appeal letters and tracks submission status.
"""
import enum
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, Enum, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class AppealStatus(str, enum.Enum):
    GENERATED = "generated"
    SUBMITTED = "submitted"
    ACKNOWLEDGED = "acknowledged"
    APPROVED = "approved"
    REJECTED = "rejected"
    SUBMISSION_FAILED = "submission_failed"


class Appeal(Base):
    """
    Persisted appeal record for a denied claim.
    Stores the Claude-generated letter text (and S3 reference) plus the
    full submission lifecycle from generation through payer response.
    """

    __tablename__ = "appeals"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    claim_id = Column(
        UUID(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    agency_id = Column(
        UUID(as_uuid=True),
        ForeignKey("agencies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Denial details
    denial_code = Column(String(20), nullable=True)
    denial_reason = Column(Text, nullable=False)
    additional_context = Column(Text, nullable=True)

    # Letter storage — full text in DB, also archived to S3
    letter_text = Column(Text, nullable=True)
    letter_s3_key = Column(String(1000), nullable=True)

    # Submission lifecycle
    status = Column(
        Enum(AppealStatus),
        nullable=False,
        default=AppealStatus.GENERATED,
        index=True,
    )
    appeal_reference = Column(String(100), nullable=True, comment="Waystar or payer confirmation reference")
    submitted_at = Column(DateTime(timezone=True), nullable=True)
    response_received_at = Column(DateTime(timezone=True), nullable=True)

    # Audit
    created_by = Column(String(255), nullable=True, comment="Auth0 sub of user who triggered generation")

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    claim = relationship("Claim", backref="appeals", lazy="select")

    def __repr__(self) -> str:
        return f"<Appeal id={self.id} claim={self.claim_id} status={self.status}>"
