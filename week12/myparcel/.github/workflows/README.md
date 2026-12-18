# GitHub Actions — MyParcel

`ci.yml` is the pull-request and `main`-branch quality gate:

- backend Ruff and `pytest` (53 tests);
- Partner Scout Ruff and `pytest` (21 tests);
- Private Assistant Ruff and `pytest` (39 tests);
- web `npm ci`, lint, type-check, tests (14) and production build;
- mobile `npm ci`, type-check and tests (29);
- `CI complete`, a single gate job suitable for branch protection.

It never deploys, never receives secrets and never uploads private assistant data. Only
pip and npm dependency caches are used.

Workflows only run when this directory is the repository root. If the project is nested
inside a larger repository, these files are inert until the project is published as its
own repository. See `docs/github-workflow.md`.
