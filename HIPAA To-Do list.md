# HIPAA Compliance To-Do List
### CareClaim / ARIA — Autonomous Revenue Intelligence Agent

Last updated: March 2, 2026

---

## Legend
- ✅ Done (implemented in codebase)
- 🔴 Must complete before handling real patient data
- 🟡 Required before going to production
- 🔵 Recommended / enterprise-buyer expectation

---

## ✅ Already Done (Code)

| Item | Details |
|------|---------|
| **Audit log table** | `audit_logs` table in PostgreSQL records every PHI access with actor, timestamp, IP, resource, and outcome. Satisfies HIPAA §164.312(b). |
| **PHI audit logging on all claims endpoints** | LIST, READ, APPROVE, REJECT, QUEUE all write audit entries automatically. |
| **Agency-scoped data access** | Every API query filters by `agency_id` from the JWT — Agency A can never see Agency B's patient data. |
| **Security headers on all responses** | `Cache-Control: no-store` (PHI never cached), `X-Frame-Options: DENY`, `X-Content-Type-Options`, `X-XSS-Protection`, `Strict-Transport-Security`. |
| **Error scrubbing** | 500 errors return "Internal server error" — stack traces and PHI are never leaked in responses. |
| **Role-based access control** | Admin, Coder, Reviewer roles enforced on every endpoint. |
| **HTTPS-only cookie config** | Auth0 session configured with `secure: true`, `httpOnly: true`, `SameSite: Lax`. |
| **Session timeout** | 8-hour absolute session, 30-minute idle timeout — satisfies §164.312(a)(2)(iii) Automatic Logoff. |
| **Rate limiting** | API rate-limited to prevent brute-force attacks on logins and PHI endpoints. |
| **No PHI in logs** | Structured logging (structlog) does not log request bodies or PHI fields. |

---

## 🔴 Must Do Before Touching Real Patient Data

### 1. Sign a BAA with Auth0
**What:** A Business Associate Agreement (BAA) is a legally required contract between you and every vendor that handles PHI on your behalf. Auth0 manages user authentication data.

**How:**
1. Upgrade to Auth0 **Business plan** (starts ~$240/month)
2. Go to Auth0 Dashboard → Settings → Compliance → Request BAA
3. Or contact: https://auth0.com/docs/secure/data-privacy-and-compliance/hipaa-compliance
4. Fill in credentials in `frontend/.env.local` once the BAA is signed

---

### 2. Sign a BAA with Anthropic ⚠️ Critical
**What:** ARIA sends patient clinical notes to Claude (Anthropic) for NLP extraction, ICD-10 coding, and appeal letter generation. This is PHI being processed by a third-party vendor — a BAA is legally required.

**How:**
1. Contact Anthropic Sales for **Enterprise plan** which includes HIPAA BAA
2. URL: https://www.anthropic.com/contact-sales
3. Request the HIPAA BAA specifically — not all enterprise plans include it by default
4. Update `ANTHROPIC_API_KEY` in `backend/.env` with your enterprise key once signed

**⚠️ Do not process real patient notes without this BAA in place.**

---

### 3. Sign a BAA with Your Cloud Hosting Provider
**What:** Wherever you deploy (AWS, GCP, Azure) must sign a BAA covering the servers, databases, and storage that hold PHI.

**How — Pick one:**

**Option A: AWS (Recommended)**
- AWS BAA is free and covered automatically under their standard agreement
- Submit via: AWS Console → Support → Create Case → Account and Billing → HIPAA BAA
- Use HIPAA-eligible services: RDS (PostgreSQL), ElastiCache (Redis), ECS or EKS (containers), S3
- Region: `us-east-1` or any US region

**Option B: Google Cloud**
- GCP BAA is also free
- Submit via: https://cloud.google.com/security/compliance/hipaa
- Use: Cloud SQL, Memorystore, GKE, Cloud Storage

**Do NOT deploy on:** Heroku (free/basic), Railway, Render, DigitalOcean without explicit BAA.

---

### 4. Enable MFA in Auth0
**What:** Multi-factor authentication is effectively required under HIPAA for ePHI access. Auth0 makes this straightforward.

**How:**
1. Auth0 Dashboard → Security → Multi-factor Auth
2. Enable **"Always require MFA"** (not just "optional")
3. Recommended factors: Authenticator app (TOTP), SMS as backup
4. Under **Actions**, add a rule to block login if MFA is not enrolled

---

### 5. Designate a Privacy Officer and Security Officer
**What:** HIPAA §164.308(a)(2) requires every covered entity/business associate to designate specific officers by name. This can be the same person (typically the founder at an early-stage company).

**How:**
1. Write a one-page internal document designating by name:
   - **Privacy Officer** — responsible for PHI policies and patient rights
   - **Security Officer** — responsible for technical safeguards and incident response
2. Store this document securely (e.g. in your company's legal/compliance folder)

---

### 6. Write a Breach Notification Plan
**What:** HIPAA §164.400 requires you to notify affected individuals within **60 days** of discovering a PHI breach. You need a documented plan before it happens.

**Minimum plan must include:**
- [ ] How you detect a breach (monitoring, alerting)
- [ ] Who is notified internally (Privacy Officer, legal, executive)
- [ ] Template notification letter to affected patients
- [ ] How to notify HHS: https://ocrportal.hhs.gov/ocr/breach/wizard_breach.jsf
- [ ] If >500 patients affected: notify HHS AND prominent media in the affected state
- [ ] Contact info for a HIPAA attorney

---

## 🟡 Required Before Production Launch

### 7. Configure Audit Log Retention (6-Year Minimum)
**What:** HIPAA §164.316(b)(2) requires audit logs to be retained for **at least 6 years**.

**How:**
- Set PostgreSQL database backup retention to **6+ years** on your hosting provider
- On AWS: RDS automated backups → set retention to maximum (35 days) + configure S3 export for long-term archival
- Consider a separate read-only `audit_logs` database user — audit records should be append-only, never deletable
- Add a database trigger or application-level guard to prevent `DELETE` on `audit_logs`

---

### 8. Enable Encryption at Rest for PostgreSQL
**What:** PHI stored in the database must be encrypted at rest (§164.312(a)(2)(iv)).

**How:**
- **AWS RDS**: Enable encryption when creating the RDS instance (checkbox at creation time — cannot be added later without migration)
- **Google Cloud SQL**: Encryption at rest is enabled by default
- **Self-hosted**: Use LUKS disk encryption on the server volume

---

### 9. Encrypt Document Storage (S3)
**What:** Clinical documents uploaded through ARIA (OASIS, progress notes) are stored in S3. These are PHI.

**How:**
1. AWS S3 → Bucket → Properties → Default encryption → Enable SSE-S3 or SSE-KMS
2. Add a bucket policy blocking all public access:
   ```json
   { "Effect": "Deny", "Principal": "*", "Action": "s3:*",
     "Condition": { "Bool": { "aws:SecureTransport": "false" } } }
   ```
3. Enable S3 access logging and send logs to a separate audit bucket

---

### 10. Add an Audit Log Viewer for Compliance Reports
**What:** HIPAA requires you to be able to produce audit reports when requested (e.g. patient requesting to know who accessed their record, or OCR investigation).

**How (code — not yet built):**
- Build an `/admin/audit-logs` page in the frontend (admin-only)
- Filter by: patient ID, actor, date range, action type
- Export to CSV for regulators
- This uses the existing `audit_logs` table — the data is already being collected

---

### 11. Vulnerability / Penetration Testing
**What:** Not explicitly required by HIPAA but expected by enterprise health system buyers and cyber liability insurers.

**How:**
- Use a service like **Cobalt**, **HackerOne**, or **Bishop Fox** for a formal pentest
- At minimum, run automated scans with **OWASP ZAP** (free) before launch
- Run `npm audit` and `pip-audit` regularly in CI/CD

---

## 🔵 Recommended (Enterprise Buyers Will Ask)

### 12. SOC 2 Type II Certification
**What:** Not required by HIPAA but almost universally required by health systems and large agencies before signing. It's an independent audit of your security controls.

**How:**
- Hire a SOC 2 auditor (Drata, Vanta, or Secureframe automate most of the evidence collection)
- Timeline: ~3–6 months for Type I, 6–12 months for Type II
- Cost: $15,000–$50,000 depending on auditor and automation level

---

### 13. Cyber Liability Insurance
**What:** Covers breach notification costs, legal fees, and regulatory fines if PHI is exposed.

**How:**
- Look for policies that explicitly cover HIPAA breaches
- Providers: Coalition, Chubb, AIG, Travelers
- Expect to show evidence of MFA, encryption at rest/in transit, and this compliance checklist

---

### 14. Employee Security Training
**What:** HIPAA §164.308(a)(5) requires workforce training on PHI handling.

**How:**
- Use a HIPAA training platform: **Compliancy Group**, **Accountable HQ**, or **KnowBe4**
- All employees who can access PHI must complete training annually
- Keep records of completion

---

## Quick-Reference: Vendor BAA Status

| Vendor | BAA Required? | How to Get It |
|--------|--------------|---------------|
| **Auth0** | ✅ Yes | Business plan → request in dashboard |
| **Anthropic (Claude)** | ✅ Yes — critical | Enterprise plan → contact sales |
| **AWS** | ✅ Yes | Free — submit via Support console |
| **Google Cloud** | ✅ Yes | Free — via GCP compliance portal |
| **Waystar (clearinghouse)** | ✅ Yes | Contact your Waystar account rep |
| **Change Healthcare** | ✅ Yes | Contact account rep |
| **GitHub (code)** | ⚠️ Only if PHI in repos | Keep repos PHI-free; use GitHub Enterprise if needed |

---

## Summary: Critical Path

```
1. Contact Anthropic Enterprise (BAA)       ← Blocks all real data processing
2. Sign up for Auth0 Business (BAA)         ← Blocks user logins with real users  
3. Choose cloud provider + get BAA          ← Blocks deployment
4. Enable MFA in Auth0                      ← Blocks production go-live
5. Designate Privacy/Security Officer       ← Legal requirement
6. Write Breach Notification Plan           ← Legal requirement
7. Enable DB + S3 encryption at rest        ← Technical requirement
8. Set audit log retention to 6+ years      ← Legal requirement
```

Once steps 1–6 are done, you are legally permitted to onboard your first pilot agency with real patient data.
