# Owner Agent — chat over the MyParcelOps MCP server

A LangGraph agent for the business owner. It calls the read-only
`mcp_server` tools over MCP (stdio), uses the shared
`observability.LLMRuntime` (any OpenAI-compatible endpoint, DeepSeek by default,
local Ollama `qwen3.5:4b` as an alternative) and answers with entity IDs.

Graph:

```
call_model ──(tool calls and steps left)──► tools ──► call_model
     │
     └──(final answer or step limit)──► END
```

Guardrails:
- tools are read-only and come from the MCP server (`mcp_server/server.py`);
  unknown tool names and invalid arguments become tool error observations;
- the system prompt forbids arithmetic and inventing numbers, requires citing
  IDs and tells the model that actions are done in the MyParcel app;
- `max_steps` (default 6) bounds the loop; token budgets and traces come from
  `observability` (component `owner_agent`, role `agent`, prompt `owner.agent@v1`).

## Three demo scenarios (`owner_agent/scenarios.py`)

1. **Free capacity to Hamburg** — `get_available_capacity`, `get_upcoming_shipments`.
   Highlighted IDs: O-2005 (60 m³ free after S-1011), O-2006, O-2007, O-2008,
   S-1009…S-1012.
2. **Capacity supplier problems** — `list_capacity_gaps`, `list_expiring_offers`,
   `list_inactive_carriers`. Highlights S-1007 and S-1012, expiring O-2012,
   inactive carrier C-6.
3. **Today's decision queue** — `list_pending_actions`, `list_carrier_pipeline`,
   `get_lead`. Highlights outreach approval L-3, replies L-2 (counteroffer) and
   L-5 (interested), expiring O-2012, unmatched S-1007.

## Prerequisites

1. MyParcelOps database created and `MYPARCEL_SQL_CONN` in `.env`
   (see `db/sqlserver/README.md` and `mcp_server/README.md`).
2. LLM configuration in `.env`: `LLM_API_KEY` (or `DEEPSEEK_API_KEY`) for the
   default DeepSeek endpoint, or local Ollama:
   `LLM_BASE_URL=http://127.0.0.1:11434/v1`, `LLM_MODEL=qwen3.5:4b`.
3. `mcp`, `pyodbc`, `langgraph`, `langchain-core` in the backend virtual
   environment (`backend/requirements.txt` lists them).

## Run (PowerShell, from the project root)

```powershell
.\backend\.venv\Scripts\python.exe -m owner_agent scenarios
.\backend\.venv\Scripts\python.exe -m owner_agent ask "What is the free capacity situation for the next shipments to Hamburg?" --verbose
.\backend\.venv\Scripts\python.exe -m owner_agent chat
```

`--json` prints `answer`, `tool_events`, `trace_ids` and `steps`.
Inspect LLM traces/costs afterwards with
`.\backend\.venv\Scripts\python.exe -m observability report`.

## Tests and lint

```powershell
.\backend\.venv\Scripts\python.exe -m pytest owner_agent\tests
.\backend\.venv\Scripts\python.exe -m ruff check owner_agent
```

Tests use a scripted fake LLM backend and an in-memory fake MCP session; one
test launches the real MCP server to verify the nine tool names, and a live tool
call test runs when `MYPARCEL_SQL_CONN` is configured.
