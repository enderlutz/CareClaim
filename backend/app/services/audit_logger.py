"""
HIPAA Audit Logger Service.

Provides a thin async service for writing audit log entries to the database.
All PHI-touching endpoints must call this service.

HIPAA reference: Security Rule §164.312(b) — Audit Controls.
"""
import logging
from typing import Any, Dict, Optional
from uuid import UUID

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditAction, AuditLog, AuditResult

logger = logging.getLogger(__name__)


class AuditLogger:
    """
    Writes an audit log entry for a single request/action.

    Instantiate once per request via FastAPI dependency injection.
    """

    def __init__(self, db: AsyncSession, request: Request):
        self._db = db
        self._request = request

    def _ip_address(self) -> str:
        """
        Extract real client IP, respecting X-Forwarded-For from load balancers.
        """
        xff = self._request.headers.get("x-forwarded-for")
        if xff:
            return xff.split(",")[0].strip()
        return self._request.client.host if self._request.client else "unknown"

    async def log(
        self,
        *,
        action: AuditAction,
        resource_type: str,
        actor_id: str,
        actor_email: Optional[str] = None,
        actor_name: Optional[str] = None,
        agency_id: Optional[str] = None,
        resource_id: Optional[str] = None,
        result: AuditResult = AuditResult.SUCCESS,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Persist one audit log entry.

        This is fire-and-log: errors are caught and logged to stderr
        so they never break the actual request flow.
        """
        try:
            entry = AuditLog(
                actor_id=actor_id,
                actor_email=actor_email,
                actor_name=actor_name,
                agency_id=agency_id,
                action=action,
                resource_type=resource_type,
                resource_id=str(resource_id) if resource_id else None,
                result=result,
                request_path=str(self._request.url.path),
                request_method=self._request.method,
                ip_address=self._ip_address(),
                user_agent=self._request.headers.get("user-agent"),
                metadata_=metadata,
            )
            self._db.add(entry)
            await self._db.flush()   # Write within the current transaction
        except Exception as exc:
            # NEVER let audit failures break the main request
            logger.error("Failed to write audit log entry: %s", exc, exc_info=True)

    async def log_access_denied(
        self,
        *,
        actor_id: str,
        resource_type: str,
        resource_id: Optional[str] = None,
        reason: Optional[str] = None,
    ) -> None:
        await self.log(
            action=AuditAction.READ,
            resource_type=resource_type,
            actor_id=actor_id,
            resource_id=resource_id,
            result=AuditResult.DENIED,
            metadata={"reason": reason} if reason else None,
        )
