# MyParcel — AI-native logistics demo

> **SYNTHETIC TRAINING DATA — NOT A REAL COMPANY.** MyParcel, its founder, carriers,
> customers, contracts and correspondence are fictional. Email domains use `.test`.

MyParcel is a fictional freight-capacity broker that owns no trucks. It matches customer
shipments to spare capacity offered by independent carriers. One shipment uses one truck;
volume is measured in m³.

## Four components

1. **Customer Portal** — React + TypeScript + Vite web form, confirmation and public
   tracking. Conventional UI; no decorative chatbot.
2. **Owner Android App** — a genuine Expo/React Native app run on the Android Studio
   emulator (primary scenario) or installed on a physical Android phone (not a PWA).
3. **Private Business Assistant** — local-only Ollama analysis of synthetic contracts,
   ledgers and correspondence. Source files never leave the laptop.
4. **Partner Scout** — agentic discovery over a local fictional Dutch carrier corpus,
   Dutch outreach drafts with English translation, mock replies and structured terms.

The demo runs without internet, real email, a paid LLM API or an AWS account.

## Repository layout

```
backend/            FastAPI + SQLModel/SQLAlchemy, services, routers, tests
web/                React + TypeScript + Vite (public + owner workspace)
mobile/             Expo + React Native + TypeScript owner app
private_assistant/  Local-only Ollama assistant (CLI + loopback UI)
partner_scout/      Corpus/mailbox adapters, scoring and reply rules
observability/      Shared OpenAI-compatible LLM runtime, tracing, budgets, cost report
db/sqlserver/       MyParcelOps SQL Server schema, synthetic seed, views, read-only login
mcp_server/         Read-only entity-shaped MCP tools over MyParcelOps
owner_agent/        LangGraph Owner Agent (CLI chat + backend assistant endpoint)
intake_agent/       Conversational shipment intake with explicit confirmation gate
fixtures/           Synthetic meetings-adjacent data, websites, mailbox, seed
docs/               Requirements, architecture, API, privacy, workflow, guides
infra/aws/          Optional deployment documentation (no resources created)
scripts/            setup/test/reset helpers
.github/workflows/  CI
```

## Prerequisites

- Python **3.11+**
- Node **20+** and npm
- Recommended for the Android demo: Android Studio with an AVD (virtual smartphone); a
  physical phone with Expo Go or an EAS account for an APK also works
- Optional: Ollama with a small local model for the assistant
- Optional: AWS CLI profile for the documented deployment path

## Quickstart

From this directory:

```powershell
scripts\setup.ps1        # install backend, assistant, web and mobile dependencies
scripts\seed.ps1         # load deterministic demo data if the database is empty
scripts\dev.ps1          # backend on :8000, web on :5173
```

Then check the whole project with `scripts\test.ps1` and `scripts\lint.ps1`. The
destructive reset is `scripts\reset-demo.ps1 -Yes`; see `docs/demo-data-reset.md`. Task
details are in `scripts/README.md` and `docs/development-workflow.md`.

Each component has its own README with direct commands. Android (run in the Android
Studio emulator) and Ollama have extra setup in `mobile/README.md` and
`private_assistant/README.md`.

## Documentation map

| File | Purpose |
| --- | --- |
| `docs/intent.md` | Problem, users, success, scope |
| `docs/product-requirements.md` | Functional and non-functional requirements |
| `docs/acceptance-criteria.md` | Testable Given/When/Then criteria |
| `docs/architecture.md` | Containers, trust zones, failure modes |
| `docs/data-model.md` | Entities, enums, invariants |
| `docs/api-contract.md` | Endpoints and payloads |
| `docs/privacy-and-trust-boundaries.md` | Data classes, privacy controls, caveats |
| `docs/development-workflow.md` | Setup, checks, branch/PR flow |
| `docs/troubleshooting.md` | Diagnosis by component, safety incidents and reset rules |
| `docs/demo-data-reset.md` | Seed/reset commands, expected counts, safety rules |
| `docs/github-workflow.md` | Branch/PR/CI/review flow, CI jobs, branch-protection recommendations |
| `docs/aws-security-and-cost.md` | Optional AWS data boundary, IAM, secrets, logging and cost controls |
| `docs/business-context.md` | Fictional company and constraints |
| `docs/fictional-data-catalog.md` | Fixtures and deliberate inconsistencies |
| `docs/capstone-extension.md` | Capstone extension plan: five AI blocks, status and run commands |

## Safety and privacy

- Synthetic data only; never replace fixtures with real companies, people or emails.
- Never send real email, contact real carriers or scrape live websites.
- Private Assistant documents stay local; no cloud LLM, embeddings, analytics or content
  logging. Local inference alone is not a privacy guarantee — read
  `docs/privacy-and-trust-boundaries.md`.
- No secrets in the repository; `.env.example` documents configuration.
- AWS deployment is optional and requires explicit human approval of the exact plan.
- Never claim a test, build, device install, CI run or deployment succeeded unless it
  actually did.

## Status

Project scope and decisions are in `PROJECT_CHARTER.md` and `DECISIONS.md`; component
READMEs state what has been verified and what remains unverified.
