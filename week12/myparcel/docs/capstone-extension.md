# Capstone Extension — MyParcel

This document describes the extension of MyParcel into a capstone exercise that
revisits the project's technologies on one product. It is additive: the existing demo,
deterministic fallbacks, privacy boundaries and synthetic fixtures remain the
foundation.

All data is synthetic. Nothing here sends real email, scrapes live websites, calls
real carriers or moves Private Assistant documents to a cloud endpoint.

## Agreed scope

| # | Block | Topics | Status |
| --- | --- | --- | --- |
| 1 | Shared observability and LLM runtime (`observability/`) | Cost control, observability, prompt versioning | Implemented |
| 2 | Hybrid RAG in Private Assistant (`sentence-transformers` + Chroma, RRF fusion, keyword fallback) | Embeddings, vector stores, chunking; RAG evaluation | Implemented |
| 3 | MyParcelOps SQL Server database (standalone SQL scripts, no sync). MCP server with read-only entity-shaped tools; Owner Agent chat with three scenarios | MCP, tool calling, structured outputs; SQL/full stack | Implemented |
| 4 | Partner Scout orchestration on LangGraph (`classifier → planner → tool loop → evaluator → replanner`), deterministic path as fallback | LangGraph, multi-agent, reflection, memory, cost limits | Implemented (draft workflow) |
| 5 | Conversational shipment intake via tool calls with explicit human confirmation | Chatbots, intent via tools, conversation memory | Implemented |

Deliberately out of scope: a scikit-learn reply classifier, Whisper voice intake,
vision extractors, a separate Node.js service, AWS IaC/deploy, CI eval gates and a
scoring bias audit.

## Shared LLM layer (implemented)

`observability/` provides one OpenAI-compatible client that works with **any
compatible endpoint**:

- Default: DeepSeek (`LLM_BASE_URL=https://api.deepseek.com/v1`, `LLM_MODEL=deepseek-chat`,
  key in `.env` as `LLM_API_KEY` or `DEEPSEEK_API_KEY`).
- Local alternative: Ollama (`ollama pull qwen3.5:4b`,
  `LLM_BASE_URL=http://127.0.0.1:11434/v1`, `LLM_MODEL=qwen3.5:4b`).
- Per-role models: `SCOUT_CLASSIFIER_MODEL`, `SCOUT_DRAFTER_MODEL`, `AGENT_MODEL`,
  `INTAKE_MODEL` (fall back to `LLM_MODEL`).
- Token budgets (`TokenBudget`) and cost estimates (`cost.py`), recorded per call.
- Traces in `.cache/observability/traces.jsonl` (gitignored): metadata only, no
  prompts, documents or keys. `python -m observability report` summarises usage.
- Structured outputs use JSON mode + Pydantic validation, not partial function-call
  arguments (D-034).

**Privacy split (D-033):** Private Assistant inference and embeddings stay
loopback-only. Only synthetic MyParcel data may be sent to DeepSeek or another remote
OpenAI-compatible endpoint (D-039).

## Planned architecture

```
Customer portal (web) ─┐
Owner mobile app ──────┼──► Backend API (FastAPI + SQLite)
                       │
                       ├── conversational intake agent
                       │
Owner Agent chat ──────┼──► MCP client ──► MyParcel MCP server ──► SQL Server MyParcelOps
                       │                    (read-only, entity tools)  (SQL scripts, seed)
                       │
Partner Scout ─────────┴──► LangGraph graph (fallback: deterministic rules)
                              │
                              └── shared LLMRuntime (DeepSeek default / local Ollama)
                                    └── traces, budgets, cost

Private Assistant ──► local sentence-transformers + Chroma (hybrid RRF retrieval)
                  └── loopback Ollama (deterministic totals and grounding checks)
```

### Owner Agent scenarios (block 3, implemented)

1. **Free capacity to Hamburg** — "What is the free capacity situation for the next
   shipments to Hamburg?" Uses `get_available_capacity` and `get_upcoming_shipments`;
   highlights O-2005 (60 m³ free after S-1011), O-2006, O-2007, O-2008 and S-1009…S-1012.
2. **Capacity supplier problems** — "Do we have any problems with our capacity
   suppliers right now?" Uses `list_capacity_gaps`, `list_expiring_offers` and
   `list_inactive_carriers`; highlights S-1007/S-1012 gaps, expiring O-2012 and
   inactive carrier C-6.
3. **Today's decision queue** — "Who is ready to work with us and what do I need to
   decide today?" Uses `list_pending_actions`, `list_carrier_pipeline` and `get_lead`;
   highlights outreach approval L-3, replies L-2/L-5, expiring O-2012 and unmatched
   S-1007.

Implemented files:
- `db/sqlserver/01…05*.sql` — MyParcelOps schema, synthetic seed, SQL views
  (`v_offer_free_capacity`, `v_capacity_gaps`, `v_pending_actions`) and the read-only
  login `myparcel_mcp_ro`.
- `mcp_server/` — FastMCP server with 9 read-only entity-shaped tools, Pydantic models
  and a pyodbc repository (no raw-SQL tool).
- `owner_agent/` — LangGraph loop (`call_model ↔ tools`), `max_steps` guard, unknown
  tool/invalid-argument handling, observability traces, CLI `ask`/`chat`/`scenarios`.
- Backend `POST /api/owner/assistant` (owner token required) exposes the agent to the
  owner app; tools stay read-only and writes remain in the existing owner UI behind
  human approval.

## Hybrid RAG in Private Assistant (implemented)

`private_assistant/embeddings.py` and `vector_index.py` add local semantic retrieval:
`sentence-transformers` (default `paraphrase-multilingual-MiniLM-L12-v2`) embeds
passages into a persistent Chroma collection under `.cache/private_assistant/chroma`.
Passage ids are content hashes, so only new/changed passages are embedded. `retrieval.hybrid_search()`
fuses keyword and vector rankings with RRF (k=60) and drops weak matches above
`PRIVATE_VECTOR_MAX_DISTANCE` (default 0.75). If embeddings or Chroma are unavailable
(or `PRIVATE_VECTOR_ENABLED=false`), it falls back to the original keyword search.
Financial/contract deterministic rules, citations and numeric grounding are unchanged.
`private_assistant/eval/rag_eval.py` compares keyword vs hybrid retrieval (hit@3, MRR,
negative clean rate) over `private_assistant/eval/questions.json`.

## Running the implemented parts

```powershell
# from the project root
.\backend\.venv\Scripts\python.exe -m pytest observability\tests
.\backend\.venv\Scripts\python.exe -m ruff check observability
.\backend\.venv\Scripts\python.exe -m observability report

.\private_assistant\.venv\Scripts\python.exe -m pytest private_assistant\tests
.\private_assistant\.venv\Scripts\python.exe -m ruff check private_assistant
.\private_assistant\.venv\Scripts\python.exe -m private_assistant.eval.rag_eval --compare
```

`scripts\test.ps1` and `scripts\lint.ps1` include the observability package and the
assistant tests.

## Partner Scout LangGraph workflow (implemented)

`partner_scout/graph.py` implements the reflection-agent pattern for outreach
drafting:

```
classify ──► planner ──► tools (tool loop) ──► evaluator ──► replanner
                  ▲                                          │
                  └──────────── replan (max_replans) ◄───────┘
```

- `classifier` (role `classifier`, JSON mode) produces `LeadAssessment`
  (`STRONG|PARTIAL|WEAK` + focus) with a rule-based baseline as fallback/retry anchor.
- `planner` (role `planner`) returns an allowlisted `DraftPlan`
  (`build_base_draft`, optional `polish_dutch`, `verify_numbers`); invalid plans
  retry once then use the deterministic default plan.
- `tools` executes one tool per graph step, bounded by `max_tool_calls`. Polish must
  preserve every number and simulation label; violations are rejected immediately.
- `evaluator` gates on deterministic verification (`verify_draft`) plus an optional
  structured LLM review (role `evaluator`); evaluator failure falls back to the
  deterministic verdict.
- `replanner` loops back to `planner` with feedback up to `max_replans`; otherwise the
  deterministic `Drafter` draft is returned with an explanatory `notice`.
- Backend switch: `SCOUT_USE_LANGGRAPH=1` (default `0`) routes `draft_for_lead` through
  the graph; any graph exception falls back to `Drafter`. The deterministic path needs
  no model or network.
- Accepted polished drafts have `Draft.mode="llm"`; LLM traces come from
  `observability` (`component="partner_scout"`, prompt labels `scout.*@v1`).
- `LLM_REASONING_EFFORT=none` is supported for thinking models such as local
  `qwen3.5:4b` served by Ollama's OpenAI-compatible endpoint.

Verified: unit tests cover the happy path, numeric violation + replan retry, evaluator
rejection exhausting replans, invalid structured output retry/fallback, unavailable
LLM, no-LLM mode, the `max_tool_calls` cap and the backend switch with graph fallback.
A real run with local Ollama `qwen3.5:4b` (reasoning disabled) produced a structured
assessment and planner plan and accepted the draft path.

## Conversational shipment intake (implemented)

- `intake_agent/validation.py` — deterministic Pydantic validation mirroring the public
  `ShipmentCreate` payload (required fields, email, ISO date on or after demo date,
  positive volume) and `is_confirmation_message()` for short affirmative replies.
- `intake_agent/tools.py` — tool schemas `validate_shipment_fields` and
  `create_shipment(payload, confirmed)` plus `HttpShipmentGateway`, which posts to the
  existing public `POST /api/shipments` endpoint.
- `intake_agent/agent.py` — LangGraph tool loop (`call_model ↔ tools`) with
  conversation memory across turns. The server enforces the confirmation gate:
  `confirmation_granted` is set only by the server on an explicit user confirmation
  turn (`confirm=true` from API/UI or an affirmative message while a draft is
  pending); `create_shipment` runs only when `confirmed=true` AND that server grant
  is present AND the payload equals the pending validated draft. Any other attempt is
  a tool error and never touches the gateway. A session creates at most one shipment.
- Backend `POST /api/intake/message` manages in-memory sessions (`session_id`) and
  returns `reply`, `awaiting_confirmation`, `draft`, `created`, `tool_events`,
  `trace_ids`.
- Web route `/request/chat` (`ChatIntakePage`) with chat log, pending summary card,
  **Confirm and create shipment** button (sends `confirm: true`), and links to the
  confirmation/tracking pages.
- CLI: `python -m intake_agent chat`.
- LLM traces come from `observability` (`component="intake_agent"`, role `intake`,
  prompt `intake.agent@v1`); LLM failures map to stable `INTAKE_*` error codes.

## Status

All five agreed blocks are implemented. Deliberately out of scope remain: the
scikit-learn reply classifier, Whisper voice intake, vision extractors, a separate
Node.js service, AWS IaC/deploy, CI eval gates and a scoring bias audit.
