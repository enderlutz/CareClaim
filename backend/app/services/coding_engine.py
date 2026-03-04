"""
Medical coding engine using Claude claude-sonnet-4-6.
Maps clinical entities to ICD-10-CM, CPT, and HCPCS codes with confidence scores.
Implements PDGM grouper logic and CCI (Correct Coding Initiative) edit validation.
"""
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings
from app.services.bedrock_client import get_ai_client

logger = logging.getLogger(__name__)


@dataclass
class CodedItem:
    """A single assigned medical code with confidence and supporting evidence."""
    code: str
    description: str
    confidence: float
    supporting_text: Optional[str] = None
    source_document_id: Optional[str] = None
    modifier: Optional[str] = None
    units: int = 1
    is_primary: bool = False


@dataclass
class CodeAssignment:
    """Full coding result for a clinical episode."""
    icd10_codes: List[CodedItem] = field(default_factory=list)
    cpt_codes: List[CodedItem] = field(default_factory=list)
    hcpcs_codes: List[CodedItem] = field(default_factory=list)
    pdgm_hipps_code: Optional[str] = None
    pdgm_clinical_group: Optional[str] = None
    pdgm_functional_level: Optional[str] = None
    pdgm_comorbidity_adj: Optional[str] = None
    episode_payment_amount: Optional[float] = None
    overall_confidence: float = 0.0
    completeness_score: float = 0.0
    coding_notes: List[str] = field(default_factory=list)
    cci_edits_passed: bool = True
    cci_edit_issues: List[str] = field(default_factory=list)


class CodingEngine:
    """
    AI-powered medical coding engine for home health claims.
    Uses Claude claude-sonnet-4-6 for code assignment and validation.
    """

    # CMS PDGM Clinical Function & Service categories
    PDGM_CLINICAL_GROUPS = {
        "MMTA_Cardiac": "MM",
        "MMTA_Endocrine": "ME",
        "MMTA_GI_GU": "MG",
        "MMTA_Infectious_Disease": "MI",
        "MMTA_Neoplasms": "MN",
        "MMTA_Respiratory": "MR",
        "MMTA_Other": "MO",
        "Musculoskeletal": "MS",
        "Neuro_Rehab": "NR",
        "Wounds": "WN",
        "Behavioral_Health": "BH",
        "Complex_Nursing": "CN",
    }

    # ICD-10 prefix to PDGM clinical group mapping
    ICD10_PDGM_MAP = {
        "I": "MMTA_Cardiac",      # Diseases of circulatory system
        "E": "MMTA_Endocrine",    # Endocrine/metabolic
        "J": "MMTA_Respiratory",  # Respiratory
        "K": "MMTA_GI_GU",        # Digestive
        "N": "MMTA_GI_GU",        # Genitourinary
        "A": "MMTA_Infectious_Disease",
        "B": "MMTA_Infectious_Disease",
        "C": "MMTA_Neoplasms",
        "D": "MMTA_Neoplasms",
        "M": "Musculoskeletal",
        "G": "Neuro_Rehab",
        "L": "Wounds",
        "F": "Behavioral_Health",
        "S": "Wounds",            # Injury
        "T": "Wounds",
    }

    def __init__(self):
        """Initialize coding engine."""

    def _get_client(self):
        """Return the configured AI client (Bedrock or direct Anthropic)."
        return get_ai_client()

    async def assign_codes(
        self,
        clinical_entities: Dict[str, Any],
        document_text: str,
        payer_id: Optional[str] = None,
        document_type: str = "visit_note",
    ) -> CodeAssignment:
        """
        Assign ICD-10-CM, CPT, and HCPCS codes from extracted clinical entities.

        Uses Claude claude-sonnet-4-6 to:
        1. Map diagnoses to specific ICD-10-CM codes with highest specificity
        2. Map procedures to CPT codes with correct modifiers
        3. Identify HCPCS supply/equipment codes
        4. Apply PDGM grouper logic for episode payment

        Args:
            clinical_entities: Output from NLPEngine.extract_clinical_entities()
            document_text: Original document text for additional context
            payer_id: Payer ID for payer-specific coding rules
            document_type: Document type context

        Returns:
            CodeAssignment with all code assignments and quality metrics
        """
        if not clinical_entities:
            return CodeAssignment()

        # Call Claude for comprehensive code assignment
        coding_result = await self._claude_assign_codes(
            clinical_entities, document_text[:8000], payer_id
        )

        # Parse results into CodedItem objects
        assignment = self._parse_coding_result(coding_result)

        # Apply PDGM logic
        self.apply_pdgm_logic(assignment)

        # Validate CCI edits
        await self.validate_cci_edits(assignment)

        # Calculate quality scores
        assignment.overall_confidence = self._calculate_overall_confidence(assignment)
        assignment.completeness_score = self._calculate_completeness_score(
            assignment, clinical_entities
        )

        logger.info(
            "Coding complete: %d ICD-10, %d CPT, %d HCPCS, confidence=%.2f",
            len(assignment.icd10_codes),
            len(assignment.cpt_codes),
            len(assignment.hcpcs_codes),
            assignment.overall_confidence,
        )

        return assignment

    async def _claude_assign_codes(
        self,
        clinical_entities: Dict[str, Any],
        document_excerpt: str,
        payer_id: Optional[str],
    ) -> Dict[str, Any]:
        """
        Call Claude claude-sonnet-4-6 to perform precise code assignment.

        Args:
            clinical_entities: Structured entity extraction result
            document_excerpt: Original text excerpt for context
            payer_id: Optional payer ID for payer-specific rules

        Returns:
            Structured JSON coding result
        """
        payer_context = f"Payer: {payer_id}. " if payer_id else ""

        system_prompt = """You are an expert home health medical coder certified in ICD-10-CM, CPT, and HCPCS coding.
You specialize in CMS home health PPS and PDGM payment models.

Your task: Assign the most specific, accurate medical codes based on the clinical documentation.
Apply ICD-10-CM Official Guidelines including sequencing rules for home health (HH PPS).

Rules:
1. Assign the most specific ICD-10-CM code supported by the documentation
2. For home health, sequence the primary diagnosis based on the reason for home health care
3. Include all relevant comorbidities that will affect plan of care
4. CPT codes must match the documented skilled services
5. HCPCS codes for all documented supplies and DME
6. Assign codes ONLY for conditions explicitly documented — do not code unconfirmed diagnoses

Return ONLY valid JSON."""

        user_prompt = f"""Assign medical codes for this home health claim.

{payer_context}

EXTRACTED CLINICAL ENTITIES:
{json.dumps(clinical_entities, indent=2)[:6000]}

ORIGINAL DOCUMENT EXCERPT:
{document_excerpt}

Return JSON with this structure:
{{
  "icd10_codes": [
    {{
      "code": "I10",
      "description": "Essential (primary) hypertension",
      "confidence": 0.97,
      "is_primary": true,
      "supporting_text": "Patient has a history of hypertension managed with lisinopril",
      "coding_rationale": "Sequenced primary per HH PPS guidelines as principal diagnosis"
    }}
  ],
  "cpt_codes": [
    {{
      "code": "97110",
      "description": "Therapeutic procedure, 1 or more areas, each 15 minutes; therapeutic exercises requiring skilled care",
      "confidence": 0.94,
      "units": 4,
      "modifier": null,
      "supporting_text": "PT performed 60 minutes of therapeutic strengthening exercises",
      "provider_type": "PT"
    }}
  ],
  "hcpcs_codes": [
    {{
      "code": "A6216",
      "description": "Gauze, non-impregnated, non-sterile, pad size 16 sq. in. or less, without adhesive border, per pad",
      "confidence": 0.88,
      "quantity": 10,
      "supporting_text": "Wound care: applied 10 gauze pads to right leg wound"
    }}
  ],
  "coding_notes": [
    "Primary diagnosis sequenced per HH PPS home health guidelines",
    "Added E11.65 for Type 2 DM with hyperglycemia per lab values documented"
  ],
  "documentation_gaps": [
    "Physician signature missing on Plan of Care",
    "Homebound status not explicitly documented"
  ]
}}"""

        try:
            client = self._get_client()
            response = await client.messages.create(
                model=settings.ANTHROPIC_MODEL,
                max_tokens=settings.ANTHROPIC_MAX_TOKENS,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )

            content = response.content[0].text.strip()
            json_match = re.search(r"\{.*\}", content, re.DOTALL)
            if json_match:
                return json.loads(json_match.group())
            return json.loads(content)

        except json.JSONDecodeError as e:
            logger.error("Claude coding returned invalid JSON: %s", e)
            return {"icd10_codes": [], "cpt_codes": [], "hcpcs_codes": [], "coding_notes": []}
        except Exception as e:
            logger.error("Claude coding failed: %s", e)
            return {"icd10_codes": [], "cpt_codes": [], "hcpcs_codes": [], "coding_notes": []}

    def _parse_coding_result(self, result: Dict[str, Any]) -> CodeAssignment:
        """
        Parse Claude JSON coding result into CodeAssignment dataclass.

        Args:
            result: Raw JSON dict from Claude

        Returns:
            Structured CodeAssignment object
        """
        assignment = CodeAssignment()

        for item in result.get("icd10_codes", []):
            if not item.get("code"):
                continue
            assignment.icd10_codes.append(
                CodedItem(
                    code=item["code"].strip().upper(),
                    description=item.get("description", ""),
                    confidence=float(item.get("confidence", 0.8)),
                    supporting_text=item.get("supporting_text"),
                    is_primary=bool(item.get("is_primary", False)),
                )
            )

        for item in result.get("cpt_codes", []):
            if not item.get("code"):
                continue
            assignment.cpt_codes.append(
                CodedItem(
                    code=item["code"].strip(),
                    description=item.get("description", ""),
                    confidence=float(item.get("confidence", 0.8)),
                    supporting_text=item.get("supporting_text"),
                    units=int(item.get("units", 1)),
                    modifier=item.get("modifier"),
                )
            )

        for item in result.get("hcpcs_codes", []):
            if not item.get("code"):
                continue
            assignment.hcpcs_codes.append(
                CodedItem(
                    code=item["code"].strip().upper(),
                    description=item.get("description", ""),
                    confidence=float(item.get("confidence", 0.8)),
                    supporting_text=item.get("supporting_text"),
                    units=int(item.get("quantity", 1)),
                )
            )

        assignment.coding_notes = result.get("coding_notes", [])
        return assignment

    def apply_pdgm_logic(self, assignment: CodeAssignment) -> None:
        """
        Apply CMS Patient-Driven Groupings Model (PDGM) logic to determine
        the HIPPS code and clinical group for Medicare episode payment.

        PDGM uses primary ICD-10 code + functional status + comorbidities
        to calculate the base payment rate.

        Args:
            assignment: CodeAssignment to update in-place with PDGM data
        """
        if not assignment.icd10_codes:
            return

        # Find primary ICD-10 code
        primary = next(
            (c for c in assignment.icd10_codes if c.is_primary),
            assignment.icd10_codes[0] if assignment.icd10_codes else None,
        )

        if not primary:
            return

        # Determine clinical group from primary ICD-10 prefix
        code_prefix = primary.code[0].upper()
        clinical_group = self.ICD10_PDGM_MAP.get(code_prefix, "MMTA_Other")
        assignment.pdgm_clinical_group = clinical_group

        # Comorbidity adjustment — check for high-impact comorbidities
        comorbidity_codes = {c.code[:3] for c in assignment.icd10_codes if not c.is_primary}

        # CMS comorbidity interaction table (simplified)
        high_comorbidities = {
            "E11", "E10",  # Diabetes
            "I50",          # Heart failure
            "N18",          # CKD
            "J44",          # COPD
            "F32", "F33",   # Depression
            "Z87",          # Personal history
        }

        has_comorbidity = bool(comorbidity_codes.intersection(high_comorbidities))
        assignment.pdgm_comorbidity_adj = "high" if has_comorbidity else "low"

        # Functional level (simplified — full implementation uses OASIS M-items)
        total_codes = len(assignment.icd10_codes)
        if total_codes >= 4:
            assignment.pdgm_functional_level = "high_impairment"
        elif total_codes >= 2:
            assignment.pdgm_functional_level = "low_impairment"
        else:
            assignment.pdgm_functional_level = "low_impairment"

        # HIPPS code structure: CFFCA
        # C = Clinical group, FF = Functional level, C = Comorbidity, A = Admission source
        clinical_abbr = self.PDGM_CLINICAL_GROUPS.get(clinical_group, "MO")
        func_abbr = "HA" if assignment.pdgm_functional_level == "high_impairment" else "LA"
        comorbidity_abbr = "H" if has_comorbidity else "L"

        assignment.pdgm_hipps_code = f"{clinical_abbr}{func_abbr}{comorbidity_abbr}1"

        # Estimated payment (CY2024 national rates — simplified)
        BASE_RATES = {
            "CN": 2847.0, "NR": 2634.0, "MS": 1987.0, "WN": 2312.0,
            "BH": 1543.0, "MR": 2156.0, "MM": 1876.0, "ME": 1654.0,
            "MG": 1432.0, "MI": 2087.0, "MN": 2543.0, "MO": 1345.0,
        }
        base = BASE_RATES.get(clinical_abbr, 1500.0)
        comorbidity_multiplier = 1.15 if has_comorbidity else 1.0
        assignment.episode_payment_amount = round(base * comorbidity_multiplier, 2)

        logger.debug(
            "PDGM: group=%s, functional=%s, comorbidity=%s, HIPPS=%s, payment=$%.2f",
            clinical_group, assignment.pdgm_functional_level,
            assignment.pdgm_comorbidity_adj, assignment.pdgm_hipps_code,
            assignment.episode_payment_amount,
        )

    async def validate_cci_edits(self, assignment: CodeAssignment) -> None:
        """
        Validate Correct Coding Initiative (CCI) edit rules.
        Checks for mutually exclusive CPT code combinations that payers will deny.

        Args:
            assignment: CodeAssignment to validate in-place (modifies cci_edits_passed)
        """
        # CCI bundling pairs (CPT code A includes CPT code B — B cannot be billed separately)
        # This is a simplified subset; full CCI table has 200k+ pairs
        MUTUALLY_EXCLUSIVE_PAIRS = [
            ("97110", "97530"),  # Therapeutic exercise vs. therapeutic activities
            ("99213", "99214"),  # Cannot bill two E&M levels same day
            ("97001", "97003"),  # PT eval and OT eval same day by same provider
        ]

        cpt_set = {c.code for c in assignment.cpt_codes}
        issues = []

        for code_a, code_b in MUTUALLY_EXCLUSIVE_PAIRS:
            if code_a in cpt_set and code_b in cpt_set:
                issue = f"CCI Edit: {code_a} and {code_b} are mutually exclusive — cannot bill together"
                issues.append(issue)
                logger.warning(issue)

        # Check for duplicate codes
        seen_codes: Dict[str, int] = {}
        for code in assignment.cpt_codes:
            seen_codes[code.code] = seen_codes.get(code.code, 0) + 1

        for code, count in seen_codes.items():
            if count > 1:
                issues.append(f"Duplicate CPT code {code} appears {count} times")

        assignment.cci_edit_issues = issues
        assignment.cci_edits_passed = len(issues) == 0

    def _calculate_overall_confidence(self, assignment: CodeAssignment) -> float:
        """
        Calculate weighted average confidence across all assigned codes.

        Args:
            assignment: Completed code assignment

        Returns:
            Confidence score between 0.0 and 1.0
        """
        all_codes = (
            assignment.icd10_codes
            + assignment.cpt_codes
            + assignment.hcpcs_codes
        )
        if not all_codes:
            return 0.0

        # Weight ICD-10 codes higher (they drive payment)
        weighted_sum = sum(
            c.confidence * (1.5 if c in assignment.icd10_codes else 1.0)
            for c in all_codes
        )
        weighted_count = (
            1.5 * len(assignment.icd10_codes)
            + len(assignment.cpt_codes)
            + len(assignment.hcpcs_codes)
        )

        return round(weighted_sum / max(weighted_count, 1), 4)

    def _calculate_completeness_score(
        self,
        assignment: CodeAssignment,
        clinical_entities: Dict[str, Any],
    ) -> float:
        """
        Score documentation completeness based on how well the coding
        covers the extracted clinical entities.

        Args:
            assignment: Completed code assignment
            clinical_entities: Original entity extraction result

        Returns:
            Completeness score between 0.0 and 1.0
        """
        score = 0.0
        max_score = 0.0

        # Check ICD-10 coverage of documented diagnoses
        max_score += 0.40
        diagnoses = clinical_entities.get("diagnoses", [])
        if diagnoses:
            covered = min(len(assignment.icd10_codes), len(diagnoses)) / len(diagnoses)
            score += 0.40 * covered

        # Check CPT coverage of documented procedures
        max_score += 0.30
        procedures = clinical_entities.get("procedures", [])
        if procedures:
            covered = min(len(assignment.cpt_codes), len(procedures)) / len(procedures)
            score += 0.30 * covered
        elif assignment.cpt_codes:
            score += 0.30  # Full score if no procedures documented but codes assigned

        # Check homebound documentation
        max_score += 0.15
        homebound = clinical_entities.get("homebound_status", {})
        if homebound.get("qualifies"):
            score += 0.15

        # Check skilled need documentation
        max_score += 0.15
        skilled = clinical_entities.get("skilled_need", {})
        if any([
            skilled.get("skilled_nursing"),
            skilled.get("physical_therapy"),
            skilled.get("occupational_therapy"),
            skilled.get("speech_therapy"),
        ]):
            score += 0.15

        return round(score / max(max_score, 0.01), 4)
