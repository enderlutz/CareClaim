"""initial_schema

Revision ID: 001
Revises:
Create Date: 2026-03-01 00:00:00.000000

Creates all ARIA tables and enables required PostgreSQL extensions.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Extensions ──────────────────────────────────────────────────────────
    op.execute("CREATE EXTENSION IF NOT EXISTS \"uuid-ossp\"")
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # ── Enums ───────────────────────────────────────────────────────────────
    claimstatus = postgresql.ENUM(
        "DRAFT",
        "PENDING_REVIEW",
        "APPROVED",
        "SUBMITTED",
        "ACKNOWLEDGED",
        "PAID",
        "PARTIAL_PAID",
        "DENIED",
        "APPEALING",
        "APPEAL_APPROVED",
        "VOIDED",
        name="claimstatus",
        create_type=True,
    )
    claimstatus.create(op.get_bind(), checkfirst=True)

    appealstatus = postgresql.ENUM(
        "generated",
        "submitted",
        "acknowledged",
        "approved",
        "rejected",
        "submission_failed",
        name="appealstatus",
        create_type=True,
    )
    appealstatus.create(op.get_bind(), checkfirst=True)

    # ── agencies ─────────────────────────────────────────────────────────────
    op.create_table(
        "agencies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("npi", sa.String(10), nullable=False),
        sa.Column("tax_id", sa.String(20), nullable=True),
        sa.Column("fhir_url", sa.Text, nullable=True),
        sa.Column("ingestion_mode", sa.String(50), nullable=False, server_default="file_upload"),
        sa.Column("billing_rate", sa.Float, nullable=True),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("contact_name", sa.String(255), nullable=True),
        sa.Column("contact_email", sa.String(255), nullable=True),
        sa.Column("contact_phone", sa.String(20), nullable=True),
        sa.Column("address", postgresql.JSONB, nullable=True),
        sa.Column("ehr_type", sa.String(100), nullable=True),
        sa.Column("clearinghouse", sa.String(50), server_default="waystar"),
        sa.Column("payer_config", postgresql.JSONB, nullable=True),
        sa.Column("fhir_client_id", sa.Text, nullable=True),
        sa.Column("fhir_client_secret_enc", sa.Text, nullable=True),
        sa.Column("upload_reminder_hours", sa.Integer, nullable=True, server_default="48"),
        sa.Column("historical_billing_baseline", sa.Float, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_agencies_name", "agencies", ["name"])
    op.create_index("ix_agencies_npi", "agencies", ["npi"], unique=True)
    op.create_index("ix_agencies_id", "agencies", ["id"])

    # ── patients ─────────────────────────────────────────────────────────────
    op.create_table(
        "patients",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fhir_patient_id", sa.String(255), nullable=True),
        sa.Column("mrn", sa.String(100), nullable=True),
        sa.Column("external_id", sa.String(255), nullable=True),
        sa.Column("first_name", sa.String(100), nullable=False),
        sa.Column("last_name", sa.String(100), nullable=False),
        sa.Column("middle_name", sa.String(100), nullable=True),
        sa.Column("dob", sa.Date, nullable=True),
        sa.Column("gender", sa.String(10), nullable=True),
        sa.Column("ssn_last4", sa.String(4), nullable=True),
        sa.Column("phone", sa.String(20), nullable=True),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("address", postgresql.JSONB, nullable=True),
        sa.Column("insurance_info", postgresql.JSONB, nullable=True),
        sa.Column("hic_number", sa.String(50), nullable=True),
        sa.Column("mbi", sa.String(11), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_patients_id", "patients", ["id"])
    op.create_index("ix_patients_agency_id", "patients", ["agency_id"])
    op.create_index("ix_patients_fhir_patient_id", "patients", ["fhir_patient_id"])
    op.create_index("ix_patients_mrn", "patients", ["mrn"])
    op.create_index("ix_patients_mbi", "patients", ["mbi"])

    # ── file_uploads ──────────────────────────────────────────────────────────
    op.create_table(
        "file_uploads",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("original_filename", sa.String(500), nullable=False),
        sa.Column("s3_key", sa.String(1000), nullable=True),
        sa.Column("file_type", sa.String(20), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger, nullable=True),
        sa.Column("mime_type", sa.String(100), nullable=True),
        sa.Column("checksum_md5", sa.String(32), nullable=True),
        sa.Column("uploaded_by", sa.String(255), nullable=False),
        sa.Column("upload_notes", sa.Text, nullable=True),
        sa.Column("status", sa.String(50), nullable=False, server_default="uploaded"),
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processing_completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processing_error", sa.Text, nullable=True),
        sa.Column("total_records", sa.Integer, nullable=True),
        sa.Column("processed_records", sa.Integer, nullable=False, server_default="0"),
        sa.Column("failed_records", sa.Integer, nullable=False, server_default="0"),
        sa.Column("created_patient_ids", postgresql.JSONB, nullable=True),
        sa.Column("created_document_ids", postgresql.JSONB, nullable=True),
        sa.Column("created_claim_ids", postgresql.JSONB, nullable=True),
        sa.Column("parsing_metadata", postgresql.JSONB, nullable=True),
        sa.Column("validation_errors", postgresql.JSONB, nullable=True),
        sa.Column("celery_task_id", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_file_uploads_id", "file_uploads", ["id"])
    op.create_index("ix_file_uploads_agency_id", "file_uploads", ["agency_id"])
    op.create_index("ix_file_uploads_status", "file_uploads", ["status"])
    op.create_index("ix_file_uploads_celery_task_id", "file_uploads", ["celery_task_id"])

    # ── clinical_documents ────────────────────────────────────────────────────
    op.create_table(
        "clinical_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("patients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_type", sa.String(100), nullable=False),
        sa.Column("document_subtype", sa.String(100), nullable=True),
        sa.Column("fhir_document_id", sa.String(255), nullable=True),
        sa.Column("fhir_resource_type", sa.String(100), nullable=True),
        sa.Column("source_file", sa.String(500), nullable=True),
        sa.Column("upload_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("file_uploads.id", ondelete="SET NULL"), nullable=True),
        sa.Column("raw_text", sa.Text, nullable=True),
        sa.Column("raw_html", sa.Text, nullable=True),
        sa.Column("page_count", sa.String(10), nullable=True),
        sa.Column("structured_data", postgresql.JSONB, nullable=True),
        sa.Column("processing_status", sa.String(50), nullable=False, server_default="pending"),
        sa.Column("processing_error", sa.Text, nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("service_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_clinical_documents_id", "clinical_documents", ["id"])
    op.create_index("ix_clinical_documents_patient_id", "clinical_documents", ["patient_id"])
    op.create_index("ix_clinical_documents_agency_id", "clinical_documents", ["agency_id"])
    op.create_index("ix_clinical_documents_document_type", "clinical_documents", ["document_type"])
    op.create_index("ix_clinical_documents_fhir_document_id", "clinical_documents", ["fhir_document_id"])

    # ── claims ────────────────────────────────────────────────────────────────
    op.create_table(
        "claims",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("patient_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("patients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("episode_start_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("episode_end_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("billing_period_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("billing_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.Enum(
            "DRAFT", "PENDING_REVIEW", "APPROVED", "SUBMITTED", "ACKNOWLEDGED",
            "PAID", "PARTIAL_PAID", "DENIED", "APPEALING", "APPEAL_APPROVED", "VOIDED",
            name="claimstatus",
            create_type=False,
        ), nullable=False, server_default="DRAFT"),
        sa.Column("icd10_codes", postgresql.JSONB, nullable=True),
        sa.Column("cpt_codes", postgresql.JSONB, nullable=True),
        sa.Column("hcpcs_codes", postgresql.JSONB, nullable=True),
        sa.Column("pdgm_hipps_code", sa.String(5), nullable=True),
        sa.Column("pdgm_clinical_group", sa.String(50), nullable=True),
        sa.Column("pdgm_functional_level", sa.String(50), nullable=True),
        sa.Column("pdgm_comorbidity_adj", sa.String(50), nullable=True),
        sa.Column("episode_payment_amount", sa.Float, nullable=True),
        sa.Column("coding_confidence", sa.Float, nullable=True),
        sa.Column("completeness_score", sa.Float, nullable=True),
        sa.Column("denial_risk_score", sa.Float, nullable=True),
        sa.Column("denial_risk_reasons", postgresql.JSONB, nullable=True),
        sa.Column("denial_risk_assessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_document_ids", postgresql.JSONB, nullable=True),
        sa.Column("reviewer_id", sa.String(255), nullable=True),
        sa.Column("reviewer_notes", sa.Text, nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text, nullable=True),
        sa.Column("clearinghouse_id", sa.String(255), nullable=True),
        sa.Column("clearinghouse_trace_number", sa.String(50), nullable=True),
        sa.Column("edi_837_file", sa.String(500), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payer_response", postgresql.JSONB, nullable=True),
        sa.Column("billed_amount", sa.Float, nullable=True),
        sa.Column("allowed_amount", sa.Float, nullable=True),
        sa.Column("paid_amount", sa.Float, nullable=True),
        sa.Column("adjustment_amount", sa.Float, nullable=True),
        sa.Column("payer_id", sa.String(50), nullable=True),
        sa.Column("payer_name", sa.String(255), nullable=True),
        sa.Column("claim_type", sa.String(10), server_default="837P"),
        sa.Column("patient_control_number", sa.String(50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_claims_id", "claims", ["id"])
    op.create_index("ix_claims_patient_id", "claims", ["patient_id"])
    op.create_index("ix_claims_agency_id", "claims", ["agency_id"])
    op.create_index("ix_claims_status", "claims", ["status"])
    op.create_index("ix_claims_payer_id", "claims", ["payer_id"])
    op.create_index("ix_claims_clearinghouse_id", "claims", ["clearinghouse_id"])

    # ── appeals ───────────────────────────────────────────────────────────────
    op.create_table(
        "appeals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("denial_code", sa.String(20), nullable=True),
        sa.Column("denial_reason", sa.Text, nullable=False),
        sa.Column("additional_context", sa.Text, nullable=True),
        sa.Column("letter_text", sa.Text, nullable=True),
        sa.Column("letter_s3_key", sa.String(1000), nullable=True),
        sa.Column("status", sa.Enum(
            "generated", "submitted", "acknowledged", "approved", "rejected", "submission_failed",
            name="appealstatus",
            create_type=False,
        ), nullable=False, server_default="generated"),
        sa.Column("appeal_reference", sa.String(100), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("response_received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_appeals_id", "appeals", ["id"])
    op.create_index("ix_appeals_claim_id", "appeals", ["claim_id"])
    op.create_index("ix_appeals_agency_id", "appeals", ["agency_id"])
    op.create_index("ix_appeals_status", "appeals", ["status"])

    # ── reviewer_overrides (Phase 2 — learning loop) ──────────────────────────
    op.create_table(
        "reviewer_overrides",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text("uuid_generate_v4()")),
        sa.Column("agency_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("claim_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("claims.id", ondelete="CASCADE"), nullable=False),
        sa.Column("reviewer_id", sa.String(255), nullable=False),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("code_type", sa.String(10), nullable=False),  # icd10 | cpt | hcpcs
        sa.Column("action", sa.String(10), nullable=False),     # added | removed | kept
        sa.Column("original_confidence", sa.Float, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_reviewer_overrides_agency_id", "reviewer_overrides", ["agency_id"])
    op.create_index("ix_reviewer_overrides_reviewer_id", "reviewer_overrides", ["reviewer_id"])
    op.create_index("ix_reviewer_overrides_code", "reviewer_overrides", ["code"])


def downgrade() -> None:
    op.drop_table("reviewer_overrides")
    op.drop_table("appeals")
    op.drop_table("claims")
    op.drop_table("clinical_documents")
    op.drop_table("file_uploads")
    op.drop_table("patients")
    op.drop_table("agencies")

    op.execute("DROP TYPE IF EXISTS appealstatus")
    op.execute("DROP TYPE IF EXISTS claimstatus")
