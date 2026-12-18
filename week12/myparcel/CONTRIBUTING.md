# Contributing — MyParcel

> **SYNTHETIC TRAINING DATA — NOT A REAL COMPANY.** Keep it that way.

## Ground rules

1. **Synthetic data only.** Use `.test` domains and label fixtures. Never add real
   companies, people, addresses, contracts, emails or bank details.
2. **No real outreach.** Do not add live scraping, real email sending or real carrier
   contact. Partner Scout uses local fixtures and a mock mailbox.
3. **Private content stays local.** Do not route contracts, ledgers or inbox content to a
   cloud LLM, embeddings service, analytics tool or file host.
4. **No secrets.** Never commit keys, tokens or `.env` files. Use `.env.example`.
5. **Do not weaken safety or tests to get green.** Fix the code; report the failure.

## Branch and pull-request flow

`main` → feature branch → pull request → CI → human review → merge.

- Keep changes scoped; do not rename or reformat unrelated files.
- One logical change per PR. Describe what changed, why, how it was tested, and what
  remains unverified.
- Do not enable force-push to `main` or auto-merge without review.
- Do not deploy from every PR; deployment is a separate, human-approved step.

## Checks before requesting review

Run the checks for the components you touched. The project intends a consistent interface:

| Command | Scope |
| --- | --- |
| `setup` | Install dependencies for all components |
| `seed` | Load deterministic demo data |
| `test` | Run backend, assistant, Scout and end-to-end tests |
| `lint` | Python lint/type-check and web/mobile TypeScript checks |
| `dev` | Start the development services |
| `reset-demo` | Drop and reseed the demo database |

Run the task commands from the project root (`scripts\...ps1`); component-specific
commands are in each component's README. Report exact commands and results; never state
that a check passed without output.

## Code conventions

- **Python:** 3.11+, type hints, Pydantic v2, business rules in `backend/app/services/`.
  Ruff for lint/format; keep route handlers thin.
- **TypeScript:** strict mode; shared API types where practical; no `any` without reason.
- **Web:** React function components; accessible labels and keyboard support.
- **Mobile:** Expo/React Native; explicit loading, empty, offline and error states.
- **Docs:** Code, comments and docs are English.
- **Logs:** request ids, timings and outcomes only. Never log contact details, document
  contents, tokens or email bodies.

## Tests

- Add or update tests with every behavior change.
- Cover validation, authorization, state transitions, matching, privacy boundaries,
  Scout scoring/classification and assistant totals.
- Do not delete or weaken a failing test to make CI pass.
- Mark hardware-, network- or model-dependent tests and keep them opt-in.

## Documentation

Update the relevant docs when behavior changes:

- requirements/acceptance criteria for product behavior,
- `docs/api-contract.md` for endpoints or payloads,
- `docs/data-model.md` for entities or invariants,
- `docs/privacy-and-trust-boundaries.md` for data-flow changes,
- `PROJECT_CHARTER.md` and `DECISIONS.md` for scope and decisions.

## Commits

Use clear, imperative messages. Reference the component or issue when useful. Do not
include secrets, generated databases or build outputs.

## Questions

Record unresolved product or technical questions in `docs/open-questions.md` with a
default, rather than guessing silently.
