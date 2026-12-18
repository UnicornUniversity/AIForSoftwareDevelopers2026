# Backend — MyParcel

FastAPI + SQLModel/SQLAlchemy modular monolith. Business rules live in `app/services/`;
routers only translate HTTP. See `docs/api-contract.md`, `docs/data-model.md` and
`docs/architecture.md`.

```
backend/
├── app/
│   ├── main.py          application factory, error envelope, startup diagnostics
│   ├── config.py        environment settings
│   ├── db.py            engine and session
│   ├── models.py        ORM entities
│   ├── schemas.py       Pydantic models
│   ├── auth.py          demo owner dependency
│   ├── diagnostics.py   read-only health checks
│   ├── services/        shipment, matching, dashboard, seed, Scout workflow
│   └── routers/         health, shipments, owner, scout, dev
├── tests/               53 tests
├── requirements.txt
├── seed.py              deterministic seed/reset
└── myparcel.db          generated, gitignored
```

## Commands

From the project root, prefer the task runner (`scripts\README.md`):

```powershell
scripts\setup.ps1
scripts\seed.ps1
scripts\dev.ps1
scripts\test.ps1
scripts\lint.ps1
```

Direct commands from `backend/`:

```powershell
.venv\Scripts\python.exe seed.py            # seed only when empty
.venv\Scripts\python.exe seed.py --reset    # destructive; requires APP_ENV=development
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
.venv\Scripts\python.exe -m pytest          # 53 tests
.venv\Scripts\python.exe -m ruff check app tests
```

The default `DATABASE_URL` is relative to the working directory
(`sqlite:///./myparcel.db`), so run `seed.py` from `backend/` or set an absolute URL.

## Health and diagnostics

- `GET /api/health` — always 200 with `status: ok|degraded`, component version,
  environment, demo date and read-only checks for the database, fixtures directory,
  seed file, Scout corpus and mock inbox.
- `GET /api/health/ready` — 200 `ready` or 503 `not_ready` based on the same checks.
- `GET /api/version` — version and a placeholder commit.

`create_app` logs a warning naming failed checks at startup; it does not create missing
fixtures or seed data.

## Tests

Backend tests use a temporary SQLite database and a temporary `scout_sent_dir`, run from
`backend/`. They never open a network socket on the Partner Scout path and never write
mock outbound messages into the repository.
