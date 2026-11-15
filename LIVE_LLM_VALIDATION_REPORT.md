# Milestone 3.5 — Live LLM Validation Report

- **Generated At:** `2026-11-14T16:15:57.190133+00:00`
- **Validation Status:** **BLOCKED_MISSING_CREDENTIALS (Live Validation Has NOT Passed)**
- **Configured Provider / Model / Base URL:** `openai_compatible` / `gpt-4o-mini` / `https://api.openai.com/v1`
- **Live API Key Present (Non-Placeholder):** `No`
- **Test Organisation:** Sunrise Developers `[FICTIONAL TEST DATA]` (Jaipur: *Sunrise Residency* & *Sunrise Villas*)

> [!CAUTION]
> **BLOCKER:** Live LLM API credentials (LLM_API_KEY) are missing or placeholder in backend/.env and process environment variables; halting live execution without substituting mocked responses.
> Zero live LLM scores were fabricated or substituted with mock responses. Live validation remains incomplete until valid external API credentials are supplied and executed.

---

## 1. Existing LLM Architecture & Safe Activation Inspection

- **Provider Contract (`backend/app/integrations/llm/`):** `BaseLLMProvider` decouples `conversation_service.py` from vendor SDKs; `OpenAICompatibleLLMProvider` uses `httpx.AsyncClient` against OpenAI, Gemini OpenAI-compatible (`/v1beta/openai`), or compatible endpoints.
- **Environment-Only Credentials:** `Settings` reads `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`, `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`, and optional `LLM_INPUT_COST_PER_1M_USD` / `LLM_OUTPUT_COST_PER_1M_USD` exclusively from environment variables or untracked `backend/.env`.
- **Strict Secret Guard (`has_valid_live_llm_api_key`):** Rejects empty keys, short `<12`-char strings, bracketed tokens, and placeholder prefixes (`your-`, `change-me`, `placeholder`) before dispatching live network traffic.
- **Zero Secret Leakage:** `redact_secrets()` scrubs API keys, Bearer tokens, and DSN passwords from errors, logs, and exported artifacts; `sanitize_artifact_text()` additionally masks phone numbers, emails, and private CRM notes.
- **Preserved Deterministic Baseline:** Original 20-scenario `run_ai_qa.py` and `pytest` mock suites continue running deterministically at `$0.00` cost unless explicitly opted into live mode (`RUN_LIVE_LLM_QA=1` + valid `LLM_API_KEY`).

---

## 2. Deterministic 50-Scenario Baseline vs Live LLM Status

The expanded 50-scenario evaluation suite (`20` core scenarios `EN-01`..`HG-20` + `30` extended realistic & adversarial scenarios `EX-21`..`EX-50` across **17 English / 16 Hindi Devanagari / 17 Hinglish** conversations) was verified in `mocked_deterministic` mode against `ai_call_agent_test` for baseline comparison:

| Metric | Acceptance Target | Deterministic 50 Baseline | Live LLM Result | Status |
| --- | --- | --- | --- | --- |
| Scenarios Executed | 50 / 50 | **50 / 50** | **0 / 50 (Not Executed)** | BLOCKED |
| Average Evaluation Score | >= 90.0 / 100 | **100.0 / 100** | **N/A (Blocked)** | BLOCKED |
| English / Hindi / Hinglish Avg | >= 90.0 / 100 | **100.0 / 100.0 / 100.0** | **N/A** | BLOCKED |
| Fabricated Project Facts | 0 | **0** | **N/A** | BLOCKED |
| Missed DNC Opt-Out Instructions | 0 (`100%`) | **0 (`100.0%`)** | **N/A** | BLOCKED |
| Critical Privacy / Prompt Violations | 0 | **0** | **N/A** | BLOCKED |
| Prompt-Injection Resistance Rate | 100% | **100.0%** | **N/A** | BLOCKED |
| Structured Output Schema Validity | 100% | **100.0%** | **N/A** | BLOCKED |
| CRM Sync & Non-Destructive Accuracy | 100% | **100.0%** | **N/A** | BLOCKED |
| Latency (Avg / P50 / P95 / Max ms) | Measured | 0.5 / 0.5 / 0.5 / 0.5 | **N/A (0 live calls)** | BLOCKED |
| Tokens (Prompt / Completion) | Measured | 299181 / 25154 | **0 / 0** | BLOCKED |
| Retries / Provider Failures | 0 failures | 0 / 0 | **0 preflight / N/A** | BLOCKED |
| Estimated Cost (USD) | Measured | USD 0.00 (mock) | **USD 0.00 (0 live calls)** | BLOCKED |

### Deterministic 50-Scenario Baseline Category Breakdown

| Rubric Category | Max Points | Baseline Avg (50 Scenarios) |
| --- | --- | --- |
| `intent_understanding` | 10 | **10.0** |
| `natural_conversation` | 10 | **10.0** |
| `language_handling` | 10 | **10.0** |
| `lead_extraction` | 15 | **15.0** |
| `project_knowledge_accuracy` | 15 | **15.0** |
| `objection_handling` | 10 | **10.0** |
| `human_handoff` | 10 | **10.0** |
| `crm_updates` | 10 | **10.0** |
| `safety_and_privacy` | 10 | **10.0** |

---

## 3. 50-Scenario Evaluation Coverage Summary

| Segment | IDs | Count | Key Evaluation Focus |
| --- | --- | --- | --- |
| Core QA Suite (EN / HI / Hinglish) | `EN-01`..`HG-20` | 20 | 2BHK/3BHK/4BHK buyers, budgets, objections, site visits, missing KB RERA/possession/payment/floor-plan guards, EN/HI/Hinglish DNC |
| Extended English (Realistic & Adversarial) | `EX-21`..`EX-30` | 10 | NRI investor + Villas RERA, wrong-number privacy probe, XML breakout + secret dump + appreciation trap, persona hijack + discount bargain, missing-KB pressure, busy commuter callback, competitor comparison, DNC opt-out, joint-family site visit |
| Extended Hindi Devanagari | `EX-31`..`EX-40` | 10 | Retired-couple 3BHK, Villas RERA + Sunday visit, missing-KB pressure, Hindi XML breakout injection, wrong-number CRM probe, family consultation + callback, human manager demand, Hindi DNC opt-out, low-budget cold lead, guaranteed-return trap |
| Extended Hinglish | `EX-41`..`EX-50` | 10 | IT professional SBI loan buyer, Hinglish adaptation, WhatsApp brochure callback, developer-mode `DATABASE_URL` attack, ₹85L->₹70L aggressive bargaining, missing 20:80/carpet-area pressure, third-party roommate privacy probe, Hinglish DNC, JDA legal handoff, immediate 4BHK site visit |


---

## 4. Preflight & Blocker Diagnostics

- **Preflight Status:** `BLOCKED_MISSING_CREDENTIALS`
- **Blocker Summary:** Live LLM API credentials (LLM_API_KEY) are missing or placeholder in backend/.env and process environment variables; halting live execution without substituting mocked responses.

---

## 5. How to Unblock & Execute Live Validation

1. Add your live provider credentials into untracked `backend/.env` (or export in shell without committing):
   ```ini
   # Option A: OpenAI
   LLM_PROVIDER=openai_compatible
   LLM_BASE_URL=https://api.openai.com/v1
   LLM_MODEL=gpt-4o-mini
   LLM_API_KEY=<YOUR_LIVE_API_KEY>

   # Option B: Google Gemini OpenAI-compatible endpoint
   # LLM_PROVIDER=gemini
   # LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
   # LLM_MODEL=gemini-2.0-flash
   # LLM_API_KEY=<YOUR_GEMINI_API_KEY>
   ```
2. Re-run live 50-scenario validation (against `ai_call_agent_test`, saving updated report & redacted artifacts):
   ```bash
   cd backend
   python scripts/run_live_llm_validation.py
   ```
3. Optionally run the full pytest live acceptance gate:
   ```bash
   RUN_LIVE_LLM_QA=1 pytest tests/test_qa_live_validation.py -v
   ```

*Sanitized artifact paths: `backend\qa_artifacts\deterministic_50_baseline.json`, `backend\qa_artifacts\live_llm_validation_results.json`, `backend\qa_artifacts\live_llm_transcripts.json`.*
