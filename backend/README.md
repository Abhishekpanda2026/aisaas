# Real Estate AI SaaS — Backend

FastAPI modular monolith backend for the Real Estate AI Lead Management & Conversion Platform.

---

## Tech Stack

- **Python 3.13**
- **FastAPI** — High-performance async web framework
- **PostgreSQL 18** — Multi-tenant database
- **SQLAlchemy 2.0 (asyncio)** — Async ORM
- **Alembic** — Schema migrations
- **Pydantic v2 & Pydantic Settings** — Request/response schemas and config
- **Argon2id** — Password hashing
- **JWT (python-jose)** — Access & refresh token auth
- **HTTPX** — Async external LLM integration (OpenAI-compatible & Gemini REST endpoints)
- **Pytest + Pytest-Asyncio + HTTPX** — Automated testing

---

## Getting Started

### 1. Database Setup (PostgreSQL)

Ensure PostgreSQL is running on `localhost:5432`.

Create the application database:
```sql
CREATE DATABASE ai_call_agent_saas OWNER postgres;
```

For running tests, create the test database:
```sql
CREATE DATABASE ai_call_agent_test OWNER postgres;
```

### 2. Environment Configuration

Copy the example file and configure variables:
```bash
cp .env.example .env
```

Ensure your `.env` contains:
```ini
APP_NAME=RealEstateAI
ENVIRONMENT=development
DEBUG=false
API_V1_PREFIX=/api/v1

# Note: special characters such as @ in the password must be URL-encoded (e.g. %40)
DATABASE_URL=postgresql+asyncpg://postgres:<URL_ENCODED_DB_PASSWORD>@127.0.0.1:5432/ai_call_agent_saas

JWT_SECRET_KEY=generate-a-strong-random-secret
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7

CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
HOST=0.0.0.0
PORT=8000

# Optional AI / LLM Provider (Milestone 3)
# Use "openai_compatible" (or "openai") for OpenAI, or "gemini" for Google Gemini
LLM_PROVIDER=openai_compatible
LLM_API_KEY=your-llm-api-key-here
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
LLM_TIMEOUT_SECONDS=30.0
LLM_MAX_RETRIES=2
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

### 4. Run Migrations

Apply database migrations:
```bash
alembic upgrade head
```

To create a new migration after changing models:
```bash
alembic revision --autogenerate -m "describe_change"
```

### 5. Start the Server

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Interactive documentation (disabled automatically when `ENVIRONMENT=production`):
- **Swagger UI:** [http://localhost:8000/docs](http://localhost:8000/docs)
- **ReDoc:** [http://localhost:8000/redoc](http://localhost:8000/redoc)
- **Health Check:** [http://localhost:8000/health](http://localhost:8000/health) *(returns HTTP `200` when healthy, or HTTP `503` `{"status": "degraded", "app": "...", "database": "unavailable"}` on DB failure without leaking exception details)*

---

## Running Tests

Execute the automated test suite against the PostgreSQL test database:

```bash
pytest -v
```

Across all **63 tests** (**62 passed, 1 skipped** by default when `RUN_LIVE_LLM_QA` is unset), the suite covers:
- Application health check & DB degradation handling (`GET /health` HTTP `200` / `503`)
- User registration with automatic organisation & owner assignment (`POST /api/v1/auth/register`)
- Duplicate email prevention (HTTP 409)
- Authentication and token issuance (`POST /api/v1/auth/login`)
- Invalid credential rejection (HTTP 401)
- Persistent refresh-token session hashing, atomic rotation (`POST /api/v1/auth/refresh`), replay family revocation, and single/all-session logout (`POST /api/v1/auth/logout`)
- Current user profile & tenant context (`GET /api/v1/auth/me`)
- Organisation profile retrieval (`GET /api/v1/organisations/current`)
- Organisation updates with role enforcement (`PATCH /api/v1/organisations/current`)
- Member invitations/creation and role management (`POST /api/v1/organisations/members`)
- **Projects CRM:** CRUD, search/filtering, invalid price range rejection, salesperson read-only enforcement, and soft-archiving
- **Leads CRM:** CRUD, E.164 Indian phone normalization & duplicate detection (HTTP 409 without overwrite), search (name/phone), filtering, sorting, and pagination
- **Lead Assignment & RBAC:** Owner/Admin assignment/reassignment, salesperson scoping (`/leads` and `/leads/assigned-to-me`), blocking unauthorized reassignments/deletes
- **Activity Timeline & Notes:** Automatic event logging (`lead_created`, `lead_assigned`, `lead_reassigned`, `status_changed`, `note_added`), manual activity recording, and notes history
- **Tenant isolation:** Cross-organisation access attempts (`X-Organisation-Id` spoofing, cross-org project/assignee links, and direct object access) are strictly rejected
- **AI Voice Agent Security & Knowledge Integrity:** XML tag escaping & untrusted buyer prompt isolation, KB/agent-config directive filtering, deterministic EN/HI/Hinglish DNC compliance, KB versioning/effective windows/superseding, contradictory fact conflict quarantine (`GET /api/v1/projects/{project_id}/knowledge/integrity`), and 20-conversation quality evaluation

---

## API Endpoints Overview (`/api/v1/`)

### Authentication & Organisations
- `POST /api/v1/auth/register` — Register user + create organisation
- `POST /api/v1/auth/login` — Authenticate and receive JWT tokens
- `POST /api/v1/auth/refresh` — Rotate refresh token (with replay-attack family revocation)
- `POST /api/v1/auth/logout` — Revoke active refresh-token session (`revoke_all_sessions` supported)
- `GET /api/v1/auth/me` — Get current user & active organisation context
- `GET /api/v1/organisations/current` — View current organisation
- `PATCH /api/v1/organisations/current` — Update organisation (Owner/Admin)
- `GET /api/v1/organisations/members` — List organisation members
- `POST /api/v1/organisations/members` — Add/create organisation member (Owner/Admin)

*(Optionally pass `X-Organisation-Id: <org_uuid>` for multi-organisation users; membership is always verified server-side.)*

### Projects
- `POST /api/v1/projects` — Create project (Owner/Admin)
- `GET /api/v1/projects` — List, search, filter, and paginate projects
- `GET /api/v1/projects/{project_id}` — Get project details
- `PATCH /api/v1/projects/{project_id}` — Update project (Owner/Admin)
- `DELETE /api/v1/projects/{project_id}` — Archive and deactivate project (Owner/Admin)

### Leads, Assignment, Activities & Notes
- `POST /api/v1/leads` — Create lead (with normalized phone deduplication)
- `GET /api/v1/leads` — List, search, filter, sort, and paginate leads (role-scoped)
- `GET /api/v1/leads/assigned-to-me` — List leads assigned to current user
- `GET /api/v1/leads/{lead_id}` — View lead details
- `PATCH /api/v1/leads/{lead_id}` — Update lead details/status
- `DELETE /api/v1/leads/{lead_id}` — Soft-delete/archive lead (Owner/Admin)
- `POST /api/v1/leads/{lead_id}/assign` — Assign or reassign lead to member (Owner/Admin)
- `GET /api/v1/leads/{lead_id}/activities` — View lead activity timeline
- `POST /api/v1/leads/{lead_id}/activities` — Record manual lead activity
- `GET /api/v1/leads/{lead_id}/notes` — View lead notes history
- `POST /api/v1/leads/{lead_id}/notes` — Add note to lead

### AI Agent Configuration (Milestone 3)
- `POST /api/v1/agents` — Create AI agent config (Owner/Admin)
- `GET /api/v1/agents` — List AI agents
- `GET /api/v1/agents/{agent_id}` — Get AI agent details
- `PATCH /api/v1/agents/{agent_id}` — Update AI agent config (Owner/Admin)
- `POST /api/v1/agents/{agent_id}/activate` — Activate agent (Owner/Admin)
- `POST /api/v1/agents/{agent_id}/deactivate` — Deactivate agent (Owner/Admin)

### Real Estate Project Knowledge Base (Milestone 3)
- `POST /api/v1/projects/{project_id}/knowledge` — Add verified project knowledge with `version`, `effective_from`, `effective_until`, `source_reference`, `supersedes_id` (Owner/Admin)
- `GET /api/v1/projects/{project_id}/knowledge` — List verified project knowledge
- `GET /api/v1/projects/{project_id}/knowledge/integrity` — Inspect effective-window counts and contradictory active field conflicts (pricing, RERA, possession, payment plans, floor plans)
- `PATCH /api/v1/knowledge/{knowledge_id}` — Update project knowledge (Owner/Admin)
- `DELETE /api/v1/knowledge/{knowledge_id}` — Delete project knowledge (Owner/Admin)

### AI Conversations, Summaries, Qualification & Handoff (Milestone 3)
- `POST /api/v1/conversations` — Start conversation session & generate AI greeting
- `GET /api/v1/conversations` — List conversations (role-scoped)
- `GET /api/v1/conversations/{conversation_id}` — Get full transcript, qualification, summary & handoffs
- `POST /api/v1/conversations/{conversation_id}/messages` — Send simulated buyer turn & receive AI reply
- `POST /api/v1/conversations/{conversation_id}/complete` — Complete session & save structured summary
- `POST /api/v1/conversations/{conversation_id}/handoff` — Escalate to human salesperson & create CRM activity
- `GET /api/v1/conversations/{conversation_id}/summary` — Retrieve structured conversation summary
- `GET /api/v1/leads/{lead_id}/qualification` — View transparent lead score, category & extracted requirements
- `PATCH /api/v1/leads/{lead_id}/qualification` — Update qualification fields manually & sync CRM

---

## Testing Conversations & 20-Scenario AI QA Evaluation

1. **Automated Full Regression Suite (Mocked LLM — Zero API Credits Needed):**
   ```bash
   pytest -v
   ```
   *(Executes Milestones 1, 2, 3, security hardening, and the 20-conversation QA & reliability suites against `ai_call_agent_test`: **62 passed, 1 skipped** by default, with live-provider smoke test skipped unless `RUN_LIVE_LLM_QA=1` is opted in.)*

---

## Production Security & Credential Rotation

### Production Startup Guardrails
When `ENVIRONMENT=production` is set, application startup fails fast unless:
- `DEBUG=false` (SQLAlchemy query echoing and `/docs` + `/redoc` are disabled).
- `JWT_SECRET_KEY` is at least 32 characters and is not a placeholder (`CHANGE-ME` / `change-me` / `dev-secret`).
- `CORS_ORIGINS` does not contain wildcard `"*"`.

Never commit `backend/.env` or real secrets to Git or container build contexts (`.gitignore`, `.gitattributes` `export-ignore`, `.dockerignore`, and `backend/.dockerignore` exclude `.env`, `.env.*`, and private key files while retaining placeholder-only `backend/.env.example`).

### PostgreSQL Password Rotation Procedure
1. **Rotate the PostgreSQL role credential** using `psql` with a newly generated high-entropy password:
   ```sql
   ALTER ROLE postgres WITH PASSWORD '<NEW_STRONG_DB_PASSWORD>';
   ```
2. **URL-encode reserved characters** in the new password (e.g., `@` -> `%40`, `:` -> `%3A`, `/` -> `%2F`) and update `DATABASE_URL` and `TEST_DATABASE_URL` inside `backend/.env` or your secret manager.
3. **Restart all backend workers and migration runners** so SQLAlchemy pools reconnect with the updated DSN.
4. **Verify health & migrations:** Run `GET /health` (expects HTTP `200`, `"database": "connected"`) and `alembic current`.

### JWT Secret Key Rotation Procedure
1. **Generate a cryptographically random secret** (`>= 64` characters):
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(64))"
   ```
2. **Update `JWT_SECRET_KEY`** in `backend/.env` or your secret manager.
3. **Revoke active refresh sessions** in PostgreSQL so any previously issued refresh tokens cannot be replayed during/after cutover:
   ```sql
   UPDATE refresh_token_sessions
   SET revoked_at = NOW(), revoked_reason = 'key_rotation'
   WHERE revoked_at IS NULL;
   ```
4. **Restart the API server** so all workers reload `Settings`.
5. **Verify rejection of stale tokens:** Confirm existing access and refresh tokens issued before rotation return HTTP `401`, and sign in cleanly to issue a fresh session family.

2. **Repeatable 20-Conversation AI QA & Security Report Generator (`AI_AGENT_QA_REPORT.md`):**
   ```bash
   python scripts/run_ai_qa.py --save-baseline
   python scripts/run_ai_qa.py --compare-baseline
   ```
   - Simulates 20 multi-turn English, Hindi, and Hinglish buyer conversations for the fictional **Sunrise Developers** organisation (`[FICTIONAL TEST DATA]`, synthetic `+9190000900xx` phones).
   - Evaluates a deterministic 100-point rubric, 12 critical security/privacy/DNC/anti-hallucination checks, and provider reliability telemetry.

3. **Optional Live LLM Integration Check (uses configured `LLM_API_KEY`):**
   ```bash
   $env:RUN_LIVE_LLM_QA="1"; pytest tests/test_qa_reliability.py -v
   ```

4. **Interactive Multi-Turn Simulation via Swagger UI:**
   - Configure a valid `LLM_API_KEY` (OpenAI or Gemini) in `.env` and start `uvicorn`.
   - Open [http://localhost:8000/docs](http://localhost:8000/docs), register/login, create a Project, add Project Knowledge (`POST /api/v1/projects/{project_id}/knowledge`), create a Lead (`POST /api/v1/leads`), and create an AI Agent (`POST /api/v1/agents`).
   - Start a session (`POST /api/v1/conversations`), send buyer messages in English, Hindi, or Hinglish (`POST /api/v1/conversations/{conversation_id}/messages`), then complete or hand off (`POST /complete` or `/handoff`) and inspect `GET /api/v1/leads/{lead_id}/qualification` and `GET /api/v1/conversations/{conversation_id}/summary`.
