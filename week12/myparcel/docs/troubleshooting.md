# Troubleshooting — MyParcel Demo

> **SYNTHETIC TRAINING DATA — NOT A REAL COMPANY.** Do not “fix” a demo problem by
> swapping in real customer data, a real carrier site, a real mailbox or a cloud model.

Use this guide in order: identify the failing layer, check the smallest thing first, and
record the actual error. Do not claim a fix worked without seeing the result. Destructive
resets and AWS changes require explicit human approval of the exact plan.

Run all commands from the project root unless stated otherwise.

---

## 1. Startup and task runner

| Symptom | Likely cause | Check and fix |
| --- | --- | --- |
| `scripts\...ps1` cannot be loaded / execution policy | PowerShell policy blocks local scripts | Use `powershell -ExecutionPolicy Bypass -File scripts\test.ps1` or adjust the policy for your user; do not disable policy machine-wide. |
| `Get-Python` / empty path error | Old script invocation or missing virtual environment | Run `scripts\setup.ps1`; ensure `backend\.venv\Scripts\python.exe` exists. |
| `python` is not recognized | Python not on `PATH` | Install Python 3.11+ and reopen the terminal; `scripts\setup.ps1` reports the interpreter it uses. |
| `npm` is not recognized or wrong Node | Node below 20 or `PATH` issue | `node --version`; install Node 20+; reopen the terminal. |
| `npm install` fails | Network/proxy or lockfile mismatch | Read the first error; check the proxy/registry; do not delete `package-lock.json` blindly. |
| Port 8000 or 5173 already in use | A previous backend/Vite/Metro process is still running | Identify the owner before stopping it; see § 2. |

**Useful checks:**

```powershell
python --version
node --version
npm --version
Test-Path backend\.venv\Scripts\python.exe
Test-Path private_assistant\.venv\Scripts\python.exe
```

---

## 2. Ports and processes

```powershell
Get-NetTCPConnection -LocalPort 8000,5173,8765 -State Listen -ErrorAction SilentlyContinue |
  Select-Object LocalPort, OwningProcess
# For backend on port 8000; change the port if needed.
$processId = (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction Stop).OwningProcess
Get-Process -Id $processId | Select-Object Id, ProcessName, Path, StartTime
```

Stop the process only after confirming it is the MyParcel backend, Vite, Metro or the
assistant UI. Do not kill an unrelated service that happens to use the port.

If `scripts\dev.ps1` was interrupted and jobs remain in the same PowerShell session:

```powershell
Get-Job
# Stop and remove only the MyParcel jobs you identified.
$jobs = Get-Job | Where-Object { $_.State -eq "Running" }
$jobs | Stop-Job
$jobs | Remove-Job
```

Press **Ctrl+C** in the `dev.ps1` window for the normal shutdown; the script stops both
jobs in its `finally` block. If you change `BACKEND_PORT`, update the web/mobile base URL
to match.

On an older copy, `dev.ps1` may print `Stopping dev servers...` and exit with
`FAILED: INFO: Will watch for changes...`. Windows PowerShell 5.1 promoted Uvicorn's
stderr log line to a terminating error. This was fixed in `scripts/task.ps1`; update
that file rather than suppressing the server logs.

---

## 3. Backend health and database

Check health first:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health | ConvertTo-Json -Depth 6
Invoke-RestMethod http://127.0.0.1:8000/api/health/ready | ConvertTo-Json -Depth 6
```

`/api/health` is always HTTP 200 with `status` `ok` or `degraded`. `/api/health/ready`
returns **503** when any check fails. The failing check name tells you what to fix.

| Symptom | Likely cause | Check and fix |
| --- | --- | --- |
| `status: degraded`, failed `database` | Database missing, unreadable or wrong path | Check `DATABASE_URL`; run `scripts\seed.ps1`; ensure the backend runs from `backend/` so relative SQLite paths resolve there. |
| Failed `fixtures` | `fixtures/` missing or `FIXTURES_DIR` wrong | Confirm `fixtures\partner-websites\corpus.json` and `fixtures\simulated-emails\inbox.json`; fix the environment variable, not the code. |
| Failed `seed_fixture` | `fixtures/seed/seed.json` missing | Restore the fixture from the repository; do not hand-write a replacement seed. |
| Failed `scout_corpus` / `mock_inbox` | Corpus or inbox fixture missing | Restore the files; restart the backend. Do not point Scout at a live website or real mailbox. |
| Counts are wrong after seed | The backend is using a different database file | Inspect `DATABASE_URL` and the process working directory; `backend/myparcel.db` is the default. |
| `no such column` / old schema after pulling changes | `create_all` does not migrate existing tables | Plan a destructive reset (human approval) or use a fresh database file for development. See § 11. |
| Seed refuses: “outside APP_ENV=development” | Direct `python seed.py` without the development env | Use `scripts\seed.ps1` / `scripts\reset-demo.ps1`, which set `APP_ENV=development`; do not set it in production-like environments. |
| `403 DEV_ONLY` from `/api/dev/reset` | `APP_ENV` is not `development` | Expected outside development. Do not weaken this guard for a demo. |

Start the backend directly when isolating a problem:

```powershell
Set-Location backend
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

If this works but `scripts\dev.ps1` does not, the issue is in the task runner or the web
process, not the API.

---

## 4. Customer Portal

| Symptom | Likely cause | Check and fix |
| --- | --- | --- |
| Page loads but API calls fail with CORS | Backend `CORS_ORIGINS` does not include the exact browser origin | Add `http://localhost:5173` and/or `http://127.0.0.1:5173`; restart the backend. Origins are scheme/host/port exact. |
| API calls go to the wrong host | `VITE_API_BASE_URL` wrong | Set it in the root `.env` (Vite `envDir` is the monorepo root) and restart Vite; only `VITE_` values reach the browser. |
| `localhost:8000` fails while `127.0.0.1:8000` works | On Windows, `localhost` can resolve to IPv6 `::1`, but Uvicorn listens on IPv4 | Use `http://127.0.0.1:8000/api` in the portal and tests; do not bind Uvicorn to `::1` for the demo. The web default and `.env.example` already use IPv4 loopback. |
| Form rejects a valid pickup date | Demo date is fixed at 2026-11-20 | Use a pickup date on or after **2026-11-20**; do not change the demo date for the demo. |
| “Request failed” with 422 | Backend validation error | Read the field mapping in the banner; compare with `docs/api-contract.md`. Do not bypass validation in the client. |
| `HTTP_ERROR ... error parsing the body` from `Invoke-RestMethod` | Windows PowerShell 5.1 sent a non-ASCII JSON string body with the wrong encoding | Use ASCII test data (such as `Jana Vesela`), or send UTF-8 bytes with `Content-Type: application/json; charset=utf-8`. The browser form is unaffected. |
| Tracking link returns not found | Token copied incorrectly or database was reset after creation | Use the token from the confirmation page; a reset invalidates prior shipments. |
| Tracking page shows contact details | This would be a defect | Stop and inspect `backend/tests/test_public_api.py` and the tracking schema; public tracking must expose only route/date/volume/status/reference. |
| Production build fails | TypeScript or asset error | `cd web; npm run typecheck; npm run build`; fix the first error, not the last. |
| `npm audit` reports findings | Toolchain dependencies | Do not run `npm audit fix --force` blindly; it upgrades major versions. Record the findings for non-demo review. |

---

## 5. Android app — emulator (primary) and LAN

Inside the Android Studio emulator, `localhost`/`127.0.0.1` is the virtual phone itself;
the laptop is `10.0.2.2`. On a physical phone the laptop is its LAN address.

**Emulator (primary scenario)**

| Symptom | Likely cause | Check and fix |
| --- | --- | --- |
| Login says “did not respond in time” | Expo Go lacks the nearby-devices/local-network permission on Android 13+ | Expo Go permission prompt → **Allow**; or emulator Settings → Apps → Expo Go → Permissions. Verified on API 37: without it the request to `10.0.2.2:8000` hangs for the 15 s timeout. |
| App shows a network error | Backend not running or not listening | `Invoke-RestMethod http://127.0.0.1:8000/api/health` on the laptop; start with `--host 0.0.0.0` (`scripts\dev.ps1` does). |
| Saved URL is wrong | Old URL from a phone test | On the login screen restore `http://10.0.2.2:8000/api` (the default) and sign in again. |
| `10.0.2.2` still unreachable | Emulator networking edge case | `adb reverse tcp:8000 tcp:8000` and enter `http://127.0.0.1:8000/api`. |
| Emulator stays `offline` in `adb devices` | Stale Quick Boot snapshot | Close the window and relaunch with `-no-snapshot-load`; cold boot took ~30 s. |
| `npx expo start --android` cannot find the emulator | AVD not running | Start the AVD in Android Studio Device Manager or with `& "$env:LOCALAPPDATA\Android\Sdk\emulator\emulator.exe" -avd Medium_Phone_API_37.0`. |
| Expo Go install fails on first run | No internet for the one-time Expo Go download | Install Expo Go manually (or use Play Store in the AVD), then run `npx expo start` and press `a`. |
| Expo Go cannot load the bundle | Metro not reachable | `npx expo start --tunnel` tunnels Metro, **not** the FastAPI backend. |

**Physical phone (alternative)**

| Symptom | Likely cause | Check and fix |
| --- | --- | --- |
| App shows a network error | Backend bound to `127.0.0.1` | Start with `--host 0.0.0.0` (`scripts\dev.ps1` does). |
| Phone browser cannot open health URL | Wrong IP, different Wi-Fi, client isolation or VPN | Recheck `ipconfig`; put both devices on the same SSID; disable VPN; check router client isolation. |
| Phone browser works, app does not | Wrong API URL saved in the app, or missing nearby-devices permission | Enter `http://<LAPTOP-LAN-IP>:8000/api` on the login screen; allow Expo Go's nearby-devices permission; restart Expo after changing `mobile/.env`. |
| Still blocked | Windows Firewall | Allow inbound TCP 8000 on the **private** profile only. Do not open it on public networks. |
| Expo Go cannot load the bundle | Metro not reachable | Try `npx expo start --tunnel`; this tunnels Metro, **not** the FastAPI backend. Use a separate HTTPS tunnel for the API only with the security caveat in `mobile/README.md`. |

**Both**

| Symptom | Likely cause | Check and fix |
| --- | --- | --- |
| `Cleartext HTTP` blocked in a built APK | Android network security | `app.json` enables cleartext through `expo-build-properties` for the demo. This is a deliberate demo-only weakening; use HTTPS for anything else. |
| APK build fails: no SDK | No `ANDROID_HOME`/`adb`/SDK | Use Expo Go on the emulator (`npx expo start --android`) or EAS (`npx eas-cli build -p android --profile preview`); a local Gradle build needs Android Studio/SDK and a supported JDK. The SDK on the verified machine is at `%LOCALAPPDATA%\Android\Sdk`. |
| EAS build fails: not logged in | No Expo account/session | `npx eas-cli login`; EAS uploads source, so ensure no secrets or real data are in the project. |
| App shows an empty list after a network error | Should show an error state | This would be a defect; `mobile/README.md` requires an explicit error with retry. Check the screen state code and tests. |
| Dashboard counts differ | A new shipment was created or data was not reset | Base seed is 5 pending / 2 in progress / 1 completed / 0 leads. After a new portal request, pending increases by one. |
| Assignment confirmation does not appear | Wrong build or a test double | Use the real app; assignment must be confirmation-gated. Do not bypass it to save time. |

**Healthy device check, in order:**

1. Laptop: `Invoke-RestMethod http://127.0.0.1:8000/api/health`.
2. Emulator: `npx expo start --android`, allow the nearby-devices permission, sign in with
   `http://10.0.2.2:8000/api` and `demo-owner`. (Phone: open
   `http://<LAPTOP-LAN-IP>:8000/api/health` in the phone browser first.)
3. Only then open a shipment.

If step 2 fails, the app cannot work. Fix the permission/network before touching the app.

---

## 6. Partner Scout

| Symptom | Likely cause | Check and fix |
| --- | --- | --- |
| 0 leads | Wrong database, missing corpus, or campaign not run | Check `/api/health` for `scout_corpus`; confirm base seed; run the campaign and read the response, not only the UI. |
| Fewer than 7 leads | Corpus fixture changed or a campaign already partially ran | Restore `fixtures/partner-websites/`; create a fresh campaign. Do not edit HTML to force a result. |
| Van Dijk is not rank 1 | Scoring/corpus changed | Inspect `partner_scout/scoring.py` and the evidence; do not hardcode a winner. |
| `400 APPROVAL_REQUIRED` | `approve` was not `true` | Expected: approval is server-side. Send `{"approve": true}` only after a human decision. |
| `409 REPLY_NOT_ACTIONABLE` on decision | Latest reply is not `INTERESTED`/`COUNTEROFFER` | Classify the reply first; a refusal or ambiguous reply cannot be approved. This is the intended rule. |
| Reply not found | Sender domain does not match the lead's `.test` domain | Use the lead's own mock thread; do not point at a real inbox. |
| Draft says `mode: deterministic` | `SCOUT_USE_LLM=0` (default) or Ollama unavailable | Supported. The deterministic draft is the demo default; the optional polisher affects wording only. |
| “Sent” message missing | Approval did not run, or the mock sent directory is elsewhere | Check `SCOUT_SENT_DIR`; inspect `fixtures/simulated-emails/mock-sent/sent.json`. Nothing should appear in a real mailbox. |
| Scout tries to reach the network | A defect or misconfiguration | Stop. The corpus and mailbox adapters must be local; the only allowed outbound call is the optional loopback Ollama polisher. |
| Old leads remain after reset | Backend still holds the old SQLite file | Restart the backend after the approved reset. |

**Reset Scout state without touching shipments?** There is no separate endpoint. The
supported reset is the whole demo reset (§ 11), which clears Scout tables and reseeds
shipments. Do not delete database rows by hand for the demo.

---

## 7. Private Assistant and Ollama

| Symptom | Likely cause | Check and fix |
| --- | --- | --- |
| `Mode: fallback` | Ollama not running, model missing, or model error | Start Ollama; `ollama list`; set `OLLAMA_MODEL` to an installed model. The fallback is labelled and supported. |
| `Mode: deterministic` with `--no-llm` | You asked for no model | Expected. Use this path when the laptop cannot run a model. |
| “model not installed” | `OLLAMA_MODEL` names a model that is absent | `ollama pull <model>` in advance, or choose an installed model. Do not start a large download during a demo. |
| Ollama connection refused | Daemon not running or wrong URL | `ollama serve`; `Invoke-RestMethod http://127.0.0.1:11434/api/tags`; `OLLAMA_BASE_URL` must be loopback. |
| Remote URL rejected | Config points at a cloud/LAN Ollama | Expected safety behavior. Do not weaken it; use a local model or `--no-llm`. |
| Non-loopback bind rejected | `PRIVATE_ASSISTANT_HOST` is not loopback | Expected. The UI is loopback-only; do not expose port 8765 to the LAN. |
| UI port 8765 in use | Another process | Find the owner (§ 2) or set `PRIVATE_ASSISTANT_PORT`; do not expose it publicly. |
| Answer has no citations | Question has no matching local material | The assistant should say it could not find an answer and not call the model. Rephrase using fixture terms; do not invent a source. |
| A number looks wrong | Model prose vs. computed total | Trust the Python-computed figures and citations; an ungrounded draft should be discarded. Inspect the ledger/CSV source. |
| Source directory contains real documents | Unsafe setup | Stop. Use only the synthetic fixtures; move real documents out of `PRIVATE_DATA_DIR` and check backups/sync. |
| Browser UI blank | Static asset/CSP issue | Check `private_assistant/tests/test_server.py`; use the CLI while diagnosing. Do not disable CSP to “make it work”. |

**Healthy assistant check:**

```powershell
.\private_assistant\.venv\Scripts\python.exe -m private_assistant status
.\private_assistant\.venv\Scripts\python.exe -m private_assistant ask `
  "What are our total expenses and net result?" --no-llm
```

The deterministic answer is the control. A model is optional.

---

## 8. CI and GitHub

| Symptom | Likely cause | Check and fix |
| --- | --- | --- |
| Workflow never runs | Project is nested inside a larger repository | A workflow only runs for its own repository root. Publish the project as its own repository or run the local gates. |
| Actions disabled | Repository settings | A human with authorization enables Actions; an agent must not change remote settings silently. |
| CI is queued for a long time | Runner capacity or outage | Do not wait during a demo; show the workflow and local results, and say the remote run is unverified. |
| `ci-complete` fails although jobs pass | A job was skipped/cancelled or the gate logic sees a non-success | Read the `toJSON(needs)` output; do not remove the gate to make it green. |
| `npm ci` fails | Lockfile out of sync | Run `npm install` locally, commit the updated lockfile, and let CI use `npm ci` again. |
| Python cache/install fails | Requirements or cache key issue | Check `backend/requirements.txt` and the workflow's cache settings; reproduce locally with the same Python version. |
| A deploy step appears in CI | This would violate the design | Remove it. CI is verification only; deployment is separate and human-approved. |

**Local equivalent (reliable):**

```powershell
scripts\lint.ps1
scripts\test.ps1
```

A local pass is not a remote CI pass. Say which one you actually ran.

---

## 9. AWS (optional)

| Symptom | Likely cause | Check and fix |
| --- | --- | --- |
| `aws` not found | AWS CLI not installed/on `PATH` | Install AWS CLI v2 or skip the optional AWS step. Do not install random binaries. |
| `Unable to locate credentials` | No profile/SSO session | Use an existing named profile or `aws sso login`; never create long-lived keys for a demo. |
| Wrong account | Profile points at the wrong account | `aws sts get-caller-identity`; stop if it is not the dedicated demo account. |
| Stack or service not found | Commands use a different region than the deployment | Pass the same `--region` consistently and confirm with `aws cloudformation describe-stacks --stack-name <name> --region $region`; do not create a duplicate stack in another region. |
| `docker` not found | Docker absent | Build in an approved CI image job or another machine; do not claim the image was built. |
| `cfn-lint` not found | Optional validator absent | YAML parse is not AWS validation; say the template is unvalidated against AWS. |
| Immutable tag rejected | Reusing an ECR tag | Use a new git commit/date tag; do not make the repository mutable. |
| Health check fails | App not ready, wrong port/path, or missing fixtures in the image | Check `/api/health/ready` locally and the App Runner logs; ensure the image copies the required fixtures. |
| Data disappears after restart | Ephemeral SQLite on `/tmp` | Expected and documented. Do not present it as durable; use RDS only if separately approved and implemented. |
| Cost surprise | Service left running | Delete the App Runner service and ECR repository after the demo; check budgets/billing. |
| Someone pastes an access key | Secret exposure | Stop, revoke the key, do not repeat it in chat/logs. Use SSO/short-lived credentials. |

**Never** run `cloudformation deploy`, `delete-stack`, `ecr delete-repository --force` or
any state-changing AWS command without explicit human approval of the exact account,
region, stack names, image tag, cost and teardown plan.

---

## 10. Privacy and safety incidents

| Situation | Immediate action |
| --- | --- |
| Real customer/contract data appears in fixtures | Stop the demo. Remove it from the working tree and any commit; do not upload it. Replace with synthetic data only. |
| A real email address or carrier domain appears | Stop. Replace with `.test` fixtures; Scout must never contact it. |
| The assistant is pointed at a cloud-synced or real directory | Stop. Move the directory local, clear the env override, and re-check `PRIVATE_DATA_DIR`. |
| A real email is about to be sent | Stop. The product must only write to the mock sent folder. |
| A partner is auto-approved | Stop. Approval must be a human decision; inspect the server-side gate. |
| A secret is printed or committed | Revoke/rotate it, remove it from history with the appropriate process, and do not repeat it. |
| A guardrail is disabled “to make the demo pass” | Revert. Deterministic fallbacks are allowed; weakening privacy/approval/scraping guards is not. |

If in doubt, stop honestly and show the documented limitation. A failed demo is
recoverable; a fake success or a privacy breach is not.

---

## 11. Destructive reset

`scripts\reset-demo.ps1` prints its plan and exits **1** unless `-Yes` is passed.

```powershell
scripts\reset-demo.ps1          # plan only, no changes
scripts\reset-demo.ps1 -Yes     # only after explicit human approval
```

Before approval, confirm:

- the **exact** `DATABASE_URL` and database file;
- that it is the disposable demo database, not a real or shared one;
- that losing shipments, assignments, audit events and Scout campaigns is acceptable;
- that the mock inbox, mock sent folder and `private_assistant/data/` are not being
  touched by the reset.

After the reset, restart the backend (it may hold the old SQLite handle) and verify:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health | ConvertTo-Json -Depth 5
```

Expected: 4 carriers, 4 offers, 8 shipments, 3 assignments, 3 audit events, 0 Scout
campaigns/leads.

If the reset still refuses, you did not pass `-Yes` or the environment guard rejected it.
Do not edit `seed.py` to bypass `APP_ENV`.

---

## 12. When nothing works

1. Stop changing multiple things at once.
2. Capture the exact command and the first error line.
3. Check the layer below: process → port → health → database → fixtures → client.
4. Switch to a documented fallback: API instead of phone, `--no-llm` instead of Ollama,
   local gates instead of remote CI, skip AWS.
5. Say what is unverified. Do not present a recording, mock or test double as a live
   success.
6. After the session, record the failure and the fallback used so future runs can fix
   it.
