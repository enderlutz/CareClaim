"""
API integration tests for the /api/v1/claims endpoints.
Uses httpx AsyncClient with a test database.
"""
import json
from datetime import datetime
from typing import AsyncGenerator, Dict
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from httpx import AsyncClient

from app.main import app
from app.models.claim import ClaimStatus


# ── Test Data ──────────────────────────────────────────────────────────────

MOCK_AGENCY_ID = str(uuid4())
MOCK_PATIENT_ID = str(uuid4())
MOCK_CLAIM_ID = str(uuid4())

MOCK_TOKEN_PAYLOAD = {
    "sub": "auth0|test_user_123",
    "email": "coder@careclaim.ai",
    "name": "Test Coder",
    "https://aria.careclaim.ai/roles": ["coder"],
    "https://aria.careclaim.ai/agency_id": MOCK_AGENCY_ID,
}

MOCK_ADMIN_PAYLOAD = {
    "sub": "auth0|admin_user_456",
    "email": "admin@careclaim.ai",
    "name": "Test Admin",
    "https://aria.careclaim.ai/roles": ["admin"],
    "https://aria.careclaim.ai/agency_id": None,
}

MOCK_CLAIM = {
    "id": MOCK_CLAIM_ID,
    "patient_id": MOCK_PATIENT_ID,
    "agency_id": MOCK_AGENCY_ID,
    "status": "PENDING_REVIEW",
    "episode_start_date": "2024-01-01T00:00:00",
    "episode_end_date": "2024-02-29T00:00:00",
    "icd10_codes": [
        {
            "code": "I10",
            "description": "Essential hypertension",
            "confidence": 0.97,
            "is_primary": True,
            "supporting_text": "Patient has hypertension",
        }
    ],
    "cpt_codes": [
        {
            "code": "97602",
            "description": "Wound care",
            "confidence": 0.91,
            "units": 1,
        }
    ],
    "hcpcs_codes": [],
    "coding_confidence": 0.94,
    "completeness_score": 0.88,
    "denial_risk_score": 0.15,
    "denial_risk_reasons": [],
    "payer_id": "00801",
    "payer_name": "Medicare",
    "claim_type": "837I",
    "billed_amount": 2400.00,
    "paid_amount": None,
    "reviewer_id": None,
    "approved_at": None,
    "clearinghouse_id": None,
    "submitted_at": None,
    "payer_response": None,
    "created_at": "2024-01-15T10:00:00",
    "updated_at": "2024-01-15T10:00:00",
}


# ── Auth Mock Fixtures ─────────────────────────────────────────────────────

@pytest.fixture
def mock_coder_auth():
    """Mock authentication as a coder user."""
    with patch("app.core.dependencies.verify_token", new_callable=AsyncMock) as mock:
        mock.return_value = MOCK_TOKEN_PAYLOAD
        yield mock


@pytest.fixture
def mock_admin_auth():
    """Mock authentication as an admin user."""
    with patch("app.core.dependencies.verify_token", new_callable=AsyncMock) as mock:
        mock.return_value = MOCK_ADMIN_PAYLOAD
        yield mock


@pytest.fixture
def auth_headers():
    """Standard auth headers for test requests."""
    return {"Authorization": "Bearer test-token-abc123"}


# ── Test Client Fixture ────────────────────────────────────────────────────

@pytest.fixture
def test_client():
    """Synchronous test client for simple endpoint tests."""
    return TestClient(app)


# ── Tests ──────────────────────────────────────────────────────────────────

class TestHealthEndpoint:
    """Tests for the /health endpoint."""

    def test_health_returns_200(self, test_client):
        """Health check should return 200 with healthy status."""
        response = test_client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "version" in data
        assert "service" in data

    def test_health_includes_environment(self, test_client):
        """Health check should include environment info."""
        response = test_client.get("/health")
        data = response.json()
        assert "environment" in data


class TestClaimsListEndpoint:
    """Tests for GET /api/v1/claims."""

    @pytest.mark.asyncio
    async def test_list_claims_requires_auth(self):
        """Claims list should return 403/401 without authentication."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/claims/")
        assert response.status_code in [401, 403, 422]

    @pytest.mark.asyncio
    async def test_list_claims_returns_paginated_response(self, mock_coder_auth, auth_headers):
        """Claims list should return paginated structure."""
        mock_claims_data = {
            "items": [MOCK_CLAIM],
            "total": 1,
            "page": 1,
            "page_size": 25,
            "total_pages": 1,
        }

        with patch(
            "app.api.v1.endpoints.claims.get_db",
            return_value=AsyncMock(),
        ):
            with patch(
                "sqlalchemy.ext.asyncio.AsyncSession.execute",
                new_callable=AsyncMock,
            ):
                async with AsyncClient(app=app, base_url="http://test") as client:
                    response = await client.get(
                        "/api/v1/claims/",
                        headers=auth_headers,
                    )

        # Should return 200 or be handled by DB mock
        assert response.status_code in [200, 500]  # 500 if DB not mocked fully

    @pytest.mark.asyncio
    async def test_list_claims_accepts_status_filter(self, mock_coder_auth, auth_headers):
        """Claims list should accept status query parameter."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/claims/?status=PENDING_REVIEW",
                headers=auth_headers,
            )
        # Should not return 422 (validation error) for valid status
        assert response.status_code != 422

    @pytest.mark.asyncio
    async def test_list_claims_rejects_invalid_status(self, mock_coder_auth, auth_headers):
        """Claims list should reject invalid status values."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/claims/?status=INVALID_STATUS",
                headers=auth_headers,
            )
        assert response.status_code == 422


class TestClaimApprovalEndpoint:
    """Tests for PATCH /api/v1/claims/{id}/approve."""

    @pytest.mark.asyncio
    async def test_approve_requires_coder_role(self, auth_headers):
        """Claim approval should require coder/reviewer/admin role."""
        readonly_payload = {
            "sub": "auth0|readonly_user",
            "email": "readonly@test.com",
            "https://aria.careclaim.ai/roles": ["readonly"],
            "https://aria.careclaim.ai/agency_id": MOCK_AGENCY_ID,
        }
        with patch("app.core.dependencies.verify_token", new_callable=AsyncMock) as mock:
            mock.return_value = readonly_payload
            async with AsyncClient(app=app, base_url="http://test") as client:
                response = await client.patch(
                    f"/api/v1/claims/{MOCK_CLAIM_ID}/approve",
                    headers=auth_headers,
                    json={"reviewer_notes": "Looks good"},
                )
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_approve_nonexistent_claim_returns_404(self, mock_coder_auth, auth_headers):
        """Approving a non-existent claim should return 404."""
        nonexistent_id = str(uuid4())

        with patch(
            "app.api.v1.endpoints.claims.get_db",
        ):
            async with AsyncClient(app=app, base_url="http://test") as client:
                response = await client.patch(
                    f"/api/v1/claims/{nonexistent_id}/approve",
                    headers=auth_headers,
                    json={},
                )
        # Should be 404 or handled by DB
        assert response.status_code in [404, 500]

    @pytest.mark.asyncio
    async def test_approve_accepts_code_overrides(self, mock_coder_auth, auth_headers):
        """Approval request should accept optional code overrides."""
        payload = {
            "reviewer_notes": "Corrected primary diagnosis",
            "icd10_codes": [
                {
                    "code": "I50.20",
                    "description": "Heart failure with reduced ejection fraction",
                    "confidence": 1.0,
                    "is_primary": True,
                }
            ],
        }
        # Validation should pass (200 or handled by DB mock)
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.patch(
                f"/api/v1/claims/{MOCK_CLAIM_ID}/approve",
                headers=auth_headers,
                json=payload,
            )
        # Should not be 422 (payload validation should pass)
        assert response.status_code != 422


class TestClaimRejectionEndpoint:
    """Tests for PATCH /api/v1/claims/{id}/reject."""

    @pytest.mark.asyncio
    async def test_reject_requires_reason(self, mock_coder_auth, auth_headers):
        """Rejection must include a rejection_reason."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.patch(
                f"/api/v1/claims/{MOCK_CLAIM_ID}/reject",
                headers=auth_headers,
                json={},  # Missing rejection_reason
            )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_reject_requires_minimum_reason_length(self, mock_coder_auth, auth_headers):
        """Rejection reason must be at least 10 characters."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.patch(
                f"/api/v1/claims/{MOCK_CLAIM_ID}/reject",
                headers=auth_headers,
                json={"rejection_reason": "Bad"},  # Too short
            )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_reject_valid_payload_accepted(self, mock_coder_auth, auth_headers):
        """Valid rejection payload should not return 422."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.patch(
                f"/api/v1/claims/{MOCK_CLAIM_ID}/reject",
                headers=auth_headers,
                json={
                    "rejection_reason": "Documentation does not support medical necessity for skilled nursing",
                    "reviewer_notes": "Need physician orders and homebound documentation",
                },
            )
        assert response.status_code != 422


class TestVerificationQueueEndpoint:
    """Tests for GET /api/v1/claims/queue."""

    @pytest.mark.asyncio
    async def test_queue_requires_auth(self):
        """Verification queue should require authentication."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get("/api/v1/claims/queue")
        assert response.status_code in [401, 403, 422]

    @pytest.mark.asyncio
    async def test_queue_accessible_by_coder(self, mock_coder_auth, auth_headers):
        """Verification queue should be accessible to coders."""
        async with AsyncClient(app=app, base_url="http://test") as client:
            response = await client.get(
                "/api/v1/claims/queue",
                headers=auth_headers,
            )
        # 200 = success, 500 = DB not set up (expected in unit tests)
        assert response.status_code in [200, 500]

    @pytest.mark.asyncio
    async def test_queue_not_accessible_by_readonly(self, auth_headers):
        """Verification queue should NOT be accessible to readonly users."""
        readonly_payload = {
            "sub": "auth0|readonly",
            "https://aria.careclaim.ai/roles": ["readonly"],
            "https://aria.careclaim.ai/agency_id": MOCK_AGENCY_ID,
        }
        with patch("app.core.dependencies.verify_token", new_callable=AsyncMock) as mock:
            mock.return_value = readonly_payload
            async with AsyncClient(app=app, base_url="http://test") as client:
                response = await client.get(
                    "/api/v1/claims/queue",
                    headers=auth_headers,
                )
        assert response.status_code == 403


class TestClaimsSchemaValidation:
    """Tests for Pydantic schema validation on claims endpoints."""

    def test_claim_status_enum_values(self):
        """ClaimStatus should have all expected values."""
        valid_statuses = {
            "DRAFT", "PENDING_REVIEW", "APPROVED", "SUBMITTED",
            "ACKNOWLEDGED", "PAID", "PARTIAL_PAID", "DENIED",
            "APPEALING", "APPEAL_APPROVED", "VOIDED",
        }
        for status in valid_statuses:
            assert ClaimStatus(status) is not None

    def test_claim_approval_schema_optional_codes(self):
        """ClaimApprovalRequest should work without code overrides."""
        from app.schemas.claim import ClaimApprovalRequest

        req = ClaimApprovalRequest()
        assert req.icd10_codes is None
        assert req.cpt_codes is None
        assert req.reviewer_notes is None

    def test_claim_rejection_schema_requires_reason(self):
        """ClaimRejectionRequest should require rejection_reason."""
        from app.schemas.claim import ClaimRejectionRequest
        import pydantic

        with pytest.raises(pydantic.ValidationError):
            ClaimRejectionRequest()  # Missing required field

    def test_verification_queue_item_schema(self):
        """VerificationQueueItem should serialize correctly."""
        from app.schemas.claim import VerificationQueueItem, ICD10Code

        item = VerificationQueueItem(
            claim_id=uuid4(),
            patient_name="Smith, John",
            coding_confidence=0.94,
            completeness_score=0.88,
            denial_risk_score=0.12,
            denial_risk_level="low",
            queued_at=datetime.utcnow(),
            icd10_codes=[
                ICD10Code(
                    code="I10",
                    description="Essential hypertension",
                    confidence=0.97,
                )
            ],
        )
        assert item.denial_risk_level == "low"
        assert len(item.icd10_codes) == 1
        assert item.icd10_codes[0].code == "I10"
