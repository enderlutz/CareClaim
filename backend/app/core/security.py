"""
JWT verification using AWS Cognito public keys.
Provides role-based access control helpers.
"""
import json
import logging
from typing import Any, Dict, List, Optional

import httpx
from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError

from app.config import settings

logger = logging.getLogger(__name__)

# Cache JWKS in memory to avoid repeated fetches
_jwks_cache: Optional[Dict[str, Any]] = None


async def get_jwks() -> Dict[str, Any]:
    """
    Fetch Cognito JSON Web Key Set for token verification.
    URL: https://cognito-idp.{region}.amazonaws.com/{userPoolId}/.well-known/jwks.json
    Result is cached in module-level variable.
    """
    global _jwks_cache
    if _jwks_cache is not None:
        return _jwks_cache

    jwks_url = settings.cognito_jwks_url
    async with httpx.AsyncClient() as client:
        response = await client.get(jwks_url, timeout=10.0)
        response.raise_for_status()
        _jwks_cache = response.json()
        return _jwks_cache


def get_rsa_key(jwks: Dict[str, Any], token: str) -> Optional[Dict[str, str]]:
    """
    Extract the RSA key matching the token's 'kid' header from JWKS.
    Returns None if no matching key is found.
    """
    try:
        unverified_header = jwt.get_unverified_header(token)
    except JWTError:
        return None

    for key in jwks.get("keys", []):
        if key.get("kid") == unverified_header.get("kid"):
            return {
                "kty": key["kty"],
                "kid": key["kid"],
                "use": key["use"],
                "n": key["n"],
                "e": key["e"],
            }
    return None


async def verify_token(token: str) -> Dict[str, Any]:
    """
    Verify Cognito JWT and return decoded payload.

    Cognito access tokens use:
      - iss: https://cognito-idp.{region}.amazonaws.com/{userPoolId}
      - token_use: "access"  (access tokens) or "id" (ID tokens)
      - No `aud` claim on access tokens; aud = client_id on ID tokens

    Raises:
        ValueError: If token is invalid, expired, or cannot be verified.
    """
    try:
        jwks = await get_jwks()
        rsa_key = get_rsa_key(jwks, token)

        if not rsa_key:
            raise ValueError("Unable to find appropriate RSA key for token verification")

        # Peek at token_use to decide whether to validate audience
        unverified = jwt.get_unverified_claims(token)
        token_use = unverified.get("token_use", "")

        audience: Optional[str] = None
        if token_use == "id":
            # ID tokens carry aud = app_client_id
            audience = settings.COGNITO_CLIENT_ID or None
        # Access tokens have no aud claim; skip audience verification

        payload = jwt.decode(
            token,
            rsa_key,
            algorithms=["RS256"],
            audience=audience,
            issuer=settings.cognito_issuer,
            options={"verify_aud": token_use == "id"},
        )
        return payload

    except ExpiredSignatureError:
        raise ValueError("Token has expired")
    except JWTError as e:
        raise ValueError(f"Invalid token: {str(e)}")
    except Exception as e:
        logger.error(f"Token verification error: {e}")
        raise ValueError("Token verification failed")


def extract_roles(token_payload: Dict[str, Any]) -> List[str]:
    """
    Extract user roles from Cognito token payload.
    Cognito stores group membership under the `cognito:groups` claim.
    Falls back to a custom `roles` claim for flexibility.
    """
    roles = token_payload.get("cognito:groups", [])
    if not roles:
        roles = token_payload.get("roles", [])
    return roles if isinstance(roles, list) else []


def extract_agency_id(token_payload: Dict[str, Any]) -> Optional[str]:
    """Extract agency_id from Cognito token payload.
    Set as a custom attribute `custom:agency_id` on the User Pool.
    """
    return token_payload.get("custom:agency_id") or token_payload.get("agency_id")


def has_role(token_payload: Dict[str, Any], required_role: str) -> bool:
    """Check if token payload contains the required role."""
    roles = extract_roles(token_payload)
    return required_role in roles


def has_any_role(token_payload: Dict[str, Any], required_roles: List[str]) -> bool:
    """Check if token payload contains any of the required roles."""
    user_roles = set(extract_roles(token_payload))
    return bool(user_roles.intersection(required_roles))


# Role constants
class Roles:
    ADMIN = "admin"
    CODER = "coder"
    REVIEWER = "reviewer"
    BILLING = "billing"
    READONLY = "readonly"

    ALL_ROLES = [ADMIN, CODER, REVIEWER, BILLING, READONLY]
    WRITE_ROLES = [ADMIN, CODER, REVIEWER]
    ADMIN_ROLES = [ADMIN]
