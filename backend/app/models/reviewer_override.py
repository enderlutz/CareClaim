"""
ReviewerOverride model — tracks code-level changes made by human reviewers.
Drives the Phase 2 learning loop (FR-055): per-agency code recommendation tuning.
"""
import uuid

from sqlalchemy import Column, DateTime, Float, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID

from app.core.database import Base


class ReviewerOverride(Base):
    """
    Records every code-level decision a reviewer makes during claim approval.
    - action='added'   — reviewer added a code that AI did not assign
    - action='removed' — reviewer removed a code the AI assigned
    - action='kept'    — reviewer explicitly kept an AI-assigned code (approved as-is)

    Aggregate patterns drive per-agency recommendation adjustments.
    """

    __tablename__ = "reviewer_overrides"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agency_id = Column(
        UUID(as_uuid=True),
        ForeignKey("agencies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    claim_id = Column(
        UUID(as_uuid=True),
        ForeignKey("claims.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reviewer_id = Column(String(255), nullable=False, index=True, comment="Auth0 sub")

    # Code details
    code = Column(String(20), nullable=False, index=True)
    code_type = Column(String(10), nullable=False, comment="icd10 | cpt | hcpcs")
    action = Column(String(10), nullable=False, comment="added | removed | kept")
    original_confidence = Column(Float, nullable=True, comment="AI confidence when originally assigned")

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    def __repr__(self) -> str:
        return f"<ReviewerOverride agency={self.agency_id} code={self.code} action={self.action}>"
