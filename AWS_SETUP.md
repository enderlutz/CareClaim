# AWS Setup Guide — Auth (Cognito) + HIPAA-Compliant Backend

> Everything below is what **you** need to do in AWS / your environment.
> All code changes are already done in the codebase.

---

## Part 1 — AWS Cognito (Authentication)

### 1.1 Create a User Pool

1. Go to [console.aws.amazon.com](https://console.aws.amazon.com) → **Amazon Cognito** → **Create user pool**
2. **Step 1 — Sign-in experience**
   - Sign-in options: ✅ Email
3. **Step 2 — Security requirements**
   - Password policy: Cognito defaults are fine (8+ chars, uppercase, number, symbol)
   - MFA: **Required** → ✅ Authenticator app + ✅ SMS text message
     > HIPAA §164.312(d) requires user verification. MFA satisfies this.
   - User account recovery: ✅ Email only
4. **Step 3 — Sign-up experience**
   - Self-registration: **Enabled** (or disable if you want admin-only provisioning)
   - Required attributes: ✅ `email`, ✅ `name`
   - Custom attributes (click **Add attribute**):
     - Name: `agency_id` | Type: String | Mutable: Yes
       > This maps to `custom:agency_id` in JWTs — how ARIA knows which agency a user belongs to
5. **Step 4 — Message delivery**
   - Email: **Send email with Cognito** (free, fine for dev)
   - For production: switch to Amazon SES with a verified domain
6. **Step 5 — Integrate your app**
   - User pool name: `aria-production` (or `aria-dev` for dev)
   - Hosted UI: ✅ **Use the Cognito Hosted UI**
   - Domain:
     - Choose **Cognito domain**
     - Prefix: `aria-careclaim` → results in `aria-careclaim.auth.us-east-1.amazoncognito.com`
   - App client name: `aria-web`
   - App type: **Public client** (no client secret — it's a browser SPA)
   - Allowed callback URLs:
     ```
     http://localhost:3000/
     https://app.aria.careclaim.ai/
     ```
   - Allowed sign-out URLs:
     ```
     http://localhost:3000/
     https://app.aria.careclaim.ai/
     ```
   - OAuth 2.0 grant types: ✅ Authorization code grant (PKCE)
   - OpenID Connect scopes: ✅ OpenID, ✅ Email, ✅ Profile
7. **Step 6 — Review and create** → click **Create user pool**

---

### 1.2 Copy IDs into environment files

After creation, grab these values:

| Where to find it | Value |
|---|---|
| User Pool → Overview → User pool ID | `us-east-1_XXXXXXXXX` |
| App integration → App clients → your client → Client ID | `xxxxxxxxxxxxxxxxxxxx` |
| App integration → Domain | `aria-careclaim.auth.us-east-1.amazoncognito.com` |

**Edit `frontend/.env.local`:**
```dotenv
NEXT_PUBLIC_COGNITO_USER_POOL_ID=us-east-1_XXXXXXXXX
NEXT_PUBLIC_COGNITO_CLIENT_ID=xxxxxxxxxxxxxxxxxxxx
NEXT_PUBLIC_COGNITO_DOMAIN=aria-careclaim.auth.us-east-1.amazoncognito.com
NEXT_PUBLIC_BASE_URL=https://app.aria.careclaim.ai   # or http://localhost:3000 for dev
```

**Edit root `.env`** (read by the Docker backend):
```dotenv
COGNITO_USER_POOL_ID=us-east-1_XXXXXXXXX
COGNITO_CLIENT_ID=xxxxxxxxxxxxxxxxxxxx
COGNITO_REGION=us-east-1
```

---

### 1.3 Create your first admin user

1. User pool → **Users** tab → **Create user**
2. Email: your email address
3. Temporary password: set one; user will be prompted to change it on first login
4. After creation → click the user → **Add user to group**
5. Groups → create a group named `admin` → add your user
   > The `cognito:groups` claim in the JWT is how ARIA reads roles (`admin`, `coder`, `reviewer`, etc.)

---

### 1.4 Assign agency_id to a user

1. User pool → Users → click a user → **Edit user attributes**
2. Add: `custom:agency_id` = `00000000-0000-0000-0000-000000000001`
   > This is how ARIA routes users to the correct agency's data

---

### 1.5 SSO (Enterprise identity providers — optional)

Allows agency staff to log in with their existing Google Workspace, Microsoft Entra (Azure AD), or Okta credentials.

1. User pool → **Sign-in experience** tab → **Federated identity provider sign-in** → **Add an identity provider**
2. Choose provider type:
   - **SAML 2.0** — for Microsoft Entra, Okta, Ping
   - **OpenID Connect (OIDC)** — for Google Workspace, generic OIDC providers
3. Map Cognito attributes to provider attributes:
   | Cognito attribute | SAML attribute (example for Entra) |
   |---|---|
   | `email` | `http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress` |
   | `name` | `http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name` |
4. Go to App Client → **Hosted UI** → **Edit** → add the new IdP under **Identity providers**
5. No code changes needed — Amplify routes SSO through the same Hosted UI

---

### 1.6 Enable Advanced Security (HIPAA)

1. User pool → **App integration** → **Advanced security features**
2. Enable: **Essentials tier** (or Full — Essentials is free, Full is ~$0.05/MAU)
   - ✅ Compromised credential detection
   - ✅ Adaptive authentication (blocks suspicious sign-in attempts)
   > HIPAA §164.312(a)(1) Access control — this satisfies anomaly-based access restriction

---

## Part 2 — AWS Backend Infrastructure (HIPAA-Compliant)

### 2.1 Sign the AWS HIPAA BAA

This is the most important step — **must be done before storing or processing any PHI**.

1. AWS Console → top-right account menu → **Support** → **Support Center**
2. **Create case** → **Account and billing** → **HIPAA-related queries**
3. Subject: "Request to execute Business Associate Agreement"
4. AWS will reply within 1 business day with the BAA for electronic signature
5. The BAA covers all HIPAA-eligible services including: **Cognito, Bedrock, RDS, S3, EC2, VPC, CloudWatch, SecretsManager, and more**

---

### 2.2 Enable CloudTrail (Audit Logging)

HIPAA §164.312(b) requires audit controls on all systems containing PHI.

1. AWS Console → **CloudTrail** → **Create trail**
2. Trail name: `aria-hipaa-audit`
3. Storage location: create a new S3 bucket named `aria-audit-logs-{your-account-id}`
4. ✅ Enable log file validation
5. ✅ Enable CloudWatch Logs integration (log group: `/aws/cloudtrail/aria`)
6. Event types: ✅ Management events + ✅ Data events (S3 + RDS)
7. Click **Create trail**

> Set S3 lifecycle rule on audit bucket: transition to **Glacier** after 90 days, retain for **6 years minimum** (HIPAA requirement).

---

### 2.3 Deploy the Backend on AWS (Recommended: ECS Fargate)

The existing Docker backend (`backend/Dockerfile`) deploys directly to ECS with no changes.

#### 2.3.1 Create a VPC

1. AWS Console → **VPC** → **Create VPC**
2. Choose **VPC and more** (auto-creates subnets, route tables, NAT gateway)
3. Name: `aria-vpc`
4. IPv4 CIDR: `10.0.0.0/16`
5. Availability Zones: 2
6. Public subnets: 2 (for load balancer)
7. Private subnets: 2 (for ECS tasks + RDS — **PHI must stay in private subnets**)
8. NAT gateways: 1 per AZ
9. Create

#### 2.3.2 Create RDS PostgreSQL (replaces local Docker postgres)

1. **RDS** → **Create database**
2. Engine: **PostgreSQL 16** + enable **pgvector** extension (same as dev)
3. Template: **Production**
4. DB instance identifier: `aria-postgres`
5. Credentials: use **AWS Secrets Manager** (auto-rotate every 30 days)
6. Instance type: `db.t3.medium` to start
7. Storage: 100 GB GP3, ✅ **Enable storage encryption** (KMS — required for HIPAA)
8. Connectivity:
   - VPC: `aria-vpc`
   - DB subnet group: private subnets only
   - Public access: **No**
9. Security group: allow port 5432 only from ECS task security group
10. Additional configuration:
    - ✅ Enable automated backups (retention: 35 days)
    - ✅ Enable deletion protection
    - ✅ Enable Performance Insights
    - ✅ Enable Enhanced Monitoring
    - Maintenance window: set a low-traffic window

#### 2.3.3 Create ElastiCache Redis (replaces local Docker redis)

1. **ElastiCache** → **Create cluster** → **Redis OSS**
2. Cluster name: `aria-redis`
3. Node type: `cache.t3.micro` to start
4. Subnets: private subnets
5. ✅ **Encryption at rest** + ✅ **Encryption in transit** (TLS)
6. Security group: allow port 6379 only from ECS task security group

#### 2.3.4 Create ECR Repository and Push Images

```bash
# Authenticate Docker to ECR
aws ecr get-login-password --region us-east-1 | \
  docker login --username AWS --password-stdin \
  <your-account-id>.dkr.ecr.us-east-1.amazonaws.com

# Create repos
aws ecr create-repository --repository-name aria-backend --region us-east-1
aws ecr create-repository --repository-name aria-celery --region us-east-1

# Build and push backend
docker build -t aria-backend ./backend
docker tag aria-backend:latest <account-id>.dkr.ecr.us-east-1.amazonaws.com/aria-backend:latest
docker push <account-id>.dkr.ecr.us-east-1.amazonaws.com/aria-backend:latest

# Build and push celery worker (same Dockerfile, different CMD)
docker tag aria-backend:latest <account-id>.dkr.ecr.us-east-1.amazonaws.com/aria-celery:latest
docker push <account-id>.dkr.ecr.us-east-1.amazonaws.com/aria-celery:latest
```

#### 2.3.5 Create ECS Cluster + Task Definitions

1. **ECS** → **Clusters** → **Create cluster**
   - Name: `aria-cluster`
   - Infrastructure: ✅ AWS Fargate (serverless — no EC2 to patch)

2. **Task Definitions** → **Create new task definition**
   - Family: `aria-backend`
   - Launch type: **Fargate**
   - CPU: 1 vCPU | Memory: 2 GB
   - Container: `aria-backend`
     - Image URI: `<account-id>.dkr.ecr.us-east-1.amazonaws.com/aria-backend:latest`
     - Port mappings: 8000 TCP
     - Environment variables: pull from **AWS Secrets Manager** (see §2.4)
   - Logging: **awslogs** → log group `/ecs/aria-backend`

3. Repeat for `aria-celery` task (same image, override CMD to `celery -A app.workers.celery_app worker`)

4. **Services** → **Create service** for each task
   - Assign to private subnets
   - Attach an Application Load Balancer (public subnets) in front of `aria-backend`
   - Health check path: `/health`

---

### 2.4 Secrets Manager (Store All Credentials)

Never store secrets in environment variables directly — use Secrets Manager.

1. **Secrets Manager** → **Store a new secret**
2. Type: **Other type of secret**
3. Create one secret named `aria/production` with all key-value pairs:
   ```
   DATABASE_URL          = postgresql+asyncpg://...@aria-postgres.xxx.rds.amazonaws.com:5432/aria
   REDIS_URL             = rediss://aria-redis.xxx.cache.amazonaws.com:6379
   COGNITO_USER_POOL_ID  = us-east-1_XXXXXXXXX
   COGNITO_CLIENT_ID     = xxxxxxxxxxxxxxxxxxxx
   COGNITO_REGION        = us-east-1
   AWS_REGION            = us-east-1
   SECRET_KEY            = (generate: openssl rand -hex 32)
   ```
4. Enable **automatic rotation** (every 30 days for database credentials)
5. Grant ECS task IAM role `secretsmanager:GetSecretValue` permission on this secret

---

### 2.5 S3 for Document Storage

1. **S3** → **Create bucket**
2. Bucket name: `aria-documents-{your-account-id}`
3. Region: `us-east-1`
4. Block all public access: ✅ **Yes**
5. Versioning: ✅ **Enabled** (protects against accidental deletion of PHI)
6. Default encryption: ✅ **SSE-KMS** (use AWS managed CMK or create your own)
7. Object Lock: ✅ **Enabled** in Compliance mode (prevents deletion — HIPAA retention)
8. Lifecycle rule: transition to Glacier after 90 days, expire after 7 years

---

### 2.6 WAF (Web Application Firewall)

1. **AWS WAF** → **Create web ACL**
2. Name: `aria-waf`
3. Associate with your Application Load Balancer
4. Add managed rule groups:
   - ✅ AWS Core rule set (CRS)
   - ✅ AWS Known bad inputs
   - ✅ AWS SQL injection protection
   - ✅ AWS Rate limiting (set to 2000 requests/5 minutes per IP)

---

### 2.7 Enable GuardDuty + Security Hub

HIPAA requires monitoring for unauthorized access attempts.

1. **GuardDuty** → **Get started** → **Enable GuardDuty** (one click)
   - Monitors CloudTrail, VPC Flow Logs, DNS logs for threats automatically
2. **Security Hub** → **Get started** → **Enable Security Hub**
   - Enable standards: ✅ **AWS Foundational Security Best Practices** + ✅ **HIPAA Security Rule**
   - This gives you a continuous HIPAA compliance score and findings dashboard

---

### 2.8 Enable Encryption at Rest (KMS)

1. **KMS** → **Create key**
2. Key type: **Symmetric**, usage: **Encrypt and decrypt**
3. Alias: `alias/aria-hipaa`
4. Key administrators: your IAM admin role
5. Key usage: ECS task role, RDS, S3, ElastiCache
6. Apply this key to: RDS (re-encrypt if already created), S3 bucket, CloudTrail logs, SecretsManager

---

### 2.9 VPC Flow Logs

1. **VPC** → select `aria-vpc` → **Flow logs** tab → **Create flow log**
2. Filter: **All** (Accept + Reject)
3. Destination: **CloudWatch Logs** → log group `/vpc/aria-flowlogs`
4. IAM role: create a new role with `logs:CreateLogGroup`, `logs:PutLogEvents`

> Flow logs provide network-level audit trail required by HIPAA §164.312(b).

---

## Part 3 — HIPAA Compliance Checklist Summary

| # | Control | Requirement | Status |
|---|---|---|---|
| 1 | AWS BAA signed | Must be done before any PHI in AWS | 🔴 Do first |
| 2 | Cognito MFA required | HIPAA §164.312(d) | 🔴 Configure in User Pool |
| 3 | Cognito Advanced Security | Adaptive auth / anomaly detection | 🟡 Enable Essentials |
| 4 | RDS encrypted at rest (KMS) | HIPAA §164.312(a)(2)(iv) | 🔴 Enable on creation |
| 5 | Redis TLS + encryption | HIPAA §164.312(e)(2)(ii) | 🔴 Enable on creation |
| 6 | S3 SSE-KMS + versioning | HIPAA §164.312(a)(2)(iv) | 🔴 Enable on creation |
| 7 | S3 Object Lock (compliance mode) | Retention / non-repudiation | 🟡 Recommended |
| 8 | CloudTrail enabled (all regions) | HIPAA §164.312(b) Audit controls | 🔴 Required |
| 9 | Audit logs retained 6+ years | HIPAA audit retention | 🔴 Set S3 lifecycle |
| 10 | VPC Flow Logs | Network-level audit trail | 🟡 Recommended |
| 11 | No PHI in public subnets | Minimum necessary / access control | 🔴 Architecture requirement |
| 12 | Secrets in Secrets Manager | No plaintext credentials | 🔴 Before production |
| 13 | GuardDuty enabled | Threat detection | 🔴 One click |
| 14 | Security Hub + HIPAA standard | Continuous compliance monitoring | 🟡 Recommended |
| 15 | WAF on ALB | HIPAA §164.312(e)(1) Transmission security | 🟡 Recommended |
| 16 | Audit log table in app DB | App-level PHI access logging (already built) | ✅ Done in code |
| 17 | Security headers (HSTS, CSP) | Transmission security | ✅ Done in next.config |
| 18 | HIPAA session timeouts (8hr / 30min idle) | §164.312(a)(2)(iii) | ✅ Done in Cognito config |
| 19 | SOC 2 Type II (AWS side) | AWS infrastructure already certified | ✅ AWS covers this |
| 20 | Penetration test | Pre-launch security validation | 🔵 Hire a vendor |

**Legend:** 🔴 Required before PHI in prod &nbsp;|&nbsp; 🟡 Strongly recommended &nbsp;|&nbsp; 🔵 Pre-launch &nbsp;|&nbsp; ✅ Already done

---

## Quick Start Order

```
1. Sign AWS BAA                       ← legal requirement, do today
2. Create Cognito User Pool + App     ← unblocks login
3. Fill .env.local + root .env        ← unblocks dev testing
4. Enable GuardDuty + CloudTrail      ← 5 minutes, one click each
5. Create RDS + ElastiCache in VPC    ← replace Docker for staging
6. Push images to ECR + deploy ECS    ← replace Docker for production
7. Move secrets to Secrets Manager    ← before any real user data
8. Enable WAF + Security Hub          ← final hardening
```
