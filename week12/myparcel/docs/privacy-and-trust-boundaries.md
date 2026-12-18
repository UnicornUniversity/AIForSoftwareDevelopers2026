# Privacy and Trust Boundaries — MyParcel

> The product uses synthetic data, but the privacy design is part of the lesson. The same
> boundaries would apply to real contracts, ledgers and correspondence.

## 1. Data classification

| Class | Examples | Allowed destinations |
| --- | --- | --- |
| Public demo | Landing page copy, status labels | Browser, public repo |
| Operational | Route, pickup date, volume, shipment status | Public tracking (restricted), owner apps |
| Customer PII | Contact name/email, handling notes | Owner backend/app only; never public tracking, never logs |
| Confidential business | Contracts, rates, ledger, invoices, inbox | Local Private Assistant only; never cloud |
| Secrets | Owner token, AWS credentials, API keys | Environment only; never source, logs, browser code or chat |

## 2. Trust boundaries

```
 PUBLIC INTERNET
 ┌──────────────────────────────────────────────────────────────┐
 │  Landing · request form · public tracking                    │
 │        │ opaque token only, no PII                            │
 │        ▼                                                     │
 │  Web portal (static) ── REST ──► FastAPI backend             │
 └──────────────────────────────────────────────────────────────┘
        ▲                                      │
        │ demo bearer token                    │ SQLite/PostgreSQL
        │                                      ▼
 OWNER LAN / PHONE                     operational data only
        │
        ▼
 ┌──────────────────────────────────────────────────────────────┐
 │  Android app · owner web workspace                           │
 └──────────────────────────────────────────────────────────────┘

 LOCAL-ONLY ZONE (same laptop, loopback)
 ┌──────────────────────────────────────────────────────────────┐
 │  Private Assistant 127.0.0.1:8765                            │
 │     ├── reads PRIVATE_DATA_DIR (contracts, ledger, inbox)    │
 │     └── calls Ollama 127.0.0.1:11434                         │
 │  No cloud LLM, no cloud embeddings, no analytics, no content │
 │  in logs, no uploads.                                        │
 └──────────────────────────────────────────────────────────────┘

 SIMULATION ZONE (no network)
 ┌──────────────────────────────────────────────────────────────┐
 │  Partner Scout: local HTML corpus + mock mailbox JSON        │
 │  Every message labelled simulated; human approval required.  │
 └──────────────────────────────────────────────────────────────┘
```

## 3. Rules by component

### Public portal

- Tracking responses use a dedicated schema containing only reference, status, route,
  pickup date/window and volume.
- Public tokens are random and non-sequential; unknown tokens return a generic 404.
- The form does not log request bodies. The backend logs method, path, status and request
  id only.
- The demo banner states all data is synthetic.

### Owner backend and apps

- Owner endpoints require the demo bearer token; missing/wrong tokens return 401 without
  data.
- The demo login is explicitly non-production: a shared access code and a static token.
  Chapter 11: do not reuse this pattern in production.
- CORS allows only configured origins (Vite dev by default).
- The mobile app stores only the session token and non-sensitive demo display data; it
  does not cache contact details beyond the session.
- Database and API ports bind to localhost/LAN for the demo, never a public interface
  without a documented approval step.

### Private Business Assistant

Guarantees:

1. Reads only `PRIVATE_DATA_DIR`; resolves every path and rejects escapes (`..`, absolute
   paths outside the root, symlinks pointing outside).
2. Allowlists file types (`.md`, `.txt`, `.csv`, `.json`, `.xlsx`).
3. Never sends file content to a cloud service; the only outbound HTTP is loopback Ollama.
4. Does not log document content; logs question ids, timings, file names and modes.
5. Computes totals in Python with `Decimal`; the model never supplies a number.
6. Does not mutate the ledger, execute payments or write to the source directory.
7. Binds the service to `127.0.0.1` by default.

Caveats the product must state honestly:

- Local inference does **not** by itself guarantee privacy. Backups, screen sharing,
  terminal scrollback, OS telemetry, crash dumps, malware and physical access can still
  expose data.
- The Ollama port must not be exposed to the LAN or internet.
- If `PRIVATE_DATA_DIR` is misconfigured to a cloud-synced folder (OneDrive, Dropbox), the
  content leaves the machine through the sync client. The README warns about this.
- A model can still be wrong. Citations and deterministic totals are the control; an
  assistant answer is not a legal or financial opinion.

Prompt-injection consideration: documents are untrusted input. Instructions found inside a
contract must not change the assistant's tools, data directory, logging or privacy rules.
The implementation treats document text as data and never executes it.

### Partner Scout

- Corpus adapter reads local files only; no HTTP client is used for discovery.
- Mailbox adapter reads/writes local JSON; outbound messages land in a mock sent folder.
- Every lead, draft and reply carries a synthetic label.
- A human approval transition is required before a message is "sent" or a partner is
  approved. Approval is enforced server-side, not only in the UI.
- Optional Ollama drafting uses loopback only and can be disabled; the deterministic path
  must produce the full demo without a model.

### Capstone extension components (synthetic only)

- **Shared LLM layer (`observability/`)**: Owner Agent, the LangGraph Partner Scout
  path and conversational intake send only synthetic MyParcel data to the configured
  OpenAI-compatible endpoint (DeepSeek by default, local Ollama alternative). Prompts,
  document text and API keys are never written to JSONL traces.
- **Private Assistant**: stays loopback-only for LLM inference. Hybrid retrieval adds
  local `sentence-transformers` embeddings and a local Chroma index under `.cache/`;
  the embedding model weights are downloaded once from Hugging Face, no private text
  leaves the machine, and `PRIVATE_INDEX_DIR` is rejected inside `PRIVATE_DATA_DIR`.
- **MyParcelOps SQL Server + MCP server**: local synthetic snapshot created from
  standalone SQL scripts (no sync with backend SQLite). The MCP server connects with
  the read-only login `myparcel_mcp_ro`, exposes only entity-shaped read tools and has
  no raw-SQL tool. Owner Agent tools cannot write; approvals and status changes remain
  in the main app behind human action.
- **Owner Agent endpoint (`POST /api/owner/assistant`)**: requires the owner bearer
  token; it returns the answer, tool events (tool name, arguments, ok flag, truncated
  result) and trace IDs. Tool results contain synthetic operational data only.
- **Conversational intake (`POST /api/intake/message`, web `/request/chat`)**: public
  chat sessions live in process memory and are keyed by a random session id; the agent
  sends only the customer's own chat messages and synthetic demo data to the configured
  LLM. Shipments are created only after explicit server-side confirmation, through the
  existing public shipment API.

### AWS (optional)

- Only the backend and web are candidates for cloud deployment.
- Private Assistant, Ollama, contracts, ledger, inbox and mock mailbox stay on the laptop.
- No private document is uploaded to S3, a database, logs or a managed AI service.
- No public database port; least-privilege IAM; dedicated demo environment.
- Deployment requires explicit human approval of the exact plan; secrets come from an
  existing profile or IAM Identity Center, never from chat or committed files.

## 4. Logging rules

Allowed:

- request id, method, path, status code, duration, component, mode (`ollama`/`fallback`),
  file name and row/section locator for assistant citations, lead id/score.

Forbidden:

- contact names/emails, handling notes, document bodies, ledger/contract contents, email
  bodies, bearer tokens, access codes, AWS credentials, full request bodies.

## 5. Verification checklist

- [ ] `grep` application logs for fixture contract text and ledger values → no matches.
- [ ] Assistant outbound connections are loopback only (`netstat`/`Get-NetTCPConnection`).
- [ ] Public tracking response has no PII fields (automated test).
- [ ] Owner endpoints reject missing/wrong tokens (automated test).
- [ ] Path traversal attempts are rejected (automated test).
- [ ] Scout run performs no outbound network requests (test monkeypatches sockets/HTTP).
- [ ] No `.env`, key or credential is committed.

## 6. Residual risks

| Risk | Mitigation | Residual |
| --- | --- | --- |
| Laptop compromised | OS security, disk encryption, access control | Accepted; local model cannot defend the host |
| Cloud-synced data directory | Warning and path check in README | User may ignore warning |
| Prompt injection in local files | Treat as data; fixed tools; no execution | Model may still produce misleading text |
| Demo token reused in production | Prominent docs and UI warning | Out of scope for a teaching demo |
| AWS misconfiguration | Plan approval, least privilege, teardown | Operator responsibility |
