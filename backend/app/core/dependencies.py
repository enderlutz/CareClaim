"""
FastAPI dependency injection functions.
Provides database sessions, current user extraction, and role guards.
"""
import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import Depends, HTTPException, Request, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings
from app.core.database import get_async_session
from app.core.security import (
    Roles,
    extract_agency_id,
    extract_roles,
    has_any_role,
    has_role,
    verify_token,
)
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# HTTP Bearer token extractor
bearer_scheme = HTTPBearer(auto_error=True)


# ── Database Dependency ────────────────────────────────────────────────────

async def get_db() -> AsyncSession:
    """
    FastAPI dependency that yields an async database session.
    Session is automatically committed on success or rolled back on error.
    """
    async for session in get_async_session():
        yield session


# ── Auth Dependencies ──────────────────────────────────────────────────────

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Security(bearer_scheme),
) -> Dict[str, Any]:
    """
    Verify JWT token and return decoded payload as current user context.

    Raises:
        HTTPException 401: If token is missing, invalid, or expired.
    """
    token = credentials.credentials
    try:
        payload = await verify_token(token)
        return payload
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e),
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user_optional(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(
        HTTPBearer(auto_error=False)
    ),
) -> Optional[Dict[str, Any]]:
    """
    Optionally verify JWT token. Returns None if no token provided.
    Used for endpoints that support both authenticated and unauthenticated access.
    """
    if not credentials:
        return None
    try:
        payload = await verify_token(credentials.credentials)
        return payload
    except ValueError:
        return None


def require_role(*required_roles: str):
    """
    Factory that creates a FastAPI dependency requiring specific roles.

    Usage:
        @router.get("/admin-only")
        async def admin_endpoint(user=Depends(require_role("admin"))):
            ...
    """
    async def role_checker(
        current_user: Dict[str, Any] = Depends(get_current_user),
    ) -> Dict[str, Any]:
        if not has_any_role(current_user, list(required_roles)):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required roles: {list(required_roles)}",
            )
        return current_user

    return role_checker


def require_admin():
    """Dependency requiring admin role."""
    return require_role(Roles.ADMIN)


def require_coder_or_above():
    """Dependency requiring coder, reviewer, or admin role."""
    return require_role(Roles.ADMIN, Roles.CODER, Roles.REVIEWER)


class CurrentUserContext:
    """
    Structured representation of the authenticated user context.
    Extracted from the JWT payload.
    """

    def __init__(self, payload: Dict[str, Any]):
        self.sub: str = payload.get("sub", "")
        self.email: str = payload.get("email", "")
        self.name: str = payload.get("name", "")
        self.roles: List[str] = extract_roles(payload)
        self.agency_id: Optional[str] = extract_agency_id(payload)
        self.raw_payload: Dict[str, Any] = payload

        # In DEBUG mode, fall back to the dev agency so local testing works
        # without requiring custom:agency_id to be set in Cognito.
        if settings.DEBUG and not self.agency_id:
            self.agency_id = settings.DEV_AGENCY_ID
            if Roles.ADMIN not in self.roles:
                self.roles = [Roles.ADMIN] + self.roles

    @property
    def is_admin(self) -> bool:
        return Roles.ADMIN in self.roles

    @property
    def is_coder(self) -> bool:
        return Roles.CODER in self.roles

    def can_access_agency(self, agency_id: str) -> bool:
        """Admins can access all agencies; others can only access their own."""
        if self.is_admin:
            return True
        return self.agency_id == str(agency_id)


async def get_user_context(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> CurrentUserContext:
    """Returns a structured CurrentUserContext from the JWT payload."""
    return CurrentUserContext(current_user)


# ── Audit Logger Dependency ────────────────────────────────────────────────

def get_audit_logger(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    FastAPI dependency that yields a per-request AuditLogger.

    Usage in endpoints::

        from app.core.dependencies import get_audit_logger
        from app.services.audit_logger import AuditLogger

        @router.get("/{claim_id}")
        async def get_claim(
            claim_id: UUID,
            audit: AuditLogger = Depends(get_audit_logger),
            user: CurrentUserContext = Depends(get_user_context),
        ):
            ...
            await audit.log(
                action=AuditAction.READ,
                resource_type="claim",
                resource_id=str(claim_id),
                actor_id=user.sub,
                actor_email=user.email,
                agency_id=user.agency_id,
            )
    """
    from app.services.audit_logger import AuditLogger
    return AuditLogger(db=db, request=request)
