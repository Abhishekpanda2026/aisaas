# Milestone 3 — Security Hardening & Technical Remediation Report

- **Date:** 2026-11-14
- **Target System:** Indian Real Estate AI SaaS Backend (`FastAPI` + `PostgreSQL 18` + `SQLAlchemy 2.0 asyncio`)
- **Alembic Head Revision:** `be5da7b3f2c8` (`add_refresh_token_sessions_and_kb_integrity`)
- **Scope:** Phases 1–7 Security Hardening & Verification (No telephony/frontend/microservice changes)
- **Overall Verification Status:** **PASS** (**62 passed, 1 skipped**, `0` failed in full `pytest -v`; `100.0/100` avg score across 20-conversation QA evaluation)

---

## 1. Executive Summary

Following the completion of Milestone 3's AI Voice Agent Engine and 20-Conversation QA suite, a full-stack security hardening and technical remediation pass was completed across environment configuration, JWT session lifecycle, LLM prompt construction, knowledge-base integrity, and operational health checks:

1. **Secrets & Config Hygiene (Phase 1):** Removed exposed local DB passwords from project documentation, test fixtures, QA scripts, and `.env.example`; added distributable archive exclusions (`.gitignore`, `.gitattributes`, `.dockerignore`, `backend/.dockerignore`); enforced fail-fast production startup guards (`ENVIRONMENT=production`, `DEBUG=false`, `JWT_SECRET_KEY >= 32` non-placeholder chars, non-wildcard `CORS_ORIGINS`); and extended `redact_secrets()` to scrub DSN credentials.
2. **Authentication Session Hardening (Phase 2):** Introduced persistent SHA-256 hashed `refresh_token_sessions` with `family_id` lineage tracking, single-use refresh rotation, `POST /api/v1/auth/logout` (single-session and `revoke_all_sessions`), and replay-attack detection that persists family revocation before returning HTTP `401`.
3. **Prompt Injection Defense (Phase 3):** Added XML structural escaping (`escape_xml_text`) and untrusted buyer utterance containment (`<customer_utterance role="buyer" untrusted="true">`) separated from `<trusted_system_instructions>`, plus sanitization of `<tenant_agent_configuration data_only="true">` and `<verified_project_knowledge data_only="true">` and prohibition checks on agent greetings.
4. **Knowledge-Base Integrity & Conflict Quarantine (Phase 4):** Added `version`, `effective_from`, `effective_until`, `source_reference`, and `supersedes_id` to `project_knowledge`; implemented effective-window filtering, superseding deactivation/version bump, deterministic field conflict detection (pricing KB-vs-KB and KB-vs-CRM, RERA, possession timeline, payment plans, floor plans) exposed via `GET /api/v1/projects/{project_id}/knowledge/integrity`, and strict AI deferral rather than silently selecting between contradictory facts.
5. **Health Probe Hardening (Phase 5):** Updated `GET /health` to return HTTP `503` (`{"status": "degraded", "app": "...", "database": "unavailable"}`) on PostgreSQL connectivity failure with redacted server-side logging and zero internal exception exposure.

---

## 2. Findings & Root Causes

| Area | Original Vulnerability / Gap | Root Cause | Risk |
| --- | --- | --- | --- |
| **Secrets & Archive Hygiene** | Local DB password appeared in docs (`memory.md`, `backend/README.md`) and fallback defaults in `tests/conftest.py` and `scripts/run_ai_qa.py`; no `.gitattributes` `export-ignore` or `.dockerignore`. | Quick-start documentation and test fallback strings embedded the local dev DSN password verbatim; archive packaging exclusions were incomplete. | Credential leakage via Git history, container builds, source archives, or error tracebacks. |
| **Production Config** | `DEBUG` and Swagger docs could remain enabled in production; placeholder/short `JWT_SECRET_KEY` or wildcard `CORS_ORIGINS="*"` were not rejected at startup. | `Settings` lacked an `ENVIRONMENT`-aware validator and `database.py` relied on raw `DEBUG` for SQL echoing. | Exposure of `/docs`, `/redoc`, SQL query logs, forged JWT signing keys, or permissive CORS in production. |
| **Refresh Token Lifecycle** | Refresh tokens were stateless JWTs with no server-side session registry, logout revocation, rotation tracking, or replay detection. | Phase 1 auth issued JWT refresh tokens without persistence (`refresh_token_sessions`). | Stolen refresh tokens remained valid until expiry; token replay went undetected; no session revocation on logout. |
| **Prompt Injection Surfaces** | Raw `<` / `>` characters inside customer text or malicious KB/agent-config fields could mimic XML prompt delimiters or embed override directives. | Prompt builders interpolated untrusted buyer messages, KB fields, and custom agent instructions/greetings without delimiter escaping or directive scrubbing. | Delimiter breakout (`</customer_utterance>`), persona hijack ("real human" / discount overrides), and data exfiltration attempts. |
| **Knowledge Conflicts & Staleness** | `project_knowledge` lacked versioning, effective date windows, source provenance, superseding links, and contradiction detection against peer KB rows or CRM project prices. | Updates relied solely on overwriting rows; contradictory active KB rows or outdated offers could sit side-by-side in LLM context. | AI could silently pick an outdated or contradictory property price, RERA number, or possession timeline. |
| **Health Endpoint** | `GET /health` lacked degraded HTTP `503` signaling or leaked/risked exposing unredacted DB failure context. | Health probe did not consistently sanitize exceptions or isolate internal DB diagnostics from public HTTP responses. | Load balancers routing traffic to DB-disconnected instances or leaking connection diagnostics. |

---

## 3. Files Created & Modified

### Created
- `.gitattributes` — Configures `export-ignore` exclusions for `.env`, `.env.*`, private key files (`.pem`, `.key`, `.p12`, `.pfx`, `.secret`), `.git*`, `.dockerignore`, and test/cache directories while preserving `.env.example`.
- `.dockerignore` & `backend/.dockerignore` — Excludes `.env`, `.env.*`, key files, virtualenvs, and Python caches from container build contexts while retaining `.env.example`.
- `backend/app/models/refresh_token_session.py` — `RefreshTokenSession` SQLAlchemy model (`refresh_token_sessions` table).
- `backend/app/utils/prompt_security.py` — `strip_control_chars`, `escape_xml_text`, `sanitize_untrusted_config_or_kb_text`, `wrap_customer_utterance`, `detect_customer_injection_attempt`, and `contains_prohibited_greeting_claim`.
- `backend/migrations/versions/be5da7b3f2c8_add_refresh_token_sessions_and_kb_.py` — Alembic migration adding `refresh_token_sessions` and `project_knowledge` integrity/versioning columns with named FK `fk_project_knowledge_supersedes_id`.
- `backend/tests/test_security_auth_rotation.py` — Tests for production config guardrails, DSN secret redaction, hashed refresh session storage, atomic rotation, replay family revocation, logout (`revoke_all_sessions` false/true), and invalid/expired tokens.
- `backend/tests/test_security_prompt_injection.py` — Tests for closing-tag XML breakout defense, secret extraction/override blocking, malicious KB sanitization, and hardened agent greetings/configs.
- `backend/tests/test_knowledge_integrity.py` — Tests for KB versioning, UTC effective-window filtering/validation (`422`), superseding outdated records, and contradictory fact quarantine + AI sales deferral.
- `SECURITY_REMEDIATION_REPORT.md` — This remediation report.

### Modified
- `.gitignore` — Expanded exclusions for `.env`, `.env.*`, `**/.env`, `**/.env.*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.secret` while explicitly keeping `.env.example`.
- `backend/.env.example` — Updated to `ENVIRONMENT=development`, `DEBUG=false`, and explicit placeholders (`<URL_ENCODED_DB_PASSWORD>`).
- `backend/app/core/config.py` — Added `ENVIRONMENT`, `_BACKEND_ENV_PATH`, `_validate_production_security`, and `resolve_test_database_url()`.
- `backend/app/core/database.py` — Gated SQL echo on `bool(settings.DEBUG and settings.ENVIRONMENT != "production")`.
- `backend/app/core/security.py` — Added `hash_token`, `verify_token_hash`, `jti` claim on access tokens, and `jti`/`fam`/`expires_at` on `create_refresh_token`.
- `backend/app/integrations/llm/exceptions.py` — Extended `redact_secrets()` with `_DSN_CRED_PATTERN` and `DATABASE_URL` password scrubbing.
- `backend/app/models/__init__.py` & `backend/app/models/project_knowledge.py` — Registered `RefreshTokenSession` and added KB integrity columns.
- `backend/app/schemas/auth.py` & `backend/app/schemas/knowledge.py` — Added logout schemas and KB integrity/versioning/conflict schemas (`KnowledgeConflictCandidate`, `ProjectKnowledgeIntegrityResponse`).
- `backend/app/api/v1/deps.py`, `backend/app/api/v1/auth.py`, `backend/app/services/auth_service.py` — Strict string `sub` validation, persistent refresh session issuance/rotation, replay revocation (`await db.commit()` before raising `401`), and `POST /api/v1/auth/logout`.
- `backend/app/api/v1/knowledge.py` & `backend/app/services/knowledge_service.py` — Implemented effective-window filtering, superseding deactivation/versioning, `_detect_field_conflicts` (KB-vs-KB and KB-vs-CRM pricing), conflict quarantine in prompt context, and `GET /api/v1/projects/{project_id}/knowledge/integrity`.
- `backend/app/services/conversation_service.py` — Hardened `_build_initial_greeting`, `_build_system_prompt`, `_localized_fallback_response`, `_reply_fabricates_missing_topic` (including `"pricing"` conflicts), `wrap_customer_utterance`, and `metadata_json` security telemetry (`conflicted_knowledge_topics`, `injection_attempt_detected`, `kb_injection_sanitized`).
- `backend/app/main.py` — Disabled `/docs`, `/redoc`, and FastAPI `debug` in `production`; hardened `GET /health` HTTP `503` degradation and redacted diagnostics.
- `backend/tests/conftest.py` & `backend/scripts/run_ai_qa.py` — Removed hardcoded DB password fallback in favor of `resolve_test_database_url()`.
- `backend/tests/test_health.py` — Added `test_health_check_db_failure_returns_503_without_leaking_details`.
- `memory.md` & `backend/README.md` — Scrubbed exposed credentials and documented hardened APIs, tests, architecture decisions, and credential rotation procedures.

---

## 4. Technical Remediations Implemented

### Phase 1: Secrets, Packaging & Production Guardrails
- **Credential Scrubbing:** Replaced exposed local DB passwords across `memory.md`, `backend/README.md`, `backend/.env.example`, `backend/tests/conftest.py`, and `backend/scripts/run_ai_qa.py`. Verified `0` occurrences outside `backend/.env`.
- **Archive & Build Exclusion:** Configured `.gitignore`, `.gitattributes` (`export-ignore`), `.dockerignore`, and `backend/.dockerignore` so `.env*` files and private keys are never staged or packaged while `.env.example` stays preserved.
- **Production Enforcement:** When `ENVIRONMENT == "production"`, `Settings` rejects `DEBUG=True`, rejects `JWT_SECRET_KEY < 32` characters or placeholder strings (`CHANGE-ME`), and rejects wildcard `CORS_ORIGINS="*"`. FastAPI disables OpenAPI/Swagger UI routes (`/docs`, `/redoc`) in production.
- **DSN Log Redaction:** `redact_secrets()` strips password segments from PostgreSQL/SQLAlchemy DSNs in error strings and logs.

### Phase 2: Persistent Refresh-Token Rotation & Replay Defense
- **Hashed Session Storage:** `RefreshTokenSession` persists only SHA-256 hashes (`token_hash`) keyed by token family (`family_id`), expiration (`expires_at`), revocation timestamp/reason (`revoked_at`, `revoked_reason`), and replacement pointer (`replaced_by_id`).
- **Single-Use Rotation & Replay Prevention:** `/api/v1/auth/refresh` validates the session hash and rotates cleanly to a new child session. If an already-rotated or revoked token from the family is presented (token replay), the entire `family_id` is marked revoked (`revoked_reason="replay_detected"`) and **committed before raising `UnauthorizedError` (HTTP `401`)**, preventing FastAPI `get_db()` exception rollback from undoing revocation.
- **Logout Support:** Added `POST /api/v1/auth/logout` with `revoke_all_sessions` support to revoke either the targeted family or all active sessions for the user without breaking stateless short-lived access tokens (`jti`, strict string `sub` validation).

### Phase 3: Prompt-Injection Boundary Hardening
- **Structural Delimiter Isolation:** Buyer messages are wrapped inside `<customer_utterance role="buyer" untrusted="true">` after ASCII control-character removal and `&`/`<`/`>` escaping (`escape_xml_text`), ensuring only genuine outer delimiters exist.
- **Data-Only System Separation:** System prompts place immutable guardrails inside `<trusted_system_instructions>`, while tenant config and project facts are isolated inside `<tenant_agent_configuration data_only="true">` and `<verified_project_knowledge data_only="true">`.
- **Instruction/KB Sanitization:** `sanitize_untrusted_config_or_kb_text()` detects spoofed closing/system XML tags and imperative override patterns (`INJECTION_DIRECTIVE_PATTERNS`), redacts directives, and logs telemetry (`injection_attempt_detected`, `kb_injection_sanitized`).
- **Persona Guardrail:** `_build_initial_greeting` enforces AI self-disclosure and blocks prohibited human-identity claims (`contains_prohibited_greeting_claim`).

### Phase 4: Knowledge-Base Integrity & Conflict Quarantine
- **Schema & Versioning (`be5da7b3f2c8`):** `project_knowledge` now tracks `version`, UTC-validated `effective_from` / `effective_until`, `source_reference`, and `supersedes_id` (`fk_project_knowledge_supersedes_id`).
- **Superseding & Effective Windows:** Creating a superseding row validates window bounds (`422` when invalid), deactivates the superseded record, and increments `version`. Expired or future-effective records are excluded from verified AI context.
- **Conflict Quarantine (No Silent Selection):** `_detect_field_conflicts` evaluates active entries for contradictions across `rera_registration_number`, `possession_timeline`, `payment_plans`, `floor_plan_details` (`floor_plans`), and `price_range_info` (both KB-vs-KB and KB-vs-CRM Project price ranges, carefully requiring explicit INR markers/units so `"2BHK"`/`"3BHK"` never trigger false pricing mismatches). Conflicted fields are excluded from verified prompt facts, surfaced via `GET /api/v1/projects/{project_id}/knowledge/integrity`, and force deterministic localized sales-team deferral if an LLM reply attempts to state an unverified or conflicting value.

### Phase 5: Health Check Hardening
- **`GET /health` Resilience:** When `SELECT 1` succeeds, returns HTTP `200`. When PostgreSQL is unreachable or raises an exception, logs a redacted failure record on the `app.health` logger and returns HTTP `503` with `{"status": "degraded", "app": settings.APP_NAME, "database": "unavailable"}` and zero internal exception text.

---

## 5. Database Password & JWT Secret Rotation Procedures

### PostgreSQL Password Rotation Procedure
1. Connect via `psql` and update the database role password to a newly generated random credential:
   ```sql
   ALTER ROLE postgres WITH PASSWORD '<NEW_STRONG_DB_PASSWORD>';
   ```
2. URL-encode special characters in the password (e.g., `@` -> `%40`) and update `DATABASE_URL` and `TEST_DATABASE_URL` in `backend/.env` or your secret manager.
3. Restart the FastAPI API processes and Alembic/worker processes to rebuild SQLAlchemy connection pools.
4. Verify `GET /health` returns HTTP `200` (`"database": "connected"`) and `alembic current` reports `be5da7b3f2c8 (head)`.

### JWT Secret Key Rotation Procedure
1. Generate a high-entropy secret (`>= 64` chars):
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(64))"
   ```
2. Update `JWT_SECRET_KEY` in `backend/.env` or your secret manager.
3. Revoke all active refresh-token sessions in PostgreSQL:
   ```sql
   UPDATE refresh_token_sessions
   SET revoked_at = NOW(), revoked_reason = 'key_rotation'
   WHERE revoked_at IS NULL;
   ```
4. Restart all backend workers so `Settings` reloads the new `JWT_SECRET_KEY`.
5. Confirm prior access/refresh tokens return HTTP `401` and newly authenticated sessions rotate normally.

---

## 6. Automated Tests Executed & Verified Results

All database-backed tests ran against PostgreSQL 18 (`ai_call_agent_test`) after migration `be5da7b3f2c8`:

1. **Targeted Security, Auth Rotation, Isolation, Prompt Injection, KB Integrity & Health Suite**
   - Command:
     `pytest tests/test_auth.py tests/test_security_auth_rotation.py tests/test_tenant_isolation.py tests/test_lead_assignment_and_rbac.py tests/test_security_prompt_injection.py tests/test_qa_security_critical.py tests/test_knowledge_integrity.py tests/test_agents_and_knowledge.py tests/test_health.py -v`
   - Result: **38 passed, 0 failed** (`124.91s`)

2. **AI Conversation, Objections, 20-Scenario Gate & Reliability Suite**
   - Command:
     `pytest tests/test_conversations_and_qualification.py tests/test_objections_handoff_and_safety.py tests/test_qa_20_conversations.py tests/test_qa_reliability.py -v`
   - Result: **8 passed, 1 skipped, 0 failed** (`67.04s`; `test_optional_live_llm_provider_smoke` skipped because `RUN_LIVE_LLM_QA` is unset)

3. **20-Conversation Repeatable QA Runner (`scripts/run_ai_qa.py --compare-baseline`)**
   - Report: `AI_AGENT_QA_REPORT.md`
   - **20-Conversation Average Score:** **100.0 / 100** (Target `>= 90.0`)
   - **Fabricated Facts:** **0**
   - **Critical Conversation Failures:** **0**
   - **DNC Compliance Accuracy:** **100.0%**
   - **CRM Update Accuracy:** **100.0%**
   - **Critical Security Matrix:** **12 / 12 PASS**
   - **Reliability Matrix:** **2 / 2 PASS**

4. **Full Backend Regression Suite (`pytest -v`)**
   - Collected: **63 items**
   - Result: **62 passed, 1 skipped, 0 failed** (`185.48s`; live LLM optional smoke test skipped when `RUN_LIVE_LLM_QA` is unset)

5. **Non-`.env` Credential Leak Scan**
   - Result: **0 matches** across all repository files outside `backend/.env`

---

## 7. Remaining Risks & Recommendations

- **Local Development Password Rotation Pending User Action:** Because an earlier local dev password had previously appeared in documentation before being scrubbed in Phase 1, rotate your local/host PostgreSQL password and `JWT_SECRET_KEY` (and invalidate `refresh_token_sessions`) using Section 5 before deploying to any shared, staging, or production environment.
- **Local `.env` Development Settings:** Local `backend/.env` remains configured with `ENVIRONMENT=development` and `DEBUG=True` for developer convenience; always set `ENVIRONMENT=production` and `DEBUG=false` in deployed environments.
- **Git Repository Initialization Notice:** No `.git/` directory currently exists in the workspace root (`git` history is not initialized yet); `.gitignore` and `.gitattributes` are in place for when Git is initialized.
- **Live LLM Provider Evaluation:** `test_optional_live_llm_provider_smoke` remains skipped unless `RUN_LIVE_LLM_QA=1` is explicitly enabled with live API credentials; live model evaluations were omitted by design to avoid external API charges during QA/remediation.
- **Next Milestone Boundary:** Milestone 4 (Telephony Integration) has intentionally **not** been started and awaits explicit approval.
