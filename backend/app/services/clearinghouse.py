"""
Waystar clearinghouse API client for 837 claim submission and 835 ERA processing.
"""
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class RemittanceAdjustment:
    """A single adjustment/denial from an 835 ERA."""
    adjustment_group_code: str  # CO, PR, OA, PI
    reason_code: str
    amount: float
    description: str = ""


@dataclass
class RemittanceRecord:
    """Parsed remittance record from an 835 ERA file."""
    claim_id: Optional[str] = None
    patient_control_number: str = ""
    payer_claim_control_number: str = ""
    service_from_date: Optional[str] = None
    service_to_date: Optional[str] = None
    patient_name: str = ""
    billed_amount: float = 0.0
    allowed_amount: float = 0.0
    paid_amount: float = 0.0
    patient_responsibility: float = 0.0
    adjustments: List[RemittanceAdjustment] = field(default_factory=list)
    claim_status: str = ""  # paid | denied | partial | adjusted
    check_number: str = ""
    check_date: Optional[str] = None


class WaystarClient:
    """
    Waystar/ZirMed clearinghouse API client.
    Handles claim submission (837), status checking, and ERA/835 processing.
    """

    def __init__(self):
        """Initialize Waystar client with configured credentials."""
        self.api_key = settings.WAYSTAR_API_KEY
        self.base_url = settings.WAYSTAR_BASE_URL.rstrip("/")
        self.submitter_id = settings.WAYSTAR_SUBMITTER_ID
        self.username = settings.WAYSTAR_USERNAME
        self.password = settings.WAYSTAR_PASSWORD
        self._session_token: Optional[str] = None

    async def _authenticate(self) -> str:
        """
        Authenticate with Waystar API and return session token.

        Returns:
            Session token string

        Raises:
            httpx.HTTPStatusError: If authentication fails
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{self.base_url}/auth/token",
                json={
                    "username": self.username,
                    "password": self.password,
                    "submitterId": self.submitter_id,
                },
                headers={"X-Api-Key": self.api_key},
            )
            response.raise_for_status()
            self._session_token = response.json()["access_token"]
            return self._session_token

    async def _get_headers(self) -> Dict[str, str]:
        """Get authenticated headers for API requests."""
        if not self._session_token:
            await self._authenticate()
        return {
            "Authorization": f"Bearer {self._session_token}",
            "X-Api-Key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
    )
    async def submit_claim(self, claim: Any) -> str:
        """
        Submit an approved claim to Waystar clearinghouse.
        Generates 837P/837I EDI and transmits to payer.

        Args:
            claim: Claim SQLAlchemy model instance with all codes assigned

        Returns:
            Waystar submission ID (track with check_status)

        Raises:
            ValueError: If claim is missing required fields
            httpx.HTTPStatusError: If Waystar API returns error
        """
        if not claim.icd10_codes:
            raise ValueError("Cannot submit claim without ICD-10 codes")

        # Build 837 EDI payload
        payload = self._build_837_payload(claim)

        headers = await self._get_headers()

        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                f"{self.base_url}/claims/submit",
                json=payload,
                headers=headers,
            )
            response.raise_for_status()
            result = response.json()

        submission_id = result.get("submissionId") or result.get("claimId")
        logger.info(
            "Claim %s submitted to Waystar, submission_id=%s",
            str(claim.id),
            submission_id,
        )
        return submission_id

    async def check_status(self, submission_id: str) -> Dict[str, Any]:
        """
        Check the status of a previously submitted claim.

        Args:
            submission_id: Waystar submission ID returned from submit_claim

        Returns:
            Dict with status, payer_status, acknowledgment_date, etc.
        """
        headers = await self._get_headers()

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                f"{self.base_url}/claims/{submission_id}/status",
                headers=headers,
            )
            response.raise_for_status()
            status_data = response.json()

        logger.debug("Status for submission %s: %s", submission_id, status_data.get("status"))
        return status_data

    async def parse_era(self, era_content: bytes) -> List[RemittanceRecord]:
        """
        Parse an 835 EDI Electronic Remittance Advice file.
        Extracts payment details, adjustment codes, and denial reasons
        for each claim in the ERA.

        Args:
            era_content: Raw 835 EDI file bytes

        Returns:
            List of RemittanceRecord objects
        """
        era_text = era_content.decode("utf-8", errors="replace")
        return self._parse_835_segments(era_text)

    def _parse_835_segments(self, era_text: str) -> List[RemittanceRecord]:
        """
        Parse 835 EDI X12 segments.
        Handles the standard CLP/SVC/CAS segment structure.

        Args:
            era_text: Raw 835 EDI text content

        Returns:
            List of parsed RemittanceRecord objects
        """
        records = []
        segments = era_text.split("~")
        current_record: Optional[RemittanceRecord] = None

        # Financial meta (from BPR segment)
        check_number = ""
        check_date = ""

        for segment in segments:
            segment = segment.strip()
            if not segment:
                continue

            parts = segment.split("*")
            segment_id = parts[0]

            if segment_id == "BPR" and len(parts) > 16:
                # Business Payment and Remittance Advice
                check_number = parts[9] if len(parts) > 9 else ""
                check_date = parts[16] if len(parts) > 16 else ""

            elif segment_id == "CLP" and len(parts) > 7:
                # Claim Level Payment segment
                if current_record:
                    records.append(current_record)

                status_code = parts[2] if len(parts) > 2 else "1"
                status_map = {"1": "paid", "2": "denied", "3": "adjusted", "4": "denied"}

                current_record = RemittanceRecord(
                    patient_control_number=parts[1] if len(parts) > 1 else "",
                    claim_status=status_map.get(status_code, "unknown"),
                    billed_amount=float(parts[3]) if len(parts) > 3 and parts[3] else 0.0,
                    paid_amount=float(parts[4]) if len(parts) > 4 and parts[4] else 0.0,
                    patient_responsibility=float(parts[5]) if len(parts) > 5 and parts[5] else 0.0,
                    payer_claim_control_number=parts[7] if len(parts) > 7 else "",
                    check_number=check_number,
                    check_date=check_date,
                )

            elif segment_id == "CAS" and current_record and len(parts) > 3:
                # Claim Adjustment segment — denial/adjustment reason codes
                i = 1
                while i + 2 < len(parts):
                    group_code = parts[i]
                    reason_code = parts[i + 1] if i + 1 < len(parts) else ""
                    amount_str = parts[i + 2] if i + 2 < len(parts) else "0"
                    try:
                        amount = float(amount_str)
                    except (ValueError, TypeError):
                        amount = 0.0

                    if reason_code:
                        current_record.adjustments.append(
                            RemittanceAdjustment(
                                adjustment_group_code=group_code,
                                reason_code=reason_code,
                                amount=amount,
                                description=self._get_adjustment_description(group_code, reason_code),
                            )
                        )
                    i += 3

            elif segment_id == "NM1" and current_record and len(parts) > 4:
                # Name segment
                entity_id = parts[1]
                if entity_id == "QC":  # Patient
                    last = parts[3] if len(parts) > 3 else ""
                    first = parts[4] if len(parts) > 4 else ""
                    current_record.patient_name = f"{last}, {first}".strip(", ")

        # Append last record
        if current_record:
            records.append(current_record)

        logger.info("Parsed %d remittance records from 835 ERA", len(records))
        return records

    def _build_837_payload(self, claim: Any) -> Dict[str, Any]:
        """
        Build Waystar API payload for 837 claim submission.
        Maps claim model fields to Waystar's API format.

        Args:
            claim: Claim model instance

        Returns:
            Dict ready for Waystar API submission
        """
        icd10_codes = claim.icd10_codes or []
        cpt_codes = claim.cpt_codes or []
        hcpcs_codes = claim.hcpcs_codes or []

        diagnosis_codes = [c["code"] for c in icd10_codes if c.get("code")]
        primary_dx = next(
            (c["code"] for c in icd10_codes if c.get("is_primary")),
            diagnosis_codes[0] if diagnosis_codes else None,
        )

        service_lines = []
        for cpt in cpt_codes:
            service_lines.append({
                "procedureCode": cpt.get("code"),
                "diagnosisPointers": ["A"],  # Points to primary diagnosis
                "chargeAmount": cpt.get("charge_amount", 0),
                "units": cpt.get("units", 1),
                "modifier": cpt.get("modifier"),
                "serviceDate": (
                    claim.episode_start_date.strftime("%Y%m%d")
                    if claim.episode_start_date else None
                ),
            })

        for hcpcs in hcpcs_codes:
            service_lines.append({
                "procedureCode": hcpcs.get("code"),
                "diagnosisPointers": ["A"],
                "chargeAmount": hcpcs.get("charge_amount", 0),
                "units": hcpcs.get("quantity", 1),
                "serviceDate": (
                    claim.episode_start_date.strftime("%Y%m%d")
                    if claim.episode_start_date else None
                ),
            })

        # Patient demographics — populated from claim.patient relationship (requires selectinload)
        patient = getattr(claim, "patient", None)
        patient_payload: Dict[str, Any] = {}
        if patient:
            # Resolve member ID: prefer MBI (Medicare), fall back to insurance_info primary member_id
            member_id = patient.mbi
            if not member_id and patient.insurance_info:
                primary_ins = patient.insurance_info.get("primary", {})
                member_id = primary_ins.get("member_id")

            addr = patient.address or {}
            addr_lines = addr.get("line", [])
            patient_payload = {
                "firstName": patient.first_name,
                "lastName": patient.last_name,
                "dateOfBirth": (
                    patient.dob.strftime("%Y%m%d") if patient.dob else None
                ),
                "gender": (patient.gender or "U")[0].upper(),  # M/F/U
                "memberId": member_id,
                "address": {
                    "line1": addr_lines[0] if addr_lines else None,
                    "line2": addr_lines[1] if len(addr_lines) > 1 else None,
                    "city": addr.get("city"),
                    "state": addr.get("state"),
                    "zip": addr.get("postalCode"),
                },
            }

        return {
            "claimType": claim.claim_type or "837P",
            "submitterId": self.submitter_id,
            "claimId": str(claim.id),
            "patientControlNumber": str(claim.id)[:20],
            "payerId": claim.payer_id,
            "patient": patient_payload,
            "serviceLines": service_lines,
            "diagnosisCodes": {
                "principalDiagnosis": primary_dx,
                "additionalDiagnoses": [c for c in diagnosis_codes if c != primary_dx],
            },
            "hippsCode": claim.pdgm_hipps_code,
            "billingPeriod": {
                "from": (
                    claim.episode_start_date.strftime("%Y%m%d")
                    if claim.episode_start_date else None
                ),
                "to": (
                    claim.episode_end_date.strftime("%Y%m%d")
                    if claim.episode_end_date else None
                ),
            },
            "billedAmount": claim.billed_amount,
        }

    def _get_adjustment_description(self, group_code: str, reason_code: str) -> str:
        """Map CAS group/reason codes to human-readable descriptions."""
        GROUP_DESCRIPTIONS = {
            "CO": "Contractual Obligation",
            "PR": "Patient Responsibility",
            "OA": "Other Adjustment",
            "PI": "Payer Initiated Reduction",
        }
        REASON_DESCRIPTIONS = {
            "45": "Charge exceeds fee schedule/maximum allowable",
            "50": "These are non-covered services",
            "96": "Non-covered charge(s)",
            "97": "Payment included in allowance for another service",
            "4": "The procedure code is inconsistent with the modifier",
            "11": "The diagnosis is inconsistent with the procedure",
            "22": "This care may be covered by another payer",
        }
        group_desc = GROUP_DESCRIPTIONS.get(group_code, group_code)
        reason_desc = REASON_DESCRIPTIONS.get(reason_code, f"Reason {reason_code}")
        return f"{group_desc}: {reason_desc}"
