"""
Appeals automation service.
Uses Claude claude-sonnet-4-6 to draft professional, evidence-based appeal letters
for denied home health claims.
"""
import json
import logging
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from app.config import settings
from app.services.bedrock_client import get_ai_client

logger = logging.getLogger(__name__)


class AppealService:
    """
    Automated appeal letter generation and submission for denied claims.
    Leverages Claude AI to craft clinically accurate, persuasive appeal letters
    tailored to specific denial reasons and payer requirements.
    """

    # Common denial reason code descriptions for context
    DENIAL_REASON_MAP = {
        "CO-50": "Medical necessity not established",
        "CO-97": "Service/procedure not separately reimbursable",
        "PR-96": "Non-covered charge",
        "N30": "Claim not found in system",
        "N517": "Prior authorization required",
        "CO-4": "Procedure code inconsistent with modifier",
        "CO-22": "Services may be covered by another payer",
        "CO-167": "Diagnosis is not covered",
        "B7": "Provider was not certified/eligible on service date",
        "CO-19": "Claim denied — other primary insurance required",
    }

    def __init__(self):
        """Initialize appeals service."""

    def _get_client(self):
        """Return the configured AI client (Bedrock or direct Anthropic)."""
        return get_ai_client()

    async def generate_appeal_letter(
        self,
        claim: Any,
        denial_reason: str,
        denial_code: Optional[str] = None,
        additional_context: Optional[str] = None,
    ) -> str:
        """
        Generate a comprehensive appeal letter for a denied claim.

        The letter includes:
        - Clinical justification citing documented diagnoses and functional status
        - References to CMS Medicare Benefit Policy Manual chapters
        - Patient-specific clinical evidence from coding data
        - Specific response to the denial reason

        Args:
            claim: Denied Claim model instance
            denial_reason: Human-readable denial reason text
            denial_code: Payer denial reason code (e.g., CO-50)
            additional_context: Any additional context for the appeal

        Returns:
            Formatted appeal letter text (ready to print/send)
        """
        # Build clinical summary from claim data
        clinical_summary = self._build_clinical_summary(claim)
        denial_description = self.DENIAL_REASON_MAP.get(denial_code or "", denial_reason)

        system_prompt = """You are a healthcare appeals specialist writing on behalf of a home health agency.
Write professional, evidence-based appeal letters for Medicare and commercial insurance denials.

Your letters:
- Reference specific CMS policy citations (Medicare Benefit Policy Manual chapters)
- Cite the patient's clinical documentation and specific diagnoses
- Use formal business letter format
- Are persuasive but factually grounded
- Address the specific denial reason directly
- Include a clear request for reversal and payment"""

        today = datetime.utcnow().strftime("%B %d, %Y")

        user_prompt = f"""Write a formal appeal letter for this denied home health claim:

CLAIM DETAILS:
- Patient: {clinical_summary.get('patient_name', 'Patient')}
- Service Dates: {clinical_summary.get('service_dates', 'See attached')}
- Payer: {claim.payer_name or 'Insurance Provider'}
- Claim Amount: ${claim.billed_amount or 0:,.2f}
- Clearinghouse ID: {claim.clearinghouse_id or 'N/A'}

DENIAL REASON:
Code: {denial_code or 'N/A'}
Reason: {denial_description}

CLINICAL DIAGNOSES DOCUMENTED:
{json.dumps([c.get('code', '') + ' - ' + c.get('description', '') for c in (claim.icd10_codes or [])[:8]], indent=2)}

SERVICES RENDERED (CPT):
{json.dumps([c.get('code', '') + ' - ' + c.get('description', '') for c in (claim.cpt_codes or [])[:6]], indent=2)}

PDGM HIPPS CODE: {claim.pdgm_hipps_code or 'N/A'}
EPISODE PAYMENT AMOUNT: ${claim.episode_payment_amount or 0:,.2f}

ADDITIONAL CLINICAL CONTEXT:
{additional_context or 'See attached clinical documentation'}

Write the complete appeal letter dated {today}. Include:
1. Formal business letter header with [Agency Name] and [Agency NPI] placeholders
2. Reference to specific Medicare Benefit Policy Manual citations relevant to this denial
3. Clinical arguments addressing each denial reason
4. Summary of documented skilled nursing/therapy needs
5. Homebound status documentation summary
6. Formal request for reconsideration and payment
7. Attestation signature block

Format as a complete, printable business letter."""

        try:
            client = self._get_client()
            response = await client.messages.create(
                model=settings.ANTHROPIC_MODEL,
                max_tokens=4096,
                system=system_prompt,
                messages=[{"role": "user", "content": user_prompt}],
            )

            letter = response.content[0].text.strip()
            logger.info(
                "Appeal letter generated for claim %s (%d chars)",
                str(claim.id),
                len(letter),
            )
            return letter

        except Exception as e:
            logger.error("Appeal letter generation failed for claim %s: %s", str(claim.id), e)
            # Return a basic template as fallback
            return self._generate_fallback_letter(claim, denial_reason, today)

    def _build_clinical_summary(self, claim: Any) -> Dict[str, Any]:
        """
        Build a clinical summary dict from claim data.

        Args:
            claim: Claim model instance

        Returns:
            Dict with key clinical facts for the appeal letter
        """
        service_dates = "Service dates not specified"
        if claim.episode_start_date and claim.episode_end_date:
            service_dates = (
                f"{claim.episode_start_date.strftime('%m/%d/%Y')} - "
                f"{claim.episode_end_date.strftime('%m/%d/%Y')}"
            )
        elif claim.episode_start_date:
            service_dates = claim.episode_start_date.strftime("%m/%d/%Y")

        primary_dx = None
        if claim.icd10_codes:
            primary_dx = next(
                (c for c in claim.icd10_codes if c.get("is_primary")),
                claim.icd10_codes[0] if claim.icd10_codes else None,
            )

        return {
            "patient_name": "Patient",  # Anonymized — pulled from patient record in full impl
            "service_dates": service_dates,
            "primary_diagnosis": primary_dx,
            "total_diagnoses": len(claim.icd10_codes or []),
            "total_procedures": len(claim.cpt_codes or []),
            "billed_amount": claim.billed_amount,
        }

    async def submit_appeal(self, claim_id: str, letter: str) -> Dict[str, Any]:
        """
        Persist the appeal letter to S3 (or local storage) and return a tracking reference.

        Waystar appeals portal API integration is not yet available — appeals must be manually
        submitted via the payer's online portal or mailed. This method saves the letter so it
        is retrievable and trackable, and returns a clear status indicating manual action needed.

        Args:
            claim_id: ARIA claim UUID string
            letter: Generated appeal letter text

        Returns:
            Dict with letter location, reference, and manual_submission_required flag
        """
        import os
        submission_ref = f"APP-{claim_id[:8].upper()}-{datetime.utcnow().strftime('%Y%m%d%H%M')}"
        letter_key: Optional[str] = None

        # Attempt S3 upload
        try:
            from app.config import settings
            if settings.AWS_ACCESS_KEY_ID and settings.AWS_SECRET_ACCESS_KEY and settings.S3_BUCKET:
                import boto3
                s3_key = f"appeals/{claim_id}/{submission_ref}.txt"
                s3 = boto3.client(
                    "s3",
                    region_name=settings.AWS_REGION,
                    aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                    aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                )
                s3.put_object(
                    Bucket=settings.S3_BUCKET,
                    Key=s3_key,
                    Body=letter.encode("utf-8"),
                    ContentType="text/plain",
                )
                letter_key = f"s3://{settings.S3_BUCKET}/{s3_key}"
                logger.info("Appeal letter saved to S3: %s", letter_key)
        except Exception as e:
            logger.warning(
                "S3 upload failed for appeal %s: %s — falling back to local storage",
                claim_id, e,
            )

        # Local filesystem fallback (development or if S3 unavailable)
        if not letter_key:
            os.makedirs("uploads/appeals", exist_ok=True)
            local_path = f"uploads/appeals/{submission_ref}.txt"
            with open(local_path, "w", encoding="utf-8") as f:
                f.write(letter)
            letter_key = local_path
            logger.info("Appeal letter saved locally: %s", local_path)

        logger.info(
            "Appeal for claim %s ready for manual submission (ref=%s, location=%s)",
            claim_id, submission_ref, letter_key,
        )

        return {
            "appeal_reference": submission_ref,
            "claim_id": claim_id,
            "submitted_at": datetime.utcnow().isoformat(),
            "status": "pending_manual_submission",
            "letter_key": letter_key,
            "manual_submission_required": True,
            "note": (
                "Appeal letter generated and saved. Submit manually via the payer's online "
                "portal, secure fax, or mail. Waystar appeals API integration is pending."
            ),
            "expected_response_days": 30,
        }

    def _generate_fallback_letter(
        self, claim: Any, denial_reason: str, date_str: str
    ) -> str:
        """
        Generate a basic fallback appeal letter when Claude API is unavailable.

        Args:
            claim: Claim model instance
            denial_reason: Denial reason text
            date_str: Formatted date string

        Returns:
            Basic appeal letter template
        """
        diagnoses = ", ".join(
            c.get("code", "") for c in (claim.icd10_codes or [])[:5]
        )

        return f"""[AGENCY NAME]
[AGENCY ADDRESS]
[AGENCY NPI]

{date_str}

Appeals Department
{claim.payer_name or 'Insurance Carrier'}
RE: APPEAL OF DENIED CLAIM
Claim Reference: {claim.clearinghouse_id or str(claim.id)}
Patient: [PATIENT NAME]
Service Dates: {claim.episode_start_date.strftime('%m/%d/%Y') if claim.episode_start_date else 'N/A'} - {claim.episode_end_date.strftime('%m/%d/%Y') if claim.episode_end_date else 'N/A'}

Dear Appeals Department,

We are writing to formally appeal the denial of the above-referenced claim for home health services.

DENIAL REASON: {denial_reason}

CLINICAL JUSTIFICATION:
The patient required medically necessary home health services as documented in the attached clinical records.
The treating physician certified the patient's eligibility and skilled service needs on the Plan of Care.

Documented Diagnoses: {diagnoses}
Billed Amount: ${claim.billed_amount or 0:,.2f}

We respectfully request reconsideration and prompt payment of this claim.

Please contact us with any questions.

Sincerely,
[AUTHORIZED REPRESENTATIVE NAME]
[TITLE]
[AGENCY NAME]
[CONTACT INFORMATION]"""
