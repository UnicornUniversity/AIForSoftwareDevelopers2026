# Demo Data Reset — MyParcel

The demo database is disposable. Resetting it restores the deterministic seed from
`fixtures/seed/seed.json` so every demo run starts from the same state.

Demo date: **2026-11-20**. Do not replace it with the current date.

## Commands

Run from the project root:

```powershell
scripts\seed.ps1                 # seed only when the database is empty
scripts\reset-demo.ps1           # print the destructive plan and exit 1 (no changes)
scripts\reset-demo.ps1 -Yes      # drop, recreate and reseed — requires explicit -Yes
```

The task runner sets `APP_ENV=development` for the duration of the command and runs
`backend\seed.py` from `backend\`. If `APP_ENV` is not `development`, `seed.py` refuses
to touch anything.

## What `-Yes` changes

1. Drops every table in the configured SQLite database.
2. Recreates the schema.
3. Inserts carriers, capacity offers, shipments, assignments and audit events from
   `fixtures/seed/seed.json`.
4. Clears Partner Scout campaigns, leads and conversations, because those tables are
   dropped with the rest.

Expected counts after a reset:

```text
carriers: 4, offers: 4, shipments: 8, assignments: 3, audit_events: 3,
campaigns: 0, partner_leads: 0, partner_conversations: 0
```

## What it does not touch

- `fixtures/simulated-emails/inbox.json` — the mock inbox is read-only fixture data.
- `fixtures/simulated-emails/mock-sent/sent.json` — simulated outbound messages are
  runtime demo state; gitignored and left in place. Delete that directory manually only
  if you deliberately want an empty mock outbox.
- Uploaded or generated files under `private_assistant/data/`.
- `backend/myparcel.db` is itself gitignored, so a fresh clone starts with no database.

## Safety rules

- Treat every reset as destructive. Confirm the exact plan with a human before adding
  `-Yes`; never put it in CI or trigger it from a web request.
- Back up anything you need first. There is no undo.
- The seed is only valid with `APP_ENV=development`; production-like environments are
  refused by `seed.py`.
- The demo database is local SQLite. A configured PostgreSQL database would be dropped
  the same way, so check `DATABASE_URL` before running the command.

## When to reset

- Before a demo run, to remove leads and messages created while practising.
- After changing the seed shape or demo fixtures (then run the full test suite).
- After a deliberately broken demo, instead of repairing rows by hand.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `Refusing to seed outside APP_ENV=development` | `scripts\reset-demo.ps1` sets it; a direct `python seed.py` does not |
| Seed file not found | Run from the project root through `scripts\`; check `FIXTURES_DIR` |
| Counts do not match | You may have pointed `DATABASE_URL` at another file |
| Scout still shows old leads | The backend process holds the old SQLite file; restart it after reset |
