# ARIA — Autonomous Revenue Intelligence Agent

**Built by CareClaim** | AI-native Revenue Cycle Management for Home Health Agencies

---

## Overview

ARIA is an end-to-end AI-powered revenue cycle management (RCM) platform designed specifically for home health agencies. It automates clinical document ingestion, medical coding (ICD-10, CPT, HCPCS), PDGM grouper logic, denial risk prediction, clearinghouse submission, and appeals generation — reducing manual coding effort by up to 80% and improving clean claim rates to 97%+.

### Core Capabilities

| Feature | Description |
|---|---|
| **Clinical NLP** | spaCy + Claude AI extract diagnoses, procedures, functional limitations from clinical notes |
| **Auto-Coding** | ICD-10-CM, CPT, HCPCS code assignment with confidence scores and supporting text |
| **PDGM Logic** | CMS Patient-Driven Groupings Model grouper for accurate episode payments |
| **Denial Prediction** | ML + Claude scoring of denial risk before submission with fix suggestions |
| **Verification Queue** | Human-in-the-loop UI for coders to review, edit, and approve AI-coded claims |
| **Clearinghouse** | Waystar/Change Healthcare integration for 837P/837I submission and 835 ERA parsing |
| **Appeals Automation** | Claude-drafted appeal letters for denied claims with one-click submission |
| **FHIR Integration** | SMART on FHIR R4 pull from EHRs (Homecare Homebase, MatrixCare, etc.) |
| **File Upload** | Manual CSV/Excel/PDF ingestion for Alora agencies |
| **Analytics** | Revenue lift, denial rates, coder productivity dashboards |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        Frontend (Next.js 14)                 │
│  Dashboard │ Verification Queue │ Claims │ Analytics │ Upload │
└─────────────────────┬───────────────────────────────────────┘
                      │ HTTPS / REST
┌─────────────────────▼───────────────────────────────────────┐
│                    Backend (FastAPI)                          │
│  /api/v1/claims │ /ingest │ /appeals │ /analytics            │
└──────┬──────────┬──────────┬─────────────────────────────────┘
       │          │          │
┌──────▼──┐  ┌───▼────┐  ┌──▼──────────────────────────────┐
│PostgreSQL│  │  Redis  │  │     Celery Workers              │
│+pgvector│  │ (queue) │  │  ingestion │ coding │ submission│
└─────────┘  └────────┘  └──────────────┬───────────────────┘
                                         │
              ┌──────────────────────────┼──────────────────┐
              │                          │                   │
         ┌────▼────┐             ┌───────▼──────┐    ┌──────▼──────┐
         │ Claude  │             │  FHIR R4     │    │  Waystar    │
         │  API    │             │  EHR Sources │    │ Clearinghouse│
         └─────────┘             └──────────────┘    └─────────────┘
```

### Tech Stack

- **Backend**: Python 3.11 / FastAPI (async)
- **AI**: Anthropic Claude claude-sonnet-4-6
- **NLP**: spaCy 3.x + MedSpaCy
- **Database**: PostgreSQL 16 + pgvector extension
- **FHIR**: fhirclient (SMART on FHIR R4)
- **Clearinghouse**: Waystar API / Change Healthcare API
- **Queue**: Celery + Redis
- **Frontend**: Next.js 14 App Router + TypeScript + Tailwind CSS
- **Auth**: Auth0 with SMART on FHIR scopes
- **Infrastructure**: AWS (ECS, RDS, ElastiCache, S3, SES)

---

## Prerequisites

- Docker & Docker Compose v2+
- Python 3.11+
- Node.js 20+
- AWS CLI (for production)
- Auth0 account
- Anthropic API key

---

## Local Development Setup

### 1. Clone and configure environment

```bash
git clone https://github.com/careclaim/aria.git
cd aria

# Backend environment
cp .env.example .env
# Edit .env with your API keys

# Frontend environment
cp frontend/.env.local.example frontend/.env.local
# Edit frontend/.env.local
```

### 2. Start the full stack with Docker Compose

```bash
docker-compose up -d
```

This starts:
- PostgreSQL with pgvector on port 5432
- Redis on port 6379
- FastAPI backend on port 8000
- Next.js frontend on port 3000
- Celery worker

### 3. Run database migrations

```bash
docker-compose exec backend alembic upgrade head
```

### 4. Download spaCy models

```bash
docker-compose exec backend python -m spacy download en_core_web_sm
docker-compose exec backend pip install https://s3-us-west-2.amazonaws.com/ai2-s2-scispacy/releases/v0.5.3/en_core_sci_sm-0.5.3.tar.gz
```

### 5. Access the app

- Frontend: http://localhost:3000
- API docs: http://localhost:8000/docs
- API redoc: http://localhost:8000/redoc

---

## Development Workflow

### Backend

```bash
# Install dependencies locally (for IDE support)
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run backend directly
uvicorn app.main:app --reload --port 8000

# Run tests
pytest tests/ -v

# Create a new migration
alembic revision --autogenerate -m "description"
alembic upgrade head
```

### Frontend

```bash
cd frontend
npm install
npm run dev      # Development server
npm run build    # Production build
npm run lint     # ESLint
```

### Celery Workers

```bash
# In a separate terminal
celery -A app.workers.celery_app worker --loglevel=info

# Beat scheduler (for periodic tasks)
celery -A app.workers.celery_app beat --loglevel=info
```

---

## Project Structure

```
aria/
├── backend/
│   ├── app/
│   │   ├── api/v1/endpoints/    # FastAPI route handlers
│   │   ├── core/                # DB, security, dependencies
│   │   ├── models/              # SQLAlchemy ORM models
│   │   ├── schemas/             # Pydantic request/response schemas
│   │   ├── services/            # Business logic (NLP, coding, FHIR)
│   │   └── workers/             # Celery async tasks
│   ├── alembic/                 # DB migrations
│   └── tests/                   # Pytest test suite
├── frontend/
│   └── src/
│       ├── app/                 # Next.js App Router pages
│       ├── components/          # React components
│       ├── lib/                 # API client, utilities
│       └── types/               # TypeScript interfaces
└── docs/                        # Architecture & API docs
```

---

## Key Workflows

### Claim Processing Pipeline

1. **Ingest** — FHIR pull or file upload triggers `process_fhir_pull` / `process_file_upload` Celery task
2. **NLP** — `nlp_engine.extract_clinical_entities()` extracts diagnoses, procedures, functional limitations
3. **Coding** — `coding_engine.assign_codes()` maps entities to ICD-10/CPT/HCPCS with confidence scores
4. **PDGM** — Episode grouping and HIPPS code assignment
5. **Risk Scoring** — `denial_predictor.score_claim()` flags high-risk claims
6. **Queue** — Claim enters verification queue for human review
7. **Approval** — Coder reviews AI codes, edits if needed, approves
8. **Submission** — `submit_approved_claim` Celery task sends 837 to Waystar
9. **ERA Processing** — `process_eras` parses 835 remittance, updates claim status
10. **Appeals** — Denied claims get auto-drafted appeal letters via Claude

---

## Environment Variables

See `.env.example` for all required configuration. Key variables:

| Variable | Description |
|---|---|
| `ANTHROPIC_API_KEY` | Claude API key for NLP and coding |
| `DATABASE_URL` | PostgreSQL connection string |
| `REDIS_URL` | Redis connection for Celery |
| `AUTH0_DOMAIN` | Auth0 tenant domain |
| `WAYSTAR_API_KEY` | Clearinghouse API credentials |
| `FHIR_BASE_URL` | EHR FHIR R4 endpoint |

---

## Contributing

1. Create a feature branch: `git checkout -b feature/my-feature`
2. Make changes with tests
3. Run `pytest` and `npm run lint`
4. Submit a PR with description of changes

---

## License

Proprietary — Copyright 2024 CareClaim, Inc. All rights reserved.
