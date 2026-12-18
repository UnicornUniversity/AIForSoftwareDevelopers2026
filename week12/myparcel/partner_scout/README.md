# Partner Scout — MyParcel

Agentic discovery over a **local fictional** Dutch carrier corpus and a **mock** mailbox.
The backend imports this package; the deterministic rules path needs no model, paid API
key or network connection.

## Modules

- `schemas.py` — Pydantic v2 models for campaigns, profiles, evidence, scores, drafts,
  extracted terms and classified replies.
- `corpus.py` — `CorpusAdapter` reads `fixtures/partner-websites/corpus.json` and the
  local HTML pages with the standard-library parser. No HTTP client and no live scraping.
- `scoring.py` — transparent 100-point score: route fit 30, groupage 20, capacity 20,
  lead time 12, completeness 15. Missing facts are reported separately.
- `classifier.py` — deterministic reply intent (`INTERESTED`, `DECLINED`,
  `CLARIFICATION`, `COUNTEROFFER`, `AMBIGUOUS`) plus term extraction with source quotes.
- `drafter.py` — generated Dutch outreach and English translation from the same facts,
  carrying explicit simulation labels.
- `mailbox.py` — `MailboxAdapter` reads `fixtures/simulated-emails/inbox.json` and writes
  only to a separate mock sent folder. The inbox is never modified.
- `llm.py` — optional Ollama polisher for Dutch wording. Loopback-only, disabled by
  default, rejects new numbers, and falls back to the deterministic draft on any failure.
- `graph.py` — LangGraph reflection workflow for outreach drafting:
  `classify → planner → tools (tool loop) → evaluator → replanner` with structured
  JSON outputs (Pydantic + one retry), `max_replans` / `max_tool_calls` / token
  budgets, deterministic assessment and default plan as fallbacks, and deterministic
  `Drafter` draft as the final safety net. `polish_dutch` may only reword: any new
  number, lost `[SIMULATIE]`/`[SIMULATION]` label or changed subject is rejected.
  Enable in the backend with `SCOUT_USE_LANGGRAPH=1`; default is `0`, so the default
  path stays deterministic. All LLM calls go through `observability.LLMRuntime`
  (`component="partner_scout"`, roles `classifier`/`planner`/`drafter`/`evaluator`,
  prompt labels `scout.*@v1`). An accepted polished draft has `mode="llm"`; failures
  return the deterministic draft with an explanatory `notice`.

## Backend workflow

`backend/app/services/scout_service.py` exposes:

1. `create_campaign` — DRAFT campaign with routes and criteria.
2. `run_campaign` — local corpus scan and ranked leads with evidence.
3. `draft_for_lead` — AWAITING_APPROVAL with Dutch and English drafts.
4. `approve_outreach` — requires `approve=true`, appends to `mock-sent/sent.json` and
   records an outbound conversation. Nothing is sent.
5. `simulate_reply` — loads an inbound fixture from the lead's own `.test` domain,
   classifies it and extracts terms.
6. `decide_partner` — explicit human QUALIFIED/DECLINED decision.

API routes live under `/api/owner/scout`; see `docs/api-contract.md`.

## Safety properties

- No live scraping, real email or carrier contact.
- Every draft and message is labelled simulated.
- Human approval is required before outreach is recorded and before a partner is
  qualified.
- The full demo runs without a paid API key or Claude API access.
- `SCOUT_USE_LLM=0` is the default. When enabled, `SCOUT_OLLAMA_URL` must be loopback.
- `SCOUT_USE_LANGGRAPH=0` is the default. When enabled, drafting goes through the
  LangGraph workflow using the shared `LLM_*` endpoint; any failure falls back to
  `Drafter` and still requires human approval before outreach.

## Commands

From the project root:

```powershell
backend\.venv\Scripts\python.exe -m pytest partner_scout\tests
backend\.venv\Scripts\python.exe -m ruff check partner_scout backend
```

The backend suite exercises the same workflow over HTTP:

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests\test_scout_workflow.py
```
