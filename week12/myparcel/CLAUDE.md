# CLAUDE.md — MyParcel

Guidance for Claude Code sessions working in this project.

## What this project is

MyParcel is a fictional **freight-capacity broker that owns no trucks**: it matches
customer shipments to spare capacity offered by independent carriers. One shipment uses
one truck; volume is measured in m³.

Four components:

- **Customer Portal** — React/TypeScript/Vite web form, confirmation and public tracking.
  No chatbot added for decoration.
- **Owner Android App** — a genuine, installable Expo/React Native/TypeScript app. Run in
  the Android Studio emulator (AVD) via Expo Go, or install on a physical phone.
  **Not a PWA.**
- **Private Business Assistant** — local-only Ollama analysis of synthetic contracts,
  ledgers and correspondence. Source files never leave the laptop.
- **Partner Scout** — agentic discovery over a local fictional Dutch carrier corpus,
  Dutch outreach drafts + English translation, mock replies, structured terms.

Everything is a teaching demonstration: all companies, people, addresses, domains,
prices, contracts and messages are synthetic.

The project layout is described in `README.md` and `docs/architecture.md`. The overview
diagram is `MyParcel AI Logistics Platform Overview.png`.

## Authoritative documents

The specification set in `docs/` is authoritative. Read the relevant files before
changing behavior:

- `docs/intent.md` — problem, scope, resolved contradictions.
- `docs/product-requirements.md` and `docs/acceptance-criteria.md` — what must work.
- `docs/architecture.md`, `docs/data-model.md`, `docs/api-contract.md` — shape.
- `docs/privacy-and-trust-boundaries.md` — what may go where.
- `PROJECT_CHARTER.md`, `DECISIONS.md` — scope and decisions.

## Non-negotiable guardrails

These are the product, not cleanup. If a change would weaken one, stop and ask.

- **Synthetic data only.** Never introduce real people, companies, carriers, addresses,
  bank details or personal data. Use `.test` domains and label fixtures
  `SYNTHETIC TRAINING DATA — NOT A REAL COMPANY`. Keep the seeded demo date fixed in
  `docs/`; do not depend on the runtime clock.
- **No real outreach.** Never send email, contact a real carrier, scrape a live website or
  run the mock mailbox against a real inbox. Partner Scout reads only local fixtures.
- **Private data stays local.** The Private Assistant must not send document contents to
  the Claude API, cloud LLMs, cloud embeddings, analytics or file services, and must not
  log document contents. Bind local services to loopback. Local inference alone is not a
  privacy guarantee — keep the documented caveats.
- **No secrets in the repo.** Never print or request AWS keys; prefer an existing named
  CLI profile or IAM Identity Center. `.env` stays gitignored; ship `.env.example` only.
- **Human approval gates.** Partner approval, any state-changing AWS command and any
  destructive database reset require explicit human confirmation of the exact plan.
  Never deploy from CI on every PR.
- **Honesty about results.** Never claim a test, build, APK install, device check, Ollama
  inference, CI run or deployment succeeded unless it actually ran and you saw the
  result. Report failures with their output. Distinguish live actions from precomputed or
  simulated ones.
- **Do not weaken safety to make the demo pass.** Deterministic fallbacks exist so the
  demo works without network, paid API keys or a model, not as a way to bypass checks.

## Default stack and architecture

- **Modular monolith**, not microservices. Python **FastAPI** + **SQLAlchemy/SQLModel**,
  **SQLite** for the demo with a configurable database for later PostgreSQL.
- Web: **React + TypeScript + Vite**. Android: **Expo + React Native + TypeScript**.
- Partner Scout: separate corpus adapter, mock mailbox adapter, orchestration and an
  optional LLM adapter, with Pydantic schemas and a deterministic rules fallback that
  works without a paid API key. A Claude Code subscription does **not** imply API access.
- Private Assistant: Ollama over its local HTTP API, deterministic Python parsing for
  every numeric total (the LLM may explain, never invent figures), explicit local data
  directory and safe path/type validation.
- Keep business rules out of route handlers and out of clients; the backend is the source
  of truth. Reuse generated/shared API types in web and mobile where practical.
- Preserve the documented trust boundaries, allowed shipment status transitions, opaque
  public tracking tokens and owner-only operations.

## Commands

Each component owns its own commands and README. The task commands are `setup`, `seed`,
`test`, `lint`, `dev` and `reset-demo` (see `docs/development-workflow.md` and
`scripts/README.md`). Do not invoke a command you have not confirmed exists, and do not
report its result unless you ran it.

Per-component READMEs take precedence for component-specific commands; this file's
guardrails still apply.

## Android and networking

The phone's `localhost` is not the laptop's `localhost`. In the Android Studio emulator
the laptop is `10.0.2.2` (the default `EXPO_PUBLIC_API_URL`); on a physical phone it is
the laptop's LAN address. Document the LAN address configuration, the tunnel/deployed
alternatives and their security caveats. Device verification is a checklist with real
results; an unverified APK is not "done". Android 13+ Expo Go needs the
nearby-devices/local-network permission or requests time out.

## Working conventions

- Read the relevant `docs/` (intent, product requirements, acceptance criteria,
  architecture, data model, API contract, privacy boundaries) before changing behavior;
  keep them in sync when behavior changes.
- Keep changes small and scoped to this project.
- Fixtures are deterministic and authoritative; do not make the demo depend on live
  internet, real email or the current date. Partner Scout's demo must finish in under five
  minutes.
- Use the narrow subagents in `.claude/agents/` (product-analyst, solution-architect,
  backend/frontend/android developer, qa-engineer, privacy-reviewer, devops-engineer)
  when a task fits one; keep QA and Privacy Reviewer independent of implementation and
  avoid excessive delegation.
- Code, comments and all docs are English.
- Never commit keys or secrets. No key belongs in source, docs, browser code or committed
  config.

## Definition of done for a feature

1. Read the relevant docs; inspect the current state.
2. State a short plan; implement only that scope.
3. Add or update tests, including failure and authorization paths.
4. Run the component's lint, type-check, tests and build where they exist; fix failures.
5. Update docs and the honest limitations/fallbacks list.
6. Report changed files, exact command results, what is verified versus unverified, and
   the next step.
