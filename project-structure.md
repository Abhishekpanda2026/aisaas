# Suggested Project Folder Structure

This document defines the recommended folder layout for the entire monorepo.
It is a reference — do not create all these files at once. Build incrementally per phase.

```
AI CALL AGENT/                          ← monorepo root
│
├── memory.md                           ← permanent project context (always update)
├── project-structure.md                ← this file
├── .gitignore
├── README.md
│
├── backend/                            ← FastAPI application
│   ├── app/
│   │   ├── main.py                     ← FastAPI app factory, router registration
│   │   │
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── config.py               ← Pydantic BaseSettings (reads .env)
│   │   │   ├── security.py             ← JWT creation/verification, password hashing
│   │   │   ├── database.py             ← async SQLAlchemy engine, session, Base
│   │   │   └── permissions.py          ← Role checks, tenant guard decorators/deps
│   │   │
│   │   ├── models/                     ← SQLAlchemy ORM models (one per entity)
│   │   │   ├── __init__.py
│   │   │   ├── base.py                 ← shared timestamps mixin
│   │   │   ├── user.py
│   │   │   ├── organisation.py
│   │   │   ├── organisation_member.py
│   │   │   ├── project.py
│   │   │   ├── lead.py
│   │   │   ├── campaign.py
│   │   │   ├── call.py
│   │   │   ├── qualification_record.py
│   │   │   ├── site_visit.py
│   │   │   ├── consent_record.py
│   │   │   └── audit_log.py
│   │   │
│   │   ├── schemas/                    ← Pydantic v2 request/response schemas
│   │   │   ├── __init__.py
│   │   │   ├── auth.py
│   │   │   ├── organisation.py
│   │   │   ├── project.py
│   │   │   ├── lead.py
│   │   │   ├── campaign.py
│   │   │   ├── call.py
│   │   │   ├── site_visit.py
│   │   │   └── common.py               ← shared pagination, error schemas
│   │   │
│   │   ├── api/
│   │   │   ├── __init__.py
│   │   │   └── v1/
│   │   │       ├── __init__.py
│   │   │       ├── router.py           ← aggregates all v1 routers
│   │   │       ├── auth.py
│   │   │       ├── organisations.py
│   │   │       ├── projects.py
│   │   │       ├── leads.py
│   │   │       ├── campaigns.py
│   │   │       ├── calls.py
│   │   │       ├── site_visits.py
│   │   │       └── webhooks.py
│   │   │
│   │   ├── services/                   ← business logic (called by routes)
│   │   │   ├── __init__.py
│   │   │   ├── auth_service.py
│   │   │   ├── organisation_service.py
│   │   │   ├── project_service.py
│   │   │   ├── lead_service.py
│   │   │   ├── campaign_service.py
│   │   │   ├── ai_service.py           ← conversation orchestration
│   │   │   ├── voice_service.py        ← call lifecycle management
│   │   │   ├── qualification_service.py ← scoring and extraction
│   │   │   └── notification_service.py ← email, SMS alerts
│   │   │
│   │   ├── integrations/               ← external provider adapters
│   │   │   ├── __init__.py
│   │   │   ├── llm/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── base.py             ← abstract LLMProvider interface
│   │   │   │   └── openai_provider.py  ← concrete implementation
│   │   │   ├── telephony/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── base.py             ← abstract TelephonyProvider interface
│   │   │   │   └── exotel_provider.py  ← (or twilio / plivo — TBD)
│   │   │   ├── speech/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── base.py             ← abstract STT/TTS interfaces
│   │   │   │   ├── stt_provider.py
│   │   │   │   └── tts_provider.py
│   │   │   └── messaging/
│   │   │       ├── __init__.py
│   │   │       └── email_provider.py
│   │   │
│   │   └── workers/
│   │       ├── __init__.py
│   │       ├── celery_app.py           ← Celery app instance and config
│   │       └── campaign_worker.py      ← task: select leads, trigger calls
│   │
│   ├── migrations/                     ← Alembic migration scripts
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/
│   │
│   ├── tests/
│   │   ├── conftest.py                 ← fixtures: test DB, test client, test orgs
│   │   ├── test_auth.py
│   │   ├── test_leads.py
│   │   ├── test_tenant_isolation.py    ← critical: cross-org access must fail
│   │   ├── test_qualification.py
│   │   └── test_webhooks.py
│   │
│   ├── requirements.txt
│   ├── requirements-dev.txt            ← pytest, httpx, factory-boy, etc.
│   ├── .env.example
│   ├── alembic.ini
│   ├── Dockerfile
│   └── README.md
│
├── frontend/                           ← Next.js + TypeScript application
│   ├── src/
│   │   ├── app/                        ← Next.js App Router
│   │   │   ├── (auth)/
│   │   │   │   ├── login/
│   │   │   │   ├── register/
│   │   │   │   └── reset-password/
│   │   │   ├── (dashboard)/
│   │   │   │   ├── leads/
│   │   │   │   ├── projects/
│   │   │   │   ├── campaigns/
│   │   │   │   ├── calls/
│   │   │   │   ├── site-visits/
│   │   │   │   └── settings/
│   │   │   └── layout.tsx
│   │   ├── components/                 ← shared UI components
│   │   ├── lib/                        ← API client, auth helpers, utils
│   │   ├── hooks/                      ← custom React hooks
│   │   └── types/                      ← TypeScript type definitions
│   ├── public/
│   ├── package.json
│   ├── tsconfig.json
│   ├── next.config.ts
│   ├── .env.local.example
│   └── README.md
│
└── docs/                               ← project documentation
    ├── api-reference.md                ← API endpoint documentation
    ├── deployment.md                   ← deployment and hosting guide
    ├── environment-variables.md        ← all env var explanations
    └── telephony-setup.md              ← telephony provider configuration guide
```
