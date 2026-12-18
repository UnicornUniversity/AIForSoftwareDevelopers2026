# Architecture — MyParcel

## 1. Style

A **modular monolith** for the demo. One FastAPI backend owns the database and business
rules. The web portal and Android app are clients. The Private Business Assistant is a
separate local-only process. Partner Scout is a module inside the backend with its own
adapters and optional local LLM.

No microservices, no Kubernetes, no mandatory paid runtime LLM API.

## 2. Monorepo layout

```
<project-root>/
├── backend/                 FastAPI + SQLModel/SQLAlchemy, tests, seed CLI
│   ├── app/
│   │   ├── main.py          app factory, routers, CORS, startup
│   │   ├── config.py        environment settings
│   │   ├── db.py            engine/session, create_all for the demo
│   │   ├── models.py        ORM entities and enums
│   │   ├── schemas.py       Pydantic request/response models
│   │   ├── auth.py          demo owner token dependency
│   │   ├── services/        shipment, matching, dashboard, seed, scout
│   │   └── routers/         shipments, tracking, offers, owner, scout, dev
│   ├── tests/
│   └── seed.py              deterministic seed/reset entry point
├── web/                     React + TypeScript + Vite (public + owner workspace)
├── mobile/                  Expo + React Native + TypeScript owner app
├── private_assistant/       local Ollama assistant (CLI + loopback UI), tests
├── partner_scout/           adapters + deterministic rules shared by backend/tests
├── fixtures/                synthetic meetings-adjacent data, corpus, mailbox, seed
├── docs/                    this spec set, guides and references
├── infra/aws/               approved-plan documentation, no executed resources
├── scripts/                 dev/test helper scripts
└── .github/workflows/       CI
```

`partner_scout/` holds the domain logic and adapters so it can be tested independently;
the backend imports it. The assistant is intentionally separate so its privacy boundary is
visible in the process model.

## 3. Containers and data flow

```
Shipper browser ──HTTPS/HTTP──► Web portal (static) ──REST──► FastAPI backend
                                                               │
Owner Android phone ───────────REST (LAN)────────────────────► │──► SQLite (demo)
                                                               │      or PostgreSQL
                                                               │
Owner laptop ── HTTP loopback ──► Private Assistant ──► local files
                                      │
                                      └── HTTP loopback ──► Ollama

Partner Scout module ──► local fixture corpus + mock mailbox
   (inside backend)      (no live network)
```

### Trust zones

| Zone | Contains | Rules |
| --- | --- | --- |
| Public | Landing page, request form, tracking | Only opaque-token data; no PII in tracking |
| Owner / LAN | Android app, owner web workspace, backend API | Demo bearer token; restricted CORS; no public DB port |
| Local-only | Private Assistant, Ollama, contracts, ledger, inbox fixtures | Loopback only; no cloud calls; no content logs |
| Simulated | Carrier websites, mock mailbox, Scout replies | Labelled synthetic; adapters never perform live I/O |
| Cloud (optional) | Backend + web on AWS | No private documents; no Ollama; explicit human approval |

## 4. Backend

- **Framework:** FastAPI, Pydantic v2.
- **Persistence:** SQLModel/SQLAlchemy over SQLite by default; `DATABASE_URL` configurable.
- **Schema creation:** `create_all` for the demo plus a documented migration path. No
  claim of production migrations.
- **Business rules:** service functions; routers validate, authorize and delegate.
- **Auth:** demo owner token via `Authorization: Bearer`; access code endpoint issues the
  configured token. Clearly not production auth.
- **Public tracking:** random token generated at creation; indexed uniquely; response uses
  a separate Pydantic model with no contact fields.
- **CORS:** configured origins only (Vite dev origin by default).
- **Logging:** request id, method, path, status, duration. Never bodies, tokens or private
  content.
- **Development-only seed/reset:** guarded by `APP_ENV=development` and a confirmation
  flag; refused otherwise.

### Matching

Exact city comparison after normalisation; date window; capacity; active status. Ranking
is deterministic. The response includes a component breakdown and a `no_match_reason`.

### Partner Scout inside the backend

Adapters:

- `CorpusAdapter` — reads `fixtures/partner-websites/corpus.json` and local HTML only.
- `MailboxAdapter` — reads `fixtures/simulated-emails/inbox.json` and appends approved
  outbound records only to a separate `mock-sent/sent.json`. The inbox is read-only.
- `ScoringRules` — deterministic weights.
- `Drafter` — deterministic Dutch/English templates; optional loopback Ollama polisher
  when `SCOUT_USE_LLM=1`, with a fallback on any model failure.
- `ReplyClassifier` — deterministic rules; ambiguous or conditional replies are sent to a
  human rather than guessed.

The human approval is a persisted state transition on `PartnerLead`, checked server-side.

## 5. Web portal

React + TypeScript + Vite. Two areas:

- Public: landing, request form, confirmation, tracking.
- Owner: login, dashboard, shipments, matching/assignment, Scout workspace.

Business logic stays in the backend. Types are generated or hand-mirrored from the API
contract. Calm navy/muted blue-green/off-white palette; responsive and accessible.

## 6. Android app

Expo + React Native + TypeScript, built as an installable APK (EAS or a local Android
build). Runtime-configurable API base URL. Session token kept in memory or secure storage
for the demo. Explicit loading, empty, offline and error states.

**Physical-device networking:** the phone's `localhost` is the phone, not the laptop. Use
the laptop's LAN IP (for example `http://192.168.1.20:8000`) with both devices on the same
network, or a tunnel/deployed backend. Tunnels and public endpoints widen the trust
boundary; document the caveat and use demo-only data.

## 7. Private Business Assistant

Separate process. Reads only `PRIVATE_DATA_DIR` (default `fixtures/` for the demo), with
safe path resolution and an allowlist of file types. Ollama at `127.0.0.1:11434` when
available; deterministic fallback otherwise. The server binds `127.0.0.1` by default.

- Structured extraction (CSV/ledger/invoices) is deterministic Python.
- Document Q&A chunks local Markdown/CSV; answers cite filename and section/row.
- Every numeric total is computed in Python with `Decimal`.
- No content logging; no cloud calls; no ledger mutation or payments.

## 8. Failure modes

| Failure | Behaviour |
| --- | --- |
| Ollama down/model missing | Assistant uses fallback and labels it |
| Phone cannot reach backend | App shows connectivity error and retry hint |
| No matching offer | Explicit no-match state, no substitution |
| Invalid status transition | 409 with allowed next states |
| Duplicate assignment | 409; existing assignment preserved |
| Corrupt/missing fixture | Startup diagnostic names the file; seed/reset can repair |
| Scout LLM unavailable | Deterministic rules produce the full demo |
| AWS credentials absent | Deployment is optional; plan and teardown remain documented |

## 9. Performance and startup

- Backend: in-process SQLite, seed at startup or by command; target under 5 seconds.
- Web: Vite dev server; static build for the demo.
- Scout: local file reads and rules; target full flow under five minutes.
- Assistant: local model latency is variable; fallback answers are instant.

## 10. AWS implications (documentation only)

Only the backend and web are cloud candidates. The Private Assistant, Ollama, private
documents and mock mailbox stay on the laptop. SQLite on ephemeral container storage is
not durable; the deployment plan must choose a managed database, a stateless seeded demo
with explicit limitations, or another durable approach. Least privilege, a dedicated demo
environment, no public database port, cost estimate, rollback and teardown are mandatory.
No AWS operation is executed automatically.
