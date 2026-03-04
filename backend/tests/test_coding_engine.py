"""
Unit tests for the CodingEngine service.
Uses mock responses to avoid actual Claude API calls during testing.
"""
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.coding_engine import CodeAssignment, CodedItem, CodingEngine


# ── Fixtures ──────────────────────────────────────────────────────────────

@pytest.fixture
def coding_engine():
    """Return a fresh CodingEngine instance."""
    return CodingEngine()


@pytest.fixture
def sample_clinical_entities():
    """Sample NLP extraction result for testing."""
    return {
        "diagnoses": [
            {
                "text": "Essential hypertension",
                "icd10_hint": "I10",
                "confidence": 0.97,
                "is_primary": True,
                "supporting_text": "Patient has essential hypertension controlled with lisinopril",
                "acuity": "chronic",
            },
            {
                "text": "Type 2 diabetes mellitus with diabetic neuropathy",
                "icd10_hint": "E11.40",
                "confidence": 0.92,
                "is_primary": False,
                "supporting_text": "T2DM with peripheral neuropathy affecting bilateral feet",
                "acuity": "chronic",
            },
            {
                "text": "Heart failure with reduced ejection fraction",
                "icd10_hint": "I50.20",
                "confidence": 0.89,
                "is_primary": False,
                "supporting_text": "HFrEF with EF of 35%, NYHA Class III",
                "acuity": "chronic",
            },
        ],
        "procedures": [
            {
                "text": "Wound care and dressing change",
                "cpt_hint": "97602",
                "confidence": 0.93,
                "supporting_text": "RN performed wound care to right lower extremity, applied wet-to-dry dressings",
                "provider_type": "RN",
            },
            {
                "text": "Skilled nursing assessment and vital signs",
                "cpt_hint": "99213",
                "confidence": 0.88,
                "supporting_text": "SN performed comprehensive assessment, recorded vitals",
                "provider_type": "RN",
            },
        ],
        "supplies": [
            {
                "text": "4x4 gauze pads, non-sterile",
                "hcpcs_hint": "A6216",
                "quantity": 10,
                "confidence": 0.90,
                "supporting_text": "Applied 10 gauze pads to wound site",
            }
        ],
        "functional_limitations": [
            {"limitation": "Ambulation limited to <50 feet", "severity": "severe"},
            {"limitation": "Unable to leave home without considerable effort", "severity": "severe"},
        ],
        "homebound_status": {
            "qualifies": True,
            "criteria": ["requires assistance to leave home", "taxing effort to leave"],
            "supporting_text": "Patient is homebound — requires walker and assistance for ambulation",
        },
        "skilled_need": {
            "skilled_nursing": True,
            "physical_therapy": False,
            "occupational_therapy": False,
            "speech_therapy": False,
            "supporting_evidence": ["wound care", "medication management", "disease teaching"],
        },
    }


MOCK_CLAUDE_RESPONSE = {
    "icd10_codes": [
        {
            "code": "I10",
            "description": "Essential (primary) hypertension",
            "confidence": 0.97,
            "is_primary": True,
            "supporting_text": "Patient has essential hypertension controlled with lisinopril",
            "coding_rationale": "Primary diagnosis — reason for home health care",
        },
        {
            "code": "E11.40",
            "description": "Type 2 diabetes mellitus with diabetic neuropathy, unspecified",
            "confidence": 0.92,
            "is_primary": False,
            "supporting_text": "T2DM with peripheral neuropathy affecting bilateral feet",
            "coding_rationale": "Secondary comorbidity affecting plan of care",
        },
        {
            "code": "I50.20",
            "description": "Unspecified systolic (congestive) heart failure",
            "confidence": 0.89,
            "is_primary": False,
            "supporting_text": "HFrEF with EF of 35%, NYHA Class III",
            "coding_rationale": "Comorbidity requiring skilled monitoring",
        },
    ],
    "cpt_codes": [
        {
            "code": "97602",
            "description": "Wound care, non-selective debridement without anesthesia",
            "confidence": 0.91,
            "units": 1,
            "modifier": None,
            "supporting_text": "RN performed wound care to right lower extremity",
            "provider_type": "RN",
        },
        {
            "code": "99213",
            "description": "E/M office or other outpatient visit, established patient, low complexity",
            "confidence": 0.85,
            "units": 1,
            "modifier": None,
            "supporting_text": "SN performed comprehensive assessment",
            "provider_type": "RN",
        },
    ],
    "hcpcs_codes": [
        {
            "code": "A6216",
            "description": "Gauze, non-impregnated, non-sterile, pad size 16 sq. in. or less",
            "confidence": 0.90,
            "quantity": 10,
            "supporting_text": "Applied 10 gauze pads to wound site",
        }
    ],
    "coding_notes": [
        "Primary I10 sequenced per HH PPS guidelines",
        "E11.40 added for documented diabetic neuropathy",
    ],
    "documentation_gaps": [],
}


# ── Tests ──────────────────────────────────────────────────────────────────

class TestCodingEngine:
    """Test suite for CodingEngine."""

    @pytest.mark.asyncio
    async def test_assign_codes_returns_code_assignment(
        self, coding_engine, sample_clinical_entities
    ):
        """assign_codes() should return a CodeAssignment with populated codes."""
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(MOCK_CLAUDE_RESPONSE))]

        with patch.object(
            coding_engine,
            "_get_client",
            return_value=MagicMock(
                messages=MagicMock(
                    create=AsyncMock(return_value=mock_response)
                )
            ),
        ):
            result = await coding_engine.assign_codes(
                clinical_entities=sample_clinical_entities,
                document_text="Patient is a 72-year-old with hypertension and diabetes.",
            )

        assert isinstance(result, CodeAssignment)
        assert len(result.icd10_codes) == 3
        assert len(result.cpt_codes) == 2
        assert len(result.hcpcs_codes) == 1

    @pytest.mark.asyncio
    async def test_primary_icd10_code_set_correctly(
        self, coding_engine, sample_clinical_entities
    ):
        """Primary diagnosis flag should be preserved from Claude response."""
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(MOCK_CLAUDE_RESPONSE))]

        with patch.object(
            coding_engine,
            "_get_client",
            return_value=MagicMock(
                messages=MagicMock(create=AsyncMock(return_value=mock_response))
            ),
        ):
            result = await coding_engine.assign_codes(
                clinical_entities=sample_clinical_entities,
                document_text="Sample text",
            )

        primary_codes = [c for c in result.icd10_codes if c.is_primary]
        assert len(primary_codes) == 1
        assert primary_codes[0].code == "I10"

    @pytest.mark.asyncio
    async def test_confidence_scores_within_range(
        self, coding_engine, sample_clinical_entities
    ):
        """All confidence scores should be between 0.0 and 1.0."""
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text=json.dumps(MOCK_CLAUDE_RESPONSE))]

        with patch.object(
            coding_engine,
            "_get_client",
            return_value=MagicMock(
                messages=MagicMock(create=AsyncMock(return_value=mock_response))
            ),
        ):
            result = await coding_engine.assign_codes(
                clinical_entities=sample_clinical_entities,
                document_text="Sample text",
            )

        all_codes = result.icd10_codes + result.cpt_codes + result.hcpcs_codes
        for code in all_codes:
            assert 0.0 <= code.confidence <= 1.0, f"Code {code.code} has invalid confidence {code.confidence}"

    @pytest.mark.asyncio
    async def test_empty_entities_returns_empty_assignment(self, coding_engine):
        """Empty clinical entities should return an empty CodeAssignment."""
        result = await coding_engine.assign_codes(
            clinical_entities={},
            document_text="",
        )
        assert isinstance(result, CodeAssignment)
        assert len(result.icd10_codes) == 0

    def test_apply_pdgm_logic_cardiac(self, coding_engine):
        """PDGM logic should assign cardiac clinical group for I-codes."""
        assignment = CodeAssignment(
            icd10_codes=[
                CodedItem(
                    code="I10",
                    description="Essential hypertension",
                    confidence=0.97,
                    is_primary=True,
                )
            ]
        )
        coding_engine.apply_pdgm_logic(assignment)

        assert assignment.pdgm_clinical_group == "MMTA_Cardiac"
        assert assignment.pdgm_hipps_code is not None
        assert len(assignment.pdgm_hipps_code) == 5
        assert assignment.episode_payment_amount is not None
        assert assignment.episode_payment_amount > 0

    def test_apply_pdgm_logic_musculoskeletal(self, coding_engine):
        """PDGM logic should assign musculoskeletal group for M-codes."""
        assignment = CodeAssignment(
            icd10_codes=[
                CodedItem(
                    code="M54.5",
                    description="Low back pain",
                    confidence=0.94,
                    is_primary=True,
                )
            ]
        )
        coding_engine.apply_pdgm_logic(assignment)
        assert assignment.pdgm_clinical_group == "Musculoskeletal"

    def test_apply_pdgm_logic_comorbidity_adjustment(self, coding_engine):
        """PDGM comorbidity adjustment should be 'high' when diabetes present."""
        assignment = CodeAssignment(
            icd10_codes=[
                CodedItem(
                    code="I10",
                    description="Hypertension",
                    confidence=0.97,
                    is_primary=True,
                ),
                CodedItem(
                    code="E11.40",
                    description="Type 2 DM with neuropathy",
                    confidence=0.92,
                    is_primary=False,
                ),
            ]
        )
        coding_engine.apply_pdgm_logic(assignment)
        assert assignment.pdgm_comorbidity_adj == "high"

    def test_apply_pdgm_logic_no_comorbidity(self, coding_engine):
        """PDGM comorbidity adjustment should be 'low' with no qualifying comorbidities."""
        assignment = CodeAssignment(
            icd10_codes=[
                CodedItem(
                    code="I10",
                    description="Hypertension",
                    confidence=0.97,
                    is_primary=True,
                ),
            ]
        )
        coding_engine.apply_pdgm_logic(assignment)
        assert assignment.pdgm_comorbidity_adj == "low"

    def test_apply_pdgm_logic_empty_codes(self, coding_engine):
        """PDGM logic with no codes should not crash and leave fields None."""
        assignment = CodeAssignment()
        coding_engine.apply_pdgm_logic(assignment)
        assert assignment.pdgm_hipps_code is None
        assert assignment.episode_payment_amount is None

    @pytest.mark.asyncio
    async def test_validate_cci_edits_passes_clean_claim(self, coding_engine):
        """CCI validation should pass for non-conflicting CPT codes."""
        assignment = CodeAssignment(
            cpt_codes=[
                CodedItem(code="97602", description="Wound care", confidence=0.92),
                CodedItem(code="99213", description="E&M visit", confidence=0.88),
            ]
        )
        await coding_engine.validate_cci_edits(assignment)
        assert assignment.cci_edits_passed is True
        assert len(assignment.cci_edit_issues) == 0

    @pytest.mark.asyncio
    async def test_validate_cci_edits_flags_conflict(self, coding_engine):
        """CCI validation should flag mutually exclusive CPT code pairs."""
        assignment = CodeAssignment(
            cpt_codes=[
                CodedItem(code="97110", description="Therapeutic exercise", confidence=0.90),
                CodedItem(code="97530", description="Therapeutic activities", confidence=0.88),
            ]
        )
        await coding_engine.validate_cci_edits(assignment)
        assert assignment.cci_edits_passed is False
        assert len(assignment.cci_edit_issues) > 0
        assert "97110" in assignment.cci_edit_issues[0]

    def test_calculate_overall_confidence_weighted(self, coding_engine):
        """Overall confidence should weight ICD-10 codes higher than CPT/HCPCS."""
        assignment = CodeAssignment(
            icd10_codes=[
                CodedItem(code="I10", description="HTN", confidence=1.0),
            ],
            cpt_codes=[
                CodedItem(code="97602", description="Wound care", confidence=0.5),
            ],
        )
        confidence = coding_engine._calculate_overall_confidence(assignment)
        # Weighted: (1.0 * 1.5 + 0.5 * 1.0) / (1.5 + 1.0) = 2.0 / 2.5 = 0.80
        assert 0.75 < confidence < 0.85

    def test_calculate_completeness_score_full_coverage(
        self, coding_engine, sample_clinical_entities
    ):
        """Completeness score should be high when all entities are coded."""
        assignment = CodeAssignment(
            icd10_codes=[
                CodedItem(code="I10", description="HTN", confidence=0.97, is_primary=True),
                CodedItem(code="E11.40", description="DM", confidence=0.92),
            ],
            cpt_codes=[
                CodedItem(code="97602", description="Wound care", confidence=0.91),
                CodedItem(code="99213", description="E&M", confidence=0.85),
            ],
        )
        score = coding_engine._calculate_completeness_score(
            assignment, sample_clinical_entities
        )
        assert score >= 0.70, f"Expected completeness >= 0.70, got {score}"

    @pytest.mark.asyncio
    async def test_claude_api_failure_returns_empty(
        self, coding_engine, sample_clinical_entities
    ):
        """If Claude API fails, assign_codes should return empty CodeAssignment gracefully."""
        with patch.object(
            coding_engine,
            "_get_client",
            return_value=MagicMock(
                messages=MagicMock(
                    create=AsyncMock(side_effect=Exception("API connection failed"))
                )
            ),
        ):
            result = await coding_engine.assign_codes(
                clinical_entities=sample_clinical_entities,
                document_text="Sample clinical note text",
            )

        # Should gracefully return empty assignment without raising
        assert isinstance(result, CodeAssignment)
        assert len(result.icd10_codes) == 0

    @pytest.mark.asyncio
    async def test_invalid_json_response_handled(
        self, coding_engine, sample_clinical_entities
    ):
        """Invalid JSON from Claude should be handled gracefully."""
        mock_response = MagicMock()
        mock_response.content = [MagicMock(text="Not valid JSON at all {{{")]

        with patch.object(
            coding_engine,
            "_get_client",
            return_value=MagicMock(
                messages=MagicMock(create=AsyncMock(return_value=mock_response))
            ),
        ):
            result = await coding_engine.assign_codes(
                clinical_entities=sample_clinical_entities,
                document_text="Sample text",
            )

        assert isinstance(result, CodeAssignment)


class TestCodedItem:
    """Tests for the CodedItem dataclass."""

    def test_coded_item_defaults(self):
        """CodedItem should have sensible defaults."""
        item = CodedItem(code="I10", description="Hypertension", confidence=0.95)
        assert item.units == 1
        assert item.is_primary is False
        assert item.modifier is None
        assert item.supporting_text is None

    def test_coded_item_with_all_fields(self):
        """CodedItem should accept all optional fields."""
        item = CodedItem(
            code="97110",
            description="Therapeutic exercise",
            confidence=0.92,
            supporting_text="PT performed strengthening exercises",
            units=4,
            modifier="GP",
            is_primary=False,
            source_document_id="doc-123",
        )
        assert item.units == 4
        assert item.modifier == "GP"
        assert item.source_document_id == "doc-123"
