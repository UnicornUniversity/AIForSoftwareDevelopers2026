# Decision Log — MyParcel

Status values: **Accepted**, **Proposed**, **Unknown**, **Superseded**.
Unknowns are recorded rather than silently guessed.

| ID | Decision | Status | Rationale |
| --- | --- | --- | --- |
| D-001 | Fictional demo date is **2026-11-20** for all seeded fixtures. | Accepted | Deterministic demos; no runtime clock dependency. |
| D-002 | Modular monolith: FastAPI + SQLAlchemy/SQLModel + SQLite. | Accepted | Small team, fast startup, easy reset; PostgreSQL remains configurable. |
| D-003 | Web portal uses React + TypeScript + Vite. | Accepted | Common default; fast dev server and familiar stack. |
| D-004 | Android app uses Expo + React Native + TypeScript; installed APK, not a PWA. | Accepted | Product requirement; demonstrates real device workflow. |
| D-005 | Private Assistant runs against local Ollama over loopback with a deterministic fallback. | Accepted | Privacy boundary and offline demo resilience. |
| D-006 | Partner Scout reads only a local fictional website corpus and a mock mailbox. | Accepted | No live scraping or real outreach. |
| D-007 | Numeric financial totals are computed in Python, never by the LLM. | Accepted | Correctness and auditability. |
| D-008 | Shipment state machine: `REQUESTED → MATCHED/ASSIGNED/CANCELLED`, `MATCHED → ASSIGNED/CANCELLED`, `ASSIGNED → IN_TRANSIT/CANCELLED`, `IN_TRANSIT → DELIVERED`. | Accepted | Minimal, enforceable demo lifecycle. |
| D-009 | Public tracking uses an opaque token, separate from internal IDs. | Accepted | Prevents enumeration of internal shipments. |
| D-010 | Demo owner authentication is a basic token/session, explicitly non-production. | Accepted | Keeps owner-only operations testable without an identity provider. |
| D-011 | AWS deployment is optional and never executed automatically. | Accepted | Safety and cost; human approval required. |
| D-012 | Code, comments and developer docs are English. | Accepted | Repository convention. |
| D-013 | Partner Scout primary campaign: Rotterdam/Amsterdam/Utrecht → Prague/Brno. | Accepted | Matches the change request and fictional carrier corpus. |
| D-014 | Python dependencies are pinned in `requirements.txt`; no paid API is required. | Accepted | Reproducibility and offline fallback. |
| D-015 | Database engine is configurable via `DATABASE_URL` (SQLite default). | Accepted | Documented path to PostgreSQL without changing demo defaults. |
| D-016 | Which AWS target (App Runner vs. ECS/Fargate vs. other) was chosen. | Superseded by D-028 | Trade-off research; persistence must be solved explicitly. |
| D-017 | Whether a physical Android device and EAS credentials are available for verification. | Unknown | Depends on the local environment; see `mobile/README.md`. |
| D-018 | Exact Ollama model name available on the demo machine. | Unknown | Configurable; fallback works without any model. |
| D-019 | Whether CI will actually run remotely (GitHub remote/actions enabled). | Unknown | Workflow is committed; local equivalent checks are the reliable gate. |
| D-020 | Containerisation/Docker for local dev is optional. | Proposed | Not required by the project; avoid adding tooling unless it simplifies the demo. |
| D-021 | Outreach approval is a server-side transition requiring `{"approve": true}`; it writes only to `mock-sent/sent.json`. | Accepted | A UI-only checkbox would be bypassable; the mock inbox stays read-only. |
| D-022 | A partner can be `QUALIFIED` only when the latest reply is `INTERESTED` or `COUNTEROFFER`; other intents require clarification or rejection. | Accepted | Prevents approving a refusal or an ambiguous answer. |
| D-023 | Scout discovery, scoring and reply classification never use the network. The optional Ollama polisher is loopback-only and affects wording only. | Accepted | Offline, deterministic demo with an honest privacy boundary. |
| D-024 | Existing SQLite files created before Scout support must be reset because `create_all` does not add columns. | Accepted | Documented demo reset; no automatic destructive migration. |
| D-025 | `/api/health` always returns 200 with `ok`/`degraded` and per-check detail; `/api/health/ready` returns 503 when checks fail. | Accepted | A demo must start even with missing fixtures, but readiness must not lie to an orchestrator. |
| D-026 | Diagnostics are read-only and never create fixtures, seed data or directories; `create_app` only logs failed checks. | Accepted | Health checks must not mutate demo state or mask a broken setup. |
| D-027 | `scripts\reset-demo.ps1` prints its plan and exits 1 unless `-Yes` is passed; CI and agent runs may verify the refusal but never the destructive path. | Accepted | Human approval gate for destructive database resets. |
| D-028 | Optional AWS target is App Runner + private ECR, with an optional S3/CloudFront static site. | Proposed | Smallest managed path; no VPC/ALB for a demo. Requires human approval and is not deployed. |
| D-029 | The AWS demo is stateless: ephemeral SQLite on `/tmp`, seeded at container start, capped at one instance. Data is lost on restart and this is documented, not presented as durable. | Accepted | Avoids RDS cost for a synthetic demo; RDS remains the documented durable alternative but is not implemented. |
| D-030 | Local API examples and the web portal default use `http://127.0.0.1:8000/api`, not `localhost`. | Accepted | On Windows, `localhost` may resolve to IPv6 `::1` while Uvicorn listens on IPv4; the failure was reproduced on Windows. |
| D-031 | `scripts\dev.ps1` treats native Uvicorn stderr as diagnostic output and reports a `Completed` job as an unexpected exit. | Accepted | PowerShell 5.1 otherwise promotes an `INFO:` line to a terminating error and shuts both servers down. |
| D-032 | Shared LLM layer (`observability/llm.py`) targets any OpenAI-compatible `/chat/completions` endpoint. Default is DeepSeek (`https://api.deepseek.com/v1`, `deepseek-chat`); the local alternative is Ollama at `http://127.0.0.1:11434/v1` with `qwen3.5:4b`. | Accepted | One client for all agent phases; provider chosen by `.env`, no vendor SDK or hard-coded key. |
| D-033 | Private Assistant remains loopback-only for LLM inference; its documents and questions are never sent to the cloud endpoint. Hybrid RAG embeddings are local (`sentence-transformers` + Chroma). | Accepted | Preserves the privacy boundary: only synthetic MyParcel data may use DeepSeek. |
| D-034 | Structured outputs on DeepSeek use JSON mode plus Pydantic validation (one retry on invalid JSON) instead of relying on partial function-call arguments. | Accepted | Function calling on DeepSeek can return only changed fields; JSON mode returns complete objects. |
| D-035 | LLM traces are appended as JSONL to `.cache/observability/traces.jsonl` (gitignored) with component, role, model, endpoint, prompt version, tokens, latency, estimated cost and sanitised error only. Token budgets are enforced in `LLMRuntime`. | Accepted | Auditable cost and latency without logging prompts, document contents or API keys. |
| D-036 | MyParcelOps is a separate SQL Server database created from standalone SQL scripts (schema + synthetic seed). There is no sync with the backend SQLite. The MCP server reads it through a read-only login and exposes entity-shaped tools only (no raw-SQL tool). | Accepted | Entity-shaped read-only boundary; no drift expectations. |
| D-037 | Partner Scout orchestration is available on LangGraph (`classifier → planner → tool loop → evaluator → replanner`) with structured outputs and step/replan/token limits; the deterministic rules path remains the fallback and default offline behaviour. | Accepted | Teaches reflection-agent design while keeping the offline demo deterministic. |
| D-038 | Conversational intake creates a shipment only after explicit human confirmation (`confirmed=true`) through the existing public `POST /api/shipments` endpoint. | Accepted | Reuses validated business logic and keeps the approval gate visible. |
| D-039 | D-023 remains in force for the deterministic path and for Private Assistant. The optional LangGraph Partner Scout path may use the shared configured endpoint (DeepSeek by default) because its inputs are synthetic; the deterministic path stays network-free. | Accepted | Activates D-032 without weakening the private-document boundary. |
| D-040 | Private Assistant retrieval is hybrid: keyword scoring plus local `sentence-transformers` embeddings in a persistent Chroma index under `.cache/private_assistant/chroma`, fused with RRF (k=60). Vector matches above `PRIVATE_VECTOR_MAX_DISTANCE` (default 0.75 cosine distance) are dropped. Any embedding/Chroma failure falls back to keyword-only search. `PRIVATE_INDEX_DIR` must be outside `PRIVATE_DATA_DIR`. | Accepted | Adds semantic recall for paraphrases and Dutch sources while keeping fixtures read-only, offline fallback and existing citations/grounding intact. |
| D-041 | The Owner Agent is exposed to the app through `POST /api/owner/assistant` (owner bearer token required). It returns `answer`, `tool_events`, `trace_ids`, `steps` and `notice`; failures map to stable `ASSISTANT_*` error codes. Existing write operations stay in their own owner endpoints with human approval. | Accepted | Gives the mobile/web owner surfaces one chat entry point without granting the agent write access to MyParcelOps or the backend. |
| D-042 | Partner Scout drafting has an opt-in LangGraph reflection workflow (`SCOUT_USE_LANGGRAPH=1`, default `0`): classifier → planner → tool loop → evaluator → replanner, structured JSON mode outputs validated by Pydantic with one retry, `max_replans`/`max_tool_calls` caps, deterministic assessment/plan fallbacks and deterministic `Drafter` draft as the final fallback. Any new number, lost simulation label or changed subject rejects a polished draft. Accepted polished drafts use `Draft.mode="llm"`. | Accepted | Demonstrates the reflection-agent architecture with bounded loops and measured cost while keeping the offline deterministic demo path unchanged. |
| D-043 | The shared LLM client forwards optional `LLM_REASONING_EFFORT` as `reasoning_effort`. Thinking models such as `qwen3.5:4b` served by Ollama's OpenAI-compatible endpoint otherwise spend the whole `max_tokens` budget on hidden reasoning and return empty content; `LLM_REASONING_EFFORT=none` disables it. | Accepted | Makes the user's local `qwen3.5:4b` model usable with structured JSON outputs over the standard endpoint. |
| D-044 | Conversational intake (`intake_agent/`, `POST /api/intake/message`, web `/request/chat`) keeps sessions in process memory and enforces the confirmation gate server-side: a validated pending payload is stored, `confirmation_granted` comes only from an explicit user confirmation turn (`confirm=true` or an affirmative message while pending), and `create_shipment` requires `confirmed=true`, the server grant and an exact payload match before calling `POST /api/shipments` through `HttpShipmentGateway`. | Accepted | Makes the human confirmation real rather than trusting the model's `confirmed` argument; reuses the existing public shipment API and validation/business rules. |

## Open technical questions

1. Should shipments support multiple volume units (pallet, dimensions) in matching, or is
   m³ the only comparable measure? (Current: m³ comparable, dimensions stored for display.)
2. Should Partner Scout persist campaigns and conversations in the main SQLite database or
   its own local store? (Current: same backend database, separate tables.)
3. How should the mobile app cache the last shipment list for offline display? (Current:
   read-only cache of non-sensitive demo data.)
4. Is the AWS demo stateless-with-seed acceptable, or must it use a managed database?
   (Resolved by D-028 and D-029; RDS remains the documented durable alternative.)
