# ARIA — Autonomous Revenue Intelligence Agent
## Claude Development Guide

---

## Project Overview

ARIA is an AI-native Revenue Cycle Management (RCM) platform for home health agencies. It autonomously reads clinical documentation, assigns ICD-10/CPT/HCPCS billing codes, submits claims to clearinghouses, and manages the full revenue cycle — replacing third-party billing agencies that charge 5–10% of collections.

**Company:** CareClaim
**Target Market:** Medicare-certified home health agencies
**Business Model:** 5% of collections (vs. 5–10% for human billing agencies)
**Core Value Prop:** +6–10% more revenue captured, <5% denial rate, >90% autonomous coding rate

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11 / FastAPI (async) |
| AI/LLM | Claude `claude-sonnet-4-6` via Anthropic SDK |
| NLP | spaCy + MedSpaCy |
| Database | PostgreSQL 16 + pgvector |
| Queue | Celery + Redis |
| Frontend | Next.js 14 App Router + TypeScript + Tailwind CSS |
| Auth | Auth0 with SMART on FHIR scopes |
| FHIR | HAPI FHIR Client (Python) — SMART on FHIR R4 |
| Clearinghouse | Waystar API + Change Healthcare API |
| Infrastructure | AWS (ECS, RDS, ElastiCache, S3, SES) |
| Monitoring | Datadog + PagerDuty |

---

## Repository Structure

```
/
├── backend/
│   ├── app/
│   │   ├── api/v1/endpoints/
│   │   │   ├── claims.py          # Claims CRUD, verify queue, approve/reject
│   │   │   ├── analytics.py       # Dashboard metrics, revenue lift, denial rates
│   │   │   ├── ingestion.py       # File upload + FHIR pull trigger
│   │   │   ├── agencies.py        # Agency management CRUD
│   │   │   └── appeals.py         # Appeal generation + submission
│   │   ├── core/
│   │   │   ├── database.py        # AsyncSession factory, pgvector init
│   │   │   ├── security.py        # Auth0 JWT validation, Roles enum
│   │   │   └── dependencies.py    # FastAPI DI: get_db, get_user_context, require_role
│   │   ├── models/
│   │   │   ├── agency.py          # Agency (NPI, FHIR URL, ingestion_mode, payer_config)
│   │   │   ├── patient.py         # Patient (demographics, MBI, insurance)
│   │   │   ├── claim.py           # Claim lifecycle, codes, risk scores, financials
│   │   │   ├── document.py        # ClinicalDocument (visit notes, OASIS, 485)
│   │   │   └── upload.py          # FileUpload (S3 key, status, processing stats)
│   │   ├── schemas/               # Pydantic request/response models
│   │   ├── services/
│   │   │   ├── nlp_engine.py      # spaCy + Claude entity extraction
│   │   │   ├── coding_engine.py   # ICD-10/CPT/HCPCS + PDGM + CCI validation
│   │   │   ├── denial_predictor.py # AI denial risk scoring (0.0–1.0)
│   │   │   ├── appeals.py         # Claude appeal letter generation
│   │   │   ├── clearinghouse.py   # Waystar 837 submit + 835 ERA parse
│   │   │   ├── file_processor.py  # CSV/Excel/PDF ingestion (Alora)
│   │   │   └── fhir_client.py     # SMART on FHIR R4 client
│   │   ├── workers/
│   │   │   ├── celery_app.py      # Celery broker/backend config
│   │   │   ├── ingestion_worker.py # FHIR pull + file upload + coding pipeline
│   │   │   └── submission_worker.py # submit_approved_claim + check_claim_statuses + process_eras
│   │   ├── config.py              # Pydantic Settings (all env vars + feature flags)
│   │   └── main.py                # FastAPI app, middleware, lifespan, routers
│   ├── alembic/                   # DB migrations (⚠️ EMPTY — needs initial migration)
│   └── tests/
│       ├── test_coding_engine.py
│       └── test_claims.py
├── frontend/
│   └── src/
│       ├── app/
│       │   ├── (dashboard)/       # Auth-protected routes
│       │   │   ├── page.tsx       # Main dashboard
│       │   │   ├── verification/  # Human verification queue
│       │   │   ├── claims/        # Claims list
│       │   │   ├── analytics/     # Analytics/reporting
│       │   │   └── upload/        # Alora file upload
│       │   └── api/auth/          # Auth0 Next.js handlers
│       ├── components/
│       │   ├── ui/                # Card, Badge, Button
│       │   ├── dashboard/         # MetricsGrid, RevenueLiftChart
│       │   └── verification/      # ClaimCard (core reviewer UI)
│       └── lib/api.ts             # Typed API client (all endpoints)
├── docker-compose.yml
└── .env.example
```

---

## Claim Lifecycle

```
EMR/Upload → NLP Extract → Claude Code → PDGM Group → Denial Score
    ↓
PENDING_REVIEW (Human Verification Queue)
    ↓
APPROVED → [Celery] submit_approved_claim → Waystar 837
    ↓
SUBMITTED → [Celery Beat] check_claim_statuses → ACKNOWLEDGED
    ↓
[Celery Beat] process_eras (835 ERA) → PAID | DENIED | PARTIAL_PAID
    ↓
DENIED → [Claude] generate_appeal_letter → APPEALING → APPEAL_APPROVED
```

**Non-negotiable rule:** No claim is ever submitted without explicit human reviewer approval (FR-050). This is hard-coded into the `approve_claim` endpoint and `submit_approved_claim` worker.

---

## Development Roadmap

---

### ✅ PHASE 0 — Foundation (COMPLETE)

**Goal:** Core infrastructure, data pipeline, HIPAA-ready architecture

#### Infrastructure & Configuration
- [x] Docker Compose stack — PostgreSQL, Redis, FastAPI, Celery, Next.js
- [x] Pydantic Settings config (`config.py`) — all env vars typed and documented
- [x] Feature flags — `ENABLE_AUTO_SUBMISSION`, `ENABLE_AUTO_APPEALS`, `MIN_CONFIDENCE_AUTO_APPROVE`, `DENIAL_RISK_THRESHOLD`
- [x] Structured logging via `structlog` (JSON in prod, console in dev)
- [x] FastAPI lifespan manager (DB init on startup, cleanup on shutdown)
- [x] CORS, GZip middleware, request timing headers
- [x] Global exception handlers (ValueError → 422, generic → 500)
- [x] `/health` endpoint for load balancers

#### Database & ORM
- [x] AsyncSession factory with `asyncpg` driver
- [x] pgvector extension initialization on startup
- [x] SQLAlchemy models: `Agency`, `Patient`, `Claim`, `ClinicalDocument`, `FileUpload`
- [x] `Claim` model — full lifecycle with JSONB code arrays, PDGM fields, denial risk, ERA data, financials
- [x] `Agency` model — NPI, FHIR URL, `ingestion_mode` (fhir | file_upload), `ehr_type`, payer config

#### Authentication & Authorization
- [x] Auth0 JWT validation (RS256)
- [x] Role-based access control — `ADMIN`, `CODER`, `REVIEWER`, `BILLING` roles
- [x] `require_role()` FastAPI dependency
- [x] Agency-scoped data access — non-admin users automatically scoped to their agency
- [x] `get_user_context()` dependency for all protected routes

#### Celery Workers
- [x] Celery app configured with Redis broker and result backend
- [x] `run_async()` helper for running async coroutines inside sync Celery tasks

---

### ✅ PHASE 1 — MVP (COMPLETE — ~85%)

**Goal:** End-to-end working claim pipeline from upload to submission

#### Data Ingestion

**FHIR Integration (`fhir_client.py`):**
- [x] SMART on FHIR R4 OAuth2 client credentials grant with token caching
- [x] Paginated FHIR Bundle fetching (follows `next` links automatically)
- [x] `pull_patients()` — fetches Patient resources with `_lastUpdated` delta support
- [x] `pull_encounters()` — filtered to home health (class: HH)
- [x] `pull_documents()` — DocumentReferences (clinical notes, OASIS, orders)
- [x] `pull_conditions()` — active diagnoses
- [x] `pull_procedures()` — clinical procedures
- [x] `extract_patient_data()` — normalizes FHIR Patient to internal schema (name, MBI, MRN, DOB, address)

**File Upload (Alora / Non-FHIR) (`file_processor.py`):**
- [x] CSV processing with UTF-8 / Latin-1 fallback encoding
- [x] Excel processing with auto-detect sheet (looks for "visit", "service", "data" sheets)
- [x] PDF processing with `pdfplumber` (extracts text + attempts to regex-extract patient name/date)
- [x] Alora column auto-detection — maps 50+ column name variants to internal fields
- [x] Visit record normalization — patient demographics, visit type, provider, diagnosis codes, notes
- [x] Multi-format date parsing (MM/DD/YYYY, YYYY-MM-DD, MM-DD-YYYY, MM/DD/YY)

**Ingestion API (`ingestion.py`):**
- [x] `POST /ingest/upload` — multipart file upload (50MB limit, validates extension)
- [x] MD5 checksum deduplication on S3 key
- [x] S3 upload with local dev fallback
- [x] Creates `FileUpload` record + triggers `process_file_upload` Celery task
- [x] `POST /ingest/fhir/{agency_id}` — triggers `process_fhir_pull` Celery task
- [x] `GET /ingest/status/{agency_id}` — returns recent uploads with processing status

**Celery Ingestion Workers (`ingestion_worker.py`):**
- [x] `process_fhir_pull` — fetches patients + documents, creates/updates DB records
- [x] `process_file_upload` — S3 download → FileProcessor → creates Patient + ClinicalDocument records → queues `run_coding_pipeline`
- [x] `run_coding_pipeline` — NLP → coding → PDGM → denial score → creates/updates Claim → moves to `PENDING_REVIEW`
- [x] Celery retry logic with exponential backoff on all tasks
- [x] Rate limiting on coding pipeline (`10/m`) to manage Claude API costs

#### AI Pipeline

**Clinical NLP (`nlp_engine.py`):**
- [x] spaCy `en_core_web_sm` with lazy loading + blank English fallback
- [x] Document segmentation into named sections (assessment, plan, procedures, homebound status, etc.)
- [x] spaCy NER for initial entity extraction (diseases, medications, anatomy, procedures)
- [x] Claude entity extraction — structured JSON with diagnoses, procedures, supplies, functional limitations, medications, homebound status, skilled need, vital signs, dates, provider
- [x] Confidence scores on all extracted entities
- [x] Supporting text excerpts for every entity (verbatim quotes from clinical note)
- [x] spaCy + Claude result merging (Claude results take priority)

**Medical Coding (`coding_engine.py`):**
- [x] Claude ICD-10-CM code assignment — primary + secondary diagnoses, comorbidities
- [x] ICD-10 sequencing per HH PPS Official Guidelines
- [x] Claude CPT code assignment — all billable clinical interventions with units and modifiers
- [x] Claude HCPCS Level II assignment — supplies, equipment, non-physician services
- [x] PDGM clinical group mapping from primary ICD-10 prefix (12 groups: MM, ME, MG, MI, MN, MR, MO, MS, NR, WN, BH, CN)
- [x] PDGM comorbidity adjustment — checks for DM (E10/E11), CHF (I50), CKD (N18), COPD (J44), Depression (F32/F33)
- [x] PDGM HIPPS code generation (5-character: clinical+functional+comorbidity+admission)
- [x] Estimated episode payment amounts (CY2024 national rates by clinical group)
- [x] CCI edit validation — checks mutually exclusive CPT pairs + duplicate codes
- [x] Confidence scores on every code assignment
- [x] Overall coding confidence (weighted: ICD-10 codes weighted 1.5x)
- [x] Documentation completeness score (0.0–1.0 based on diagnosis/procedure/homebound/skilled coverage)

**Denial Prediction (`denial_predictor.py`):**
- [x] Rule-based checks (fast, no API): missing ICD-10, no primary diagnosis, low confidence, low completeness, missing CPT, episode >60 days, missing PDGM HIPPS for Medicare
- [x] Claude AI analysis for complex payer-specific patterns
- [x] Risk levels: `low` (<0.25) / `medium` (0.25–0.5) / `high` (0.5–0.75) / `critical` (>0.75)
- [x] Per-risk `suggested_fix` for actionable remediation
- [x] Submission recommendations: `submit` / `fix_first` / `hold`
- [x] Severity-weighted scoring (critical: 0.40, high: 0.20, medium: 0.10, low: 0.05)

**Appeals (`appeals.py`, `appeals.py` endpoint):**
- [x] Claude-drafted professional appeal letters with CMS citation references
- [x] Denial reason code to human-readable description mapping (CO-50, CO-97, N517, etc.)
- [x] Clinical evidence extraction from claim codes for letter body
- [x] Fallback letter template when Claude API is unavailable
- [x] `POST /appeals/{claim_id}` — generates letter, optionally auto-submits
- [x] `auto_submit` flag moves claim to `APPEALING` status on submission
- [x] `GET /appeals/` — lists claims in APPEALING/APPEAL_APPROVED status

#### Claims Management

**Claims API (`claims.py`):**
- [x] `GET /claims/` — paginated list with filters (agency, status, payer)
- [x] `GET /claims/queue` — verification queue sorted by denial risk score (highest first)
- [x] Queue enrichment — parses JSONB codes into typed Pydantic models, computes risk level, builds document excerpts
- [x] Claim priority calculation (urgent / high / normal based on risk + payment amount)
- [x] `GET /claims/{id}` — single claim detail
- [x] `PATCH /claims/{id}/approve` — applies reviewer code edits, marks APPROVED, triggers `submit_approved_claim` if `ENABLE_AUTO_SUBMISSION=true`
- [x] `PATCH /claims/{id}/reject` — returns to DRAFT with rejection reason
- [x] `PATCH /claims/{id}` — general-purpose admin/coder edit

**Clearinghouse (`clearinghouse.py`, `submission_worker.py`):**
- [x] Waystar OAuth session authentication with token caching
- [x] `submit_claim()` — builds 837P/I payload from Claim model + submits to Waystar API (3 retries with exponential backoff)
- [x] `check_status()` — polls Waystar for claim status updates
- [x] `parse_era()` — parses 835 EDI X12 segments (BPR, CLP, CAS, NM1) into `RemittanceRecord` objects
- [x] `submit_approved_claim` Celery task — submits APPROVED claims, updates to SUBMITTED
- [x] `check_claim_statuses` Celery task — polls submitted claims in batches of 50, updates to ACKNOWLEDGED/PAID/DENIED
- [x] `process_eras` Celery task — downloads 835 files from S3, parses, matches to claims by patient control number, updates payment data, archives processed files

#### Analytics API (`analytics.py`)

- [x] `GET /analytics/dashboard/{agency_id}` — all-time status counts, revenue (billed/paid/collection rate), quality (clean claim rate, denial rate, avg confidence), this month vs last month comparison, MoM % change
- [x] `GET /analytics/revenue-lift/{agency_id}` — monthly breakdown with estimated AI lift (hardcoded 10% currently)
- [x] `GET /analytics/denial-rates/{agency_id}` — monthly denial rates + top 10 payers by volume with per-payer denial rates

#### Frontend Dashboard

- [x] Next.js 14 App Router with Auth0 integration (`@auth0/nextjs-auth0`)
- [x] Protected `(dashboard)` route group with shared layout
- [x] Dashboard page — greeting, MetricsGrid (claims counts, revenue, quality), RevenueLiftChart, Claims by Status bar chart, Quick Actions CTA
- [x] Verification Queue page — queue stats, priority filter, ClaimCard list with approve/reject
- [x] Claims page (scaffolded)
- [x] Analytics page (scaffolded)
- [x] Upload page (scaffolded)
- [x] Typed API client (`lib/api.ts`) — all endpoints with token injection
- [x] Utility functions — `formatCurrency`, `formatConfidence`, `getRiskColor`, `getStatusColor`
- [x] Loading skeletons (pulse animations) on all data-fetching pages
- [x] Empty states with contextual messaging

---

### ✅ PHASE 1 — Remaining Gaps (ALL COMPLETE)

All Phase 1 blockers have been resolved. The application is now runnable end-to-end.

#### 1. Database Schema ✅
- [x] **Alembic initial migration** — `backend/alembic/versions/001_initial_schema.py` (handwritten; creates 7 tables: agencies, patients, file_uploads, clinical_documents, claims, appeals, reviewer_overrides; enables uuid-ossp + vector extensions; full downgrade)
- [x] **Seed demo data** — `backend/scripts/seed.py` (idempotent; demo agency UUID `00000000-0000-0000-0000-000000000001`, 3 test patients, 4 claims across statuses)

#### 2. Patient Deduplication ✅
- [x] **`ingestion_worker.py: process_file_upload`** — dedup now checks MBI → MRN → last_name+DOB before inserting; existing patient is updated, not duplicated

#### 3. Frontend Auth Integration ✅
- [x] **`useAgencyId` hook** (`frontend/src/lib/useAgencyId.ts`) — reads JWT custom claim `https://aria.careclaim.ai/agency_id`; falls back to `NEXT_PUBLIC_DEV_AGENCY_ID` in development
- [x] **`useAccessToken` hook** (`frontend/src/lib/useAuthenticatedApi.ts`) — fetches token from `/api/auth/token`; wired into dashboard and verification pages
- [x] **`DEMO_AGENCY_ID` removed** from `dashboard/page.tsx` and `verification/page.tsx`

#### 4. Appeal Storage ✅
- [x] **`Appeal` model** — `backend/app/models/appeal.py` with `AppealStatus` enum (generated | submitted | acknowledged | approved | rejected | submission_failed); stores `letter_text` in DB + `letter_s3_key` reference
- [x] **Appeals endpoint rewritten** — `POST`, `GET /`, `GET /{id}` all persist and retrieve from DB (stub replaced)
- [ ] **Real Waystar appeal submission** — `submit_appeal()` still logs + returns placeholder; actual Waystar appeals portal API integration pending

#### 5. `agencies.py` Endpoint ✅
- [x] **Already complete** — full CRUD confirmed on audit (list, create, get, update, soft-delete)

#### 6. Celery Beat Schedule ✅
- [x] **Full schedule configured** in `celery_app.py`: ERA processing (daily 6am), status checks (hourly), FHIR pull (every 4h), upload reminders (daily 9am)

---

---

### 🔐 PHASE 1.5 — HIPAA / HITECH / CMS Compliance Sprint (NOW — Before First Patient)

**Goal:** Achieve pre-production HIPAA compliance. No real PHI enters the system until CRITICAL and HIGH findings are resolved.
**Reference:** See [COMPLIANCE.md](COMPLIANCE.md) for full regulation citations, code samples, and finding details.

#### Immediate Fixes (This Week — Days 1–7)
- [ ] **T-004: Remove debug ADMIN bypass** — scope to `APP_ENV=development` only; add production startup assertion — [dependencies.py](backend/app/core/dependencies.py), [main.py](backend/app/main.py)
- [ ] **I-001: Remove docker default credentials** — replace `:-ariapassword` with `:?must be set` fail-fast syntax — [docker-compose.yml](docker-compose.yml)
- [ ] **T-010: Block direct Anthropic API in production** — hard-fail in `get_ai_client()` if `APP_ENV=production` and `USE_BEDROCK=false` — [bedrock_client.py](backend/app/services/bedrock_client.py)
- [ ] **T-007: PHI redactor** — create `phi_redactor.py`; apply `redact_exception(e)` to all exception log calls in workers and services — [phi_redactor.py](backend/app/services/phi_redactor.py) *(NEW)*
- [ ] **T-009: JWKS cache TTL** — replace global dict with `JWKSCache` class (24h TTL + asyncio lock) — [security.py](backend/app/core/security.py)
- [ ] **T-008: TLS 1.2+ enforcement** — create `http_client.py` with `_create_hipaa_client()` factory; use in FHIR + clearinghouse clients — [http_client.py](backend/app/core/http_client.py) *(NEW)*
- [ ] **T-005: Audit logging coverage** — create `@audit_phi_access` decorator; apply to all PHI endpoints; add `CLAIM_APPROVED`, `CLAIM_VIEW`, `APPEAL_VIEWED`, `AI_CODING_REQUEST` to `AuditAction` enum — [audit_decorator.py](backend/app/core/audit_decorator.py) *(NEW)*
- [ ] **C-001: Claim approval snapshot** — write immutable `approved_codes_snapshot` + `AuditLog` entry with before/after code diff on every claim approval — [claims.py](backend/app/api/v1/endpoints/claims.py)
- [ ] **A-003: Chat PHI safety** — apply `phi_minimizer.minimize_for_ai()` to chat messages on backend; add UI disclaimer in `ARIAChat.tsx` — [chat.py](backend/app/api/v1/endpoints/chat.py), [ARIAChat.tsx](frontend/src/components/ARIAChat.tsx)

#### Pre-Launch Fixes (Days 8–30 — Before First Patient Record)
- [ ] **T-002: Encrypt FHIR secrets** — create `kms_service.py` with KMS envelope encryption; apply on write/read of `fhir_client_secret_enc` — [kms_service.py](backend/app/services/kms_service.py) *(NEW)*
- [ ] **T-003: AWS Secrets Manager** — add `_load_aws_secrets()` to `config.py`; remove all plaintext credential defaults; use ECS `secrets:` in task definitions — [config.py](backend/app/config.py)
- [ ] **T-001: Encrypted RDS** — migrate to AWS RDS with CMK encryption; add `?ssl=require` to `DATABASE_URL`; enforce SSL in SQLAlchemy engine — [database.py](backend/app/core/database.py)
- [ ] **A-001: PHI minimizer for AI** — create `phi_minimizer.py`; strip names/DOBs/MBIs from clinical text before every NLP, coding, and denial predictor AI call — [phi_minimizer.py](backend/app/services/phi_minimizer.py) *(NEW)*
- [ ] **T-006: Redis security** — configure ElastiCache with AUTH + TLS for production; add Pydantic validator that `REDIS_URL` starts with `rediss://` in production — [celery_app.py](backend/app/workers/celery_app.py)
- [ ] **I-002: Network segmentation** — add `db-net` (internal) + `backend-net` to docker-compose; PostgreSQL and Redis not reachable from frontend — [docker-compose.yml](docker-compose.yml)
- [ ] **H-001: Breach detection** — create `anomaly_detection.py` middleware; define per-user hourly thresholds on `/claims`, `/patients`; emit CloudWatch metrics + SNS alerts — [anomaly_detection.py](backend/app/middleware/anomaly_detection.py) *(NEW)*
- [ ] **BAA — AWS** — sign HIPAA BAA in AWS Artifact console *(Business/Legal)*
- [ ] **BAA — Waystar** — obtain signed BAA from Waystar clearinghouse *(Business/Legal)*
- [ ] **BAA — per-agency FHIR** — require signed BAA from each agency before FHIR sync activation *(Business/Legal)*

#### Phase 2 Compliance (Days 30–90)
- [ ] **C-002: Approved codes migration** — Alembic migration adds `approved_codes_snapshot JSONB` to claims (written once on approval) — [003_approved_codes_snapshot.py](backend/alembic/versions/003_approved_codes_snapshot.py) *(NEW)*
- [ ] **C-003: Document versioning** — Alembic migration adds `document_version INT` + `previous_version_id UUID` to `clinical_documents`; ingestion creates new rows instead of overwriting — [004_document_versioning.py](backend/alembic/versions/004_document_versioning.py) *(NEW)*
- [ ] **H-003: Audit log immutability** — Alembic migration adds PostgreSQL RLS denying DELETE/UPDATE on `audit_logs`; nightly export to S3 with Object Lock (6-year WORM) — [005_audit_log_rls.py](backend/alembic/versions/005_audit_log_rls.py) *(NEW)*
- [ ] **H-002: Patient access accounting** — add `GET /patients/{id}/access-log` endpoint querying audit_logs by patient resource_id (HITECH §13405(c))
- [ ] **A-002: AI coding audit trail** — log `AuditAction.AI_CODING_REQUEST` with prompt SHA-256 hash, model ID, confidence, and code count for every coding AI call
- [ ] **I-003: Pin Docker image SHAs** — pin all base images to specific `@sha256:` digest in Dockerfiles; enable ECR image scanning
- [ ] **HIPAA Security Risk Analysis** — document formal risk analysis per 45 CFR §164.308(a)(1)(ii)(A) *(Policy)*
- [ ] **Designate HIPAA Security Officer** — assign and document per 45 CFR §164.308(a)(2) *(Business/Legal)*
- [ ] **External penetration test** — schedule and conduct before any agency goes live at scale *(Security)*

---

### 🟡 PHASE 2 — Intelligence (Month 4–6)

**Goal:** ARIA gets smarter. Denial rates drop. Revenue lift becomes measurable.

#### PDGM Full Implementation
- [ ] **Replace functional level proxy** — currently uses ICD-10 code count as a proxy for functional impairment. Real PDGM uses OASIS-E M-items (M1800, M1810, M1820, M1830, M1840, M1850, M1860).
  - Build OASIS M-item parser for structured OASIS-E data
  - Implement CMS functional level grouping table (M-item score → low/high impairment)
- [ ] **PDGM admission source classification** — early episode (days 1–30) vs late episode (days 31–60) affects payment rate. Currently hardcoded to `1` (community admit).
- [ ] **Comorbidity interaction pairs** — CMS has a full interaction table (50+ pairs). Currently only checks 6 comorbidity codes.
- [ ] **Actual CY2025 payment rates** — rates need updating annually from the CMS final rule.

#### Reviewer Learning Loop (FR-055) — ✅ Mostly complete
- [x] **Track reviewer override patterns** — `reviewer_overrides` table + `ReviewerOverride` model; diff computed at approve time (added/removed/kept per code)
- [ ] **Adjust recommendations per agency** — if Agency X's reviewer always removes CPT 97110 in favor of 97530, auto-recommend 97530 (requires coding engine changes, not yet implemented)
- [x] **Override analytics** — `GET /analytics/reviewer-overrides/{agency_id}` returns most-removed + most-added codes with insights and `ai_acceptance_rate`

#### Suggested Additional Codes Panel (FR-053) — ✅ Complete
- [x] **Backend: confidence threshold split** — codes with confidence < 0.65 go to `suggested_additional_codes` in `VerificationQueueItem`; `SuggestedCode` schema added
- [x] **Frontend: Suggested Codes panel** in `ClaimCard.tsx` — indigo-themed panel with one-click Add/Remove toggle; added codes merged into approval payload by code type

#### Real Revenue Lift Calculation — ✅ Complete
- [x] **Per-agency historical baseline** — `historical_billing_baseline` (Float) on `Agency` model
- [x] **Actual lift calculation** — `get_revenue_lift()` compares monthly billed vs `baseline/12`; `baseline_source: "historical" | "estimated"` field per month
- [x] **Hardcoded 10% replaced** — falls back to 10% estimate only when `historical_billing_baseline` is null

#### OASIS-E Cross-Validation (FR-021) — ✅ Mostly complete
- [x] **Parse OASIS-E structured data** — `backend/app/services/oasis_validator.py` with `OASISValidator` class
- [x] **Cross-validate coding** — 5 checks: M1000 payer consistency, M1021/M1023 diagnosis matching, M1800-M1860 functional level, M2020 medication management, M2200 therapy visits; hooked into `run_coding_pipeline` when `document_type == "oasis"`
- [ ] **Documentation gap alerts (FR-022)** — surface when OASIS data supports higher-acuity code but clinical notes don't document it (not yet implemented)

#### Upload Reminder Notifications (FR-013) — ✅ Mostly complete
- [x] **Scheduled check** — `check_upload_reminders` Celery task runs daily at 9am via Beat
- [x] **Email notification via AWS SES** — sends to `agency.contact_email` when no upload within threshold window
- [x] **Configurable window** — `upload_reminder_hours` (Integer, default 48) on `Agency` model
- [ ] **SMS option** — Twilio/SNS integration not yet implemented

---

### 🟠 PHASE 3 — Scale (Month 6–12)

**Goal:** Support 25+ agencies, multi-EMR FHIR, production-grade infrastructure

#### Multi-EMR FHIR Connectors
- [ ] **Axxess official integration** — apply for Axxess Interoperability Partner Program. Use their certified FHIR R4 endpoint. Document specific quirks in their FHIR implementation.
- [ ] **WellSky (Kinnser) FHIR** — WellSky has a FHIR R4 API. Map their specific Encounter and DocumentReference formats.
- [ ] **MatrixCare FHIR** — MatrixCare uses FHIR R4 with proprietary extensions. Handle their auth flow.
- [ ] **KanTime FHIR** — Smaller market share but growing. Standard FHIR R4.
- [ ] **EMR-specific adapters** — each EMR has quirks in how they represent home health encounters. Build adapter layer per EMR on top of generic `FHIRClient`.
- [ ] **Bulk FHIR export (FR-003)** — for initial agency onboarding, use FHIR `$export` operation to pull full patient history instead of paginated queries.

#### Patient Eligibility Verification (FR-062)
- [ ] **Pre-submission eligibility check** — before routing approved claim to clearinghouse, verify patient coverage is active
- [ ] **Waystar Eligibility API** — Waystar supports real-time 270/271 eligibility transactions
- [ ] **Block submission on eligibility failure** — if patient is not eligible for the billed payer, hold claim and alert reviewer
- [ ] **Cache eligibility responses** — 24-hour cache to avoid redundant checks for same patient/payer

#### Prior Authorization Tracking (FR-063)
- [ ] **`Authorization` model** — `id`, `patient_id`, `agency_id`, `payer_id`, `service_type`, `auth_number`, `approved_units`, `used_units`, `expiry_date`, `status`
- [ ] **Pre-submission auth check** — before submitting claim, check if payer/service combination requires auth
- [ ] **Auth number injection** — add auth number to 837 claim when required
- [ ] **Auth tracking dashboard** — show auths expiring within 7 days, units utilization per auth

#### Upload Portal Enhancement (Alora)
- [ ] **Field mapping UI (FR-015)** — when Alora exports don't match known column patterns, show a drag-and-drop field mapping interface so the user can manually map columns once (save mapping per agency)
- [ ] **Upload status on dashboard (FR-085)** — for file_upload agencies, show "Last upload: 2 hours ago | 143 records processed | Next expected: 22 hours" on the main dashboard
- [ ] **Configurable reminder window per agency** — let admins set their own upload schedule (daily, twice weekly, etc.)

#### Documentation Quality Coaching (FR-083)
- [ ] **Per-clinician quality scores** — analyze coding outcomes per provider NPI. Track: documentation completeness score avg, denial rate per clinician, most common documentation gaps.
- [ ] **Clinician coaching alerts** — when a clinician's notes consistently miss homebound documentation, send a weekly summary to their supervisor
- [ ] **"What's Missing" report** — automated weekly PDF showing top 5 documentation gaps across the agency

#### Production Infrastructure
- [ ] **AWS ECS deployment** — Docker containers on ECS Fargate with auto-scaling
- [ ] **RDS PostgreSQL** — Multi-AZ deployment, automated backups, encryption at rest
- [ ] **ElastiCache Redis** — for Celery broker + result backend + eligibility caching
- [ ] **S3 buckets** — `aria-documents-prod`, `aria-era-files-prod`, `aria-exports-prod` with lifecycle policies
- [ ] **AWS SES** — for upload reminders and notification emails
- [ ] **ALB + Route 53** — load balancer with health checks, custom domain
- [ ] **AWS Secrets Manager** — for API keys (replace env vars in production)
- [ ] **CloudWatch** — log aggregation, alerting for pipeline failures

---

### 🔵 PHASE 4 — Expansion (Year 2)

**Goal:** 100 agencies, new verticals, Alora official partnership

#### Hospice Billing Module
- [ ] **GIP (General Inpatient) and routine home care** — different payment model from home health PDGM. Uses per-diem rates.
- [ ] **Hospice-specific codes** — Q codes, revenue codes for hospice claims (UB-04 / 837I)
- [ ] **NOE/NOA filing** — Notice of Election / Notice of Admission automation

#### Behavioral Health Billing
- [ ] **H-codes and T-codes** — Medicaid behavioral health HCPCS codes
- [ ] **Session notes NLP** — behavioral health notes have different structure than home health clinical notes
- [ ] **Mental health parity compliance** — flag potential parity violations

#### Alora Official API Partnership
- [ ] **Business development** — negotiate direct API access with Alora Health
- [ ] **Eliminate file upload step** — replace manual CSV export with automated FHIR or proprietary API pull
- [ ] **Real-time sync** — pull new visits as they're documented, not in daily batches

#### Scheduling Layer
- [ ] **Visit scheduling integration** — connect ARIA to agency scheduling to predict upcoming billing
- [ ] **EVV (Electronic Visit Verification)** — parse EVV data (Sandata, HHAeXchange) to verify visit completion before billing
- [ ] **Missed visit detection** — alert when a scheduled visit has no corresponding clinical documentation

---

### 🟣 PHASE 5 — Platform (Year 3–5)

**Goal:** Full home health operating system. ARIA becomes the EMR.

#### Proprietary EMR
- [ ] **Clinical documentation module** — mobile-first visit documentation for field clinicians
- [ ] **OASIS-E data collection** — structured OASIS assessment built into the clinician workflow
- [ ] **Plan of Care (485) generation** — auto-draft 485 from ARIA's understanding of the patient's care needs
- [ ] **Physician signature integration** — DocuSign or similar for remote physician order signing

#### Data Network Effect
- [ ] **Cross-agency benchmarking** — anonymized comparison of denial rates, coding patterns, revenue per episode across all ARIA agencies
- [ ] **Predictive models** — train ARIA's denial predictor on proprietary dataset of 1M+ claims across 100+ agencies. No competitor can replicate this.
- [ ] **Payer intelligence** — maintain per-payer rule databases based on observed acceptance/denial patterns

---

## Current Sprint Priorities

**Active sprint: HIPAA Compliance Hardening — no real patient PHI until all CRITICAL items resolved.**

See [COMPLIANCE.md](COMPLIANCE.md) for full finding details, regulation citations, and pre-production checklist.

### 🔴 Compliance Sprint — Immediate (Production Blockers)

| Status | Task | Finding | File(s) |
|---|---|---|---|
| 🔲 | Remove debug ADMIN role auto-grant; add production startup assertion | T-004 | [dependencies.py](backend/app/core/dependencies.py), [main.py](backend/app/main.py) |
| 🔲 | Remove docker-compose default credentials (`:-ariapassword`) | I-001 | [docker-compose.yml](docker-compose.yml) |
| 🔲 | Block direct Anthropic API in `APP_ENV=production` | T-010 | [bedrock_client.py](backend/app/services/bedrock_client.py) |
| 🔲 | Create `phi_redactor.py`; apply to all exception log calls | T-007 | [phi_redactor.py](backend/app/services/phi_redactor.py) *(NEW)* |
| 🔲 | Add JWKS cache TTL (24h) with asyncio lock | T-009 | [security.py](backend/app/core/security.py) |
| 🔲 | Enforce TLS 1.2+ in FHIR + clearinghouse httpx clients | T-008 | [fhir_client.py](backend/app/services/fhir_client.py), [clearinghouse.py](backend/app/services/clearinghouse.py) |
| 🔲 | Add `@audit_phi_access` decorator + apply to all PHI endpoints | T-005 | [audit_decorator.py](backend/app/core/audit_decorator.py) *(NEW)* |
| 🔲 | Add immutable claim approval snapshot + audit log on `approve_claim` | C-001 | [claims.py](backend/app/api/v1/endpoints/claims.py) |
| 🔲 | Chat endpoint: apply PHI minimizer + add UI disclaimer | A-003 | [chat.py](backend/app/api/v1/endpoints/chat.py), [ARIAChat.tsx](frontend/src/components/ARIAChat.tsx) |

### 🟠 Compliance Sprint — Pre-Launch (Before First Real Patient)

| Status | Task | Finding | File(s) |
|---|---|---|---|
| 🔲 | Create `kms_service.py`; encrypt FHIR secret before DB write | T-002 | [kms_service.py](backend/app/services/kms_service.py) *(NEW)*, [agencies.py](backend/app/api/v1/endpoints/agencies.py) |
| 🔲 | Integrate AWS Secrets Manager for production credentials | T-003 | [config.py](backend/app/config.py) |
| 🔲 | Migrate to encrypted AWS RDS; add `?ssl=require` to DATABASE_URL | T-001 | [database.py](backend/app/core/database.py), [docker-compose.yml](docker-compose.yml) |
| 🔲 | Create `phi_minimizer.py`; apply before all AI calls (NLP + coding + denial) | A-001 | [phi_minimizer.py](backend/app/services/phi_minimizer.py) *(NEW)*, [nlp_engine.py](backend/app/services/nlp_engine.py), [coding_engine.py](backend/app/services/coding_engine.py) |
| 🔲 | Configure Redis AUTH + TLS (ElastiCache in prod); add config validator | T-006 | [celery_app.py](backend/app/workers/celery_app.py), [config.py](backend/app/config.py) |
| 🔲 | Add Docker network segmentation (`db-net` internal only) | I-002 | [docker-compose.yml](docker-compose.yml) |
| 🔲 | Add CloudWatch anomaly detection middleware + alarms | H-001 | [anomaly_detection.py](backend/app/middleware/anomaly_detection.py) *(NEW)* |
| 🔲 | ECS task definition: use Secrets Manager `secrets:` references | I-004 | Infrastructure (ECS task def) |
| 🔲 | Sign AWS HIPAA BAA via AWS Artifact | — | Business/Legal |
| 🔲 | Obtain BAA from Waystar clearinghouse | — | Business/Legal |

### 🟡 Compliance Sprint — Phase 2 (First 60 Days)

| Status | Task | Finding | File(s) |
|---|---|---|---|
| 🔲 | Add `approved_codes_snapshot` JSONB column to claims | C-002 | [003_approved_codes_snapshot.py](backend/alembic/versions/003_approved_codes_snapshot.py) *(NEW)* |
| 🔲 | Add document version chain to `clinical_documents` | C-003 | [004_document_versioning.py](backend/alembic/versions/004_document_versioning.py) *(NEW)* |
| 🔲 | Audit log RLS (deny DELETE/UPDATE) + S3 WORM archival | H-003 | [005_audit_log_rls.py](backend/alembic/versions/005_audit_log_rls.py) *(NEW)* |
| 🔲 | Add `GET /patients/{id}/access-log` accounting endpoint | H-002 | [patients.py](backend/app/api/v1/endpoints/patients.py) |
| 🔲 | Log AI coding requests to audit trail (prompt hash + metadata) | A-002 | [nlp_engine.py](backend/app/services/nlp_engine.py), [coding_engine.py](backend/app/services/coding_engine.py) |
| 🔲 | Pin Docker base images to SHA256 digests | I-003 | [Dockerfile](backend/Dockerfile), [frontend/Dockerfile](frontend/Dockerfile) |
| 🔲 | Conduct formal HIPAA Security Risk Analysis (document) | — | Policy/Documentation |
| 🔲 | Designate HIPAA Security Officer | — | Business/Legal |
| 🔲 | Commission external penetration test | — | Business/Security |

### ✅ Previously Completed (Phase 1 + 2)

| Status | Task | File(s) |
|---|---|---|
| ✅ | Generate Alembic initial migration + seed script | [001_initial_schema.py](backend/alembic/versions/001_initial_schema.py), [seed.py](backend/scripts/seed.py) |
| ✅ | Fix patient deduplication in ingestion | [ingestion_worker.py](backend/app/workers/ingestion_worker.py) |
| ✅ | Replace hardcoded `DEMO_AGENCY_ID` in frontend | [useAgencyId.ts](frontend/src/lib/useAgencyId.ts), dashboard pages |
| ✅ | Wire Cognito access token through frontend API calls | [useAuthenticatedApi.ts](frontend/src/lib/useAuthenticatedApi.ts) |
| ✅ | Create `Appeal` database model + persist letters | [appeal.py](backend/app/models/appeal.py), [appeals.py](backend/app/api/v1/endpoints/appeals.py) |
| ✅ | Configure full Celery Beat schedule | [celery_app.py](backend/app/workers/celery_app.py) |
| ✅ | Reviewer override tracking + analytics (FR-055) | [reviewer_override.py](backend/app/models/reviewer_override.py), [analytics.py](backend/app/api/v1/endpoints/analytics.py) |
| ✅ | Suggested Codes panel — backend + UI (FR-053) | [claims.py](backend/app/api/v1/endpoints/claims.py), [ClaimCard.tsx](frontend/src/components/verification/ClaimCard.tsx) |
| ✅ | Real revenue lift from historical baseline | [analytics.py](backend/app/api/v1/endpoints/analytics.py), [agency.py](backend/app/models/agency.py) |
| ✅ | OASIS-E cross-validation (FR-021) | [oasis_validator.py](backend/app/services/oasis_validator.py) |
| ✅ | AuditLog model + AuditLogger service | [audit_log.py](backend/app/models/audit_log.py), [audit_logger.py](backend/app/services/audit_logger.py) |
| ✅ | AWS Bedrock client adapter (HIPAA BAA compliant AI path) | [bedrock_client.py](backend/app/services/bedrock_client.py) |
| 🔲 | Add tests for coding pipeline | `backend/tests/test_coding_pipeline.py` |
| 🔲 | PDGM full implementation (real OASIS M-item functional scoring) | [coding_engine.py](backend/app/services/coding_engine.py) |
| 🔲 | Real Waystar appeal submission | [appeals.py](backend/app/services/appeals.py) |

---

## Non-Negotiable Business Rules

These must never be broken in any code change:

### Core Business Rules
1. **Human approval is mandatory** — `submit_approved_claim` worker checks `claim.status == APPROVED` before proceeding. The approve endpoint is the only path to `APPROVED`. Never bypass this.
2. **Every code must have `supporting_text`** — links to the clinical note sentence. Required for RAC audit defense.
3. **Agency data isolation** — all DB queries filter by `agency_id`. Multi-tenancy is enforced at the query layer, not just the API layer.
4. **CCI validation before queue** — all CPT combinations must pass CCI edit check in `coding_engine.py` before a claim enters `PENDING_REVIEW`.
5. **Confidence threshold** — claims with `overall_confidence < 0.60` stay in `DRAFT`, not `PENDING_REVIEW` (see `ingestion_worker.py:481`).

### HIPAA / HITECH Compliance Rules
6. **Never log PHI** — no patient names, DOBs, MBIs, MRNs, or diagnosis codes tied to an identified patient in any log output. Use UUIDs only. Apply `phi_redactor.redact_exception(e)` before logging exception messages.
7. **AI calls always go through Bedrock in production** — `USE_BEDROCK=true` must be set in all non-dev environments. Direct `api.anthropic.com` has no HIPAA BAA coverage. Enforced by startup assertion in `main.py`.
8. **Minimize PHI before AI** — apply `phi_minimizer.minimize_for_ai()` to all clinical text before sending to any AI model. Strip names, DOBs, MBIs, MRNs. Retain clinical language only.
9. **Every PHI endpoint must write an audit log** — any endpoint that reads or modifies patient data, claims, appeals, or clinical documents must call `AuditLogger.log()`. No exceptions. Use `@audit_phi_access` decorator.
10. **Debug mode must never reach production** — `APP_ENV=production` triggers a startup assertion that `DEBUG=false`. The debug ADMIN bypass in `dependencies.py` is scoped to `APP_ENV=development` only.
11. **FHIR secrets are encrypted in the database** — `fhir_client_secret_enc` must always be written via `kms_service.encrypt_secret()` and read via `kms_service.decrypt_secret()`. Never store the raw plaintext value.
12. **No credentials in environment variables in production** — all secrets come from AWS Secrets Manager. `.env` files are for local development only and are in `.gitignore`.

---

## PDGM Quick Reference

**Clinical Groups (from primary ICD-10 prefix):**

| Prefix | Group | Abbr |
|---|---|---|
| I | MMTA Cardiac | MM |
| E | MMTA Endocrine | ME |
| J | MMTA Respiratory | MR |
| K, N | MMTA GI/GU | MG |
| A, B | MMTA Infectious | MI |
| C, D | MMTA Neoplasms | MN |
| M | Musculoskeletal | MS |
| G | Neuro/Rehab | NR |
| L, S, T | Wounds | WN |
| F | Behavioral Health | BH |
| all others | MMTA Other | MO |

**HIPPS Code Format:** `{Clinical}{FuncLevel}{Comorbidity}{AdmissionSource}`
Example: `MMHAH1` = Musculoskeletal + High Impairment + High Comorbidity + Community Admit

**High-Impact Comorbidities:** E10/E11 (DM), I50 (CHF), N18 (CKD), J44 (COPD), F32/F33 (Depression), Z87 (Personal History)

---

## Key Files Reference

### Core Business Logic
| File | Purpose |
|---|---|
| [coding_engine.py](backend/app/services/coding_engine.py) | Core AI coding — most critical business logic |
| [nlp_engine.py](backend/app/services/nlp_engine.py) | Entity extraction from clinical notes |
| [denial_predictor.py](backend/app/services/denial_predictor.py) | Risk scoring before verification queue |
| [claim.py](backend/app/models/claim.py) | Central data model — full claim lifecycle |
| [ingestion_worker.py](backend/app/workers/ingestion_worker.py) | Full pipeline orchestration |
| [submission_worker.py](backend/app/workers/submission_worker.py) | Clearinghouse submission + ERA processing |
| [claims.py](backend/app/api/v1/endpoints/claims.py) | Verification queue + approve/reject |
| [clearinghouse.py](backend/app/services/clearinghouse.py) | Waystar 837 + 835 ERA |
| [ClaimCard.tsx](frontend/src/components/verification/ClaimCard.tsx) | Core reviewer UI |
| [api.ts](frontend/src/lib/api.ts) | Frontend API client |
| [config.py](backend/app/config.py) | All env vars + feature flags |

### Compliance & Security (HIPAA / HITECH / CMS)
| File | Purpose | Status |
|---|---|---|
| [COMPLIANCE.md](COMPLIANCE.md) | Full compliance audit report, finding tracker, pre-production checklist | ✅ Created |
| [audit_log.py](backend/app/models/audit_log.py) | Immutable audit trail model — tracks all PHI access | ✅ Complete |
| [audit_logger.py](backend/app/services/audit_logger.py) | Async audit log writer service | ✅ Complete |
| [audit_decorator.py](backend/app/core/audit_decorator.py) | `@audit_phi_access` decorator for PHI endpoints | 🔲 Needs creation (T-005) |
| [kms_service.py](backend/app/services/kms_service.py) | AWS KMS encrypt/decrypt for FHIR secrets + field encryption | 🔲 Needs creation (T-002) |
| [phi_redactor.py](backend/app/services/phi_redactor.py) | Regex PHI stripping for log messages + error handling | 🔲 Needs creation (T-007) |
| [phi_minimizer.py](backend/app/services/phi_minimizer.py) | Strip direct identifiers from clinical text before AI calls | 🔲 Needs creation (A-001) |
| [anomaly_detection.py](backend/app/middleware/anomaly_detection.py) | Breach detection: rate thresholds + CloudWatch alerts | 🔲 Needs creation (H-001) |
| [http_client.py](backend/app/core/http_client.py) | TLS 1.2+ enforced httpx factory for external PHI transmission | 🔲 Needs creation (T-008) |
| [bedrock_client.py](backend/app/services/bedrock_client.py) | AWS Bedrock adapter — HIPAA BAA compliant AI routing | ✅ Complete (enforce in prod) |
| [security.py](backend/app/core/security.py) | Cognito JWT RS256 validation, RBAC, JWKS cache | ✅ Needs TTL fix (T-009) |
| [dependencies.py](backend/app/core/dependencies.py) | FastAPI DI: agency scoping, role guards, debug bypass | ✅ Needs debug fix (T-004) |

---

## Development Setup

```bash
# 1. Configure environment
cp .env.example .env
# Required: ANTHROPIC_API_KEY, AUTH0_DOMAIN, AUTH0_CLIENT_ID, AUTH0_AUDIENCE
cp frontend/.env.local.example frontend/.env.local
# Required: AUTH0_SECRET, AUTH0_BASE_URL, AUTH0_ISSUER_BASE_URL, AUTH0_CLIENT_ID, AUTH0_CLIENT_SECRET

# 2. Start full stack
docker-compose up -d

# 3. Create DB schema (run this after first docker-compose up)
docker-compose exec backend alembic revision --autogenerate -m "initial_schema"
docker-compose exec backend alembic upgrade head

# 4. Download spaCy models
docker-compose exec backend python -m spacy download en_core_web_sm

# 5. URLs
# Frontend:  http://localhost:3000
# API docs:  http://localhost:8000/docs
# API redoc: http://localhost:8000/redoc
```

### Backend Only (faster iteration)
```bash
cd backend && python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend Only
```bash
cd frontend && npm install && npm run dev
```

### Running Tests
```bash
cd backend && pytest tests/ -v
```

### Creating a New Migration
```bash
docker-compose exec backend alembic revision --autogenerate -m "describe_change"
docker-compose exec backend alembic upgrade head
```

---

## Environment Variables

See `.env.example` for full list. Minimum to run locally:

```bash
ANTHROPIC_API_KEY=sk-ant-...
DATABASE_URL=postgresql+asyncpg://aria:ariapassword@localhost:5432/aria_db
REDIS_URL=redis://localhost:6379/0
AUTH0_DOMAIN=your-tenant.us.auth0.com
AUTH0_CLIENT_ID=...
AUTH0_AUDIENCE=https://api.aria.careclaim.ai
DEBUG=true
ENABLE_AUTO_SUBMISSION=false    # Keep false until clearinghouse is tested
ENABLE_AUTO_APPEALS=false
```

Production additionally requires:
```bash
WAYSTAR_API_KEY=...
WAYSTAR_SUBMITTER_ID=...
WAYSTAR_USERNAME=...
WAYSTAR_PASSWORD=...
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
S3_BUCKET=aria-documents-prod
S3_BUCKET_ERA=aria-era-files-prod
```
