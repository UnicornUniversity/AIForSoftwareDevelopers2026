# API Contract — MyParcel

Base URL: `http://127.0.0.1:8000/api` (development). Use the IPv4 loopback
explicitly; on Windows `localhost` may resolve to `::1` while Uvicorn listens on IPv4.
Content type: `application/json`.
Owner routes require `Authorization: Bearer <token>`.
Timestamps are ISO-8601 UTC. Dates are `YYYY-MM-DD`.

## Error shape

```json
{
  "error": {
    "code": "INVALID_STATUS_TRANSITION",
    "message": "REQUESTED cannot transition to IN_TRANSIT",
    "details": [{"field": "status", "allowed": ["MATCHED", "ASSIGNED", "CANCELLED"]}]
  }
}
```

Codes: `VALIDATION_ERROR` (422), `UNAUTHORIZED` (401), `FORBIDDEN` (403),
`NOT_FOUND` (404), `CONFLICT` (409), `DEV_ONLY` (403), `INTERNAL_ERROR` (500).

## Health and session

### `GET /health`
Public. Always `200`; `status` is `ok` or `degraded`.

```json
{
  "status": "ok",
  "version": "0.1.0",
  "env": "development",
  "demo_date": "2026-11-20",
  "checks": {
    "database": {"ok": true, "carriers": 4, "offers": 4, "shipments": 8},
    "fixtures": {"ok": true},
    "seed_fixture": {"ok": true},
    "scout_corpus": {"ok": true},
    "mock_inbox": {"ok": true}
  }
}
```

### `GET /health/ready`
Public. `200` `{"status": "ready", "checks": {...}}` when every check passes; `503`
`{"status": "not_ready", "checks": {...}}` otherwise. Checks are read-only.

### `GET /version`
Public. `200` `{"version": "0.1.0", "commit": "unknown"}`.

### `POST /owner/session`
Public, demo only.

Request: `{"access_code": "demo-owner"}`
Response `200`: `{"token": "demo-owner-token", "demo": true}`
`401` on a wrong code. This is not production authentication.

## Public shipments and tracking

### `POST /shipments`
Public. Creates a request.

```json
{
  "origin": "Prague",
  "destination": "Rotterdam",
  "pickup_date": "2026-11-24",
  "pickup_window": "08:00-12:00",
  "cargo_description": "Assembled office chairs",
  "volume_m3": 24.0,
  "dimensions": "6 pallets, 1.2 x 0.8 x 1.5 m",
  "weight_kg": 3100,
  "contact_name": "Jana Veselá",
  "contact_email": "jana.vesela@firma-a.test",
  "handling_notes": "Tail lift required"
}
```

`201`:

```json
{
  "id": "S-1009",
  "reference": "MP-2026-1009",
  "public_token": "tok_...",
  "status": "REQUESTED",
  "tracking_path": "/track/tok_..."
}
```

Field errors return `422` with `details`.

### `GET /tracking/{public_token}`
Public. `200`:

```json
{
  "reference": "MP-2026-1001",
  "status": "REQUESTED",
  "origin": "Prague",
  "destination": "Amsterdam",
  "pickup_date": "2026-11-24",
  "pickup_window": "08:00-12:00",
  "volume_m3": 24.0
}
```

No contact details, notes, rates, assignments or audit data. Unknown token → `404`
`NOT_FOUND` without extra detail.

## Owner — dashboard and shipments

### `GET /owner/dashboard`
`200`:

```json
{
  "pending_requests": 5,
  "in_progress": 2,
  "completed": 1,
  "partner_leads": 3,
  "demo_date": "2026-11-20"
}
```

### `GET /owner/shipments?status=REQUESTED&origin=Prague&destination=Rotterdam`
`200`: `{"items": [ShipmentDetail...], "count": 1}`.
Filters are optional; status accepts one enum value or a comma list.

### `GET /owner/shipments/{id}`
`200` `ShipmentDetail`:

```json
{
  "id": "S-1001",
  "reference": "MP-2026-1001",
  "public_token": "tok_...",
  "origin": "Prague",
  "destination": "Amsterdam",
  "pickup_date": "2026-11-24",
  "pickup_window": "08:00-12:00",
  "cargo_description": "Assembled office chairs, wrapped",
  "volume_m3": 24.0,
  "weight_kg": 3100.0,
  "contact_name": "Jana Veselá",
  "contact_email": "jana.vesela@firma-a.test",
  "handling_notes": "Tail lift required at destination",
  "status": "REQUESTED",
  "assignment": null,
  "created_at": "2026-11-18T09:12:00Z",
  "updated_at": "2026-11-18T09:12:00Z"
}
```

### `GET /owner/shipments/{id}/matches`
`200`:

```json
{
  "shipment_id": "S-1001",
  "matches": [
    {
      "offer": {"id": "O-2001", "origin": "Prague", "destination": "Rotterdam",
                "available_from": "2026-11-23", "available_to": "2026-12-05",
                "capacity_m3": 120.0, "rate_eur_per_m3": 38.0,
                "lead_time_days": 3, "groupage": true},
      "carrier": {"id": "C-1", "name": "Van Dijk Transport BV"},
      "rank": 1,
      "components": {
        "route_fit": 1.0,
        "date_fit": 1.0,
        "capacity_fit": 1.0,
        "rate": 38.0,
        "lead_time_days": 3
      },
      "reasons": ["exact origin and destination", "pickup inside window",
                  "capacity 120 >= 24"]
    }
  ],
  "no_match_reason": null
}
```

No compatible offer → `{"shipment_id": "...", "matches": [], "no_match_reason": "No active offer matches the route, date and capacity."}`.

### `POST /owner/shipments/{id}/assign`
Request: `{"offer_id": "O-2001"}`
`200`: `ShipmentDetail` with `status: "ASSIGNED"` and `assignment`.
`409` if already assigned or offer no longer compatible; `404` if either is missing.

### `PATCH /owner/shipments/{id}/status`
Request: `{"status": "IN_TRANSIT", "note": "Departed Prague hub"}`
`200`: `ShipmentDetail`.
`409` `INVALID_STATUS_TRANSITION` with the allowed next states. `note` is audit-only and
must not contain customer contact details.

### `GET /owner/offers?origin=&destination=&min_capacity_m3=&date=`
`200`: `{"items": [OfferWithCarrier...], "count": n}`.

## Owner — Partner Scout

### `POST /owner/scout/campaigns`
```json
{
  "target_country": "NL",
  "target_routes": [
    {"origin": "Rotterdam", "destination": "Prague"},
    {"origin": "Amsterdam", "destination": "Brno"},
    {"origin": "Utrecht", "destination": "Prague"}
  ],
  "criteria": {"groupage_required": true, "min_capacity_m3": 40,
               "max_lead_time_days": 5}
}
```
`201`: `Campaign`.

### `POST /owner/scout/campaigns/{id}/run`
Runs discovery and scoring over the local corpus. Re-running a completed campaign is
idempotent. `200`:

```json
{
  "id": "CMP-1",
  "target_country": "NL",
  "target_routes_json": [{"origin": "Rotterdam", "destination": "Prague"}],
  "criteria_json": {"groupage_required": true, "min_capacity_m3": 40,
                    "max_lead_time_days": 5},
  "status": "COMPLETED",
  "created_at": "2026-11-20T09:00:00Z",
  "lead_count": 7,
  "leads": [
    {
      "id": "L-1",
      "carrier_name": "Van Dijk Transport BV",
      "score": 97.0,
      "score_breakdown_json": {"route_fit": 30.0, "groupage": 20.0,
                               "capacity": 20.0, "lead_time": 12.0,
                               "completeness": 15.0},
      "missing_facts_json": [],
      "status": "SCORED"
    }
  ]
}
```

### `GET /owner/scout/campaigns/{id}`
`200`: campaign with `lead_count`, `leads` and full evidence.

### `GET /owner/scout/leads/{id}`
`200`: lead, full `evidence`, `missing_facts`, `conversations`.

### `POST /owner/scout/leads/{id}/draft`
Generates a labelled Dutch draft and English translation. Never sends anything. `200`:

```json
{
  "subject_nl": "[SIMULATIE] Kennismaking — groupage Rotterdam–Praag",
  "subject_en": "[SIMULATION] Introduction — groupage Rotterdam–Prague",
  "dutch": "[SIMULATIE — NIET VERZONDEN]\n\nGoedemiddag ...",
  "english": "[SIMULATION — NOT SENT]\n\nGood afternoon ...",
  "simulated": true,
  "mode": "deterministic",
  "notice": null,
  "status": "AWAITING_APPROVAL"
}
```

### `POST /owner/scout/leads/{id}/approve-outreach`
Request: `{"approve": true}`. Without `true` the API returns `400 APPROVAL_REQUIRED`
and writes nothing. `200`:

```json
{
  "status": "CONTACTED",
  "conversation_id": "PC-1",
  "sent_message_id": "M-101",
  "thread_id": "T-101",
  "simulated": true
}
```

The outbound record is appended to `SCOUT_SENT_DIR/sent.json` (mock sent folder) only.
The inbox fixture is never modified.

### `POST /owner/scout/leads/{id}/simulate-reply`
Request: `{"thread_id": "T-001"}` or `{"message_id": "M-002"}`. An empty body selects the
latest inbound message from the lead's own `.test` domain. The sender domain must match.
`200`:

```json
{
  "conversation_id": "PC-2",
  "message_id": "M-002",
  "thread_id": "T-001",
  "classification": "INTERESTED",
  "rationale": "The carrier confirms it can serve the lane.",
  "extracted_terms": {
    "routes": [{"origin": "Rotterdam", "destination": "Prague",
                "capacity_m3": 120, "frequency": "twice weekly"},
               {"origin": "Amsterdam", "destination": "Brno",
                "capacity_m3": 90, "frequency": "twice weekly"}],
    "rate_eur_per_m3": 38.0,
    "lead_time_days": 2,
    "lead_time_text": "2-3 working days",
    "frequency": "twice weekly",
    "minimum_volume_m3": null,
    "conditions": [],
    "source_message_id": "M-002"
  },
  "next_action": "Review the offered capacity and terms, then approve or reject the partner.",
  "lead_status": "REPLIED",
  "simulated": true
}
```

### `POST /owner/scout/leads/{id}/decision`
Request: `{"decision": "APPROVED"}` or `{"decision": "REJECTED", "reason": "..."}`
`200`: lead with status `QUALIFIED`/`DECLINED`. `APPROVED` is accepted only when the
latest reply is `INTERESTED` or `COUNTEROFFER`; otherwise the API returns
`409 REPLY_NOT_ACTIONABLE`. This human decision is separate from outreach approval and is
required before a partner is considered approved.

## Development only

### `POST /dev/seed?confirm=true`
`403 DEV_ONLY` unless `APP_ENV=development`. Loads `fixtures/seed/seed.json`.

### `POST /dev/reset?confirm=true`
`403 DEV_ONLY` unless development. Drops demo tables and reseeds.

Both are idempotent.

## Private Business Assistant (separate local service)

Base URL: `http://127.0.0.1:8765`. Not part of the public backend.

- `GET /api/health` → `{"status": "ok"}`
- `POST /api/ask` `{"question": "What is the total expense in the ledger?"}` →

```json
{
  "answer": "Ledger expenses total €10,640.00 across 6 EXPENSE entries.",
  "mode": "deterministic",
  "notice": null,
  "sources": [
    {"source": "financial-data/ledger.csv", "locator": "L-1002"}
  ]
}
```

`mode` is `deterministic` (Python-computed facts), `local-model` (grounded local Ollama
draft) or `fallback` (deterministic answer with a `notice` explaining why the model was
not used). The service binds to loopback and rejects non-loopback `OLLAMA_URL` values.

CLI equivalents: `python -m private_assistant ask "..."` and `python -m private_assistant serve`.
