# Product Requirements — MyParcel

Priorities: **MUST** (demo fails without it), **SHOULD** (strongly expected),
**MAY** (optional if time allows).

## 1. Customer Portal

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-CP-001 | Landing page explains that MyParcel brokers spare third-party truck capacity. No chatbot and no LLM required. | MUST |
| FR-CP-002 | Shipment request form collects origin, destination, preferred pickup date, pickup window (optional), cargo description, volume in m³, optional dimensions, optional weight in kg, contact name, contact email and optional handling notes. | MUST |
| FR-CP-003 | Client and server validation: origin ≠ destination, volume > 0, pickup date not before the demo date, valid email, required fields present. Errors are specific and accessible. | MUST |
| FR-CP-004 | On success the portal shows a confirmation with a human-readable reference and a link to tracking. | MUST |
| FR-CP-005 | Public tracking page takes the opaque tracking token and shows route, pickup date, volume, status and reference. It never shows contact details, carrier rates, internal notes or audit data. | MUST |
| FR-CP-006 | A visible banner states the data is synthetic and the demo date is fixed. | SHOULD |
| FR-CP-007 | Loading, empty, validation and server-error states are handled. | MUST |

## 2. Owner Android App

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-MOB-001 | Demo owner login using an access code; the resulting session token is stored only for the session, and never alongside sensitive data. | MUST |
| FR-MOB-002 | Dashboard shows pending requests, in-progress shipments, completed shipments and partner leads. | MUST |
| FR-MOB-003 | Shipment list supports status filtering and shows route, date, volume and status. | MUST |
| FR-MOB-004 | Shipment detail shows customer-safe fields plus owner-only details, compatible offers and the current assignment. | MUST |
| FR-MOB-005 | Owner can assign one compatible offer; an incompatible or already-assigned offer is rejected with a clear message. | MUST |
| FR-MOB-006 | Owner can advance status only along the allowed transitions. Illegal transitions are refused. | MUST |
| FR-MOB-007 | Partner Scout summary shows the campaign status and the top leads with scores and missing facts. | SHOULD |
| FR-MOB-008 | API base URL is configurable at runtime; LAN guidance explains that the phone's `localhost` is not the laptop's. | MUST |
| FR-MOB-009 | Loading, empty, offline and error states are explicit; the app never shows an empty list as if there were no shipments when the API is unreachable. | MUST |
| FR-MOB-010 | The deliverable is a genuine Expo/React Native app, not a PWA. | MUST |

## 3. Backend

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-BE-001 | Entities: Shipment, Carrier, CapacityOffer, Assignment, PartnerLead, PartnerConversation, Campaign and AuditEvent, with stable IDs, timestamps, enums and validation. | MUST |
| FR-BE-002 | Create, list and get shipments; owner-only access to full shipment data. | MUST |
| FR-BE-003 | Public tracking by opaque token with a restricted response schema. | MUST |
| FR-BE-004 | Enforce the shipment state machine; reject illegal transitions with a machine-readable error. | MUST |
| FR-BE-005 | Match offers by exact origin/destination, pickup date inside the availability window, sufficient capacity and ACTIVE status; return transparent reasons and ranking components. | MUST |
| FR-BE-006 | Assignment is owner-only, one-to-one per shipment, and only to a currently compatible offer. | MUST |
| FR-BE-007 | Owner dashboard summary endpoint. | MUST |
| FR-BE-008 | Development-only seed and reset commands/endpoints; forbidden outside development mode. | MUST |
| FR-BE-009 | Health and version endpoints, including the fixed demo date. | MUST |
| FR-BE-010 | Business rules live in services/domain modules, not route handlers. | MUST |
| FR-BE-011 | OpenAPI is available in development and documents the error shapes. | SHOULD |
| FR-BE-012 | CORS is restricted to configured web origins. | MUST |

### Shipment state machine

```
REQUESTED ──► MATCHED ──► ASSIGNED ──► IN_TRANSIT ──► DELIVERED
    │            │            │
    └────────────┴────────────┴──────► CANCELLED
```

`DELIVERED` and `CANCELLED` are terminal. `REQUESTED → ASSIGNED` is allowed when the owner
assigns directly (the assignment implies a match). `MATCHED → CANCELLED`,
`ASSIGNED → CANCELLED` and `IN_TRANSIT → CANCELLED` require an explicit owner action and
are recorded in the audit log.

### Matching rules (demo)

1. Normalise and compare origin and destination cities exactly (case-insensitive).
2. `available_from ≤ pickup_date ≤ available_to`.
3. `capacity_m3 ≥ shipment.volume_m3`.
4. Offer status `ACTIVE` and carrier status `ACTIVE`.
5. Rank by `rate_eur_per_m3` ascending (null last), then `lead_time_days` ascending, then
   `id` ascending.
6. If no offer qualifies, return an empty list with `no_match_reason` — never split the
   shipment or substitute a city.

## 4. Private Business Assistant

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-PA-001 | Reads only an explicitly configured local data directory; rejects paths outside it. | MUST |
| FR-PA-002 | Accepts only safe file types (`.md`, `.txt`, `.csv`, `.json`, `.xlsx` in the fixture set); rejects others. | MUST |
| FR-PA-003 | Answers with filename plus section heading or row/invoice identifier for every claim. | MUST |
| FR-PA-004 | Computes every numeric total in Python with exact decimal arithmetic. The LLM may explain but never produce a total. | MUST |
| FR-PA-005 | Can extract contract rates, dates, cancellation terms, payment periods and liability limits. | MUST |
| FR-PA-006 | Works with a deterministic fallback when Ollama or the configured model is unavailable, and clearly labels fallback answers. | MUST |
| FR-PA-007 | Binds to loopback by default; does not expose Ollama or the assistant service on the LAN. | MUST |
| FR-PA-008 | Does not log document contents, send them to cloud LLMs, cloud embeddings, analytics or file services, and does not mutate the ledger or execute payments. | MUST |
| FR-PA-009 | Includes tests for totals, citations, path traversal and fallback. | MUST |

## 5. Partner Scout

| ID | Requirement | Priority |
| --- | --- | --- |
| FR-PS-001 | Start a campaign with target country, target routes and criteria. | MUST |
| FR-PS-002 | Search only the local fictional website corpus. No live HTTP. | MUST |
| FR-PS-003 | Extract company, routes, groupage, capacity, lead time, frequency, indicative rate, contact email and evidence snippets; missing facts stay missing. | MUST |
| FR-PS-004 | Score candidates transparently with route fit, groupage, capacity, lead time/frequency and completeness. | MUST |
| FR-PS-005 | List missing facts and questions to ask. | MUST |
| FR-PS-006 | Draft a Dutch outreach email and an English translation, personalised from the evidence. | MUST |
| FR-PS-007 | Require explicit human approval before the message is placed in the mock sent folder or a partner is approved. | MUST |
| FR-PS-008 | Process a simulated reply: classify as interested, declined, clarification, counteroffer or ambiguous. | MUST |
| FR-PS-009 | Extract routes, minimum volume, rate, lead time, frequency and conditions from the reply. | MUST |
| FR-PS-010 | Propose the next action and persist an evidence-backed lead profile. | MUST |
| FR-PS-011 | Deterministic rules fallback works without any paid API key or Claude API access. | MUST |
| FR-PS-012 | UI shows campaign, leads, evidence, Dutch draft, English translation, mock thread, extracted terms and approve/reject. | SHOULD |
| FR-PS-013 | The Scout demo completes in under five minutes. | MUST |

## 6. Cross-cutting requirements

| ID | Requirement |
| --- | --- |
| NFR-001 | Backend starts in under 5 seconds from a seeded SQLite file on the demo laptop. |
| NFR-002 | All demo data is deterministic; no runtime current-date dependence. |
| NFR-003 | The demo path needs no internet, real email, paid API or AWS account. |
| NFR-004 | Logs contain request IDs, timings and outcomes, never secrets or private document content. |
| NFR-005 | Configuration comes from environment variables with safe development defaults; `.env.example` documents them. |
| NFR-006 | Tests cover validation, matching, transitions, authorization, public-token privacy, Scout scoring/classification and assistant totals. |
| NFR-007 | Web portal is responsive, keyboard-accessible and readable at phone width. |
| NFR-008 | Android app is usable on a small screen and handles poor connectivity honestly. |
| NFR-009 | No real outreach, scraping or upload of private documents anywhere in the system. |
| NFR-010 | Every component README states how to run it and what is verified versus unverified. |
