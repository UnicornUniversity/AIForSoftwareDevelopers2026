# GitHub Workflow — MyParcel

Branch → pull request → CI → human review → merge. Nothing deploys from a pull request,
and no workflow receives cloud credentials.

## Repository layout caveat

GitHub only reads workflows from the **repository root** (`.github/workflows/`). If this
project sits inside a nested folder of a larger repository, the files under
`<project>/.github/` are inert while the project stays nested. To use this CI, publish the
project as its own repository (or copy the workflow to a suitable root). Until then, the
local commands below are the reliable gate.

## Branch and pull request

1. Branch from `main`: `feature/<short-name>`, `fix/<short-name>` or `docs/<short-name>`.
2. Keep the change scoped to one component unless it must span components.
3. Update tests and `docs/` when behavior or status changes.
4. Open a pull request using `.github/pull_request_template.md`.
5. CI must pass and a human must approve before merge.
6. Delete the branch after merge.

Commit messages are short and imperative. Do not commit `.env`, database files, mock-sent
state, APKs, build output or real data.

## CI jobs

Workflow: `.github/workflows/ci.yml`. Triggers: pull request to `main`, push to `main`,
manual dispatch. Permissions are read-only (`contents: read`).

| Job | What it runs |
| --- | --- |
| Backend and Partner Scout | `ruff check backend/app backend/tests`, `ruff check partner_scout`, `pytest backend/tests`, `pytest partner_scout/tests` |
| Private Assistant | `ruff check private_assistant`, `pytest private_assistant/tests` |
| Web | `npm ci`, `lint`, `typecheck`, `test`, `build` |
| Mobile TypeScript and tests | `npm ci`, `typecheck`, `npm test` (no APK build) |
| CI complete | Fails unless every job above succeeded; use this as the single required check |

Caching is limited to pip and npm dependency caches keyed by their lock/requirements
files. No model, database or fixture cache is used, so a poisoned cache cannot change demo
data.

The workflow has no `secrets`, no cloud login, no `deploy` step and no write permissions.
Partner Scout and Private Assistant tests never contact the network.

## Recommended branch protection

A human with repository-admin rights should apply these settings.

- Protect `main`: require a pull request, one approval, “CI complete” as a required status
  check, and conversation resolution.
- Require branches to be up to date before merging.
- Block force pushes and deletions on `main`.
- Restrict who can push to `main` (no direct pushes).
- Do not require a deployment workflow.

Verify actual settings in the GitHub UI after applying them; nothing in this repository
proves they are enabled.

## Secrets and untrusted pull requests

- CI uses no repository secrets.
- Pull requests from forks run with a read-only token and receive no secrets.
- Never add AWS keys, API keys or `.env` contents to workflows, logs or artifacts.
- The demo path must work without paid APIs; CI must not depend on one.
- Security reports follow `SECURITY.md`, not a public issue.

## Local equivalent

From the project root:

```powershell
scripts\lint.ps1
scripts\test.ps1
cd web; npm run build; cd ..
```

These are the same checks as CI except that CI runs them on Ubuntu with Node 22 and Python
3.13. The local machine has been used for all recorded results; remote CI has **not** run
unless you have observed and recorded an actual workflow run URL.

## Workflow validation

- YAML syntax is parsed locally with PyYAML before commit.
- `actionlint` and `yamllint` were not installed on the local machine, so no
  actionlint-specific schema check was run.
- A workflow file being valid does not mean a run occurred. Record the first real run's
  URL before claiming CI is green.

## Release

Deployment and release steps are separate and human-approved. See
`docs/development-workflow.md` and `infra/aws/README.md`.
