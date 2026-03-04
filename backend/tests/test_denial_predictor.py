"""
Unit tests for the DenialPredictor service.
Uses mock claim objects and mock Claude responses to avoid live API calls.
"""
import json
from dataclasses import dataclass, field
from datetime import date
from typing import Any, List, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.denial_predictor import DenialPredictor, DenialRiskReason, DenialRiskScore


# ── Mock Claim Fixture ─────────────────────────────────────────────────────

@dataclass
class MockClaim:
    """Minimal claim-like object for testing the denial predictor."""
    id: str = "claim-test-001"
    payer_id: Optional[str] = "00801"
    payer_name: Optional[str] = "Medicare"
    episode_start_date: Optional[date] = date(2024, 1, 1)
    episode_end_date: Optional[date] = date(2024, 2, 29)
    icd10_codes: List[Any] = field(default_factory=lambda: [
        {"code": "I10", "description": "Essential hypertension", "confidence": 0.97, "is_primary": True}
    ])
    cpt_codes: List[Any] = field(default_factory=lambda: [
        {"code": "97602", "description": "Wound care", "confidence": 0.91, "units": 1}
    ])
    hcpcs_codes: List[Any] = field(default_factory=list)
    coding_confidence: float = 0.88
    completeness_score: float = 0.85
    pdgm_hipps_code: Optional[str] = "MMLALH1"
    billed_amount: float = 2400.0
    approved_at: Optional[Any] = None


MOCK_CLAUDE_RISK_RESPONSE = {
    "risks": [
        {
            "reason": "Homebound status documentation is not explicit in clinical notes",
            "severity": "medium",
            "suggested_fix": "Add explicit homebound criteria documentation to visit notes",
            "category": "documentation",
        }
    ],
    "medical_necessity_concerns": "Medical necessity appears adequate",
    "homebound_risk": "Homebound criteria not explicitly stated",
    "overall_risk_assessment": "Low risk claim with one documentation concern",
}


# ── Tests ──────────────────────────────────────────────────────────────────

class TestDenialPredictorRuleBasedChecks:
    """Tests for the rule-based denial checks (no API calls)."""

    def test_missing_icd10_codes_is_critical(self):
        """Claim with no ICD-10 codes should trigger a critical risk."""
        predictor = DenialPredictor()
        claim = MockClaim(icd10_codes=[])
        risks = predictor._run_rule_based_checks(claim)
        critical = [r for r in risks if r.severity == "critical"]
        assert len(critical) >= 1
        assert any("ICD-10" in r.reason for r in critical)

    def test_no_primary_icd10_is_high_risk(self):
        """Claim where no ICD-10 code is marked primary should be high risk."""
        predictor = DenialPredictor()
        claim = MockClaim(icd10_codes=[
            {"code": "I10", "description": "HTN", "confidence": 0.97, "is_primary": False}
        ])
        risks = predictor._run_rule_based_checks(claim)
        high_or_critical = [r for r in risks if r.severity in ("high", "critical")]
        assert any("primary" in r.reason.lower() for r in high_or_critical)

    def test_missing_cpt_codes_is_medium_risk(self):
        """Claim with no CPT codes should be flagged as medium risk."""
        predictor = DenialPredictor()
        claim = MockClaim(cpt_codes=[])
        risks = predictor._run_rule_based_checks(claim)
        assert any("CPT" in r.reason for r in risks)
        assert any(r.severity == "medium" for r in risks)

    def test_low_coding_confidence_is_high_risk(self):
        """Coding confidence below 0.70 should trigger a high-severity risk."""
        predictor = DenialPredictor()
        claim = MockClaim(coding_confidence=0.55)
        risks = predictor._run_rule_based_checks(claim)
        assert any("confidence" in r.reason.lower() for r in risks)
        assert any(r.severity == "high" for r in risks)

    def test_low_completeness_score_is_high_risk(self):
        """Documentation completeness below 0.60 should be flagged."""
        predictor = DenialPredictor()
        claim = MockClaim(completeness_score=0.45)
        risks = predictor._run_rule_based_checks(claim)
        assert any("completeness" in r.reason.lower() or "incomplete" in r.reason.lower() for r in risks)

    def test_episode_over_60_days_is_critical(self):
        """Episode longer than 60 days violates CMS certification period."""
        predictor = DenialPredictor()
        claim = MockClaim(
            episode_start_date=date(2024, 1, 1),
            episode_end_date=date(2024, 4, 1),  # 91 days
        )
        risks = predictor._run_rule_based_checks(claim)
        critical = [r for r in risks if r.severity == "critical"]
        assert any("60" in r.reason for r in critical)

    def test_episode_end_before_start_is_critical(self):
        """Episode end date before start date should be caught."""
        predictor = DenialPredictor()
        claim = MockClaim(
            episode_start_date=date(2024, 2, 1),
            episode_end_date=date(2024, 1, 1),  # end before start
        )
        risks = predictor._run_rule_based_checks(claim)
        critical = [r for r in risks if r.severity == "critical"]
        assert any("end date" in r.reason.lower() or "before" in r.reason.lower() for r in critical)

    def test_medicare_claim_without_hipps_is_critical(self):
        """Medicare claim missing PDGM HIPPS code should be flagged critical."""
        predictor = DenialPredictor()
        claim = MockClaim(payer_id="00801", pdgm_hipps_code=None)
        risks = predictor._run_rule_based_checks(claim)
        critical = [r for r in risks if r.severity == "critical"]
        assert any("HIPPS" in r.reason for r in critical)

    def test_clean_claim_has_no_rule_risks(self):
        """A well-formed claim should produce no rule-based risks."""
        predictor = DenialPredictor()
        claim = MockClaim()  # default is a clean claim
        risks = predictor._run_rule_based_checks(claim)
        assert len(risks) == 0, f"Expected no risks but got: {[r.reason for r in risks]}"

    def test_all_risks_have_suggested_fixes(self):
        """Every risk reason should include an actionable suggested_fix."""
        predictor = DenialPredictor()
        claim = MockClaim(icd10_codes=[], cpt_codes=[], coding_confidence=0.50)
        risks = predictor._run_rule_based_checks(claim)
        for risk in risks:
            assert risk.suggested_fix is not None and len(risk.suggested_fix) > 0, (
                f"Risk '{risk.reason}' has no suggested_fix"
            )


class TestDenialPredictorScoring:
    """Tests for the risk score calculation logic."""

    def test_score_increases_with_severity(self):
        """Higher severity risks should produce higher scores."""
        predictor = DenialPredictor()

        low_risks = [DenialRiskReason(reason="minor", severity="low", suggested_fix="fix")]
        med_risks = [DenialRiskReason(reason="medium", severity="medium", suggested_fix="fix")]
        crit_risks = [DenialRiskReason(reason="critical", severity="critical", suggested_fix="fix")]

        assert predictor._calculate_risk_score(low_risks) < predictor._calculate_risk_score(med_risks)
        assert predictor._calculate_risk_score(med_risks) < predictor._calculate_risk_score(crit_risks)

    def test_score_capped_at_1(self):
        """Score must never exceed 1.0 regardless of risk count."""
        predictor = DenialPredictor()
        many_criticals = [
            DenialRiskReason(reason=f"critical {i}", severity="critical", suggested_fix="fix")
            for i in range(10)
        ]
        score = predictor._calculate_risk_score(many_criticals)
        assert score == 1.0

    def test_empty_risks_give_zero_score(self):
        """No risks should result in a score of 0.0."""
        predictor = DenialPredictor()
        assert predictor._calculate_risk_score([]) == 0.0

    def test_score_to_level_mapping(self):
        """Risk score ranges should map to the correct level labels."""
        predictor = DenialPredictor()
        assert predictor._score_to_level(0.10) == "low"
        assert predictor._score_to_level(0.30) == "medium"
        assert predictor._score_to_level(0.60) == "high"
        assert predictor._score_to_level(0.80) == "critical"
        assert predictor._score_to_level(0.25) == "medium"
        assert predictor._score_to_level(0.75) == "critical"


class TestDenialPredictorFullScoring:
    """Integration-style tests for score_claim() with mocked Claude."""

    async def test_score_claim_returns_denial_risk_score(self):
        """score_claim() should return a DenialRiskScore object."""
        predictor = DenialPredictor()
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(MOCK_CLAUDE_RISK_RESPONSE))]

        with patch.object(
            predictor,
            "_get_client",
            return_value=MagicMock(
                messages=MagicMock(create=AsyncMock(return_value=mock_response))
            ),
        ):
            result = await predictor.score_claim(MockClaim())

        assert isinstance(result, DenialRiskScore)
        assert 0.0 <= result.score <= 1.0
        assert result.risk_level in ("low", "medium", "high", "critical")
        assert result.submission_recommendation in ("submit", "fix_first", "hold")

    async def test_clean_claim_recommends_submit(self):
        """A clean claim with no risks should recommend submission."""
        predictor = DenialPredictor()
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps({"risks": []}))]

        with patch.object(
            predictor,
            "_get_client",
            return_value=MagicMock(
                messages=MagicMock(create=AsyncMock(return_value=mock_response))
            ),
        ):
            result = await predictor.score_claim(MockClaim())

        assert result.submission_recommendation == "submit"
        assert result.score < 0.50

    async def test_critical_claim_recommends_hold(self):
        """A claim with critical risks should recommend hold."""
        predictor = DenialPredictor()
        # Missing ICD-10 codes + missing CPT + over 60 days → score > 0.75
        claim = MockClaim(
            icd10_codes=[],
            cpt_codes=[],
            episode_start_date=date(2024, 1, 1),
            episode_end_date=date(2024, 4, 1),
        )
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps({"risks": []}))]

        with patch.object(
            predictor,
            "_get_client",
            return_value=MagicMock(
                messages=MagicMock(create=AsyncMock(return_value=mock_response))
            ),
        ):
            result = await predictor.score_claim(claim)

        assert result.submission_recommendation == "hold"
        assert result.score >= 0.75

    async def test_claude_api_failure_falls_back_to_rule_based(self):
        """If Claude fails, score_claim should still return rule-based results."""
        predictor = DenialPredictor()

        with patch.object(
            predictor,
            "_get_client",
            return_value=MagicMock(
                messages=MagicMock(
                    create=AsyncMock(side_effect=Exception("API timeout"))
                )
            ),
        ):
            result = await predictor.score_claim(MockClaim())

        # Should still return valid result (rule-based only)
        assert isinstance(result, DenialRiskScore)
        assert 0.0 <= result.score <= 1.0

    async def test_claude_invalid_json_falls_back_gracefully(self):
        """Invalid Claude JSON should not crash score_claim."""
        predictor = DenialPredictor()
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="Not JSON {{{{")]

        with patch.object(
            predictor,
            "_get_client",
            return_value=MagicMock(
                messages=MagicMock(create=AsyncMock(return_value=mock_response))
            ),
        ):
            result = await predictor.score_claim(MockClaim())

        assert isinstance(result, DenialRiskScore)


class TestDenialRiskReasonDataclass:
    """Tests for DenialRiskReason dataclass."""

    def test_reason_has_required_fields(self):
        """DenialRiskReason must have reason, severity, and suggested_fix."""
        r = DenialRiskReason(
            reason="Missing homebound documentation",
            severity="high",
            suggested_fix="Document homebound qualifying criteria explicitly",
        )
        assert r.reason == "Missing homebound documentation"
        assert r.severity == "high"
        assert r.suggested_fix is not None

    def test_suggested_fix_is_optional(self):
        """suggested_fix can be None."""
        r = DenialRiskReason(reason="Some risk", severity="low")
        assert r.suggested_fix is None
