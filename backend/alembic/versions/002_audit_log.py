"""
002_audit_log

HIPAA Security Rule §164.312(b) — Audit Controls.
Creates the audit_logs table for immutable PHI access/modification records.

Retention policy: records must be kept for a MINIMUM of 6 years per HIPAA
§164.316(b)(2). Configure database backups / archival accordingly.

Revision ID: 002
Revises: 001
Create Date: 2026-03-02
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, UUID

# revision identifiers
revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create enum types (idempotent via DO block — safe to re-run)
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'auditaction') THEN
                CREATE TYPE auditaction AS ENUM (
                    'READ', 'LIST', 'CREATE', 'UPDATE', 'DELETE',
                    'APPROVE', 'REJECT', 'SUBMIT', 'APPEAL',
                    'LOGIN', 'LOGOUT', 'TOKEN_REFRESH',
                    'UPLOAD', 'DOWNLOAD'
                );
            END IF;
        END$$;
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'auditresult') THEN
                CREATE TYPE auditresult AS ENUM ('success', 'denied', 'error');
            END IF;
        END$$;
        """
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),

        # Actor (who)
        sa.Column("actor_id", sa.String(255), nullable=False),
        sa.Column("actor_email", sa.String(255), nullable=True),
        sa.Column("actor_name", sa.String(255), nullable=True),

        # Scope
        sa.Column("agency_id", sa.String(36), nullable=True),

        # Action (what)
        sa.Column("action", sa.Enum("READ", "LIST", "CREATE", "UPDATE", "DELETE",
                                     "APPROVE", "REJECT", "SUBMIT", "APPEAL",
                                     "LOGIN", "LOGOUT", "TOKEN_REFRESH",
                                     "UPLOAD", "DOWNLOAD",
                                     name="auditaction"), nullable=False),
        sa.Column("resource_type", sa.String(64), nullable=False),
        sa.Column("resource_id", sa.String(36), nullable=True),

        # Outcome
        sa.Column("result", sa.Enum("success", "denied", "error", name="auditresult"),
                  nullable=False, server_default="success"),

        # Request metadata
        sa.Column("request_path", sa.String(512), nullable=True),
        sa.Column("request_method", sa.String(10), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.Text, nullable=True),

        # Extra context
        sa.Column("metadata", JSONB, nullable=True),
    )

    # Performance indexes for common HIPAA audit queries:
    # "Show all access to patient X", "Show all actions by user Y", etc.
    op.create_index("ix_audit_logs_timestamp", "audit_logs", ["timestamp"])
    op.create_index("ix_audit_logs_actor_id", "audit_logs", ["actor_id"])
    op.create_index("ix_audit_logs_agency_id", "audit_logs", ["agency_id"])
    op.create_index("ix_audit_logs_resource_type", "audit_logs", ["resource_type"])
    op.create_index("ix_audit_logs_resource_id", "audit_logs", ["resource_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])

    # Composite index for "all access to a specific resource"
    op.create_index(
        "ix_audit_logs_resource",
        "audit_logs",
        ["resource_type", "resource_id"],
    )


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.execute("DROP TYPE IF EXISTS auditaction")
    op.execute("DROP TYPE IF EXISTS auditresult")
