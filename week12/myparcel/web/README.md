# MyParcel Customer Portal

React + TypeScript + Vite portal for the fictional MyParcel freight-capacity broker.
Three user-facing flows:

- **Landing page** — what MyParcel does and how a request is matched to carrier capacity.
- **Shipment request** — validated form, review step, then creation through the backend API.
- **Public tracking** — opaque-token page showing route, pickup details and status only.

There is no chatbot and no client-side business logic: matching, state transitions and
the restricted public payload all live in the FastAPI backend.

> **SYNTHETIC TRAINING DATA — NOT A REAL COMPANY.** Everything shown is fictional. The
> demo date is fixed at **2026-11-20**; no real freight is booked.

## Routes

| Route | Purpose |
| --- | --- |
| `/` | Landing page |
| `/request` | Shipment request form + review (two steps) |
| `/confirmation/:token` | Success screen with public reference and tracking link |
| `/track` | Tracking-reference lookup (accepts a full tracking URL) |
| `/track/:token` | Public tracking page |

## Prerequisites

- Node.js **20+** (verified with Node 26.5.0 / npm 11.17.0).
- The backend running on `http://127.0.0.1:8000` with demo data seeded.

## Run locally

From the project root:

```powershell
# Terminal 1 — backend
cd backend
.venv\Scripts\python.exe seed.py --reset
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Terminal 2 — portal
cd web
npm install
npm run dev
```

Open <http://localhost:5173>.

Configuration comes from environment variables (Vite reads the monorepo-root `.env`,
see `envDir` in `vite.config.ts`):

| Variable | Default | Meaning |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000/api` | Backend API root |
| `VITE_DEMO_DATE` | `2026-11-20` | Earliest accepted pickup date |

Only `VITE_`-prefixed values reach the browser. Never put secrets in them.

The backend must allow the portal origin through `CORS_ORIGINS`; the example value
already includes `http://localhost:5173` and `http://127.0.0.1:5173`.

## Checks

```powershell
cd web
npm run lint        # ESLint, zero warnings expected
npm run typecheck   # tsc --noEmit, strict
npm run test        # Vitest + Testing Library
npm run build       # type-check + production bundle into dist/
```

Verified:

- `npm run lint` — passed with no findings.
- `npm run typecheck` — passed.
- `npm run test` — **14 tests passed** (validation/payload unit tests and tracking-page
  loading, not-found and cancelled states).
- `npm run build` — passed; produces `dist/index.html` plus hashed CSS/JS assets.

## Behavior notes

- Client validation mirrors the backend contract: required route/cargo/contact fields,
  distinct origin and destination, pickup on or after the demo date, positive volume.
- Server-side validation errors are shown as a banner and mapped back to fields when the
  backend reports a field location.
- The review step sends nothing until **Confirm request** is pressed.
- The confirmation screen fetches the public tracking payload, so a refresh still shows
  the reference. The tracking link is shareable.
- Public tracking never renders contact details, handling notes, carrier identity or
  rates. An unknown token shows a dedicated not-found state.
- A cancelled shipment shows a cancellation notice instead of a progress timeline.
- The layout is responsive at phone width, has a skip link, labelled inputs, visible
  focus rings, `aria-invalid`/`aria-describedby` on invalid fields and live error text.

## Known limitations

- No owner workspace in the portal; owner operations are exercised through the API and
  the Android app.
- Tracking is fetch-on-load with no polling or push updates.
- The demo bearer-token auth is not production authentication.
- `npm install` reported transitive audit findings (mostly in the dev/test toolchain);
  no `npm audit fix --force` was applied because it upgrades across major versions.
  Re-check before any non-demo use.
