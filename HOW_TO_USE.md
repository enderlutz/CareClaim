# ARIA — How to Use

**ARIA** (Autonomous Revenue Intelligence Agent) reads clinical documentation, assigns billing codes, scores denial risk, and routes claims for human review before submitting to the clearinghouse. This guide covers setup, daily workflows, and all major features.

---

## Table of Contents

1. [Setup](#setup)
2. [Starting the Application](#starting-the-application)
3. [Core Workflows](#core-workflows)
   - [Ingesting Clinical Documents](#ingesting-clinical-documents)
   - [Reviewing the Verification Queue](#reviewing-the-verification-queue)
   - [Approving a Claim](#approving-a-claim)
   - [Rejecting a Claim](#rejecting-a-claim)
   - [Generating an Appeal](#generating-an-appeal)
4. [Dashboard & Analytics](#dashboard--analytics)
5. [Feature Reference](#feature-reference)
6. [Roles & Permissions](#roles--permissions)
7. [Developer Access](#developer-access)

---

## Setup

### Required credentials

| Variable | Where to get it |
|---|---|
| `ANTHROPIC_API_KEY` | [console.anthropic.com](https://console.anthropic.com) |
| `AUTH0_DOMAIN`, `AUTH0_CLIENT_ID`, `AUTH0_CLIENT_SECRET` | Auth0 dashboard → Applications |
| `AUTH0_SECRET` | Run: `openssl rand -hex 32` |

Everything else (Waystar, AWS, FHIR) is optional for local development.

### Configure environment files

```bash
# Backend
cp .env.example .env
# Fill in: ANTHROPIC_API_KEY, AUTH0_DOMAIN, AUTH0_CLIENT_ID, AUTH0_AUDIENCE

# Frontend
cp frontend/.env.local.example frontend/.env.local
# Fill in: AUTH0_SECRET, AUTH0_ISSUER_BASE_URL, AUTH0_CLIENT_ID, AUTH0_CLIENT_SECRET
```

Minimum `.env` for a working local instance:

```bash
ANTHROPIC_API_KEY=sk-ant-...
AUTH0_DOMAIN=your-tenant.us.auth0.com
AUTH0_CLIENT_ID=...
AUTH0_AUDIENCE=https://api.aria.careclaim.ai
DEBUG=true
ENABLE_AUTO_SUBMISSION=false
```

Minimum `frontend/.env.local`:

```bash
AUTH0_SECRET=<openssl rand -hex 32>
AUTH0_BASE_URL=http://localhost:3000
AUTH0_ISSUER_BASE_URL=https://your-tenant.us.auth0.com
AUTH0_CLIENT_ID=...
AUTH0_CLIENT_SECRET=...
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_DEV_AGENCY_ID=00000000-0000-0000-0000-000000000001
```

---

## Starting the Application

### Full stack (Docker — recommended)

```bash
# Start all services (Postgres, Redis, FastAPI, Celery, Next.js)
docker-compose up -d

# First-time only: create database tables
docker-compose exec backend alembic upgrade head

# First-time only: load demo data (1 agency, 3 patients, 4 claims)
docker-compose exec backend python scripts/seed.py

# First-time only: download spaCy NLP model
docker-compose exec backend python -m spacy download en_core_web_sm
```

**Service URLs:**

| Service | URL | Purpose |
|---|---|---|
| Frontend | http://localhost:3000 | Main application |
| API Docs | http://localhost:8000/docs | Interactive Swagger UI |
| API Health | http://localhost:8000/health | Load balancer check |

### Backend only (faster iteration)

```bash
# Requires Postgres + Redis running via docker
docker-compose up postgres redis -d

cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend only

```bash
cd frontend
npm install
npm run dev
```

---

## Core Workflows

### Ingesting Clinical Documents

ARIA supports two ingestion modes per agency:

#### Option 1 — File Upload (Alora / CSV / Excel / PDF)

1. Navigate to **Upload** in the sidebar
2. Drag and drop or select your file (CSV, Excel, or PDF — up to 50 MB)
3. ARIA auto-detects Alora column formats and maps 50+ field name variants
4. Processing runs in the background (Celery worker): NLP → AI coding → PDGM grouping → denial scoring
5. Processed claims appear in the **Verification Queue** when ready

#### Option 2 — FHIR Pull (EMR integration)

Trigger via API (or automatically every 4 hours via Celery Beat):

```bash
POST /api/v1/ingest/fhir/{agency_id}
```

ARIA pulls Patient, Encounter, DocumentReference, Condition, and Procedure resources from the configured FHIR endpoint, then runs the same coding pipeline.

#### Checking ingestion status

```bash
GET /api/v1/ingest/status/{agency_id}
```

Returns recent uploads with processing status, record counts, and error summaries.

---

### Reviewing the Verification Queue

Navigate to **Verification Queue** in the sidebar. Claims are sorted by denial risk score (highest first) so the most urgent ones appear at the top.

Each **Claim Card** shows:

| Section | What it contains |
|---|---|
| **Header** | Patient name, payer, episode dates, priority badge (Urgent / High / Normal) |
| **Risk banner** | Denial risk score, level (Low / Medium / High / Critical), and specific risk reasons with suggested fixes |
| **Assigned Codes** | ICD-10, CPT, and HCPCS codes with confidence scores and supporting clinical text excerpts |
| **PDGM Info** | HIPPS code, clinical group, functional level, comorbidity adjustment, estimated episode payment |
| **AI Considered** panel | Low-confidence codes the AI identified but didn't fully assign — reviewable for one-click addition |
| **Clinical Excerpts** | Verbatim quotes from the clinical note that support each code assignment |

Click a card to expand the full detail view.

---

### Approving a Claim

1. Expand the claim card
2. Review assigned codes, confidence scores, and denial risk reasons
3. **Optional:** Add low-confidence codes from the "AI Considered" panel by clicking **Add** next to each code
   - Added codes turn green and show "Added" — click again to remove
   - A counter shows how many codes will be included on approval
4. Click **Approve Claim**

On approval:
- Reviewer's code additions/removals are recorded for the learning loop analytics
- If `ENABLE_AUTO_SUBMISSION=true` in `.env`, the claim is immediately submitted to the clearinghouse (Waystar 837P)
- If `ENABLE_AUTO_SUBMISSION=false`, the claim moves to `APPROVED` status and waits for manual submission

> **Non-negotiable:** No claim is ever submitted without an explicit human approval action. This is enforced in both the API and the Celery worker.

---

### Rejecting a Claim

1. Expand the claim card
2. Click **Reject**
3. Enter a rejection reason (minimum 10 characters)
4. Click **Confirm Reject**

The claim returns to **DRAFT** status with the rejection reason attached. The coding pipeline can be re-run after clinical documentation is updated.

---

### Generating an Appeal

For claims in **DENIED** status:

```bash
POST /api/v1/appeals/{claim_id}
Content-Type: application/json

{
  "denial_code": "CO-97",
  "denial_reason": "Payment adjusted because this procedure/service is not paid separately",
  "auto_submit": false
}
```

ARIA uses Claude to draft a professional appeal letter with:
- CMS citation references specific to the denial code
- Clinical evidence extracted from the claim's assigned codes
- A structured argument addressing the specific denial reason

The letter is persisted in the database and retrievable at:

```bash
GET /api/v1/appeals/{appeal_id}
GET /api/v1/appeals/          # List all appeals for your agency
```

Set `auto_submit: true` to move the claim to `APPEALING` status immediately. Manual submission to the payer's appeals portal is still required (Waystar appeals API integration is pending).

---

## Dashboard & Analytics

Navigate to **Analytics** in the sidebar, or view the summary on the main **Dashboard**.

### Dashboard metrics

| Metric | Description |
|---|---|
| Claims by status | Counts across all lifecycle statuses |
| Clean claim rate | (Submitted − Denied) / Submitted |
| Avg denial risk | Average AI-predicted denial risk score across all claims |
| Revenue (billed / paid / collection rate) | Financial summary |
| This month vs last month | MoM % change in claim volume and billed amount |

### Revenue lift

Compares monthly billed amount against the agency's pre-ARIA historical baseline (set during onboarding on the `Agency` record). When no baseline is configured, shows an estimated 10% lift. The `baseline_source` field in the response (`historical` vs `estimated`) tells you which mode is active.

### Denial rates

Monthly denial rate trends and a breakdown by payer (top 10 by volume). Useful for identifying problematic payers and tracking improvement over time.

### Reviewer override analytics (Learning Loop)

```bash
GET /api/v1/analytics/reviewer-overrides/{agency_id}
```

Shows over the last 90 days:
- **Most removed codes** — codes AI assigned that reviewers consistently remove (signals over-coding or documentation gaps)
- **Most added codes** — codes reviewers consistently add that AI missed (signals documentation templates to update)
- **AI acceptance rate** — percentage of AI-assigned codes reviewers kept without change

---

## Feature Reference

### Denial Risk Scoring

Every claim gets a risk score from `0.0` to `1.0` before entering the queue.

| Score range | Level | Meaning |
|---|---|---|
| 0.00 – 0.24 | Low | High likelihood of clean claim |
| 0.25 – 0.49 | Medium | Review recommended |
| 0.50 – 0.74 | High | Likely to be denied without fixes |
| 0.75 – 1.00 | Critical | Fix before submission |

Each risk finding includes a `suggested_fix` with specific, actionable remediation steps.

### PDGM Grouping

For Medicare home health claims, ARIA automatically calculates:

- **Clinical group** (from primary ICD-10 prefix: MM, ME, MR, MG, MI, MN, MS, NR, WN, BH, MO)
- **Functional level** (low / high — based on code count proxy; full OASIS M-item scoring planned for Phase 2)
- **Comorbidity adjustment** (checks for DM, CHF, CKD, COPD, Depression)
- **HIPPS code** (5-character: e.g., `MMHAH1`)
- **Estimated episode payment** (CY2024 national rates)

### OASIS-E Cross-Validation

When an OASIS-E assessment document is ingested, ARIA cross-validates the coding against M-item responses:

| M-item | What ARIA checks |
|---|---|
| M1000 | If Medicare FFS patient, claim payer must be a Medicare payer code |
| M1021 / M1023 | Primary and secondary diagnoses must appear in assigned ICD-10 codes |
| M1800–M1860 | Functional scores must align with PDGM functional level assignment |
| M2020 | Complex medication management (score 2) requires skilled nursing CPT code |
| M2200 | Therapy estimate ≥ 10 visits requires therapy CPT codes |

Mismatches surface as denial risk findings with severity and suggested fixes.

### Suggested Additional Codes (AI Considered panel)

Codes below the 0.65 confidence threshold are separated from the main assigned code list and shown in the "AI Considered" panel. Reviewers can one-click add any of these to the claim before approval. The confidence score and supporting clinical text excerpt are shown for each suggestion to aid the decision.

### Upload Reminders

For agencies using file upload (rather than FHIR), ARIA sends an email via AWS SES when no upload has been received within the configured window (default: 48 hours). The window is configurable per agency via the `upload_reminder_hours` field on the Agency record.

---

## Roles & Permissions

| Role | Access |
|---|---|
| `ADMIN` | Full access to all agencies, all endpoints |
| `CODER` | Verification queue, claim edits, approve/reject |
| `REVIEWER` | Verification queue, approve/reject (read-only codes) |
| `BILLING` | Claims list, analytics, submission status |

Roles are set as Auth0 user metadata and validated from the JWT on every request. Non-admin users are automatically scoped to their own agency — they cannot see or modify other agencies' data.

---

## Developer Access

### Interactive API docs

All endpoints are documented with request/response schemas at:

```
http://localhost:8000/docs    ← Swagger UI (try it live)
http://localhost:8000/redoc   ← ReDoc (clean reference)
```

### Running tests

```bash
cd backend
pytest tests/ -v
```

### Creating a database migration

After changing a SQLAlchemy model:

```bash
docker-compose exec backend alembic revision --autogenerate -m "describe_the_change"
docker-compose exec backend alembic upgrade head
```

### Environment variables

See [`.env.example`](.env.example) for the full list with descriptions. See [`backend/app/config.py`](backend/app/config.py) for all feature flags and their defaults.
