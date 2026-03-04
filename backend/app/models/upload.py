"""
FileUpload model — tracks Alora and other manual file uploads.
"""
import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.core.database import Base


class FileUpload(Base):
    """
    Tracks file uploads from agencies that use manual ingestion (e.g., Alora EHR).
    Stores metadata about the upload, processing status, and extracted records.
    """

    __tablename__ = "file_uploads"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    agency_id = Column(
        UUID(as_uuid=True),
        ForeignKey("agencies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # File metadata
    original_filename = Column(String(500), nullable=False)
    s3_key = Column(String(1000), nullable=True, comment="S3 object key for stored file")
    file_type = Column(String(20), nullable=False, comment="csv | xlsx | pdf | json")
    file_size_bytes = Column(BigInteger, nullable=True)
    mime_type = Column(String(100), nullable=True)
    checksum_md5 = Column(String(32), nullable=True)

    # Upload context
    uploaded_by = Column(String(255), nullable=False, comment="Auth0 sub of uploader")
    upload_notes = Column(Text, nullable=True)

    # Processing status
    status = Column(
        String(50),
        default="uploaded",
        nullable=False,
        comment="uploaded | processing | completed | failed | partial",
        index=True,
    )
    processing_started_at = Column(DateTime(timezone=True), nullable=True)
    processing_completed_at = Column(DateTime(timezone=True), nullable=True)
    processing_error = Column(Text, nullable=True)

    # Results
    total_records = Column(Integer, nullable=True, comment="Total rows/pages found in file")
    processed_records = Column(Integer, default=0, nullable=False)
    failed_records = Column(Integer, default=0, nullable=False)
    created_patient_ids = Column(JSONB, nullable=True, comment="List of patient UUIDs created")
    created_document_ids = Column(JSONB, nullable=True, comment="List of document UUIDs created")
    created_claim_ids = Column(JSONB, nullable=True, comment="List of claim UUIDs created")

    # Parsed data summary
    parsing_metadata = Column(
        JSONB,
        nullable=True,
        comment="Column mapping, data quality stats, detected format version",
    )
    validation_errors = Column(JSONB, nullable=True, comment="List of validation errors with row numbers")

    # Celery task tracking
    celery_task_id = Column(String(255), nullable=True, index=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    agency = relationship("Agency", back_populates="uploads")

    def __repr__(self) -> str:
        return f"<FileUpload id={self.id} filename={self.original_filename!r} status={self.status!r}>"
