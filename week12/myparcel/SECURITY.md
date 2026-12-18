# Security Policy — MyParcel

> **This is a synthetic classroom demonstration, not a production service.** Do not deploy
> it for real customers, real carriers or real private documents.

## Reporting

This repository is a teaching artifact with no production users. If you find a security
issue in the demo, report it privately to the project maintainer rather than opening a
public issue with exploit details. There is no bug bounty and no production SLA.

## Supported versions

Only the current `main` branch of this repository is maintained. There are no released
versions or backports.

## Security model

- **Demo authentication.** Owner routes use a shared access code and a static bearer
  token. This is intentionally weak and labelled as non-production. Do not reuse it.
- **Public tracking.** Opaque random tokens expose a restricted schema with no PII.
- **Synthetic data.** No real personal, financial or commercial data belongs here.
- **Local-only assistant.** The Private Business Assistant reads only an explicit local
  directory and binds to loopback. Its source documents must not be sent to cloud LLMs,
  cloud embeddings, analytics or file services.
- **Simulated outreach.** Partner Scout reads local HTML and a mock mailbox. It performs no
  live scraping, email sending or carrier contact. Human approval is required before a
  message is "sent" or a partner is approved.
- **AWS.** Deployment is optional and documented only. No state-changing AWS command may
  run without explicit human approval of the exact plan. No AWS keys in chat, source or
  logs; prefer IAM Identity Center or an existing named profile.

## Secrets

- Never commit `.env`, tokens, keys, certificates or keystores.
- `.env.example` contains placeholders only.
- If a secret is exposed, rotate it and remove it from history; do not rely on deleting the
  file in a later commit.

## Known limitations (accepted for the demo)

- Shared demo token; no per-user accounts, rotation or expiry.
- SQLite demo database; no production hardening, backups or encryption at rest.
- No rate limiting or abuse protection on public endpoints.
- Local inference does not guarantee privacy: backups, logs, OS telemetry, screen sharing
  and cloud-synced folders can still expose data.
- The LLM may produce incorrect text; numeric totals are computed in code and cited, but
  answers are not legal or financial advice.

## Hardening before any real use

1. Replace demo authentication with a real identity provider and per-user authorization.
2. Use a managed database with backups, encryption and private networking.
3. Add rate limiting, audit retention and monitoring.
4. Move private analysis into a hardened local environment with disk encryption and
   explicit data-directory controls.
5. Review all cloud data flows and delete anything that is not strictly necessary.
