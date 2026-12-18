# Observability — shared LLM runtime, tracing and cost control

Common building block for the MyParcel AI components (Owner Agent, Partner Scout
LangGraph orchestration and conversational intake). It talks to **any
OpenAI-compatible `/chat/completions` endpoint** over plain HTTP — no vendor SDK.

- **Default endpoint:** DeepSeek (`https://api.deepseek.com/v1`, `deepseek-chat`).
- **Local alternative:** Ollama (`http://127.0.0.1:11434/v1`, `qwen3.5:4b`); no API
  key is required and calls are priced at zero.
- **Private Assistant does not use this package for cloud calls** — its documents stay
  local and its LLM remains loopback-only (see `docs/privacy-and-trust-boundaries.md`).

## Modules

| File | Purpose |
| --- | --- |
| `config.py` | `LLMSettings`: endpoint, key, default model, per-role model overrides, timeout, trace path; validates URLs and rejects embedded credentials/query strings. |
| `llm.py` | `OpenAIChatBackend` (HTTP transport via `httpx`), `LLMRuntime` (model-per-role, budgets, tracing, cost), `Message`, `ToolCall`, `LLMResponse`, `parse_json_object`. |
| `budget.py` | `TokenBudget` and `BudgetExceeded`: per-call `max_tokens` limit and per-session input+output token limit. |
| `cost.py` | `ModelPrice`, `DEFAULT_PRICES`, `estimate_cost` in USD using exact `Decimal` arithmetic. |
| `tracer.py` | `TraceRecord`, `Tracer` (append-only JSONL) and `summarize` for the report. Metadata only: never prompts, document text or API keys. |
| `prompt_versions.py` | `PromptVersion` and `prompt_label` — labels such as `scout.drafter@v1` recorded in every trace. |
| `cli.py` / `__main__.py` | `python -m observability report [--file PATH] [--json]`. |

## Configuration

Settings come from the process environment or the project-root `.env` (see
`.env.example`):

| Variable | Default | Meaning |
| --- | --- | --- |
| `LLM_BASE_URL` | `https://api.deepseek.com/v1` | OpenAI-compatible base URL. |
| `LLM_API_KEY` | — | API key; falls back to `DEEPSEEK_API_KEY`. Required for non-loopback endpoints. |
| `LLM_MODEL` | `deepseek-chat` | Default model when no role override is set. |
| `SCOUT_CLASSIFIER_MODEL`, `SCOUT_PLANNER_MODEL`, `SCOUT_DRAFTER_MODEL`, `SCOUT_EVALUATOR_MODEL`, `AGENT_MODEL`, `INTAKE_MODEL` | — | Optional per-role model overrides. |
| `LLM_REASONING_EFFORT` | — | Optional `reasoning_effort` field for endpoints that support it. For thinking models served by Ollama (e.g. `qwen3.5:4b` over `/v1`), set `none` so tokens are not spent on hidden reasoning. |
| `LLM_TIMEOUT_SECONDS` | `120` | HTTP timeout. |
| `OBSERVABILITY_TRACE_FILE` | `.cache/observability/traces.jsonl` | JSONL trace file (gitignored). |

For local Ollama, set `LLM_BASE_URL=http://127.0.0.1:11434/v1`,
`LLM_MODEL=qwen3.5:4b` and `LLM_REASONING_EFFORT=none` in `.env`.

> Do not put `$env:NAME = "..."` in PowerShell snippets for this project — keep
> settings in `.env` so every component reads the same values.

## Usage

```python
from observability.llm import LLMRuntime, Message
from observability.budget import TokenBudget

runtime = LLMRuntime.from_env(budget=TokenBudget(max_tokens_session=20_000))
response = runtime.complete(
    component="owner_agent",
    role="agent",
    messages=[
        Message("system", "Answer only from the tool results."),
        Message("user", "What is the free capacity to Hamburg?"),
    ],
    max_tokens=400,
    json_mode=True,
    prompt="agent.owner",
    prompt_version=1,
)
print(response.content, response.trace_id)
```

Every call writes one trace record (`ok`, `error` or `budget_exceeded`) with
component, role, model, endpoint, prompt label, token counts, latency and estimated
cost. Values are recorded in traces; `estimated_cost_usd` is `null` for remote models
without a configured price and `"0"` for loopback endpoints.

### DeepSeek structured output note

For JSON outputs use `json_mode=True` and validate with Pydantic
(`parse_json_object` parses the envelope). Do not rely on partial function-call
arguments from DeepSeek.

## Report CLI

```powershell
# from the project root, using the backend virtual environment
.\backend\.venv\Scripts\python.exe -m observability report
.\backend\.venv\Scripts\python.exe -m observability report --json
```

The report prints total calls, status breakdown, tokens, estimated cost, latency
p50/p95/max and groupings by component, role and model.

## Tests and lint

```powershell
.\backend\.venv\Scripts\python.exe -m pytest observability\tests
.\backend\.venv\Scripts\python.exe -m ruff check observability
```

Tests are offline: HTTP is mocked with `httpx.MockTransport`. They cover URL
validation, role model resolution, budgets, cost decimals, trace round-trip and
summaries, tool-call parsing, JSON mode, error/timeout handling, secret-free traces
and the report CLI.
