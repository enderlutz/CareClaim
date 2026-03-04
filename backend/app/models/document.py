"""
ClinicalDocument model — stores raw and structured clinical notes.
Used as input for the NLP and coding pipeline.
"""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class ClinicalDocument(Base):
    """
    Stores clinical documents ingested from FHIR or file uploads.
    Includes raw text, NLP-extracted structured data, and processing metadata.
    """

    __tablename__ = "clinical_documents"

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

    # Document classification
    document_type = Column(
        String(100),
        nullable=False,
        comment="oasis | visit_note | physician_order | discharge_summary | lab_result | care_plan",
        index=True,
    )
    document_subtype = Column(String(100), nullable=True)

    # Source tracking
    fhir_document_id = Column(String(255), nullable=True, index=True)
    fhir_resource_type = Column(String(100), nullable=True, comment="DocumentReference | Composition | DiagnosticReport")
    source_file = Column(String(500), nullable=True, comment="S3 key or original filename")
    upload_id = Column(
        UUID(as_uuid=True),
        ForeignKey("file_uploads.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Content
    raw_text = Column(Text, nullable=True, comment="Full extracted text from document")
    raw_html = Column(Text, nullable=True)
    page_count = Column(String(10), nullable=True)

    # NLP-extracted structured data
    structured_data = Column(
        JSONB,
        nullable=True,
        comment="""
        {
          "entities": {
            "diagnoses": [{"text": "...", "code": "...", "confidence": 0.95}],
            "procedures": [...],
            "supplies": [...],
            "functional_limitations": [...],
            "medications": [...]
          },
          "dates": {"service_start": "...", "service_end": "..."},
          "provider": {"name": "...", "npi": "..."},
          "extraction_model": "claude-sonnet-4-6",
          "extraction_version": "1.0"
        }
        """,
    )

    # Processing status
    processing_status = Column(
        String(50),
        default="pending",
        nullable=False,
        comment="pending | processing | completed | failed",
    )
    processing_error = Column(Text, nullable=True)
    processed_at = Column(DateTime(timezone=True), nullable=True)

    # Service dates
    service_date = Column(DateTime(timezone=True), nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    patient = relationship("Patient", back_populates="documents")
    agency = relationship("Agency", back_populates="documents")
    upload = relationship("FileUpload", foreign_keys=[upload_id], lazy="select")

    def __repr__(self) -> str:
        return f"<ClinicalDocument id={self.id} type={self.document_type!r} patient={self.patient_id}>"
