"""
OASIS-E Cross-Validation Service (FR-021).

When a ClinicalDocument of type 'oasis' is ingested, this service parses
M-item responses and cross-validates against the claim's ICD-10 codes and
payer information. Findings are surfaced as denial risk reasons.

OASIS-E M-items referenced:
  M1000 — Medicare HMO coverage (if 01=FFS Medicare, ensure Medicare claim)
  M1021/M1023 — Primary/secondary diagnoses (validate against ICD-10 codes)
  M1200 — Vision (not used for billing)
  M1800-M1860 — Grooming, dressing, bathing, toilet, transferring, ambulation
  M2020 — Oral medications (flags complex medication management)
  M2200 — Therapy need estimate (used for PDGM functional level)
"""
import logging
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# OASIS M1021/M1023 ICD-10 to payer mapping
MEDICARE_PAYER_IDS = {"00801", "00812", "00825", "00826", "00860"}  # CMS/Medicare payer codes

# Functional OASIS M-items used for PDGM functional scoring
FUNCTIONAL_ITEMS = {
    "M1800": "Grooming",
    "M1810": "Current ability to dress upper body",
    "M1820": "Current ability to dress lower body",
    "M1830": "Bathing",
    "M1840": "Toilet transferring",
    "M1850": "Transferring",
    "M1860": "Ambulation / Locomotion",
}

# Scores 2+ on any of these M-items indicates high functional impairment
HIGH_IMPAIRMENT_THRESHOLD = 2


class OASISValidator:
    """
    Cross-validates claim coding against OASIS-E structured assessment data.

    Produces actionable findings for the denial predictor:
    - Payer mismatch (M1000 says Medicare, claim billed to commercial)
    - Missing diagnoses (M1021 diagnosis not in ICD-10 codes)
    - Functional level mismatch (OASIS functional score ≠ PDGM functional_level)
    - Missing medication management code (M2020 complex medications, no skilled nursing)
    - Therapy need mismatch (M2200 therapy estimate ≠ CPT therapy codes)
    """

    def validate(
        self,
        oasis_data: Dict[str, Any],
        claim_icd10_codes: List[Dict[str, Any]],
        claim_cpt_codes: List[Dict[str, Any]],
        claim_payer_id: Optional[str],
        pdgm_functional_level: Optional[str],
    ) -> List[Dict[str, Any]]:
        """
        Run all OASIS cross-validation checks.

        Args:
            oasis_data: Structured OASIS-E M-item data from ClinicalDocument.structured_data
            claim_icd10_codes: ICD-10 codes assigned to the claim
            claim_cpt_codes: CPT codes assigned to the claim
            claim_payer_id: Primary payer ID on the claim
            pdgm_functional_level: PDGM functional level assigned by coding engine

        Returns:
            List of finding dicts with keys: reason, severity, suggested_fix
            Empty list if no issues found.
        """
        findings = []
        m_items = oasis_data.get("m_items", {})

        if not m_items:
            return findings

        findings.extend(self._check_payer_consistency(m_items, claim_payer_id))
        findings.extend(self._check_diagnosis_consistency(m_items, claim_icd10_codes))
        findings.extend(self._check_functional_level(m_items, pdgm_functional_level))
        findings.extend(self._check_medication_management(m_items, claim_cpt_codes))
        findings.extend(self._check_therapy_consistency(m_items, claim_cpt_codes))

        return findings

    def _check_payer_consistency(
        self, m_items: Dict, claim_payer_id: Optional[str]
    ) -> List[Dict]:
        """M1000: If OASIS indicates Medicare FFS, verify claim payer is Medicare."""
        findings = []
        m1000 = str(m_items.get("M1000", "")).strip()

        if m1000 == "01" and claim_payer_id not in MEDICARE_PAYER_IDS:
            findings.append({
                "reason": "OASIS M1000 indicates Medicare FFS patient but claim payer is not Medicare",
                "severity": "high",
                "suggested_fix": (
                    "Verify insurance information. If patient has Medicare, update payer ID "
                    "to a Medicare payer code (e.g., 00801)."
                ),
            })
        return findings

    def _check_diagnosis_consistency(
        self, m_items: Dict, claim_icd10_codes: List[Dict]
    ) -> List[Dict]:
        """M1021/M1023: Primary and secondary diagnoses must appear in claim ICD-10 codes."""
        findings = []
        claim_codes = {c.get("code", "").upper() for c in claim_icd10_codes}

        oasis_primary = str(m_items.get("M1021", "")).strip().upper()
        if oasis_primary and len(oasis_primary) >= 3 and oasis_primary not in claim_codes:
            findings.append({
                "reason": f"OASIS M1021 primary diagnosis '{oasis_primary}' not found in assigned ICD-10 codes",
                "severity": "high",
                "suggested_fix": (
                    f"Add ICD-10 code {oasis_primary} to the claim — it is the primary diagnosis "
                    f"documented on the OASIS-E assessment."
                ),
            })

        oasis_secondary = [
            str(m_items.get(f"M1023_{i}", "")).strip().upper()
            for i in range(1, 7)
        ]
        for dx in oasis_secondary:
            if dx and len(dx) >= 3 and dx not in claim_codes:
                findings.append({
                    "reason": f"OASIS M1023 secondary diagnosis '{dx}' not found in assigned ICD-10 codes",
                    "severity": "medium",
                    "suggested_fix": (
                        f"Consider adding ICD-10 code {dx} — it appears as a secondary "
                        f"diagnosis on the OASIS-E assessment."
                    ),
                })

        return findings

    def _check_functional_level(
        self, m_items: Dict, pdgm_functional_level: Optional[str]
    ) -> List[Dict]:
        """
        M1800-M1860: OASIS functional scores should align with PDGM functional_level.
        High impairment (any item ≥ 2) should map to 'high' functional level.
        """
        findings = []
        if pdgm_functional_level is None:
            return findings

        max_score = 0
        for item_code in FUNCTIONAL_ITEMS:
            try:
                score = int(str(m_items.get(item_code, "0")).strip())
                max_score = max(max_score, score)
            except (ValueError, TypeError):
                continue

        oasis_high_impairment = max_score >= HIGH_IMPAIRMENT_THRESHOLD

        if oasis_high_impairment and pdgm_functional_level == "low":
            findings.append({
                "reason": (
                    f"OASIS functional items indicate high impairment (max score {max_score}) "
                    f"but PDGM functional level is coded as 'low'"
                ),
                "severity": "medium",
                "suggested_fix": (
                    "Review PDGM functional level assignment. OASIS-E assessment suggests "
                    "patient qualifies for high functional impairment grouping, which increases payment."
                ),
            })
        elif not oasis_high_impairment and pdgm_functional_level == "high":
            findings.append({
                "reason": (
                    f"PDGM functional level is 'high' but OASIS items show low impairment (max score {max_score})"
                ),
                "severity": "medium",
                "suggested_fix": (
                    "Verify OASIS M1800-M1860 scores match clinical documentation. "
                    "Coding high impairment without supporting OASIS data may trigger audit."
                ),
            })

        return findings

    def _check_medication_management(
        self, m_items: Dict, claim_cpt_codes: List[Dict]
    ) -> List[Dict]:
        """
        M2020: Complex medication management (score 2) typically requires skilled nursing CPT.
        If OASIS shows complex med management but no SN codes billed, flag it.
        """
        findings = []
        m2020 = str(m_items.get("M2020", "")).strip()

        # Score 2 = complex, requires skilled nurse assistance
        if m2020 == "2":
            sn_codes = {"99213", "99214", "99215", "G0299", "G0300"}
            cpt_set = {c.get("code", "") for c in claim_cpt_codes}
            if not sn_codes.intersection(cpt_set):
                findings.append({
                    "reason": "OASIS M2020 indicates complex medication management but no skilled nursing visit codes found",
                    "severity": "medium",
                    "suggested_fix": (
                        "If skilled nursing was provided for medication management, "
                        "add appropriate SN visit CPT code (e.g., G0299 for home health SN)."
                    ),
                })

        return findings

    def _check_therapy_consistency(
        self, m_items: Dict, claim_cpt_codes: List[Dict]
    ) -> List[Dict]:
        """
        M2200: OASIS therapy need estimate — if patient needs therapy, therapy CPT should be present.
        Estimated ≥ 10 visits suggests therapy plan should be reflected in CPT codes.
        """
        findings = []
        m2200 = m_items.get("M2200")
        if m2200 is None:
            return findings

        try:
            therapy_estimate = int(str(m2200).strip())
        except (ValueError, TypeError):
            return findings

        if therapy_estimate >= 10:
            therapy_cpt = {"97110", "97530", "97112", "97116", "97150", "92507"}
            cpt_set = {c.get("code", "") for c in claim_cpt_codes}
            if not therapy_cpt.intersection(cpt_set):
                findings.append({
                    "reason": (
                        f"OASIS M2200 estimates {therapy_estimate} therapy visits "
                        f"but no therapy CPT codes found on the claim"
                    ),
                    "severity": "medium",
                    "suggested_fix": (
                        "If therapy was provided, add appropriate therapy CPT codes "
                        "(e.g., 97110 therapeutic exercises, 97530 therapeutic activities)."
                    ),
                })

        return findings


def run_oasis_cross_validation(
    document_structured_data: Dict[str, Any],
    claim: Any,
) -> List[Dict[str, Any]]:
    """
    Convenience function for use in the coding/ingestion pipeline.
    Returns a list of denial risk findings from OASIS cross-validation.

    Args:
        document_structured_data: ClinicalDocument.structured_data dict
        claim: Claim ORM instance (or dict-like object)

    Returns:
        List of denial risk reason dicts (may be empty)
    """
    oasis_data = document_structured_data or {}
    if not oasis_data.get("m_items"):
        return []

    validator = OASISValidator()
    icd10 = getattr(claim, "icd10_codes", None) or []
    cpt = getattr(claim, "cpt_codes", None) or []
    payer_id = getattr(claim, "payer_id", None)
    functional_level = getattr(claim, "pdgm_functional_level", None)

    findings = validator.validate(
        oasis_data=oasis_data,
        claim_icd10_codes=icd10,
        claim_cpt_codes=cpt,
        claim_payer_id=payer_id,
        pdgm_functional_level=functional_level,
    )

    if findings:
        logger.info(
            "OASIS cross-validation found %d issues for claim %s",
            len(findings),
            getattr(claim, "id", "unknown"),
        )

    return findings
