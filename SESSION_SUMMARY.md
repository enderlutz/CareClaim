# CareClaim Session Summary
**Date:** March 2, 2026  
**Scope:** AWS Bedrock migration, Auth0 → Cognito migration, live Cognito setup, login flow debugging

---

## 1. AWS Bedrock Migration

Migrated all AI service calls from the direct Anthropic SDK to AWS Bedrock.

**New file created:**
- `backend/app/services/bedrock_client.py` — Adapter wrapping `boto3` Bedrock Runtime, drop-in replacement for Anthropic client

**Services updated (all 5):**
- `backend/app/services/coding_engine.py`
- `backend/app/services/denial_predictor.py`
- `backend/app/services/nlp_engine.py`
- `backend/app/services/appeals.py`
- `backend/app/services/oasis_validator.py`

**Config changes:**
- `backend/app/config.py` — added `USE_BEDROCK: bool` flag
- `.env` — set `USE_BEDROCK=true`

---

## 2. Auth0 → AWS Cognito Migration (Code)

Fully removed `@auth0/nextjs-auth0` and replaced with AWS Amplify v6 + AWS Cognito.

### Frontend packages
```bash
# Removed
npm uninstall @auth0/nextjs-auth0

# Installed
npm install aws-amplify @aws-amplify/adapter-nextjs
```

### New files created
| File | Purpose |
|------|---------|
| `frontend/src/lib/amplify-config.ts` | Amplify v6 `ResourcesConfig` — User Pool, Client ID, OAuth/PKCE config |
| `frontend/src/lib/amplify-server-utils.ts` | `runWithAmplifyServerContext` for server-side token access |
| `frontend/src/components/ConfigureAmplify.tsx` | Client component that initializes Amplify once on app startup |
| `frontend/src/hooks/useCurrentUser.ts` | Drop-in for Auth0's `useUser()` — uses `fetchUserAttributes` + Hub listener |

### Files modified
| File | Change |
|------|--------|
| `frontend/src/app/layout.tsx` | Replaced `<UserProvider>` with `<ConfigureAmplify />` |
| `frontend/src/app/page.tsx` | Full rewrite — Cognito login UI, `signInWithRedirect()`, `?code=` callback detection |
| `frontend/src/app/(dashboard)/layout.tsx` | `useUser` → `useCurrentUser`; sign-out → Amplify `signOut()` |
| `frontend/src/app/(dashboard)/page.tsx` | `useUser` → `useCurrentUser` |
| `frontend/src/lib/useAuthenticatedApi.ts` | Replaced Auth0 token fetch with Amplify `fetchAuthSession()` |
| `frontend/src/lib/useAgencyId.ts` | Auth0 namespace claim → Cognito `custom:agency_id` attribute |
| `frontend/src/app/api/auth/[auth0]/route.ts` | Converted to stub (Amplify handles OAuth internally) |
| `frontend/src/app/api/auth/token/route.ts` | Uses `runWithAmplifyServerContext` + `fetchAuthSession` server-side |
| `backend/app/config.py` | Auth0 fields removed; replaced with `COGNITO_USER_POOL_ID`, `COGNITO_CLIENT_ID`, `COGNITO_REGION` |
| `backend/app/core/security.py` | JWKS URL → Cognito; `verify_token()` handles Cognito `token_use`; `extract_roles()` reads `cognito:groups` |

---

## 3. AWS Cognito User Pool Setup (Live)

Created and configured a real Cognito User Pool in the AWS console.

**User Pool details:**
| Setting | Value |
|---------|-------|
| User Pool ID | `us-east-2_LzNnmBhbu` |
| Region | `us-east-2` |
| App Client ID | `7dnqvfuimljuctqk8ed7f9jrg1` |
| App Client Name | CareClaim |
| Hosted UI Domain | `us-east-2lznnmbhbu.auth.us-east-2.amazoncognito.com` |
| Callback URL | `http://localhost:3000/` |
| Sign-out URL | `http://localhost:3000/` |
| OAuth Flow | Authorization code grant (PKCE) |
| Scopes | `openid`, `email`, `profile` |
| MFA | Authenticator app (TOTP) only |

**Issues resolved during setup:**
- SNS sandbox error on SMS MFA → switched to Authenticator app only
- New Cognito UI required enabling TOTP before SMS could be unchecked
- Had to clear leftover SMS IAM role from the Messaging tab after creation
- Domain was entered with `https://` prefix in `.env.local` → removed (Amplify adds it)
- User Pool created in `us-east-2` but config had `us-east-1` → corrected everywhere

### Environment variables set

**`frontend/.env.local`:**
```dotenv
NEXT_PUBLIC_USE_MOCK_DATA=false
NEXT_PUBLIC_COGNITO_USER_POOL_ID=us-east-2_LzNnmBhbu
NEXT_PUBLIC_COGNITO_CLIENT_ID=7dnqvfuimljuctqk8ed7f9jrg1
NEXT_PUBLIC_COGNITO_DOMAIN=us-east-2lznnmbhbu.auth.us-east-2.amazoncognito.com
NEXT_PUBLIC_BASE_URL=http://localhost:3000
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXT_PUBLIC_DEV_AGENCY_ID=00000000-0000-0000-0000-000000000001
```

**`.env` (backend):**
```dotenv
USE_BEDROCK=true
COGNITO_USER_POOL_ID=us-east-2_LzNnmBhbu
COGNITO_CLIENT_ID=7dnqvfuimljuctqk8ed7f9jrg1
COGNITO_REGION=us-east-2
```

---

## 4. Login Page — UI & Bug Fixes

### UI changes
- Renamed sign-in button: `"Sign in with AWS Cognito"` → `"Sign Into CareClaim"`
- Added **OR** divider
- Added **Create Account** button
- Added loading spinner + `"Redirecting…"` state on button click
- Added red error banner that surfaces Cognito error messages

### Bugs fixed
| Bug | Fix |
|-----|-----|
| Buttons did nothing | `useEffect` was called after a conditional `return`, violating React Rules of Hooks — moved `useEffect` before early returns |
| `signInWithRedirect()` errors were silent | Wrapped in `try/catch`, display error in UI |
| "Invalid request" from Cognito | Caused by manually building redirect URL without PKCE state — restored `signInWithRedirect()` so Amplify handles PKCE |
| After sign-in, stayed on login page | Cognito's `?code=` callback wasn't being handled — added `useSearchParams` detection; shows `"Completing sign-in…"` spinner while Amplify exchanges the code |
| Mock mode showed "Development Mode" even when disabled | Bypass condition was `NODE_ENV === "development"` → changed to `NEXT_PUBLIC_USE_MOCK_DATA === "true"` |

---

## 5. Documentation Created

- **`AWS_SETUP.md`** — Comprehensive guide covering:
  - Part 1: Cognito User Pool, MFA, SSO/SAML, Advanced Security setup
  - Part 2: Full HIPAA-compliant backend infrastructure (VPC, RDS, ElastiCache, ECS, WAF, KMS, CloudTrail, GuardDuty)
  - Part 3: 20-item HIPAA compliance checklist

---

## 6. Remaining To-Do

- [ ] Create a test user in Cognito to verify end-to-end login (Cognito console → User management → Users → Create user)
- [ ] Assign `custom:agency_id` attribute to test user (`00000000-0000-0000-0000-000000000001`)
- [ ] Create `admin` group in Cognito and add test user to it
- [ ] Replace placeholder AWS IAM credentials in `.env` (`AKIAIOSFODNN7EXAMPLE`) with real keys
- [ ] Restart backend Docker containers after `.env` Cognito config changes: `docker-compose restart backend celery-worker`
- [ ] Test full login flow: login page → Cognito Hosted UI → dashboard
- [ ] For production: update `NEXT_PUBLIC_BASE_URL` and Cognito callback URL to production domain

---

## 7. Mock Mode Toggle

To switch between live Cognito and demo mode, edit `frontend/.env.local`:

```dotenv
# Live Cognito login (current)
NEXT_PUBLIC_USE_MOCK_DATA=false

# Demo/dev bypass — skips login, goes straight to dashboard
NEXT_PUBLIC_USE_MOCK_DATA=true
```
