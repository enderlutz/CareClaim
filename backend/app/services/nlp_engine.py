"""
NLP engine for clinical entity extraction.
Uses spaCy for initial parsing and Claude claude-sonnet-4-6 for complex medical NLP.
"""
import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

from app.config import settings
from app.services.bedrock_client import get_ai_client

logger = logging.getLogger(__name__)


class ClinicalEntity:
    """Represents a single extracted clinical entity."""

    def __init__(
        self,
        text: str,
        entity_type: str,
        confidence: float,
        start: int = 0,
        end: int = 0,
        normalized_code: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
    ):
        self.text = text
        self.entity_type = entity_type
        self.confidence = confidence
        self.start = start
        self.end = end
        self.normalized_code = normalized_code
        self.attributes = attributes or {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "entity_type": self.entity_type,
            "confidence": self.confidence,
            "start": self.start,
            "end": self.end,
            "normalized_code": self.normalized_code,
            "attributes": self.attributes,
        }


class NLPEngine:
    """
    Clinical NLP engine combining spaCy pattern matching with Claude AI
    for comprehensive entity extraction from home health clinical documents.
    """

    # Known clinical section headers for document segmentation
    SECTION_HEADERS = [
        "chief complaint", "history of present illness", "past medical history",
        "medications", "allergies", "review of systems", "physical examination",
        "assessment", "plan", "diagnoses", "procedures performed",
        "functional limitations", "homebound status", "skilled nursing",
        "physical therapy", "occupational therapy", "speech therapy",
        "wound care", "vital signs", "laboratory results",
    ]

    def __init__(self):
        """Initialize NLP engine with spaCy model and AI client."""
        self._nlp = None
        self._initialized = False

    def _get_nlp(self):
        """Lazy-load spaCy model to avoid import-time overhead."""
        if self._nlp is None:
            try:
                import spacy
                self._nlp = spacy.load("en_core_web_sm")
                logger.info("spaCy model loaded: en_core_web_sm")
            except OSError:
                logger.warning("spaCy model not found, using blank English pipeline")
                import spacy
                self._nlp = spacy.blank("en")
        return self._nlp

    def _get_anthropic(self):
        """Return the configured AI client (Bedrock or direct Anthropic)."""
        return get_ai_client()

    def _segment_document(self, text: str) -> Dict[str, str]:
        """
        Segment clinical document into named sections.

        Args:
            text: Full clinical note text

        Returns:
            Dict mapping section name to section text
        """
        sections: Dict[str, str] = {"full_text": text}
        lines = text.split("\n")
        current_section = "header"
        current_content: List[str] = []

        for line in lines:
            line_lower = line.lower().strip()
            matched_section = None
            for header in self.SECTION_HEADERS:
                if line_lower.startswith(header) or line_lower == header + ":":
                    matched_section = header.replace(" ", "_")
                    break

            if matched_section:
                if current_content:
                    sections[current_section] = "\n".join(current_content)
                current_section = matched_section
                current_content = []
            else:
                current_content.append(line)

        if current_content:
            sections[current_section] = "\n".join(current_content)

        return sections

    def _extract_spacy_entities(self, text: str) -> List[ClinicalEntity]:
        """
        Extract medical entities using spaCy NER.
        Catches diseases, conditions, medications, and anatomical terms.

        Args:
            text: Clinical note text

        Returns:
            List of extracted ClinicalEntity objects
        """
        nlp = self._get_nlp()
        doc = nlp(text[:100000])  # spaCy has token limits

        entities = []
        for ent in doc.ents:
            entity_type = "unknown"
            confidence = 0.7

            label = ent.label_.lower()
            if label in ["disease", "condition", "problem"]:
                entity_type = "diagnosis"
                confidence = 0.75
            elif label in ["chemical", "drug"]:
                entity_type = "medication"
                confidence = 0.78
            elif label in ["body_part", "anatomy"]:
                entity_type = "anatomy"
                confidence = 0.72
            elif label in ["procedure", "treatment"]:
                entity_type = "procedure"
                confidence = 0.73
            else:
                entity_type = label
                confidence = 0.65

            entities.append(
                ClinicalEntity(
                    text=ent.text,
                    entity_type=entity_type,
                    confidence=confidence,
                    start=ent.start_char,
                    end=ent.end_char,
                )
            )

        return entities

    async def extract_clinical_entities(
        self, text: str, document_type: str = "clinical_note"
    ) -> Dict[str, Any]:
        """
        Main entry point for clinical entity extraction.
        Combines spaCy pattern matching with Claude AI for comprehensive extraction.

        Args:
            text: Raw clinical document text
            document_type: Type hint for extraction focus (oasis | visit_note | physician_order)

        Returns:
            Structured dict with:
            - diagnoses: list of {text, icd10_hint, confidence, supporting_text}
            - procedures: list of {text, cpt_hint, confidence, supporting_text}
            - supplies: list of {text, hcpcs_hint, quantity, supporting_text}
            - functional_limitations: list of {limitation, severity}
            - medications: list of {name, dose, frequency}
            - homebound_status: evidence of homebound qualifying criteria
            - skilled_need: documentation of skilled nursing/therapy need
            - dates: {service_start, service_end, physician_order_date}
        """
        if not text or len(text.strip()) < 50:
            return self._empty_extraction_result()

        # Step 1: spaCy-based entity extraction (fast, no API call)
        spacy_entities = self._extract_spacy_entities(text)

        # Step 2: Claude AI extraction (slower, much more accurate for medical)
        claude_result = await self._claude_extract_entities(text, document_type)

        # Merge and deduplicate results
        merged = self._merge_extraction_results(spacy_entities, claude_result)

        return merged

    async def _claude_extract_entities(
        self, text: str, document_type: str
    ) -> Dict[str, Any]:
        """
        Use Claude claude-sonnet-4-6 to extract clinical entities from a medical document.
        Provides detailed, structured extraction with clinical context.

        Args:
            text: Clinical document text
            document_type: Document type for context

        Returns:
            Structured extraction result from Claude
        """
        # Truncate to ~12k tokens (Claude context limit consideration)
        truncated_text = text[:15000]

        system_prompt = """You are a clinical medical coder with 15+ years of home health experience.
Your task is to extract clinical entities from home health documentation to support ICD-10-CM, CPT, and HCPCS coding.

Extract entities with high precision — only include findings explicitly documented in the text.
Do NOT infer diagnoses that are not directly stated. Include supporting text excerpts.

Return ONLY valid JSON, no other text."""

        user_prompt = f"""Extract clinical entities from this {document_type} for home health coding:

<document>
{truncated_text}
</document>

Return a JSON object with this exact structure:
{{
  "diagnoses": [
    {{
      "text": "exact text from document",
      "icd10_hint": "most likely ICD-10-CM code if known",
      "confidence": 0.0-1.0,
      "is_primary": true/false,
      "supporting_text": "verbatim excerpt supporting this diagnosis",
      "acuity": "acute|chronic|resolved"
    }}
  ],
  "procedures": [
    {{
      "text": "procedure name",
      "cpt_hint": "likely CPT code if known",
      "units": 1,
      "confidence": 0.0-1.0,
      "supporting_text": "verbatim excerpt",
      "provider_type": "RN|PT|OT|ST|HHA"
    }}
  ],
  "supplies": [
    {{
      "text": "supply name",
      "hcpcs_hint": "likely HCPCS code if known",
      "quantity": null,
      "unit": null,
      "confidence": 0.0-1.0,
      "supporting_text": "verbatim excerpt"
    }}
  ],
  "functional_limitations": [
    {{
      "limitation": "description",
      "severity": "mild|moderate|severe",
      "supporting_text": "verbatim excerpt"
    }}
  ],
  "medications": [
    {{
      "name": "medication name",
      "dose": null,
      "frequency": null,
      "route": null
    }}
  ],
  "homebound_status": {{
    "qualifies": true/false,
    "criteria": ["taxing effort to leave home", "requires assistance to leave", etc],
    "supporting_text": "verbatim excerpt"
  }},
  "skilled_need": {{
    "skilled_nursing": true/false,
    "physical_therapy": true/false,
    "occupational_therapy": true/false,
    "speech_therapy": true/false,
    "supporting_evidence": ["teaching insulin injection", "gait training", etc]
  }},
  "vital_signs": {{
    "blood_pressure": null,
    "heart_rate": null,
    "temperature": null,
    "oxygen_saturation": null,
    "weight": null
  }},
  "dates": {{
    "service_date": null,
    "episode_start": null,
    "episode_end": null,
    "physician_order_date": null
  }},
  "provider": {{
    "name": null,
    "credential": null,
    "npi": null
  }}
}}"""

        try:
            client = self._get_anthropic()
            response = await client.messages.create(
                model=settings.ANTHROPIC_MODEL,
                max_tokens=settings.ANTHROPIC_MAX_TOKENS,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )

            content = response.content[0].text.strip()

            # Extract JSON from response
            json_match = re.search(r"\{.*\}", content, re.DOTALL)
            if json_match:
                result = json.loads(json_match.group())
            else:
                result = json.loads(content)

            logger.debug(
                "Claude extracted %d diagnoses, %d procedures, %d supplies",
                len(result.get("diagnoses", [])),
                len(result.get("procedures", [])),
                len(result.get("supplies", [])),
            )
            return result

        except json.JSONDecodeError as e:
            logger.error("Claude returned invalid JSON: %s", e)
            return self._empty_extraction_result()
        except Exception as e:
            logger.error("Claude entity extraction failed: %s", e)
            return self._empty_extraction_result()

    def _merge_extraction_results(
        self,
        spacy_entities: List[ClinicalEntity],
        claude_result: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Merge spaCy and Claude extraction results.
        Claude results take priority; spaCy fills in gaps.

        Args:
            spacy_entities: Entities extracted by spaCy
            claude_result: Structured result from Claude

        Returns:
            Merged extraction result dict
        """
        # Start with Claude result as primary
        merged = claude_result.copy()

        # Supplement diagnoses with any spaCy entities not already covered
        existing_texts = {
            d.get("text", "").lower()
            for d in merged.get("diagnoses", [])
        }

        for entity in spacy_entities:
            if (
                entity.entity_type == "diagnosis"
                and entity.text.lower() not in existing_texts
                and len(entity.text) > 3
            ):
                merged.setdefault("diagnoses", []).append({
                    "text": entity.text,
                    "icd10_hint": None,
                    "confidence": entity.confidence * 0.8,  # Discount spaCy confidence
                    "is_primary": False,
                    "supporting_text": None,
                    "acuity": "unknown",
                    "source": "spacy",
                })

        return merged

    def _empty_extraction_result(self) -> Dict[str, Any]:
        """Return empty extraction result structure."""
        return {
            "diagnoses": [],
            "procedures": [],
            "supplies": [],
            "functional_limitations": [],
            "medications": [],
            "homebound_status": {"qualifies": None, "criteria": [], "supporting_text": None},
            "skilled_need": {
                "skilled_nursing": False,
                "physical_therapy": False,
                "occupational_therapy": False,
                "speech_therapy": False,
                "supporting_evidence": [],
            },
            "vital_signs": {},
            "dates": {},
            "provider": {},
        }
