# Acceptance Criteria — MyParcel

Each criterion is written so it can become an automated test. "Demo date" is fixed at
**2026-11-20**.

## Customer and public API

### AC-01 — Valid shipment is created
**Given** a valid request (Prague → Rotterdam, 2026-11-24, 24 m³, valid contact)
**When** the customer submits it
**Then** the backend returns 201, a stable shipment id, a non-guessable public token and a
readable reference; the shipment status is `REQUESTED`.

### AC-02 — Invalid shipment is rejected
**Given** origin equal to destination, or volume ≤ 0, or an invalid email, or a pickup
date before the demo date
**When** the request is submitted
**Then** the backend returns 422 with field-level errors and creates nothing.

### AC-03 — Public tracking is restricted
**Given** a shipment with contact details, handling notes and an assignment
**When** the public tracking endpoint is called with the opaque token
**Then** the response contains route, pickup date, volume, status and reference only; it
does not contain contact name, email, handling notes, rates, offer ids or audit data.

### AC-04 — Public tracking does not enumerate
**Given** an unknown token or an internal shipment id used as a token
**When** tracking is requested
**Then** the backend returns 404 and does not reveal whether a shipment exists.

### AC-05 — Owner endpoints require authentication
**Given** no token or a wrong token
**When** any owner endpoint is called
**Then** the backend returns 401; the response does not leak shipment data.

## Matching and assignment

### AC-06 — Exact route match
**Given** shipment Prague → Rotterdam, pickup 2026-11-25, 30 m³
**When** matches are requested
**Then** offers O-2001 (120 m³) and O-2003 (40 m³) are returned, ranked by rate (€38
before €45), with reasons for each component.

### AC-07 — No match is explicit
**Given** shipment Brno → Utrecht, 80 m³ (S-1007)
**When** matches are requested
**Then** the result is an empty list with `no_match_reason`, and no split or nearby-city
substitution occurs.

### AC-08 — Assignment is owner-only and valid
**Given** a compatible offer and an owner token
**When** the owner assigns it
**Then** an Assignment is created, the shipment becomes `ASSIGNED`, and an audit event is
recorded.
**Given** an incompatible offer or an already-assigned shipment
**When** assignment is attempted
**Then** the backend returns 409/422 and changes nothing.

## Shipment lifecycle

### AC-09 — Legal transitions only
**Given** a shipment in `REQUESTED`
**When** the owner sets `IN_TRANSIT`
**Then** the backend returns 409 and the status is unchanged.
**When** the owner sets `ASSIGNED` after a valid assignment
**Then** the status changes and the audit event records actor, from and to.

### AC-10 — Terminal states
**Given** a `DELIVERED` or `CANCELLED` shipment
**When** any further transition is attempted
**Then** the backend refuses it.

## Owner app

### AC-11 — Physical-device flow
**Given** the app is configured with the laptop's LAN API URL and the backend is seeded
**When** the owner logs in on a physical Android phone
**Then** the dashboard shows counts, the assigned request appears in the list, and the
owner can assign a compatible offer and advance the status.
**If** the phone cannot reach the API, the app shows an explicit connectivity error, not
an empty success state.

### AC-12 — Demo login is clearly non-production
**Given** the demo access code
**When** the owner logs in
**Then** a session token is issued for the demo; the UI and docs state that this is not
production authentication.

## Private Business Assistant

### AC-13 — Totals are exact and cited
**Given** the fixture ledger and invoices
**When** the assistant answers "What is the total expense in the ledger?"
**Then** it reports **€10,640.00**, cites `ledger.csv` (all EXPENSE rows), and does not
estimate.
**When** asked to compare paid invoices, it reports **€10,760.00** and explains the €120
fuel-surcharge difference with references to `invoices.csv` and PN-001.

### AC-14 — Contract extraction is grounded
**Given** the Van Dijk contract
**When** asked about payment period, rate and liability
**Then** the answer cites `fixtures/contracts/01-van-dijk-supplier-contract.md` with the
relevant section, and reports 30 days, €37/m³ and €50,000 — while noting the website's
conflicting €38/14 days if asked to compare sources.

### AC-15 — Path safety
**Given** a request for `../secrets.txt` or a path outside the configured data directory
**When** the assistant tries to read it
**Then** the request is rejected before any file read.

### AC-16 — Fallback works
**Given** Ollama is not running
**When** a question is asked
**Then** a deterministic keyword/structured answer is returned, labelled as fallback, with
the same citations and computed totals.

### AC-17 — No private content leaves the laptop
**Given** the assistant runs
**When** logs and outbound connections are inspected
**Then** no document contents appear in logs, and the only network destinations are
loopback Ollama/assistant addresses.

## Partner Scout

### AC-18 — Strong carrier is discovered
**Given** a campaign for NL → Prague/Brno with groupage and capacity criteria
**When** the Scout searches the local corpus
**Then** Van Dijk Transport BV is returned as the top lead with route, groupage, capacity,
lead time and evidence snippets.

### AC-19 — Incomplete and refusal cases are distinguished
**Given** the same campaign
**When** leads are reviewed
**Then** Noordzee Groupage is marked interested but incomplete (missing capacity/rate),
Zuidwest Vracht is marked declined/refusal, Randstad Stadsdistributie is marked
domestic-only, and Maas & Waal shows its counteroffer terms.

### AC-20 — Approval gate
**Given** a drafted outreach message
**When** it is not yet approved
**Then** it is not in the mock sent folder and no reply is generated.
**When** a human approves it
**Then** it moves to the mock sent folder and a simulated reply can be processed.

### AC-21 — Dutch draft and translation
**Given** the Van Dijk lead
**When** outreach is drafted
**Then** a Dutch email and an English translation are produced, referencing the carrier's
actual routes, and both are labelled simulated/draft.

### AC-22 — Reply classification and extraction
**Given** the simulated positive reply (T-001)
**When** it is processed
**Then** intent is `interested`, and terms include 120 m³/week Rotterdam–Prague, 90 m³/week
Amsterdam–Brno, €38/m³ and 2–3 working days, with message ID M-002.
**Given** the refusal (T-002)
**Then** intent is `declined` and no terms are invented.

### AC-23 — Scout demo is fast
**Given** a clean seeded state
**When** the full Scout flow runs
**Then** it completes in under five minutes without network access.

## Operations and quality

### AC-24 — Deterministic seed and reset
**Given** any database state
**When** `seed` or `reset-demo` runs
**Then** the fixture counts are 4 carriers, 4 offers, 8 shipments, 3 assignments and the
demo date is 2026-11-20; running twice is idempotent.

### AC-25 — Test and CI gates
**Given** the repository
**When** the documented local test commands run
**Then** backend, web, mobile type-check, assistant and Scout tests pass with their output
recorded.

### AC-26 — AWS documentation is safe
**Given** `infra/aws/`
**When** read
**Then** it contains prerequisites, an exact plan, approval gate, smoke test, rollback and
teardown, and states that no resource is created automatically.

### AC-27 — Honest reporting
**Given** a check that was not run
**When** documentation is written
**Then** it is labelled unverified; no test, device install, CI run or deployment is
claimed without output.
