# Scripts — MyParcel

PowerShell 5.1 task commands for Windows, implemented in `task.ps1` with one thin
wrapper per task. Paths are resolved from the script location, so the commands work from
any directory.

| Command | What it does |
| --- | --- |
| `scripts\setup.ps1` | Create backend/assistant virtual environments if absent and install Python, web and mobile dependencies |
| `scripts\seed.ps1` | Seed the demo database **only when it is empty** |
| `scripts\test.ps1` | Backend, Partner Scout, Private Assistant, web and mobile test suites |
| `scripts\lint.ps1` | Ruff (backend, Scout, assistant), ESLint, web and mobile TypeScript checks |
| `scripts\dev.ps1` | Start `uvicorn --reload` on port 8000 and the Vite dev server on 5173; Ctrl+C stops both |
| `scripts\reset-demo.ps1` | Destructive: drop, recreate and reseed the demo database. Prints the plan and exits 1 unless `-Yes` is passed |

Examples:

```powershell
scripts\setup.ps1
scripts\seed.ps1
scripts\test.ps1
scripts\lint.ps1
scripts\dev.ps1
scripts\reset-demo.ps1          # plan only, no changes
scripts\reset-demo.ps1 -Yes     # requires explicit human confirmation
```

Notes:

- `task.ps1` is the implementation; the wrapper scripts only forward arguments.
- `reset-demo` is a human-approval action. Never run it from CI or an automated agent
  without confirming the exact plan. See `docs/demo-data-reset.md`.
- `dev` blocks until stopped. Override ports with `BACKEND_PORT`; change the web proxy or
  mobile base URL to match.
- If PowerShell blocks the scripts, run them with
  `powershell -ExecutionPolicy Bypass -File scripts\test.ps1` or adjust the policy for
  your user account.
- Verified on Windows 11 with Windows PowerShell 5.1: `setup`, `seed`, `test`, `lint`,
  `dev` startup/health and the `reset-demo` refusal path. `dev` treats Uvicorn's stderr
  `INFO:` lines as diagnostic output; both servers stay up, and a server that exits is
  detected and cleaned up. The destructive `reset-demo -Yes` path was **not** executed.
