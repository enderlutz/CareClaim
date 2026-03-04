"""
HIPAA-required audit log model.

Every access to or modification of PHI (patients, claims, appeals) must be logged.
This satisfies HIPAA Security Rule §164.312(b) — Audit Controls.
"""
import enum
from datetime import datetime
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Enum, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AuditAction(str, enum.Enum):
    # Data access
    READ = "READ"
    LIST = "LIST"

    # Data modification
    CREATE = "CREATE"
    UPDATE = "UPDATE"
    DELETE = "DELETE"

    # Claim workflow
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    SUBMIT = "SUBMIT"
    APPEAL = "APPEAL"

    # Auth events
    LOGIN = "LOGIN"
    LOGOUT = "LOGOUT"
    TOKEN_REFRESH = "TOKEN_REFRESH"

    # File handling
    UPLOAD = "UPLOAD"
    DOWNLOAD = "DOWNLOAD"


class AuditResult(str, enum.Enum):
    SUCCESS = "success"
    DENIED = "denied"       # 403 / 401
    ERROR = "error"         # 500


class AuditLog(Base):
    """
    Immutable audit trail of every PHI access/modification.

    Records are append-only — never updated or deleted.
    Retention: minimum 6 years per HIPAA §164.316(b)(2).
    """
    __tablename__ = "audit_logs"

    id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), primary_key=True, default=uuid4
    )

    # When
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Who — Auth0 sub is the canonical unique user identifier
    actor_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    actor_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    actor_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Scope
    agency_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)

    # What
    action: Mapped[AuditAction] = mapped_column(
        Enum(AuditAction), nullable=False, index=True
    )
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    resource_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)

    # Outcome
    result: Mapped[AuditResult] = mapped_column(
        Enum(AuditResult), nullable=False, default=AuditResult.SUCCESS
    )

    # Request metadata
    request_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    request_method: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)  # IPv6 max
    user_agent: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Extra structured context (e.g. old/new values, denial reason, etc.)
    metadata_: Mapped[Optional[dict]] = mapped_column(
        "metadata", JSONB, nullable=True
    )

    def __repr__(self) -> str:
        return (
            f"<AuditLog {self.action.value} {self.resource_type}:{self.resource_id} "
            f"by {self.actor_email} at {self.timestamp}>"
        )
