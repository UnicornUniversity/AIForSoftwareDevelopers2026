# Pull request

## Summary

<!-- What changed and why. Link the issue or task. -->

## Scope

- [ ] Backend / API
- [ ] Web portal
- [ ] Android owner app
- [ ] Private Business Assistant
- [ ] Partner Scout
- [ ] Scripts, CI or documentation

## Tests and checks

List the commands you actually ran and their results. Do not check a box for a command
that was not run.

- [ ] `scripts\lint.ps1`
- [ ] `scripts\test.ps1`
- [ ] Other (describe):

```text
Paste the relevant command output or summary here.
```

## Guardrails

- [ ] Synthetic data only; no real people, companies, carriers or addresses added.
- [ ] No live scraping, real email, carrier contact or cloud upload of private documents.
- [ ] No secrets, keys or `.env` contents in the diff.
- [ ] Human approval gates (partner approval, destructive reset, AWS actions) remain
      server-side or human-confirmed.
- [ ] Demo behavior does not depend on the current date; demo date remains 2026-11-20.

## Documentation and status

- [ ] Relevant `docs/` files updated.
- [ ] `DECISIONS.md` updated when behavior or status changed.
- [ ] Limitations and unverified items are stated honestly.

## Deployment

- [ ] This pull request does not deploy anything.
- [ ] If a deployment is intended, it is a separate, human-approved action (see
      `infra/aws/README.md`).

## Reviewer notes

<!-- Risks, migration/reset steps, screenshots, or what you want reviewed closely. -->
