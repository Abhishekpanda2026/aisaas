# Project Memory — Real Estate AI SaaS Platform

> **Purpose:** This is the permanent project context document. Update it whenever significant architectural decisions are made, major features are implemented, requirements change, or milestones are completed. Always read this before starting a new session.

**Last updated:** 2026-11-14  
**Current phase:** Phase 3 — AI Voice Agent & Qualification Engine (Security Hardened)  
**Current milestone:** Milestone 3 (AI Agent Engine, 20-Conversation QA & Security Remediation) Completed — Ready for Milestone 4 Upon Approval

---

## 1. Project Overview and Product Vision

Build a multi-tenant SaaS platform that helps Indian real estate developers and brokers:
- Manage property enquiries through a CRM.
- Qualify potential buyers using AI voice agents.
- Organise sales team follow-ups.
- Track and schedule site visits.

**Core value proposition:** An AI-powered sales assistant that reduces repetitive outbound calling work, qualifies leads automatically, and helps salespeople focus on serious buyers — without replacing the human sales team.

**Initial market:** Indian real estate developers and brokers  
**Founder:** Solo founder  
**Initial budget:** Under ₹50,000  

---

## 2. Target Users and Customers

### Paying customers (organisations)
- Real estate developers (builders with their own projects).
- Real estate brokers (agencies managing multiple projects or clients).

### End users within each organisation
| Role | Responsibility |
|---|---|
| **Owner / Admin** | Manages organisation, creates projects, imports leads, configures AI agent, views reports, manages users |
| **Salesperson** | Views assigned leads, reads call summaries, updates lead status, manages follow-ups and site visits |

### Downstream (not platform users)
- **Buyers / Leads** — receive AI voice calls; never log into the platform.

---

## 3. Core Problems the Platform Solves

1. Sales teams spend significant time on repetitive outbound qualification calls.
2. Leads from property portals go cold due to slow follow-up.
3. No structured way to capture buyer requirements from calls.
4. Manual tracking of site visits and follow-ups in spreadsheets.
5. No visibility into which leads are worth prioritising.

---

## 4. MVP Features and Requirements

### Module 1: Authentication & Organisation Management (Critical)
- Sign up, login, logout, password reset.
- Organisation creation and profile management.
- User invitations (email-based).
- Roles: Owner/Admin, Salesperson.
- User activation and deactivation.
- Secure JWT session handling with refresh tokens.
- **Tenant isolation:** A user of Organisation A must never access Organisation B's data.

### Module 2: Multi-Tenant CRM (Critical)
- Lead CRUD (create, read, update, delete).
- CSV lead import with duplicate detection.
- Lead search and filtering.
- Project association and salesperson assignment.
- Lead status workflow (12 statuses — see Section 7).
- Lead activity timeline and notes.
- Full lead profile capturing all qualification fields.

### Module 3: AI Voice Agent (Critical)
- Per-organisation, per-project agent configuration.
- Configurable: agent name, language, voice, greeting, project info, qualification questions, escalation rules, calling schedule, max retry attempts.
- AI must conduct natural conversations in Hindi and English (Hinglish post-testing).
- Must extract structured buyer data from conversations.
- Must detect site visit interest, callback requests, and human escalation triggers.
- **Safety rules:** Agent must never invent prices, inventory, discounts, possession dates, legal approvals, or amenities. Unknown facts → "Sales team will confirm."

### Module 4: Lead Qualification (Critical)
- AI extracts: buyer name, budget, configuration, location preference, purchase timeline, buyer intent, site visit interest, preferred date, callback required.
- Simple transparent scoring (max 100 points):
  - Budget matches project: 25 pts
  - Purchase timeline ≤ 3 months: 25 pts
  - Interested in site visit: 25 pts
  - Suitable configuration: 15 pts
  - Confirmed contact: 10 pts
- Priority tiers: High (75–100), Medium (45–74), Low (0–44).
- Scoring rules must be configurable per organisation.

### Module 5: Call Recording and Summary (High)
- Track: call status, duration, recording URL, transcript, AI summary, extracted lead info, call outcome, failure reason, human review status.
- Recordings stored in S3-compatible object storage.
- Consent, access control, retention policies, and recording disclosures required.

### Module 6: Site Visit Booking (High)
- Create site visit requests (project, preferred date, preferred time, salesperson).
- Statuses: Requested → Pending confirmation → Confirmed → Rescheduled → Completed / Cancelled / No-show.
- MVP: manual salesperson confirmation (no calendar integration yet).

---

## 5. Features Explicitly Excluded from MVP

The following are deferred to Version 2:
- WhatsApp automation
- Human live-call takeover (real-time)
- Calendar synchronisation (Google/Outlook)
- Advanced AI quality monitoring
- Follow-up automation workflows
- Advanced analytics / BI dashboards
- Broker and channel partner portal
- CRM integrations (Salesforce, HubSpot, etc.)
- Multiple language expansion beyond Hindi/English
- Mobile application
- Custom workflow builder
- Advanced AI sales manager

---

## 6. Technology Stack and Architecture

| Component | Technology | Notes |
|---|---|---|
| Frontend | Next.js + TypeScript | Separate frontend repo/folder |
| Backend | Python + FastAPI | Primary development focus |
| Database | PostgreSQL | Single DB, multi-tenant via org_id |
| ORM | SQLAlchemy | Async-compatible |
| Migrations | Alembic | Version-controlled schema |
| Validation | Pydantic v2 | Request/response schemas |
| Authentication | JWT (access + refresh tokens) | Argon2 or bcrypt for passwords |
| AI/LLM | External LLM API | Provider-independent integration layer |
| Speech-to-Text | External STT API | Provider-independent |
| Text-to-Speech | External TTS API | Provider-independent |
| Telephony | Indian CPaaS provider | To be selected (see open decisions) |
| Background Jobs | Redis + Celery | Campaign worker, async tasks |
| File Storage | S3-compatible | Recording storage |
| Deployment | Managed hosting (to be decided) | Cost-conscious, under ₹50k budget |
| Version Control | GitHub | — |

### Architecture Pattern
**Modular monolith.** All modules live in one deployed application, but are separated into Python packages that can be extracted into microservices later if justified.

---

## 7. Backend Structure and Conventions

### Project layout
```
backend/
├── app/
│   ├── main.py                  # FastAPI app entry point
│   ├── core/
│   │   ├── config.py            # Settings (Pydantic BaseSettings, reads .env)
│   │   ├── security.py          # JWT, password hashing
│   │   ├── database.py          # DB engine, session, base
│   │   └── permissions.py       # Role checks, tenant guards
│   ├── models/                  # SQLAlchemy ORM models
│   │   ├── user.py
│   │   ├── organisation.py
│   │   ├── project.py
│   │   ├── lead.py
│   │   ├── campaign.py
│   │   ├── call.py
│   │   └── site_visit.py
│   ├── schemas/                 # Pydantic request/response schemas
│   │   ├── auth.py
│   │   ├── organisation.py
│   │   ├── project.py
│   │   ├── lead.py
│   │   └── call.py
│   ├── api/
│   │   └── v1/                  # Versioned API routes
│   │       ├── auth.py
│   │       ├── organisations.py
│   │       ├── projects.py
│   │       ├── leads.py
│   │       ├── campaigns.py
│   │       ├── calls.py
│   │       ├── site_visits.py
│   │       └── webhooks.py
│   ├── services/                # Business logic layer
│   │   ├── ai_service.py
│   │   ├── voice_service.py
│   │   ├── qualification_service.py
│   │   ├── lead_service.py
│   │   └── notification_service.py
│   ├── integrations/            # External provider adapters
│   │   ├── llm/
│   │   ├── telephony/
│   │   ├── speech/
│   │   └── messaging/
│   └── workers/
│       └── campaign_worker.py   # Celery tasks
├── migrations/                  # Alembic migrations
├── tests/
├── requirements.txt
├── .env.example
└── README.md
```

### Conventions
- All routes prefixed with `/api/v1/`.
- Route handlers are thin — business logic lives in `services/`.
- Every organisation-owned resource includes `organisation_id` as a FK.
- Tenant guard applied at the service layer, not just route layer.
- All secrets from environment variables — never hardcoded.
- Async SQLAlchemy sessions used throughout.

---

## 8. Database Entities and Relationships

### Key tables and relationships

| Table | Key FKs | Purpose |
|---|---|---|
| `organisations` | — | Tenant root |
| `users` | — | Platform users (cross-tenant identity) |
| `organisation_members` | `organisation_id`, `user_id` | Binds users to orgs with roles |
| `refresh_token_sessions` | `user_id`, `replaced_by_id` | Persistent SHA-256 hashed refresh-token families for rotation, logout, and replay detection (`be5da7b3f2c8`) |
| `projects` | `organisation_id` | Real estate projects per org (`is_archived` soft archive) |
| `project_knowledge` | `organisation_id`, `project_id`, `supersedes_id` | Versioned, effective-windowed (`version`, `effective_from`, `effective_until`, `source_reference`) project FAQs/facts with conflict quarantine |
| `leads` | `organisation_id`, `project_id`, `assigned_user_id` | Buyer leads per org (`is_deleted` soft delete, partial unique phone per org) |
| `lead_activities` | `organisation_id`, `lead_id`, `user_id` | Immutable lead activity timeline (auto & manual events) |
| `lead_notes` | `organisation_id`, `lead_id`, `user_id` | User-authored notes history attached to leads |
| `campaigns` | `organisation_id`, `project_id`, `created_by` | AI calling campaigns (planned Phase 3+) |
| `calls` | `organisation_id`, `lead_id`, `campaign_id` | Individual call records (planned Phase 3+) |
| `qualification_records` | `organisation_id`, `lead_id`, `call_id` | Extracted AI qualification data (planned Phase 3+) |
| `site_visits` | `organisation_id`, `lead_id`, `project_id`, `assigned_user_id` | Visit requests (planned Phase 5) |
| `consent_records` | `organisation_id`, `lead_id` | TRAI/regulatory compliance (planned Phase 4) |
| `audit_logs` | `organisation_id`, `user_id` | Immutable action trail (planned) |

### Lead statuses (Milestone 2 active CRM pipeline)
1. `new` (New)
2. `contacted` (Contacted)
3. `interested` (Interested)
4. `qualified` (Qualified)
5. `site_visit_scheduled` (Site Visit Scheduled)
6. `site_visit_completed` (Site Visit Completed)
7. `negotiation` (Negotiation)
8. `converted` (Converted)
9. `lost` (Lost)

*(Additional AI calling statuses such as `contact_eligible`, `calling`, `do_not_contact` will be integrated in Phase 3/4.)*

---

## 9. API Design Conventions

- Base prefix: `/api/v1/`
- Authentication: Bearer JWT in `Authorization` header.
- All responses: JSON.
- Error format: `{ "detail": "...", "code": "..." }`.
- Pagination: offset/page pagination (`page`, `page_size`) returning `PaginatedResponse` (`items`, `total`, `page`, `page_size`, `total_pages`).
- Multi-org tenant selection: optional `X-Organisation-Id` header verified against `organisation_members` on every request.
- Webhook endpoints: validate HMAC/signature before processing; idempotent event handling.

### Endpoint groups
- `POST/GET /auth/*` — Authentication (`register`, `login`, `refresh`, `logout`, `me`)
- `GET/PATCH /organisations/*` — Org management & member onboarding (owner/admin for writes)
- `POST/GET/PATCH/DELETE /projects` — Project CRUD, search/filter, and soft-archive (owner/admin writes; all org members read)
- `POST/GET/PATCH/DELETE /projects/{project_id}/knowledge` + `GET .../knowledge/integrity` — Versioned project knowledge CRUD and conflict/effective-window inspection
- `POST/GET/PATCH/DELETE /leads` — Lead CRUD, search/filter/sort/pagination, role-scoped access, soft-delete
- `POST /leads/{lead_id}/assign`, `GET /leads/assigned-to-me` — Lead assignment & salesperson queue
- `GET/POST /leads/{lead_id}/activities`, `GET/POST /leads/{lead_id}/notes` — Lead activity timeline & note history
- `GET /health` — Health check (`200` connected, `503` degraded without leaked details)
- `CRUD /campaigns` + start/pause — Campaign control (Phase 3+)
- `GET /calls` + summary — Call history (Phase 3+)
- `CRUD /site-visits` — Visit management (Phase 5)
- `POST /webhooks/*` — Incoming provider events (Phase 4)

---

## 10. Authentication and Multi-Tenant Security Requirements

- JWT access tokens (short-lived, e.g. 15–30 min, strict string `sub` validation, `jti` claims).
- Refresh tokens stored server-side as SHA-256 hashes in `refresh_token_sessions` (`jti` + `fam` family tracking); single-use atomic rotation on `/auth/refresh`, family revocation persisted before HTTP 401 on replay detection, and single-session / all-session revocation via `POST /api/v1/auth/logout`.
- Local dev credentials previously recorded in docs were scrubbed; production/shared deployments require rotating DB passwords and `JWT_SECRET_KEY` (documented in `backend/README.md` and `SECURITY_REMEDIATION_REPORT.md`).
- Argon2id (preferred) or bcrypt for password hashing.
- Every API request: validate JWT → resolve user → resolve organisation membership → enforce role.
- `organisation_id` must be derived from the authenticated session, never from request body or query param alone.
- Row-level security enforced in service layer (and optionally PostgreSQL RLS).
- Invite system: time-limited signed tokens for user onboarding.
- Sensitive actions logged to `audit_logs`.

---

## 11. AI Voice Agent Workflow and Integration Requirements

### Conversation pipeline (per call)
1. Campaign worker selects eligible lead.
2. Requests call from telephony provider.
3. Provider connects buyer.
4. STT converts buyer speech to text.
5. AI engine receives text + project context.
6. LLM generates controlled response.
7. TTS synthesises spoken response.
8. Provider plays audio.
9. Loop until call completion, escalation, or max duration.
10. Webhook delivers call events/outcome to FastAPI.
11. Backend stores transcript, summary, qualification data.
12. CRM lead record updated.

### AI context per call
Each LLM call must include: agent identity, project details, approved FAQs, pricing info (with last-updated date), available configurations/inventory (if maintained), qualification questions, escalation rules, language setting, and safety constraints.

### Integration design
- `integrations/llm/` — LLM provider adapter (OpenAI-compatible interface).
- `integrations/telephony/` — Telephony provider adapter.
- `integrations/speech/` — STT and TTS adapters.
- Swappable without rewriting CRM or business logic.

---

## 12. Development Roadmap

| Phase | Focus | Completion Milestone |
|---|---|---|
| **Phase 1** | FastAPI setup, DB, Auth, Org management, Tenant isolation, Next.js connect | Users can sign in and manage their organisation |
| **Phase 2** | Projects, Leads CRUD, CSV import, Filters, Assignment, Statuses | A business can manage property leads |
| **Phase 3** | LLM integration, Project knowledge context, Conversation state, Qualification extraction, Summaries, Simulated tests | AI can conduct a project-specific conversation in test environment |
| **Phase 4** | Telephony provider integration, Live call initiation, Webhooks, Recording storage, Transcript processing, Retries, Escalation | Authorised test lead can complete an AI voice interaction |
| **Phase 5** | Site visit requests, Salesperson assignment, Visit statuses, Dashboard metrics, Call history, Qualification results | Complete lead-to-site-visit workflow end-to-end |
| **Phase 6** | Tenant isolation testing, Permissions testing, CSV validation, AI answer accuracy, Webhook retries, Opt-out, Data retention | Limited pilot can run safely with authorised customer |

### Recommended build order (granular)
1. FastAPI backend foundation
2. PostgreSQL + SQLAlchemy + Alembic
3. Authentication (JWT, register, login, refresh, logout)
4. Organisation management + tenant isolation
5. Project management API
6. Lead CRM API
7. CSV import
8. AI qualification engine (text/simulation)
9. Simulated calling workflow
10. Live voice integration (telephony)
11. Call recording and summaries
12. Site visit management
13. Dashboard analytics

---

## 13. Important Technical Decisions

| Decision | Choice | Reason |
|---|---|---|
| Architecture pattern | Modular monolith | Appropriate for solo founder MVP; avoids premature complexity of microservices |
| Multi-tenancy strategy | `organisation_id` on all business records + service-layer enforcement | Simple, proven, allows PostgreSQL RLS as an additional layer later |
| Password hashing | Argon2id (preferred) or bcrypt | Argon2id is current best practice; bcrypt is acceptable fallback |
| Background jobs | Redis + Celery | Mature, well-documented, suits campaign and call orchestration needs |
| File storage | S3-compatible (e.g. AWS S3, Backblaze B2) | Cost-effective, managed, provider-agnostic |
| AI safety | LLM always receives explicit constraints; no unverified facts | Regulatory and trust requirement for Indian real estate |
| API versioning | `/api/v1/` prefix | Allows non-breaking changes in future versions |
| Webhook handling | HMAC signature validation + idempotent processing | Prevents replay attacks and duplicate records |
| Lead scoring | Simple point-based model (transparent) | Appropriate for MVP; predictive ML is premature and hard to explain |
| DB Connection URL | URL-encode `@` as `%40` | Passwords containing `@` must be percent-encoded (e.g., `<URL_ENCODED_DB_PASSWORD>`) to prevent DSN parsing errors |
| Test Database | Dedicated PostgreSQL DB (`ai_call_agent_test`) | Prevents sqlite dialect discrepancies and ensures full native asyncpg compatibility |
| Phone Normalization & Dedup | `normalize_phone` (E.164 `+91...`) + partial unique index `uq_leads_org_phone_active` | Prevents duplicate active leads across formats (`9876543210`, `09876543210`, `+91 98765-43210`) without silent overwrite |
| Soft Delete / Archive | `is_archived` on `projects`, `is_deleted` + `deleted_at` on `leads` | Preserves audit/timeline integrity while allowing re-enquiry after archival |
| Tenant Selection Header | Optional `X-Organisation-Id` verified via `OrganisationMember` | Enables multi-org users without trusting unverified client org IDs |
| CRM Pagination | `page` & `page_size` offset pagination (`PaginatedResponse`) | Clean, predictable UX for CRM tables and Swagger API |
| CRM Role Permissions | Owner/Admin full org control; Salesperson scoped to assigned leads | Enforces RBAC at both route and service layers to prevent IDOR |
| AI Provider Layer | `BaseLLMProvider` + `OpenAICompatibleLLMProvider` (httpx, retries, secret redaction, latency/token/invalid-JSON telemetry) | Decouples AI engine from vendors while recording reliability telemetry and preventing API key exposure |
| Pre-Confirmation Privacy Gate | `_build_system_prompt` gates `ALREADY COLLECTED BUYER REQUIREMENTS` behind `conversation.identity_confirmed` | Prevents revealing saved buyer requirements or private CRM notes before identity verification |
| Deterministic AI Guardrails | Multilingual EN/HI/Hinglish DNC detector (`_detect_opt_out_intent`), missing-KB fabrication regex/topic blocker (`_reply_fabricates_missing_topic`), prohibited claim & secret scrubber | Guarantees DNC compliance, non-fabrication of missing RERA/possession/payment/floor plans, and zero appreciation guarantees even if raw LLM output misbehaves |
| Pytest Async Event-Loop & Teardown | `asyncio_default_test_loop_scope = session` in `pytest.ini` + `_terminate_other_connections()` in `conftest.py` | Prevents cross-loop teardown hangs against PostgreSQL `ai_call_agent_test` |
| Secrets Hygiene & Production Startup Guards | `ENVIRONMENT=production` enforces `DEBUG=False`, `JWT_SECRET_KEY >= 32` non-placeholder chars, non-wildcard `CORS_ORIGINS`; `.gitignore`/`.gitattributes`/`.dockerignore` exclude `.env`/keys; `redact_secrets()` scrubs DSN credentials | Eliminates hardcoded fallback credentials, accidental `.env` archive leaks, Swagger exposure in prod, and credential leakage in logs/errors |
| Refresh-Token Session Rotation & Replay Defense | `refresh_token_sessions` stores SHA-256 hashes + `family_id`; `/auth/refresh` commits replay revocation BEFORE raising `401`; `/auth/logout` revokes session or all sessions | Prevents token theft replay and guarantees FastAPI `get_db()` rollback on HTTP error never undoes family revocation |
| Prompt-Injection XML & Untrusted Boundaries | `app/utils/prompt_security.py` (`escape_xml_text`, `wrap_customer_utterance`, `sanitize_untrusted_config_or_kb_text`) + `<trusted_system_instructions>` vs `data_only="true"` blocks | Stops closing-tag breakout (`</customer_utterance>`) and malicious KB/agent-config override directives without modifying existing caller contracts |
| KB Integrity & Conflict Quarantine | `project_knowledge` adds `version`, `effective_from`, `effective_until`, `source_reference`, `supersedes_id`; `GET .../knowledge/integrity`; contradictory fields quarantined | Ensures contradictory prices or RERA/possession/payment/floor-plan facts are never silently picked by AI and instead defer safely to sales team |
| Health Probe Degradation | `GET /health` logs redacted error server-side and returns HTTP `503` `{"status": "degraded", "app": ..., "database": "unavailable"}` | Prevents load balancers routing traffic to DB-disconnected instances without exposing internal exception strings |

---

## 14. Pending Decisions and Open Questions

> These must be resolved before the relevant development phase begins.

### Critical (resolve before Phase 1)
- [ ] **Database hosting:** Which managed PostgreSQL provider? (Supabase free tier, Railway, Render, Neon — all within budget)
- [ ] **Deployment target:** Where will the FastAPI backend be hosted? (Railway, Render, Fly.io — assess free tiers)
- [ ] **Frontend deployment:** Vercel (recommended for Next.js) vs. self-hosted?
- [ ] **Redis hosting:** Upstash (serverless Redis, generous free tier) vs. managed Redis on Railway?

### Important (resolve before Phase 3)
- [ ] **LLM provider:** OpenAI GPT-4o-mini vs. Google Gemini Flash vs. Anthropic Claude Haiku? (Cost and Hindi quality are key factors)
- [ ] **STT provider:** Which Speech-to-Text for Hindi/English? (Deepgram, Google Cloud STT, Sarvam AI — Sarvam may be best for Indian languages)
- [ ] **TTS provider:** Which Text-to-Speech for Hindi/English with natural Indian voices? (ElevenLabs, Google TTS, Sarvam AI, Murf)

### Important (resolve before Phase 4)
- [ ] **Telephony provider:** Which Indian CPaaS? (Exotel, Twilio India, Plivo, Knowlarity, TATA Tele — assess pricing, DND/TRAI compliance, outbound call support)
- [ ] **DND/TRAI compliance:** How will the platform handle TRAI's Do Not Disturb registry checks? This is legally mandatory for outbound calls in India.
- [ ] **Call consent:** How is buyer consent for AI calling recorded and evidenced? (consent_records table exists, but consent capture flow needs design)
- [ ] **Recording storage:** AWS S3 vs. Backblaze B2 vs. Cloudflare R2 for cost optimisation?
- [ ] **Recording retention policy:** How long are call recordings and transcripts retained? Must be defined before pilot.

### Design decisions (resolve before implementation of each feature)
- [x] **Pagination style:** Offset/page pagination (`page`, `page_size`) implemented for projects and leads.
- [ ] **Invitation flow:** Email provider for user invitations (SendGrid, Resend, AWS SES)? (Direct member creation with optional email+password supported in Milestone 2).
- [ ] **Calling schedule enforcement:** How granular? Per campaign, per lead, timezone handling?
- [ ] **Multi-language conversation state:** How does language switching mid-call work?
- [x] **Lead deduplication logic:** Normalized E.164 phone match enforced per org via app validation and partial unique index (`uq_leads_org_phone_active`); rejects duplicates with 409 instead of overwriting.

---

## 15. Known Limitations and Future Improvements

### MVP limitations (accepted)
- No real-time human takeover during AI call.
- No calendar integration — site visits confirmed manually.
- No WhatsApp channel.
- No advanced analytics — basic metrics only.
- Single LLM/telephony provider at launch (abstraction ready for swap).
- English and Hindi only (Hinglish after testing).

### Planned improvements (Version 2)
- WhatsApp automation
- Live call takeover
- Google/Outlook calendar sync
- Advanced AI quality monitoring
- Multi-language expansion
- Mobile app
- Broker portal
- CRM integrations

---

## 16. Budget Allocation (₹50,000 max)

| Item | Budget ceiling |
|---|---:|
| Domain | ₹1,500 |
| Hosting and database | ₹3,000 |
| AI API testing | ₹5,000 |
| Voice and telephony testing | ₹8,000 |
| Messaging testing | ₹2,000 |
| Compliance and provider verification | ₹8,000 |
| Pilot onboarding and travel | ₹5,000 |
| Contingency (do not touch until actual costs known) | ₹17,500 |
| **Total** | **₹50,000** |

---

## 17. Progress Log

| Date | Milestone | Notes |
|---|---|---|
| 2026-11-14 | Project initialised | memory.md created, folder structure defined, milestones listed |
| 2026-11-14 | Milestone 1 Completed | FastAPI modular monolith backend created, PostgreSQL (`ai_call_agent_saas`) connected via `.env` configuration, initial Alembic migration executed, multi-tenant auth + org models implemented, 12/12 pytest tests passing |
| 2026-11-14 | Milestone 2 Completed | Multi-tenant CRM implemented (`projects`, `leads`, `lead_activities`, `lead_notes`), Alembic migration `e647b0ef42a7` applied, E.164 phone deduplication, RBAC + `X-Organisation-Id` verification, activity timeline & notes, 23/23 pytest tests passing |
| 2026-11-14 | Milestone 3 Implemented | Modular LLM provider layer (`BaseLLMProvider` / `OpenAICompatibleLLMProvider`), Project Knowledge Base (`project_knowledge`), AI Agent Configs (`agent_configs`), Stateful Conversations (`conversations`, `conversation_messages`), Transparent Lead Qualification (`lead_qualifications`), Summaries (`conversation_summaries`), Human Handoffs (`human_handoffs`); Alembic migration `5a57fd74e9cf` applied cleanly (`19` new `/api/v1/` endpoints) |
| 2026-11-14 | Milestone 3 QA & Hardening Passed | Built Sunrise Developers `[FICTIONAL TEST DATA]` fixture + 20 multi-turn EN/HI/Hinglish scenarios (`tests/qa/`), 8-area security suite (`test_qa_security_critical.py`), reliability suite (`test_qa_reliability.py`), and repeatable runner (`scripts/run_ai_qa.py`). Fixed Run #1 code/guardrail defects (telemetry, pytest loop teardown, EN/HI/Hinglish detection, pre-confirmation privacy gate, deterministic DNC, missing-KB anti-hallucination, appreciation-guarantee scrubbing). Run #2 verified `100.0/100` avg score across 20 conversations, `0` fabricated facts, `0` critical failures, `100%` DNC/CRM accuracy, `12/12` security checks, `2/2` reliability checks (`AI_AGENT_QA_REPORT.md`); full suite `49 passed, 1 skipped` (`test_optional_live_llm_provider_smoke` skipped without `RUN_LIVE_LLM_QA=1`) |
| 2026-11-14 | Milestone 3 Security Hardening & Remediation Completed | Completed Phases 1–7 remediation: scrubbed docs/tests/QA script credentials, added `.gitattributes`/`.dockerignore` archive exclusions, production config guards & DSN scrubbing; implemented `refresh_token_sessions` (Alembic `be5da7b3f2c8`), refresh rotation, replay family revocation & `/auth/logout`; added XML delimiter escaping & untrusted KB/agent-config sanitization; added KB versioning, effective windows, superseding & conflict quarantine (`GET .../knowledge/integrity`); hardened `GET /health` HTTP `503`. Verified via targeted security suites (`38 passed`), 20-conversation QA runner (`100.0/100`, `0` fabricated, `0` critical, `12/12` sec, `2/2` rel), and full `pytest -v` (**62 passed, 1 skipped**, 0 failed). Documented in `SECURITY_REMEDIATION_REPORT.md`. |


---

*Keep this file updated. It is the single source of truth for all project decisions.*
