"""
Denial risk prediction service.
Analyzes claims against payer rules using Claude to generate risk scores
and actionable fix suggestions before submission.
"""
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.config import settings
from app.services.bedrock_client import get_ai_client

logger = logging.getLogger(__name__)


@dataclass
class DenialRiskReason:
    """A single identified denial risk factor."""
    reason: str
    severity: str  # low | medium | high | critical
    suggested_fix: Optional[str] = None
    category: str = "general"  # documentation | coding | authorization | eligibility | timely_filing


@dataclass
class DenialRiskScore:
    """Complete denial risk assessment for a claim."""
    score: float  # 0.0 (no risk) to 1.0 (certain denial)
    risk_level: str  # low | medium | high | critical
    reasons: List[DenialRiskReason] = field(default_factory=list)
    top_risk_category: Optional[str] = None
    overall_assessment: str = ""
    submission_recommendation: str = ""  # submit | fix_first | hold


class DenialPredictor:
    """
    AI-powered denial risk prediction for home health claims.
    Uses Claude claude-sonnet-4-6 to analyze claims against:
    - CMS coverage criteria
    - Common payer-specific denial patterns
    - Documentation completeness requirements
    - Authorization requirements
    - Timely filing deadlines
    """

    # Common denial reason codes and their patterns
    COMMON_DENIAL_PATTERNS = {
        "CO-4": "Procedure code inconsistent with modifier",
        "CO-5": "Procedure code inconsistent with place of service",
        "CO-11": "Diagnosis inconsistent with procedure",
        "CO-22": "Service not authorized",
        "CO-50": "Medical necessity not established",
        "CO-97": "Service/procedure was included in allowance",
        "CO-167": "Diagnosis is not covered",
        "PR-1": "Deductible not met",
        "PR-96": "Non-covered charge",
        "N30": "Original claim not found",
        "N517": "Resubmit with the pending prior authorization number",
    }

    def __init__(self):
        """Initialize denial predictor."""

    def _get_client(self):
        """Return the configured AI client (Bedrock or direct Anthropic)."""
        return get_ai_client()

    async def score_claim(self, claim: Any) -> DenialRiskScore:
        """
        Analyze a claim and return a comprehensive denial risk score.

        Args:
            claim: Claim SQLAlchemy model instance

        Returns:
            DenialRiskScore with score, reasons, and fix suggestions
        """
        # Build claim summary for Claude
        claim_summary = self._build_claim_summary(claim)

        # Run rule-based checks (fast, no API)
        rule_based_risks = self._run_rule_based_checks(claim)

        # Claude AI analysis for complex pattern matching
        ai_risks = await self._claude_analyze_claim(claim_summary, claim.payer_id)

        # Merge and score
        all_risks = rule_based_risks + ai_risks
        score = self._calculate_risk_score(all_risks)

        risk_level = self._score_to_level(score)

        # Determine top risk category
        if all_risks:
            category_counts: Dict[str, int] = {}
            for risk in all_risks:
                category_counts[risk.category] = category_counts.get(risk.category, 0) + 1
            top_category = max(category_counts, key=lambda k: category_counts[k])
        else:
            top_category = None

        recommendation = "submit"
        if score >= 0.75:
            recommendation = "hold"
        elif score >= 0.50:
            recommendation = "fix_first"

        critical_risks = [r for r in all_risks if r.severity == "critical"]
        high_risks = [r for r in all_risks if r.severity == "high"]

        assessment_parts = []
        if critical_risks:
            assessment_parts.append(
                f"{len(critical_risks)} critical issue(s) requiring immediate attention"
            )
        if high_risks:
            assessment_parts.append(f"{len(high_risks)} high-severity risk(s) identified")
        if not all_risks:
            assessment_parts.append("No significant denial risks identified")

        return DenialRiskScore(
            score=round(score, 4),
            risk_level=risk_level,
            reasons=all_risks,
            top_risk_category=top_category,
            overall_assessment=". ".join(assessment_parts) or "Claim appears clean",
            submission_recommendation=recommendation,
        )

    def _build_claim_summary(self, claim: Any) -> Dict[str, Any]:
        """
        Build a structured claim summary dict for AI analysis.

        Args:
            claim: Claim model instance

        Returns:
            Dict with claim data suitable for Claude prompt
        """
        return {
            "claim_id": str(claim.id),
            "payer_id": claim.payer_id,
            "payer_name": claim.payer_name,
            "episode_start": claim.episode_start_date.isoformat() if claim.episode_start_date else None,
            "episode_end": claim.episode_end_date.isoformat() if claim.episode_end_date else None,
            "icd10_codes": claim.icd10_codes or [],
            "cpt_codes": claim.cpt_codes or [],
            "hcpcs_codes": claim.hcpcs_codes or [],
            "coding_confidence": claim.coding_confidence,
            "completeness_score": claim.completeness_score,
            "pdgm_hipps_code": claim.pdgm_hipps_code,
            "billed_amount": claim.billed_amount,
            "reviewer_approved": claim.approved_at is not None,
        }

    def _run_rule_based_checks(self, claim: Any) -> List[DenialRiskReason]:
        """
        Fast rule-based denial risk checks that don't require API calls.
        Checks for common, easily-detectable issues.

        Args:
            claim: Claim model instance

        Returns:
            List of identified risk reasons
        """
        risks = []

        # Check for missing primary ICD-10 code
        icd10 = claim.icd10_codes or []
        if not icd10:
            risks.append(DenialRiskReason(
                reason="No ICD-10 diagnosis codes assigned",
                severity="critical",
                suggested_fix="Assign at least one ICD-10-CM diagnosis code",
                category="coding",
            ))
        else:
            has_primary = any(c.get("is_primary") for c in icd10)
            if not has_primary:
                risks.append(DenialRiskReason(
                    reason="No primary ICD-10 code designated",
                    severity="high",
                    suggested_fix="Designate one ICD-10 code as the primary diagnosis",
                    category="coding",
                ))

        # Check for low coding confidence
        if claim.coding_confidence and claim.coding_confidence < 0.70:
            risks.append(DenialRiskReason(
                reason=f"Low AI coding confidence ({claim.coding_confidence:.0%}) — codes may be inaccurate",
                severity="high",
                suggested_fix="Review and verify all assigned codes before submission",
                category="coding",
            ))

        # Check for low documentation completeness
        if claim.completeness_score and claim.completeness_score < 0.60:
            risks.append(DenialRiskReason(
                reason=f"Incomplete documentation ({claim.completeness_score:.0%} completeness score)",
                severity="high",
                suggested_fix="Obtain additional clinical documentation to support all coded diagnoses",
                category="documentation",
            ))

        # Check for missing CPT codes when services were rendered
        cpt = claim.cpt_codes or []
        if not cpt:
            risks.append(DenialRiskReason(
                reason="No CPT procedure codes assigned",
                severity="medium",
                suggested_fix="Add appropriate CPT codes for all skilled services rendered",
                category="coding",
            ))

        # Check episode dates
        if claim.episode_start_date and claim.episode_end_date:
            duration = (claim.episode_end_date - claim.episode_start_date).days
            if duration > 60:
                risks.append(DenialRiskReason(
                    reason=f"Episode duration ({duration} days) exceeds CMS 60-day certification period",
                    severity="critical",
                    suggested_fix="Split into separate 60-day certification periods",
                    category="documentation",
                ))
            elif duration < 1:
                risks.append(DenialRiskReason(
                    reason="Episode end date is before or same as start date",
                    severity="critical",
                    suggested_fix="Correct episode dates to reflect actual service period",
                    category="documentation",
                ))

        # Medicare-specific checks
        if claim.payer_id and claim.payer_id in ["00801", "00811", "00826"]:  # Medicare MACs
            if not claim.pdgm_hipps_code:
                risks.append(DenialRiskReason(
                    reason="Missing PDGM HIPPS code for Medicare claim",
                    severity="critical",
                    suggested_fix="Run PDGM grouper to assign HIPPS code before submission",
                    category="coding",
                ))

        return risks

    async def _claude_analyze_claim(
        self,
        claim_summary: Dict[str, Any],
        payer_id: Optional[str],
    ) -> List[DenialRiskReason]:
        """
        Use Claude claude-sonnet-4-6 to perform deep denial risk analysis.
        Identifies complex patterns and payer-specific issues.

        Args:
            claim_summary: Structured claim summary dict
            payer_id: Payer identifier for payer-specific rules

        Returns:
            List of AI-identified denial risk reasons
        """
        payer_context = ""
        if payer_id:
            if payer_id.startswith("008"):
                payer_context = "Medicare MAC. Apply CMS home health coverage criteria strictly."
            elif payer_id.startswith("1"):
                payer_context = "Medicaid. Check state-specific home health authorization requirements."
            else:
                payer_context = f"Commercial payer {payer_id}. Apply standard home health guidelines."

        system_prompt = """You are an expert home health billing compliance specialist with deep knowledge of:
- CMS Medicare home health coverage criteria (Conditions of Participation)
- ICD-10-CM coding conventions for home health
- PDGM payment model requirements
- Common denial patterns for home health claims
- Payer-specific billing requirements

Analyze claims for denial risk factors and provide specific, actionable recommendations.
Return ONLY valid JSON."""

        user_prompt = f"""Analyze this home health claim for denial risk factors:

{payer_context}

CLAIM SUMMARY:
{json.dumps(claim_summary, indent=2, default=str)}

Identify denial risks. Return JSON:
{{
  "risks": [
    {{
      "reason": "specific reason for denial risk",
      "severity": "low|medium|high|critical",
      "suggested_fix": "specific actionable fix",
      "category": "documentation|coding|authorization|eligibility|timely_filing"
    }}
  ],
  "medical_necessity_concerns": "assessment of medical necessity documentation",
  "homebound_risk": "assessment of homebound status documentation",
  "overall_risk_assessment": "brief overall assessment"
}}

Focus on real, specific risks. Return empty risks array if claim appears clean."""

        try:
            client = self._get_client()
            response = await client.messages.create(
                model=settings.ANTHROPIC_MODEL,
                max_tokens=2048,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )

            content = response.content[0].text.strip()
            json_match = re.search(r"\{.*\}", content, re.DOTALL)
            result = json.loads(json_match.group() if json_match else content)

            risks = []
            for risk_data in result.get("risks", []):
                if not risk_data.get("reason"):
                    continue
                risks.append(DenialRiskReason(
                    reason=risk_data["reason"],
                    severity=risk_data.get("severity", "medium"),
                    suggested_fix=risk_data.get("suggested_fix"),
                    category=risk_data.get("category", "general"),
                ))

            return risks

        except Exception as e:
            logger.error("Claude denial analysis failed: %s", e)
            return []

    def _calculate_risk_score(self, risks: List[DenialRiskReason]) -> float:
        """
        Calculate composite denial risk score from 0.0 to 1.0.

        Severity weights:
        - critical: 0.40 per occurrence (capped at 1.0)
        - high: 0.20 per occurrence
        - medium: 0.10 per occurrence
        - low: 0.05 per occurrence

        Args:
            risks: List of identified risk reasons

        Returns:
            Risk score between 0.0 and 1.0
        """
        WEIGHTS = {"critical": 0.40, "high": 0.20, "medium": 0.10, "low": 0.05}
        score = sum(WEIGHTS.get(r.severity, 0.05) for r in risks)
        return min(score, 1.0)

    def _score_to_level(self, score: float) -> str:
        """Convert numeric score to categorical risk level."""
        if score >= 0.75:
            return "critical"
        elif score >= 0.50:
            return "high"
        elif score >= 0.25:
            return "medium"
        return "low"
