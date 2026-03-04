# ARIA — HIPAA / HITECH / CMS Compliance Reference

**Last Audit:** March 3, 2026
**Overall Readiness:** 68% — Pre-production blockers exist
**Regulation Coverage:** HIPAA Security Rule (45 CFR §164), HITECH Act, CMS Billing Integrity

> This document is the living compliance reference for the ARIA platform.
> Update finding statuses as each item is remediated. Do not remove findings — mark them ✅ RESOLVED with the date and PR number.

---

## Quick Status Dashboard

| Domain | Score | Blocker? |
|---|---|---|
| Authentication & Authorization | 82% | No |
| PHI Data Protection (Encryption) | 51% | **YES** |
| Audit Logging Coverage | 74% | **YES** |
| AI / LLM PHI Handling | 78% | **YES** (config-dep.) |
| Secrets Management | 20% | **YES** |
| CMS Billing Integrity | 84% | No |
| Infrastructure Security | 45% | **YES** |

**Rule:** No real patient PHI enters the system until all CRITICAL and HIGH findings are resolved.

---

## Finding Index

| ID | Title | Risk | Regulation | Status |
|---|---|---|---|---|
| T-001 | Database not encrypted at rest | 🔴 CRITICAL | §164.312(a)(2)(iv) | 🔲 Open |
| T-002 | FHIR secret stored plaintext in DB | 🔴 CRITICAL | §164.312(a)(2)(iv) | 🔲 Open |
| T-003 | All credentials in plaintext env vars | 🔴 CRITICAL | §164.308(a)(4) | 🔲 Open |
| T-004 | Debug mode auto-grants ADMIN role | 🔴 CRITICAL | §164.312(a)(1) | 🔲 Open |
| T-005 | Incomplete audit logging on PHI endpoints | 🟠 HIGH | §164.312(b) | 🔲 Open |
| T-006 | Redis has no auth or TLS | 🟠 HIGH | §164.312(e)(1) | 🔲 Open |
| T-007 | PHI may leak in exception log messages | 🟠 HIGH | §164.308(a)(1)(ii)(D) | 🔲 Open |
| T-008 | No TLS 1.2+ enforcement for external APIs | 🟠 HIGH | §164.312(e)(2)(ii) | 🔲 Open |
| T-009 | JWKS cache has no TTL | 🟡 MODERATE | §164.312(d) | 🔲 Open |
| T-010 | Direct Anthropic API allowed (no HIPAA BAA) | 🟠 HIGH | §164.308(b) | 🔲 Open |
| H-001 | No breach detection mechanism | 🟠 HIGH | §164.400-414 (HITECH) | 🔲 Open |
| H-002 | No patient PHI access accounting endpoint | 🟠 HIGH | HITECH §13405(c) | 🔲 Open |
| H-003 | Audit logs not immutable or retained 6 years | 🟡 MODERATE | §164.316(b)(2) | 🔲 Open |
| H-004 | No documented encryption standard | 🟡 MODERATE | HITECH Safe Harbor | 🔲 Open |
| C-001 | Claim approval lacks immutable code-change record | 🟠 HIGH | False Claims Act | 🔲 Open |
| C-002 | Approved codes in mutable JSONB (no snapshot) | 🟡 MODERATE | CMS Medical Review | 🔲 Open |
| C-003 | No clinical document version chain | 🟡 MODERATE | 42 CFR §484.110 | 🔲 Open |
| C-004 | Denial reason codes not from CARC/RARC standard | 🟢 LOW | CMS Remittance Advice | 🔲 Open |
| C-005 | PDGM rates hardcoded (CY2024) | 🟢 LOW | 42 CFR §484.215 | 🔲 Open |
| A-001 | Clinical notes sent to AI without PHI minimization | 🟠 HIGH | §164.514(d) | 🔲 Open |
| A-002 | AI prompt content not logged for audit trail | 🟡 MODERATE | CMS Medical Review | 🔲 Open |
| A-003 | Chat endpoint accepts freeform PHI from users | 🟡 MODERATE | §164.514(d) | 🔲 Open |
| A-004 | No AI code output validation against active code set | 🟢 LOW | False Claims Act | 🔲 Open |
| I-001 | Docker default DB credentials (ariapassword) | 🔴 CRITICAL | §164.308(a)(5)(ii)(D) | 🔲 Open |
| I-002 | No Docker/VPC network segmentation | 🟠 HIGH | §164.312(e)(1) | 🔲 Open |
| I-003 | Base images not pinned to SHA digest | 🟡 MODERATE | Supply chain | 🔲 Open |
| I-004 | No ECS Secrets Manager integration planned | 🟠 HIGH | §164.308(a)(4) | 🔲 Open |

---

## Detailed Findings

---

### T-001 — Database Not Encrypted at Rest
**Risk:** 🔴 CRITICAL
**Regulation:** 45 CFR §164.312(a)(2)(iv) — Encryption and Decryption
**Status:** 🔲 Open

**Description:**
PostgreSQL stores all PHI (patient demographics, clinical notes, diagnosis codes, appeal letters) with no encryption at rest. The `docker-compose.yml` uses a standard pgvector image with no volume encryption. No AWS RDS encryption, KMS CMKs, or TDE configuration exists anywhere in the codebase.

**Affected Files:**
- [docker-compose.yml](docker-compose.yml)
- [backend/app/core/database.py](backend/app/core/database.py)

**Remediation:**
1. Deploy PostgreSQL on AWS RDS with encryption enabled at creation time using a Customer Managed Key in AWS KMS. (Cannot be enabled on existing unencrypted instances — requires snapshot-and-restore.)
2. Add `?ssl=require` to the production `DATABASE_URL`.
3. Enforce SSL in the SQLAlchemy engine:

```python
# backend/app/core/database.py
engine = create_async_engine(
    settings.DATABASE_URL,
    connect_args={"ssl": "require"} if not settings.DEBUG else {},
)
```

**New Files Required:** None (infrastructure change + config update)

---

### T-002 — FHIR Client Secret Stored Plaintext in Database
**Risk:** 🔴 CRITICAL
**Regulation:** 45 CFR §164.312(a)(2)(iv), §164.308(a)(4)
**Status:** 🔲 Open

**Description:**
`agencies.fhir_client_secret_enc` is named as if encrypted but stored plaintext. Any DB breach exposes all FHIR OAuth2 secrets, enabling an attacker to pull live patient records from every connected EHR.

**Affected Files:**
- [backend/app/api/v1/endpoints/agencies.py](backend/app/api/v1/endpoints/agencies.py) — stores plaintext on create/update
- [backend/app/models/agency.py](backend/app/models/agency.py) — field definition

**Remediation:**
Create `backend/app/services/kms_service.py` with `encrypt_secret()` / `decrypt_secret()` using AWS KMS. Apply on write in `agencies.py`, decrypt on read in `fhir_client.py`.

```python
# backend/app/services/kms_service.py (CREATE)
import boto3, base64
from app.config import settings

_kms = boto3.client("kms", region_name=settings.AWS_REGION)

def encrypt_secret(plaintext: str) -> str:
    resp = _kms.encrypt(KeyId=settings.KMS_KEY_ARN, Plaintext=plaintext.encode())
    return base64.b64encode(resp["CiphertextBlob"]).decode()

def decrypt_secret(ciphertext_b64: str) -> str:
    blob = base64.b64decode(ciphertext_b64)
    resp = _kms.decrypt(CiphertextBlob=blob)
    return resp["Plaintext"].decode()
```

**New Files Required:** `backend/app/services/kms_service.py`
**Config Required:** `KMS_KEY_ARN` added to `config.py` and `.env.example`

---

### T-003 — All Credentials in Plaintext Environment Variables, No Rotation
**Risk:** 🔴 CRITICAL
**Regulation:** 45 CFR §164.308(a)(4)
**Status:** 🔲 Open

**Description:**
`ANTHROPIC_API_KEY`, `AWS_SECRET_ACCESS_KEY`, `WAYSTAR_PASSWORD`, `POSTGRES_PASSWORD`, `FHIR_CLIENT_SECRET` are all loaded from `.env` via Pydantic Settings. No AWS Secrets Manager integration. No secret rotation. If `.env` is ever committed or leaked, all PHI systems are compromised.

**Affected Files:**
- [backend/app/config.py](backend/app/config.py)
- [.env.example](.env.example)

**Remediation:**
1. Integrate AWS Secrets Manager. Load `aria/production` secret at startup.
2. Use ECS task definition `secrets:` references (not `environment:`) in production.
3. Enable automatic rotation for DB password (30-day cycle via Secrets Manager).
4. Add `KMS_KEY_ARN` to config for T-002.

```python
# backend/app/config.py — add loader
import boto3, json, os

def _load_aws_secrets() -> dict:
    if os.getenv("APP_ENV") != "production":
        return {}
    client = boto3.client("secretsmanager", region_name=os.getenv("AWS_REGION", "us-east-1"))
    value = client.get_secret_value(SecretId="aria/production")
    return json.loads(value["SecretString"])
```

**New Files Required:** None
**Config Required:** `KMS_KEY_ARN`, `SECRETS_MANAGER_SECRET_NAME` in config + env example

---

### T-004 — Debug Mode Auto-Grants ADMIN Role to All Users
**Risk:** 🔴 CRITICAL
**Regulation:** 45 CFR §164.312(a)(1) — Access Control, §164.308(a)(3) — Workforce Access
**Status:** 🔲 Open

**Description:**
In `dependencies.py`, when `DEBUG=true` and the JWT has no `custom:agency_id` claim, the system silently promotes the user to `ADMIN` role. If `DEBUG=true` reaches production — even in staging — any authenticated user gets unrestricted read/write across all agencies.

**Affected Files:**
- [backend/app/core/dependencies.py](backend/app/core/dependencies.py) — lines where debug bypass occurs
- [backend/app/main.py](backend/app/main.py) — needs startup assertion

**Remediation:**

```python
# backend/app/core/dependencies.py — fix debug bypass
if settings.DEBUG and settings.APP_ENV == "development":
    if not self.agency_id:
        self.agency_id = settings.DEV_AGENCY_ID
    # Never auto-promote to ADMIN — role must come from JWT
else:
    if not self.agency_id:
        raise HTTPException(status_code=401, detail="Token missing agency claim")

# backend/app/main.py — add startup guard
@app.on_event("startup")
async def validate_production_config():
    if os.getenv("APP_ENV") == "production":
        assert not settings.DEBUG, "FATAL: DEBUG=true in production"
        assert settings.USE_BEDROCK, "FATAL: USE_BEDROCK=false — PHI would leave HIPAA BAA boundary"
```

---

### T-005 — Incomplete Audit Logging on PHI-Access Endpoints
**Risk:** 🟠 HIGH
**Regulation:** 45 CFR §164.312(b) — Audit Controls, §164.308(a)(1)(ii)(D)
**Status:** 🔲 Open

**Description:**
The `AuditLog` model and `AuditLogger` service are excellent. But most PHI endpoints don't call them. `GET /claims/{id}`, `PATCH /claims/{id}/approve`, analytics endpoints, appeals endpoints, and agency endpoints have no audit entries.

**Endpoints Missing Audit Coverage:**

| Endpoint | PHI Accessed | Priority |
|---|---|---|
| `GET /claims/queue` | Full claim + codes | High |
| `GET /claims/{id}` | Full claim + clinical context | **Critical** |
| `PATCH /claims/{id}/approve` | Code edits + reviewer identity | **Critical** |
| `GET /analytics/dashboard/{id}` | Revenue, denial, volume | Medium |
| `POST /appeals/{claim_id}` | Appeal generation | High |
| `GET /appeals/{id}` | Letter text | High |
| `GET /agencies/{id}` | Profile + FHIR secrets | High |

**Affected Files:**
- [backend/app/api/v1/endpoints/claims.py](backend/app/api/v1/endpoints/claims.py)
- [backend/app/api/v1/endpoints/appeals.py](backend/app/api/v1/endpoints/appeals.py)
- [backend/app/api/v1/endpoints/analytics.py](backend/app/api/v1/endpoints/analytics.py)
- [backend/app/api/v1/endpoints/agencies.py](backend/app/api/v1/endpoints/agencies.py)

**Remediation:**
Create `backend/app/core/audit_decorator.py` with an `@audit_phi_access` decorator. Apply to all endpoints above. For `PATCH /claims/{id}/approve`, include pre/post code diff in metadata. See CLAUDE.md compliance sprint for implementation details.

**New Files Required:** `backend/app/core/audit_decorator.py`

---

### T-006 — Redis Has No Authentication or TLS
**Risk:** 🟠 HIGH
**Regulation:** 45 CFR §164.312(e)(1) — Transmission Security
**Status:** 🔲 Open

**Description:**
Redis is configured with `redis-server --appendonly yes` — no `requirepass`, no TLS, no ACLs. Celery task queues flow through Redis. While task payloads use only IDs, a compromised Redis allows task injection (e.g., triggering claim submissions) and reveals processing volumes.

**Affected Files:**
- [docker-compose.yml](docker-compose.yml)
- [backend/app/workers/celery_app.py](backend/app/workers/celery_app.py)

**Remediation:**
1. Production: use AWS ElastiCache for Redis with in-transit encryption, at-rest encryption, AUTH token, VPC-only access.
2. Add config validator:

```python
# config.py
@validator("REDIS_URL")
def validate_redis_production(cls, v, values):
    if values.get("APP_ENV") == "production":
        assert v.startswith("rediss://"), "Production Redis must use TLS (rediss://)"
    return v
```

---

### T-007 — PHI May Leak Through Exception Log Messages
**Risk:** 🟠 HIGH
**Regulation:** 45 CFR §164.308(a)(1)(ii)(D), §164.514(b) — Minimum Necessary
**Status:** 🔲 Open

**Description:**
`logger.error("... %s", e)` in `submission_worker.py`, `clearinghouse.py`, and other services logs raw exception messages. Exceptions from claim serialization or clearinghouse API responses can contain patient names, MBIs, diagnosis codes, or claim data.

**Affected Files:**
- [backend/app/workers/submission_worker.py](backend/app/workers/submission_worker.py)
- [backend/app/services/clearinghouse.py](backend/app/services/clearinghouse.py)
- [backend/app/workers/ingestion_worker.py](backend/app/workers/ingestion_worker.py)

**Remediation:**
Create `backend/app/services/phi_redactor.py` with regex-based PHI stripping. Apply `redact_exception(e)` before all error log calls that process claim or patient data.

**New Files Required:** `backend/app/services/phi_redactor.py`

---

### T-008 — No TLS 1.2+ Enforcement for External API Calls
**Risk:** 🟠 HIGH
**Regulation:** 45 CFR §164.312(e)(2)(ii) — Encryption in Transit
**Status:** 🔲 Open

**Description:**
`FHIRClient` and `ClearinghouseClient` use default `httpx.AsyncClient()` settings. While httpx validates certs by default, TLS 1.0/1.1 are not explicitly disabled, and there is no mechanism to detect or alert on certificate changes for PHI-transmitting endpoints.

**Affected Files:**
- [backend/app/services/fhir_client.py](backend/app/services/fhir_client.py)
- [backend/app/services/clearinghouse.py](backend/app/services/clearinghouse.py)

**Remediation:**
Create a shared `_create_hipaa_client()` factory that sets `ssl.TLSVersion.TLSv1_2` as minimum and `CERT_REQUIRED`. Both clients should use this factory.

**New Files Required:** Add helper to `backend/app/core/http_client.py`

---

### T-009 — JWKS Cache Has No TTL (Stale Keys Accepted)
**Risk:** 🟡 MODERATE
**Regulation:** 45 CFR §164.312(d) — Person Authentication
**Status:** 🔲 Open

**Description:**
The Cognito JWKS (public key set) is cached globally with no expiration. AWS rotates Cognito signing keys periodically. Stale cache can cause all auth to fail or, in edge cases, accept tokens signed with a rotated key.

**Affected Files:**
- [backend/app/core/security.py](backend/app/core/security.py)

**Remediation:**
Replace dict cache with a `JWKSCache` class using a 24-hour TTL and an asyncio lock to prevent stampede on refresh.

---

### T-010 — Direct Anthropic API Usable Without HIPAA BAA
**Risk:** 🟠 HIGH
**Regulation:** 45 CFR §164.308(b) — Business Associate Contracts
**Status:** 🔲 Open

**Description:**
`bedrock_client.py` supports `USE_BEDROCK=false`, which routes PHI-containing clinical notes to `api.anthropic.com` without a HIPAA BAA. The default is `true`, but there is no enforcement preventing production use of the direct path.

**Affected Files:**
- [backend/app/services/bedrock_client.py](backend/app/services/bedrock_client.py)

**Remediation:**
Hard-fail in `get_ai_client()` if `APP_ENV=production` and `USE_BEDROCK=false`.

---

### H-001 — No Breach Detection Mechanism
**Risk:** 🟠 HIGH
**Regulation:** HITECH Act §13402, 45 CFR §164.400-414
**Status:** 🔲 Open

**Description:**
No mechanism detects unusual access patterns, bulk data exports, or mass queries. An attacker with a valid JWT can enumerate all claims for an agency without triggering any alert.

**Remediation:**
1. Add CloudWatch custom metrics for PHI-access endpoints: count per user per hour.
2. Create alarms at 2× baseline that trigger SNS → PagerDuty.
3. Log `AUDIT_ANOMALY` audit events when thresholds exceeded.

**New Files Required:** `backend/app/middleware/anomaly_detection.py`

---

### H-002 — No Patient PHI Access Accounting Endpoint
**Risk:** 🟠 HIGH
**Regulation:** HITECH §13405(c) — Accounting of Disclosures
**Status:** 🔲 Open

**Description:**
HITECH grants patients the right to an accounting of disclosures of their PHI. There is no API endpoint to retrieve access records for a specific patient.

**Remediation:**
Add `GET /patients/{patient_id}/access-log` that queries `audit_logs` filtered by `resource_id = patient_id` and returns timestamped access records.

---

### H-003 — Audit Logs Not Immutable or Retained 6 Years
**Risk:** 🟡 MODERATE
**Regulation:** 45 CFR §164.316(b)(2) — Documentation Retention
**Status:** 🔲 Open

**Description:**
The `audit_logs` table in PostgreSQL has no Row Level Security preventing `DELETE` or `UPDATE`. HIPAA requires audit records for 6 years. A developer with DB access could tamper with or delete logs.

**Remediation:**
1. Apply PostgreSQL RLS: deny `DELETE` and `UPDATE` on `audit_logs` for app role.
2. Nightly export to S3 with Object Lock (WORM, 6-year retention).
3. Add Alembic migration for the RLS policy.

---

### H-004 — No Documented PHI Encryption Standard
**Risk:** 🟡 MODERATE
**Regulation:** HITECH Safe Harbor (45 CFR §164.402)
**Status:** 🔲 Open

**Description:**
HITECH Safe Harbor exempts properly encrypted breaches from notification requirements, but only if NIST-approved algorithms are documented and implemented. The codebase has no documented encryption policy.

**Remediation:**
Add encryption policy to this document (see Encryption Standards section below) and implement AES-256 everywhere PHI is stored or transmitted.

---

### C-001 — Claim Approval Lacks Immutable Code-Change Record
**Risk:** 🟠 HIGH
**Regulation:** False Claims Act (31 U.S.C. §3729), CMS IOM Pub. 100-08 Ch. 3
**Status:** 🔲 Open

**Description:**
When a reviewer approves a claim and edits codes, there is no immutable snapshot of: (a) what AI originally suggested, (b) what the reviewer changed to, (c) when, and (d) who. A CMS RAC audit would require this evidence.

**Affected Files:**
- [backend/app/api/v1/endpoints/claims.py](backend/app/api/v1/endpoints/claims.py) — `approve_claim` endpoint

**Remediation:**
At approval time, write an `AuditLog` entry with `action=CLAIM_APPROVED` and `metadata` containing the complete before/after code diff. Also write `claim.approved_codes_snapshot` (a new JSONB column, populated once, never updated).

---

### C-002 — Approved Codes in Mutable JSONB Column
**Risk:** 🟡 MODERATE
**Regulation:** CMS Medical Review Standards
**Status:** 🔲 Open

**Description:**
`claims.icd10_codes` is a JSONB column that can be overwritten at any time. A CMS auditor expects the originally approved code set to be preserved exactly as submitted.

**Remediation:**
Add `approved_codes_snapshot JSONB` column to claims via Alembic migration. Populate on approval, never update.

**New Migration Required:** `backend/alembic/versions/003_approved_codes_snapshot.py`

---

### C-003 — No Clinical Document Version Chain
**Risk:** 🟡 MODERATE
**Regulation:** 42 CFR §484.110 — Clinical Records
**Status:** 🔲 Open

**Description:**
`clinical_documents.raw_text` is overwritten on re-ingestion. Original clinical documentation must be preserved; amendments tracked separately.

**Remediation:**
Add `document_version INT` and `previous_version_id UUID FK` to `clinical_documents`. New ingestion of an existing document creates a new row rather than overwriting.

---

### A-001 — Clinical Notes Sent to AI Without PHI Minimization
**Risk:** 🟠 HIGH
**Regulation:** 45 CFR §164.514(d) — Minimum Necessary
**Status:** 🔲 Open

**Description:**
`nlp_engine.py` sends full raw clinical notes (containing patient names, DOBs, MBIs) to Claude. Only clinical content is needed for coding. Unnecessary direct identifiers are transmitted to the AI model.

**Affected Files:**
- [backend/app/services/nlp_engine.py](backend/app/services/nlp_engine.py)
- [backend/app/services/coding_engine.py](backend/app/services/coding_engine.py)

**Remediation:**
Create `backend/app/services/phi_minimizer.py` that strips direct identifiers (names, DOBs, MBIs, MRNs) from clinical text before AI submission, retaining clinical content.

**New Files Required:** `backend/app/services/phi_minimizer.py`

---

### A-002 — AI Coding Requests Not Logged for Audit Trail
**Risk:** 🟡 MODERATE
**Regulation:** CMS Medical Review; 45 CFR §164.312(b)
**Status:** 🔲 Open

**Description:**
When Claude assigns ICD-10 codes, the prompt and response are not persisted. A RAC auditor asking "what clinical evidence did the AI use to assign I63.411?" has no traceable answer beyond `supporting_text` in JSONB.

**Remediation:**
Log `AuditAction.AI_CODING_REQUEST` entries with `prompt_hash` (SHA-256, not the prompt itself), model ID, token count, and code count. This creates a non-PHI audit trail of every AI coding decision.

---

### A-003 — Chat Endpoint Accepts Freeform PHI from Users
**Risk:** 🟡 MODERATE
**Regulation:** 45 CFR §164.514(d) — Minimum Necessary
**Status:** 🔲 Open

**Description:**
The ARIA chat endpoint encourages discussing specific claims. A user could paste a patient MBI, name, or diagnosis directly into the chat. No sanitization occurs before the message reaches the AI model.

**Affected Files:**
- [backend/app/api/v1/endpoints/chat.py](backend/app/api/v1/endpoints/chat.py)
- [frontend/src/components/ARIAChat.tsx](frontend/src/components/ARIAChat.tsx)

**Remediation:**
Apply `phi_minimizer.minimize_for_ai()` to all chat messages on the backend. Add a visible disclaimer in the chat UI: "Do not enter patient names, MBIs, or dates of birth in this chat."

---

### I-001 — Docker Default Database Credentials
**Risk:** 🔴 CRITICAL
**Regulation:** 45 CFR §164.308(a)(5)(ii)(D) — Password Management
**Status:** 🔲 Open

**Description:**
`docker-compose.yml` contains `${POSTGRES_PASSWORD:-ariapassword}` — a publicly visible weak default. Any deployment that fails to set the env var uses a known password.

**Affected Files:**
- [docker-compose.yml](docker-compose.yml)

**Remediation:**
Replace all defaults with fail-fast syntax:

```yaml
POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?POSTGRES_PASSWORD must be set — no default allowed}
```

---

### I-002 — No Network Segmentation Between Services
**Risk:** 🟠 HIGH
**Regulation:** 45 CFR §164.312(e)(1)
**Status:** 🔲 Open

**Description:**
All Docker services share one network. The frontend container can reach the PostgreSQL port directly. In production VPC, the database must be isolated to a private subnet.

**Affected Files:**
- [docker-compose.yml](docker-compose.yml)

**Remediation:**
Split into `frontend-net`, `backend-net`, and `db-net` (internal: true). PostgreSQL and Redis reachable only from backend. See CLAUDE.md for full YAML.

---

### I-003 — Base Docker Images Not Pinned to SHA
**Risk:** 🟡 MODERATE
**Regulation:** Supply chain security
**Status:** 🔲 Open

**Remediation:**
Pin all base images to SHA256 digest in Dockerfiles. Enable ECR image scanning in CI/CD.

---

### I-004 — No ECS Secrets Manager Integration
**Risk:** 🟠 HIGH
**Regulation:** §164.308(a)(4)
**Status:** 🔲 Open

**Description:**
Production ECS task definitions will inherit the same env-var pattern from docker-compose. Secrets must be referenced from AWS Secrets Manager in the ECS task definition, not passed as environment variables.

**Remediation:**
ECS task definition must use `secrets:` block (Secrets Manager ARN references) for all sensitive values. Never use `environment:` for secrets in ECS.

---

## New Files Required by Compliance Sprint

| File | Purpose | Addresses |
|---|---|---|
| `backend/app/services/kms_service.py` | KMS encrypt/decrypt for FHIR secrets | T-002 |
| `backend/app/services/phi_redactor.py` | Regex PHI stripping from log messages | T-007 |
| `backend/app/services/phi_minimizer.py` | Strip direct identifiers before AI calls | A-001, A-003 |
| `backend/app/core/http_client.py` | TLS 1.2+ enforced httpx factory | T-008 |
| `backend/app/core/audit_decorator.py` | `@audit_phi_access` decorator | T-005 |
| `backend/app/middleware/anomaly_detection.py` | Breach detection thresholds | H-001 |
| `backend/alembic/versions/003_approved_codes_snapshot.py` | Adds immutable snapshot column to claims | C-002 |
| `backend/alembic/versions/004_document_versioning.py` | Adds version chain to clinical_documents | C-003 |
| `backend/alembic/versions/005_audit_log_rls.py` | PostgreSQL RLS on audit_logs | H-003 |

---

## Business Associate Agreements (BAA) Tracker

| Vendor | PHI Transmitted | BAA Required | BAA Status |
|---|---|---|---|
| AWS (all services) | Yes — RDS, S3, Bedrock, SES | Yes | 🔲 Sign via AWS Artifact |
| Anthropic (direct API) | Yes — if USE_BEDROCK=false | Yes | ⛔ Not available — use Bedrock only |
| AWS Bedrock (Claude) | Yes — clinical notes | Covered under AWS BAA | ✅ Covered when AWS BAA signed |
| Waystar | Yes — 837 claims | Yes | 🔲 Obtain from Waystar |
| Change Healthcare | Yes — ERA files | Yes | 🔲 Obtain from CHC |
| FHIR EHR (per agency) | Yes — patient records | Yes | 🔲 Per-agency BAA required |
| Cognito / Auth0 | JWT only (no PHI) | No | ✅ N/A |

---

## Encryption Standards Policy

Per NIST SP 800-111 and HITECH Safe Harbor requirements:

| Data Location | Required Algorithm | Status |
|---|---|---|
| PostgreSQL at rest | AES-256 (AWS RDS CMK) | 🔲 Not configured |
| S3 clinical documents | AES-256-S3 (SSE-KMS) | 🔲 Verify bucket policy |
| S3 ERA files | AES-256-S3 (SSE-KMS) | 🔲 Verify bucket policy |
| Redis at rest | AES-256 (ElastiCache) | 🔲 Not configured |
| DB connection (transit) | TLS 1.2+ | 🔲 Not enforced |
| External API calls | TLS 1.2+ | 🔲 Not enforced |
| FHIR secret in DB | AES-256 (KMS envelope) | 🔲 Not implemented |
| Backups | AES-256 (RDS backup encryption) | 🔲 Follows RDS config |

---

## Minimum Necessary PHI Rule (§164.514(d))

The following data minimization rules must be applied before any PHI transmission:

1. **AI prompts:** Strip patient name, DOB, MBI, MRN, SSN. Retain diagnosis language and clinical observations.
2. **Log messages:** Never include patient name, DOB, MBI, MRN. Use patient_id (UUID) only.
3. **Error responses:** Return generic messages to clients. Detailed errors go to logs only (after redaction).
4. **Chat endpoint:** Strip direct identifiers before forwarding user message to AI model.
5. **Analytics API:** Return aggregate counts and rates only. No individual patient records.

---

## Audit Log Coverage Requirements

Every PHI access must produce an `AuditLog` entry containing:
- `actor_id` (user ID from JWT)
- `actor_email`
- `agency_id`
- `action` (from `AuditAction` enum)
- `resource_type` + `resource_id`
- `result` (SUCCESS / FAILURE / DENIED)
- `ip_address` (from X-Forwarded-For or direct)
- `timestamp` (server-side, UTC)

Required actions not yet in `AuditAction` enum:
- `CLAIM_VIEW` — any read of a single claim's full detail
- `CLAIM_APPROVED` — reviewer approves with code edits recorded
- `CLAIM_REJECTED` — reviewer rejects
- `APPEAL_GENERATED` — AI generates appeal letter
- `APPEAL_VIEWED` — letter text accessed
- `PATIENT_RECORD_ACCESSED` — any read of patient demographics
- `AI_CODING_REQUEST` — clinical note sent to AI for coding
- `FHIR_PULL_INITIATED` — agency FHIR sync triggered
- `BULK_EXPORT` — mass data export (triggers anomaly check)

---

## Incident Response Checklist (Breach Protocol)

When a potential PHI breach is detected:

1. **Contain** — revoke affected JWT tokens via Cognito; isolate affected services
2. **Assess** — query `audit_logs` for the actor's activity in the 24 hours prior
3. **Count affected** — identify all `patient_id` values accessed by the actor
4. **Classify** — was data encrypted at rest? If AES-256 per NIST, may qualify for Safe Harbor
5. **Notify** — if ≥1 patient affected: notify within 60 days (HITECH §13402)
6. **Report to HHS** — via HHS Breach Portal; if ≥500 patients, also notify media
7. **Document** — preserve all audit logs to S3 WORM immediately; do not modify DB

---

## Pre-Production HIPAA Readiness Checklist

**All items must be checked before any real patient data enters the system:**

### Critical (Production Blockers)
- [ ] T-001 — RDS encryption at rest enabled (CMK)
- [ ] T-002 — FHIR secrets encrypted via KMS before DB storage
- [ ] T-003 — AWS Secrets Manager integrated; no secrets in .env in production
- [ ] T-004 — Debug ADMIN bypass removed; production startup assertion added
- [ ] T-005 — All PHI endpoints have audit log entries (claims approve/view, appeals, analytics)
- [ ] T-010 — Direct Anthropic API blocked in production
- [ ] I-001 — Docker default credentials removed

### High Priority (Pre-First Patient)
- [ ] T-006 — Redis AUTH + TLS (ElastiCache in production)
- [ ] T-007 — PHI redactor applied to all exception logging
- [ ] T-008 — TLS 1.2+ enforced for Waystar and FHIR clients
- [ ] A-001 — PHI minimizer applied before all AI calls
- [ ] A-003 — Chat PHI sanitization + UI disclaimer
- [ ] C-001 — Claim approval creates immutable audit snapshot
- [ ] H-001 — CloudWatch anomaly alerts active
- [ ] I-002 — Network segmentation (VPC private subnets for DB/Redis)
- [ ] I-004 — ECS task definitions use Secrets Manager references

### Required Before Scale (First 60 Days)
- [ ] T-009 — JWKS cache TTL implemented
- [ ] H-002 — Patient access accounting endpoint live
- [ ] H-003 — Audit log RLS + S3 WORM archival running
- [ ] C-002 — Approved codes snapshot column added
- [ ] C-003 — Document versioning implemented
- [ ] A-002 — AI coding requests logged to audit trail
- [ ] I-003 — Docker images pinned to SHA digests
- [ ] BAA with AWS signed via AWS Artifact
- [ ] BAA with Waystar obtained
- [ ] Penetration test completed
- [ ] HIPAA Security Risk Analysis documented
- [ ] HIPAA Security Officer designated
