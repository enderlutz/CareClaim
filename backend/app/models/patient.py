"""
Patient model — represents a home health patient linked to an agency.
"""
import uuid
from datetime import date, datetime

from sqlalchemy import Column, Date, DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class Patient(Base):
    """
    Represents a home health patient.
    Linked to the originating agency and optionally to a FHIR patient resource.
    """

    __tablename__ = "patients"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    agency_id = Column(
        UUID(as_uuid=True),
        ForeignKey("agencies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # Identifiers
    fhir_patient_id = Column(String(255), nullable=True, index=True, comment="FHIR Patient resource ID")
    mrn = Column(String(100), nullable=True, index=True, comment="Medical Record Number")
    external_id = Column(String(255), nullable=True, comment="EHR system patient ID")

    # Demographics
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    middle_name = Column(String(100), nullable=True)
    dob = Column(Date, nullable=True, comment="Date of birth")
    gender = Column(String(10), nullable=True)
    ssn_last4 = Column(String(4), nullable=True)

    # Contact
    phone = Column(String(20), nullable=True)
    email = Column(String(255), nullable=True)
    address = Column(JSONB, nullable=True)

    # Insurance / payer information
    insurance_info = Column(
        JSONB,
        nullable=True,
        comment="""
        {
          "primary": {
            "payer_id": "00801",
            "payer_name": "Medicare",
            "member_id": "1EG4TE5MK72",
            "group_number": null,
            "plan_name": "Medicare Part A"
          },
          "secondary": { ... }
        }
        """,
    )

    # Episode tracking
    hic_number = Column(String(50), nullable=True, comment="Medicare HIC/HICN or MBI")
    mbi = Column(String(11), nullable=True, comment="Medicare Beneficiary Identifier")

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    agency = relationship("Agency", back_populates="patients")
    documents = relationship("ClinicalDocument", back_populates="patient", lazy="select")
    claims = relationship("Claim", back_populates="patient", lazy="select")

    @property
    def full_name(self) -> str:
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join(p for p in parts if p)

    def __repr__(self) -> str:
        return f"<Patient id={self.id} name={self.full_name!r} mrn={self.mrn!r}>"
