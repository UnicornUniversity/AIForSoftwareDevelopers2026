# Fixtures — Synthetic Only

> **SYNTHETIC TRAINING DATA — NOT A REAL COMPANY.**

Everything in this directory is fictional and exists only for the MyParcel classroom
demonstration. Do not replace these files with real company data, real email addresses,
real contracts, real bank details or real personal data.

## Rules

- Use `.test` domains for every email address and website.
- Keep the fixed demo date **2026-11-20**; do not rewrite fixtures to the current date.
- Treat fixtures as read-only inputs for the application. The backend seeds a database
  from `seed/seed.json`; it does not modify the fixture files.
- Partner Scout reads `partner-websites/` and `simulated-emails/`. It must never perform
  a live request, send mail or contact a real organisation.
- Private Assistant reads `contracts/` and `financial-data/` from an explicitly configured
  local directory. It must not send their contents anywhere.
- Deliberate inconsistencies are catalogued in `docs/fictional-data-catalog.md`. Do not
  "fix" them silently.

## Adding data

If a demo needs another fixture, label it synthetic, use `.test` domains, keep dates
deterministic, and add it to the catalog.
