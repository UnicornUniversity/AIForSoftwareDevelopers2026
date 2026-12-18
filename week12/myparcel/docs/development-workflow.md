# Development Workflow — MyParcel

## 1. Prerequisites

| Tool | Version | Needed for |
| --- | --- | --- |
| Python | 3.11+ | Backend, assistant, Scout tests |
| Node.js + npm | 20+ | Web, Expo app, tests |
| Git | any recent | Version control |
| Android Studio/JDK **or** EAS account | current | Building the APK |
| Ollama | optional | Private Assistant live model |
| AWS CLI + profile | optional | Deployment path only |

No internet is required for the demo path after dependencies are installed.

## 2. First-time setup

From the project root:

```powershell
scripts\setup.ps1
scripts\seed.ps1
```

`setup` creates the backend and Private Assistant virtual environments when they are
missing, installs both `requirements.txt` files, and runs `npm install` in `web/` and
`mobile/`. Copy `.env.example` to `.env` for the component you run. Never commit `.env`.

Manual equivalent, if you need to run a step yourself:

```powershell
# Backend
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe seed.py --reset

# Web
cd ..\web
npm install

# Mobile
cd ..\mobile
npm install

# Private Assistant (optional model)
cd ..\private_assistant
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 3. Task commands

The commands live in `scripts/` and work from any directory:

| Command | What it does |
| --- | --- |
| `scripts\setup.ps1` | Install backend/assistant/web/mobile dependencies |
| `scripts\seed.ps1` | Load deterministic demo data when the database is empty |
| `scripts\test.ps1` | Run all feasible test suites |
| `scripts\lint.ps1` | Ruff, ESLint and TypeScript checks |
| `scripts\dev.ps1` | Start backend (8000) and web (5173) dev servers |
| `scripts\reset-demo.ps1` | Drop and reseed the demo database; requires `-Yes` |

`reset-demo` is destructive and prints its plan before changing anything; see
`docs/demo-data-reset.md`. Task flags and exact behavior are documented in
`scripts/README.md`.

### Component commands

```powershell
# Backend
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m ruff check .
.venv\Scripts\python.exe seed.py --reset

# Web
cd web
npm run dev
npm run lint
npm run typecheck
npm run build

# Mobile
cd mobile
npm run typecheck   # tsc --noEmit
npm test            # Vitest
npx expo start      # development
# APK: EAS build or a local Android build — see mobile/README.md

# Private Assistant (run the module from the project root)
private_assistant\.venv\Scripts\python.exe -m private_assistant ask "What is the total expense in the ledger?"
private_assistant\.venv\Scripts\python.exe -m private_assistant serve    # 127.0.0.1:8765
cd private_assistant
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m ruff check .

# Partner Scout
cd partner_scout
python -m pytest
```

## 4. Demo data

- Seed source: `fixtures/seed/seed.json`.
- Demo date: **2026-11-20**. Do not switch to the current date.
- Expected state: 4 carriers, 4 offers, 8 shipments, 3 assignments, 3 audit events, no
  Scout campaigns or leads.
- Reset drops and reseeds; run `scripts\seed.ps1` for the non-destructive "seed if empty"
  path. Details and safety rules: `docs/demo-data-reset.md`.
- Development seed/reset is forbidden outside `APP_ENV=development`.

## 5. Branch and pull-request flow

1. Branch from `main`: `feature/<short-name>`.
2. Make a small, scoped change; add or update tests.
3. Run the relevant checks locally and capture output.
4. Open a PR describing behavior, tests, risks and unverified items.
5. CI runs; a human reviews; merge only after review.
6. Do not deploy from every PR. AWS steps are separate and require approval.

Recommended (not automatically configured): protect `main`, require the CI check and one
review. Remote settings are changed only by a human with authorization.

## 6. Working with Claude Code agents

- `product-analyst` — requirements/acceptance criteria.
- `solution-architect` — architecture, data model, API contract.
- `backend-developer` — FastAPI, services, backend tests.
- `frontend-developer` — React portal and owner workspace.
- `android-developer` — Expo app and device networking.
- `qa-engineer` — independent verification; read-only.
- `privacy-reviewer` — independent privacy audit; read-only.
- `devops-engineer` — scripts, CI, AWS documentation.

Use one narrow agent when the task fits it. Keep QA and Privacy Reviewer independent of the
implementation. Do not delegate the whole project at once.

## 7. Environment variables

See `.env.example`. Key values:

- `APP_ENV=development` enables seed/reset and OpenAPI.
- `DATABASE_URL` defaults to SQLite; PostgreSQL remains possible.
- `OWNER_ACCESS_CODE` / `OWNER_TOKEN` are demo-only.
- `CORS_ORIGINS` must include the Vite dev origin.
- `EXPO_PUBLIC_API_URL` defaults to `http://10.0.2.2:8000/api` for the Android Studio
  emulator; a physical phone needs the laptop's LAN address.
- `PRIVATE_DATA_DIR` must point at a local (not cloud-synced) directory.
- `OLLAMA_MODEL` names the local model; the fallback works without it.

## 8. Troubleshooting

| Symptom | Check |
| --- | --- |
| Phone shows a network error | Phone and laptop on the same LAN; use the laptop IP, not `localhost`; Windows firewall allows port 8000 |
| Emulator shows a timeout | Grant Expo Go the nearby-devices/local-network permission; keep `http://10.0.2.2:8000/api`; see `mobile/README.md` |
| Web calls fail with CORS | Backend `CORS_ORIGINS` includes the exact Vite origin |
| Assistant says fallback | Ollama running on `127.0.0.1:11434`; model pulled; `OLLAMA_MODEL` matches |
| Seed fails | Run from `backend/`; check `fixtures/seed/seed.json`; `APP_ENV=development` |
| Port in use | Change `BACKEND_PORT` and the client base URL together |
| Expo cannot find the API | Restart Expo after changing `EXPO_PUBLIC_API_URL` |

## 9. Definition of done for a change

1. Behavior matches the relevant requirement and acceptance criterion.
2. Tests cover the change, including failure and authorization paths.
3. Lint/type-check/tests/build run for touched components; output recorded.
4. Docs and status files updated honestly.
5. No secrets, real data, live outreach or cloud upload of private content.
