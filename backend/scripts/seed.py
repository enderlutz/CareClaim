"""
Seed script — creates demo data for local development.

Run from backend/ directory:
    python scripts/seed.py

Or via Docker:
    docker-compose exec backend python scripts/seed.py
"""
import asyncio
import sys
import os

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import date, datetime, timedelta
import uuid

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select

from app.config import settings
from app.models import Agency, Patient, Claim, ClinicalDocument
from app.models.claim import ClaimStatus

# Demo agency UUID matches the DEMO_AGENCY_ID hardcoded in frontend pages
DEMO_AGENCY_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")


async def seed():
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as db:
        # ── Agency ───────────────────────────────────────────────────────────
        existing = await db.execute(select(Agency).where(Agency.id == DEMO_AGENCY_ID))
        if existing.scalar_one_or_none():
            print(f"Agency {DEMO_AGENCY_ID} already exists — skipping agency seed.")
        else:
            agency = Agency(
                id=DEMO_AGENCY_ID,
                name="Sunrise Home Health",
                npi="1234567890",
                tax_id="12-3456789",
                ingestion_mode="file_upload",
                billing_rate=0.05,
                active=True,
                contact_name="Jane Doe",
                contact_email="billing@sunrisehh.example.com",
                contact_phone="555-555-0100",
                ehr_type="alora",
                clearinghouse="waystar",
                address={
                    "line": ["100 Health Blvd"],
                    "city": "Austin",
                    "state": "TX",
                    "postalCode": "78701",
                    "country": "US",
                },
                historical_billing_baseline=850000.0,  # $850K/year before ARIA
            )
            db.add(agency)
            await db.flush()
            print(f"Created demo agency: {agency.name} ({agency.id})")

        # ── Patients ─────────────────────────────────────────────────────────
        patients_data = [
            {
                "first_name": "Mary",
                "last_name": "Johnson",
                "dob": date(1942, 3, 15),
                "mbi": "1EG4TE5MK72",
                "mrn": "MRN-001",
                "gender": "female",
            },
            {
                "first_name": "Robert",
                "last_name": "Smith",
                "dob": date(1938, 11, 4),
                "mbi": "2EG4TE5MK73",
                "mrn": "MRN-002",
                "gender": "male",
            },
            {
                "first_name": "Helen",
                "last_name": "Williams",
                "dob": date(1951, 7, 22),
                "mbi": "3EG4TE5MK74",
                "mrn": "MRN-003",
                "gender": "female",
            },
        ]

        patient_ids = []
        for pd in patients_data:
            existing_p = await db.execute(
                select(Patient).where(
                    Patient.agency_id == DEMO_AGENCY_ID,
                    Patient.mrn == pd["mrn"],
                )
            )
            if existing_p.scalar_one_or_none():
                print(f"Patient {pd['mrn']} already exists — skipping.")
                continue

            patient = Patient(
                agency_id=DEMO_AGENCY_ID,
                insurance_info={
                    "primary": {
                        "payer_id": "00801",
                        "payer_name": "Medicare",
                        "member_id": pd["mbi"],
                        "plan_name": "Medicare Part A",
                    }
                },
                **pd,
            )
            db.add(patient)
            await db.flush()
            patient_ids.append(patient.id)
            print(f"Created patient: {patient.full_name} ({patient.id})")

        # Fetch all patients for this agency to create claims
        all_patients = await db.execute(
            select(Patient).where(Patient.agency_id == DEMO_AGENCY_ID)
        )
        all_patients = all_patients.scalars().all()

        # ── Claims ───────────────────────────────────────────────────────────
        claim_templates = [
            {
                "status": ClaimStatus.PENDING_REVIEW,
                "payer_name": "Medicare",
                "payer_id": "00801",
                "billed_amount": 2847.50,
                "episode_payment_amount": 2450.00,
                "coding_confidence": 0.87,
                "completeness_score": 0.82,
                "denial_risk_score": 0.18,
                "pdgm_hipps_code": "MMHAH",
                "pdgm_clinical_group": "MMTA Cardiac",
                "pdgm_functional_level": "high",
                "pdgm_comorbidity_adj": "high",
                "icd10_codes": [
                    {
                        "code": "I50.9",
                        "description": "Heart failure, unspecified",
                        "confidence": 0.95,
                        "is_primary": True,
                        "supporting_text": "Patient has documented CHF with reduced ejection fraction",
                    },
                    {
                        "code": "I10",
                        "description": "Essential (primary) hypertension",
                        "confidence": 0.91,
                        "is_primary": False,
                        "supporting_text": "Hypertension documented as active problem",
                    },
                    {
                        "code": "E11.9",
                        "description": "Type 2 diabetes mellitus without complications",
                        "confidence": 0.88,
                        "is_primary": False,
                        "supporting_text": "Type 2 DM listed in active problem list",
                    },
                ],
                "cpt_codes": [
                    {
                        "code": "99213",
                        "description": "Office or outpatient visit, established patient, low complexity",
                        "confidence": 0.85,
                        "units": 1,
                        "supporting_text": "Skilled nursing visit for cardiac monitoring",
                    },
                    {
                        "code": "97110",
                        "description": "Therapeutic exercises",
                        "confidence": 0.82,
                        "units": 2,
                        "supporting_text": "PT performed strengthening exercises for functional mobility",
                    },
                ],
                "denial_risk_reasons": [
                    {
                        "reason": "Episode duration within normal range",
                        "severity": "low",
                        "suggested_fix": None,
                    }
                ],
            },
            {
                "status": ClaimStatus.PENDING_REVIEW,
                "payer_name": "Medicare",
                "payer_id": "00801",
                "billed_amount": 1950.00,
                "episode_payment_amount": 1680.00,
                "coding_confidence": 0.72,
                "completeness_score": 0.65,
                "denial_risk_score": 0.52,
                "pdgm_hipps_code": "MRHAH",
                "pdgm_clinical_group": "MMTA Respiratory",
                "pdgm_functional_level": "high",
                "pdgm_comorbidity_adj": "low",
                "icd10_codes": [
                    {
                        "code": "J44.1",
                        "description": "COPD with acute exacerbation",
                        "confidence": 0.78,
                        "is_primary": True,
                        "supporting_text": "COPD exacerbation requiring skilled respiratory therapy",
                    },
                ],
                "cpt_codes": [
                    {
                        "code": "94640",
                        "description": "Pressurized/non-pressurized inhalation treatment",
                        "confidence": 0.74,
                        "units": 3,
                        "supporting_text": "Nebulizer treatments documented per visit note",
                    },
                ],
                "denial_risk_reasons": [
                    {
                        "reason": "Documentation completeness below 0.70 threshold",
                        "severity": "medium",
                        "suggested_fix": "Ensure homebound status is explicitly documented in all visit notes",
                    },
                    {
                        "reason": "Physician order not referenced in notes",
                        "severity": "high",
                        "suggested_fix": "Add reference to Plan of Care / 485 in clinical notes",
                    },
                ],
            },
            {
                "status": ClaimStatus.SUBMITTED,
                "payer_name": "Aetna",
                "payer_id": "60054",
                "billed_amount": 3100.00,
                "episode_payment_amount": 2800.00,
                "coding_confidence": 0.93,
                "completeness_score": 0.91,
                "denial_risk_score": 0.09,
                "pdgm_hipps_code": "MSHAH",
                "pdgm_clinical_group": "Musculoskeletal",
                "pdgm_functional_level": "high",
                "pdgm_comorbidity_adj": "low",
                "icd10_codes": [
                    {
                        "code": "M17.11",
                        "description": "Primary osteoarthritis, right knee",
                        "confidence": 0.96,
                        "is_primary": True,
                        "supporting_text": "Post-TKR home PT following right knee arthroplasty",
                    },
                ],
                "cpt_codes": [
                    {
                        "code": "97110",
                        "description": "Therapeutic exercises",
                        "confidence": 0.94,
                        "units": 4,
                        "supporting_text": "Strengthening and ROM exercises per PT evaluation",
                    },
                    {
                        "code": "97530",
                        "description": "Therapeutic activities",
                        "confidence": 0.90,
                        "units": 2,
                        "supporting_text": "Functional activity training for ADL independence",
                    },
                ],
                "denial_risk_reasons": [],
                "clearinghouse_id": "WS-2026-001234",
                "submitted_at": datetime.utcnow() - timedelta(days=3),
            },
            {
                "status": ClaimStatus.PAID,
                "payer_name": "Medicare",
                "payer_id": "00801",
                "billed_amount": 2600.00,
                "episode_payment_amount": 2350.00,
                "paid_amount": 2200.00,
                "allowed_amount": 2350.00,
                "adjustment_amount": 150.00,
                "coding_confidence": 0.89,
                "completeness_score": 0.88,
                "denial_risk_score": 0.12,
                "pdgm_hipps_code": "CNHAH",
                "pdgm_clinical_group": "Behavioral Health",
                "pdgm_functional_level": "high",
                "pdgm_comorbidity_adj": "low",
                "icd10_codes": [
                    {
                        "code": "F32.1",
                        "description": "Major depressive disorder, single episode, moderate",
                        "confidence": 0.91,
                        "is_primary": True,
                        "supporting_text": "MDD diagnosed and requiring skilled psychiatric nursing",
                    },
                ],
                "cpt_codes": [],
                "denial_risk_reasons": [],
                "clearinghouse_id": "WS-2026-001100",
                "submitted_at": datetime.utcnow() - timedelta(days=30),
                "payer_response": {
                    "payer_name": "Medicare",
                    "check_number": "MC20260115",
                    "check_date": "2026-01-25",
                    "paid_amount": 2200.00,
                    "adjustment_codes": [
                        {"code": "CO-45", "amount": 150.00, "description": "Charge exceeds fee schedule"}
                    ],
                },
            },
        ]

        # Distribute claims across patients
        for i, ct in enumerate(claim_templates):
            patient = all_patients[i % len(all_patients)] if all_patients else None
            if not patient:
                print("No patients available — skipping claim seed.")
                break

            # Check if claim already exists for this patient+status
            existing_claim = await db.execute(
                select(Claim).where(
                    Claim.patient_id == patient.id,
                    Claim.status == ct["status"],
                )
            )
            if existing_claim.scalar_one_or_none():
                print(f"Claim [{ct['status']}] for patient {patient.id} already exists — skipping.")
                continue

            episode_start = datetime.utcnow() - timedelta(days=45)
            episode_end = episode_start + timedelta(days=30)

            claim_data = {k: v for k, v in ct.items()}
            claim = Claim(
                agency_id=DEMO_AGENCY_ID,
                patient_id=patient.id,
                episode_start_date=episode_start,
                episode_end_date=episode_end,
                billing_period_start=episode_start,
                billing_period_end=episode_end,
                claim_type="837P",
                **claim_data,
            )
            db.add(claim)
            await db.flush()
            print(f"Created claim [{claim.status}] ${claim.billed_amount:,.2f} for {patient.full_name} ({claim.id})")

        await db.commit()
        print("\nSeed complete.")
        print(f"  Agency: http://localhost:8000/api/v1/agencies/{DEMO_AGENCY_ID}")
        print(f"  Docs:   http://localhost:8000/docs")


if __name__ == "__main__":
    asyncio.run(seed())
