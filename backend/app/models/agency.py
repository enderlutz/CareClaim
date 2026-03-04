"""
Agency model — represents a home health agency using ARIA.
"""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text, func  # noqa: F401
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class Agency(Base):
    """
    Represents a home health agency customer.
    Each agency has its own FHIR endpoint or file upload configuration.
    """

    __tablename__ = "agencies"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    name = Column(String(255), nullable=False, index=True)
    npi = Column(String(10), nullable=False, unique=True, index=True, comment="National Provider Identifier")
    tax_id = Column(String(20), nullable=True)
    fhir_url = Column(Text, nullable=True, comment="FHIR R4 base URL for EHR integration")
    ingestion_mode = Column(
        String(50),
        nullable=False,
        default="file_upload",
        comment="fhir | file_upload | api",
    )
    billing_rate = Column(Float, nullable=True, comment="Per-claim billing rate in USD")
    active = Column(Boolean, default=True, nullable=False)
    historical_billing_baseline = Column(Float, nullable=True, comment="Annual revenue before ARIA (USD) — used for real lift calculation")
    upload_reminder_hours = Column(Integer, nullable=True, server_default="48", comment="Hours without upload before SES reminder is sent")

    # Contact info
    contact_name = Column(String(255), nullable=True)
    contact_email = Column(String(255), nullable=True)
    contact_phone = Column(String(20), nullable=True)
    address = Column(JSONB, nullable=True, comment="Structured address JSON")

    # EHR / clearinghouse config
    ehr_type = Column(String(100), nullable=True, comment="homecare_homebase | matrixcare | alora | kinnser")
    clearinghouse = Column(String(50), default="waystar", comment="waystar | changehealthcare")
    payer_config = Column(JSONB, nullable=True, comment="Payer-specific NPI/billing mappings")

    # FHIR auth credentials (encrypted at rest via RDS)
    fhir_client_id = Column(Text, nullable=True)
    fhir_client_secret_enc = Column(Text, nullable=True, comment="Encrypted client secret")

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    patients = relationship("Patient", back_populates="agency", lazy="select")
    claims = relationship("Claim", back_populates="agency", lazy="select")
    documents = relationship("ClinicalDocument", back_populates="agency", lazy="select")
    uploads = relationship("FileUpload", back_populates="agency", lazy="select")

    def __repr__(self) -> str:
        return f"<Agency id={self.id} name={self.name!r} npi={self.npi!r}>"
