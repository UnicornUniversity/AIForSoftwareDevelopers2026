# Intake Agent — conversational shipment requests

Customers can describe a shipment in chat instead of filling the web form. The
agent collects fields over several turns, validates them deterministically, shows a
summary and creates the request through the existing public `POST /api/shipments`
endpoint **only after explicit confirmation**.

## Files

| File | Purpose |
| --- | --- |
| `validation.py` | Pydantic `ShipmentDraft` mirroring the public API payload, `validate_fields()` (required fields, email, ISO date >= demo date, positive volume) and `is_confirmation_message()` for short affirmative replies (`yes`, `confirm`, `да`, `подтверждаю`, …). |
| `tools.py` | OpenAI tool schemas `validate_shipment_fields` and `create_shipment`; `HttpShipmentGateway` posts to `{INTAKE_API_BASE_URL}/shipments`. |
| `agent.py` | LangGraph tool loop (`call_model ↔ tools`) with conversation memory and the server-side confirmation gate. |
| `cli.py` | Interactive terminal chat (`python -m intake_agent chat`). |

## Confirmation gate (server-side, not model-trust)

1. `validate_shipment_fields` returns `valid`, `missing_fields`, `errors` and a
   normalized payload. A valid result becomes `pending_payload` and opens
   `awaiting_confirmation`.
2. The **server**, not the LLM, grants `confirmation_granted` only when the latest user
   turn is an explicit confirmation: `confirm: true` from the API/UI or an affirmative
   message while a validated draft is pending. Changing fields or saying "no/cancel"
   never grants it.
3. `create_shipment` executes only if the model passed `confirmed=true` AND
   `confirmation_granted` is true AND the payload equals `pending_payload` exactly.
   Otherwise it returns a tool error and the gateway is never called.
4. After success the session stores `created`; a second create in the same session is
   rejected. The reply always contains the shipment reference even if the model omits it.

## Backend endpoint (customer portal)

`POST /api/intake/message`

```json
{"session_id": null, "message": "I need to ship 30 m3 of machine parts from Prague to Rotterdam on 2026-11-25", "confirm": false}
```

Response fields: `session_id`, `reply`, `awaiting_confirmation`, `draft` (validated
pending payload or `null`), `created` (`id`, `reference`, `public_token`, `status`,
`tracking_path` or `null`), `tool_events`, `trace_ids`. A confirmation turn sends the
same `session_id` with `{"message": "Yes, create the shipment", "confirm": true}`.
Sessions are in-process memory (demo only, max 200, evicted oldest-first); unknown ids
return `404 SESSION_NOT_FOUND`. Errors use the standard envelope with codes
`INTAKE_NOT_CONFIGURED`, `INTAKE_BUDGET_EXCEEDED`, `INTAKE_LLM_ERROR`,
`INTAKE_UNAVAILABLE`, `VALIDATION_ERROR`.

Web UI: `web` route `/request/chat` (`ChatIntakePage`) shows chat messages, a pending
summary card with **Confirm and create shipment**, and links to confirmation/tracking
after creation.

## Configuration

Uses the shared LLM settings (`observability`): component `intake_agent`, role
`intake`, prompt `intake.agent@v1`, tool calls plus 800 max output tokens, default
DeepSeek or local Ollama (`LLM_BASE_URL=http://127.0.0.1:11434/v1`,
`LLM_MODEL=qwen3.5:4b`, `LLM_REASONING_EFFORT=none`). The backend needs
`INTAKE_API_BASE_URL` (default `http://127.0.0.1:8000/api`) so the gateway can call
`POST /api/shipments`; if the backend runs on another port, update `.env`.

## Run and test (PowerShell, from the project root)

```powershell
# chat in terminal (backend must be running)
.\backend\.venv\Scripts\python.exe -m intake_agent chat

# tests and lint
.\backend\.venv\Scripts\python.exe -m pytest intake_agent\tests
.\backend\.venv\Scripts\python.exe -m ruff check intake_agent
```

Unit tests use a scripted fake LLM backend and an in-memory fake shipment gateway;
`HttpShipmentGateway` is tested with `httpx.MockTransport` (success, backend error
envelope, network failure).
