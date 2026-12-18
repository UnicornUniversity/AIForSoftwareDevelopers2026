# Project Charter — MyParcel

> **SYNTHETIC TRAINING DATA — NOT A REAL COMPANY.**
> MyParcel, its founder, carriers, customers, contracts and correspondence are fictional
> and exist only for a teaching demonstration.

## 1. Purpose

Build a complete teaching demonstration that shows how an AI coding agent can take a
product from founder interviews through architecture, implementation, testing, CI and
optional cloud deployment. The system is walked through as a finished product.

## 2. Product

MyParcel is a fictional freight-capacity broker based in Prague, Czechia. It owns no
trucks. Customers submit shipment requests; MyParcel matches each shipment to spare
capacity offered by independent carriers. **One shipment uses one truck.** Volume is
measured in **m³**.

### Components

| # | Component | Audience | Technology |
| --- | --- | --- | --- |
| 1 | Customer Portal | Shippers | React + TypeScript + Vite |
| 2 | Owner Android App | Founder/ops | Expo + React Native + TypeScript (real APK, not a PWA) |
| 3 | Private Business Assistant | Founder only | Local Ollama + Python, local files only |
| 4 | Partner Scout | Founder only | Agentic pipeline over fictional Dutch carrier sites and a mock mailbox |

## 3. Scope

In scope:

- Shipment request, validation, confirmation with a public reference and tracking.
- Carrier capacity offers, transparent matching by route/date/capacity, owner-only
  assignment and allowed status transitions.
- Owner dashboard and shipment operations on a physical Android phone.
- Local-only analysis of synthetic contracts, ledgers, invoices and correspondence with
  filename/section/row citations, deterministic numeric totals and a no-Ollama fallback.
- Partner Scout campaign for the Netherlands: local corpus search, evidence-backed
  candidate profiles, transparent scoring, Dutch outreach drafts with English translation,
  simulated replies, intent classification, term extraction and human approval.
- Automated tests, GitHub Actions CI and demo seed/reset scripts.
- Documentation of an optional, human-approved AWS deployment path. No deployment is
  executed automatically.

## 4. Non-goals

Payments, real freight booking, real customer data, real partner outreach or scraping,
production route optimization, live GPS, Kubernetes, microservices, a mandatory paid
runtime LLM API, autonomous financial transactions, and any claim that AWS resources were
created when they were not.

## 5. Assumptions

- The laptop running the demo can run Python 3.11+ and Node 20+; the demo phone is a
  physical Android device on the same LAN as the laptop, or reaches a deployed backend.
- Ollama is optional at runtime; a deterministic fallback keeps the demo working when it
  is absent.
- No internet is required for the demo. Fixtures and seeds are local and deterministic.
- The fixed synthetic demo date is **2026-11-20**; no behavior depends on the current
  clock.
- All code, fixtures and docs remain inside the project directory.

## 6. Constraints and guardrails

- Synthetic data only; `.test` domains; fixtures labelled.
- Never send real email, contact real carriers or scrape live websites.
- Private Assistant source contents never leave the laptop; no cloud LLM, embeddings,
  analytics or content logging.
- No secrets in the repository; `.env.example` only.
- Destructive database/AWS operations require explicit human approval of the exact plan.
- Never claim a test, build, device install, CI run or deployment succeeded unless it
  actually did.

## 7. Risks

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Physical Android device unavailable or LAN blocked | Portal/mobile demo fails | Simulated device checklist, documented tunnel/deployed backend, pre-recorded fallback |
| Ollama/model not installed on the demo machine | Assistant demo fails | Deterministic mock fallback and precomputed answers |
| AWS credentials/region missing or cost concerns | Deployment demo fails | Deployment is optional; precomputed plan and teardown; never block the demo |
| GitHub Actions queue delay | CI demo stalls | Show committed workflow plus local equivalent results |
| Fixture inconsistencies confuse the demo | Demo stumbles | Deliberate inconsistencies catalogued in `docs/fictional-data-catalog.md` |
| Scope creep beyond the four components | Demo not ready | Non-goals list; features are frozen for the demo |

## 8. Definition of done

1. A customer can submit a valid shipment and receive a public reference.
2. The owner can see the pending request and assign a compatible carrier offer on the
   physical Android app, then advance the shipment through allowed statuses.
3. Partner Scout completes its fictional Netherlands campaign: discovers the suitable
   carrier, drafts Dutch outreach, processes a positive reply and a refusal, extracts
   terms and requires human approval before approval.
4. Private Business Assistant answers questions from local synthetic files using Ollama,
   or the deterministic fallback, with citations and correct computed totals.
5. Automated tests pass; the committed CI workflow is valid; the demo can be reset to a
   known state with one command.
6. The AWS path is documented with approval, rollback and teardown, and no resources were
   created without approval.
7. Documentation states honestly what was verified and what was not.
8. All four components can be demonstrated in roughly 2h–2h15m without generating the
   application live.
