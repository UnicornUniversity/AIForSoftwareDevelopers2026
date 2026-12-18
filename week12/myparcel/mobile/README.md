# MyParcel Owner App — Android

A genuine Expo + React Native + TypeScript Android app for the MyParcel owner. It is
**not a PWA** and does not reuse the web portal. All data comes from the FastAPI backend.

> **SYNTHETIC TRAINING DATA — NOT A REAL COMPANY.** Shipments, carriers, contacts and
> prices are fictional. No real freight is booked and no real carrier is contacted.

## Screens

| Screen | What it does |
| --- | --- |
| Demo login | Editable backend API URL + demo owner access code; stores only the URL and demo token |
| Dashboard | Pending requests, in-progress, completed and Partner Scout KPI counts; fixed demo date |
| Shipments | Status filters (All, Requested, Matched, Assigned, In transit, Delivered, Cancelled), pull-to-refresh, assignment summary |
| Shipment detail | Owner-only details, carrier offers with rank/rate/reasons, confirmation-gated assignment, allowed status updates |
| Partner Scout | Create/run the demo campaign, ranked leads with evidence and score breakdown, Dutch draft + English translation, confirmation-gated simulated send, mock thread, extracted terms and human approve/reject decisions |

Loading, error, empty and offline states are handled explicitly. After a network failure
the screen names the address it tried and how to fix it (emulator alias or LAN address)
and offers retry.

## Prerequisites

- Node.js **20+** (verified with Node 26.5.0 / npm 11.17.0).
- Expo SDK **58** tooling (installed by `npm install`).
- The backend running and seeded.
- **Primary scenario:** Android Studio with the Android SDK, the `emulator` package and
  an AVD (virtual smartphone). Verified on an **Android 17 / API 37** x86_64 AVD
  (`Medium_Phone_API_37.0`, 1080×2400, 2 GB RAM) with hardware acceleration (WHPX).
- Optional alternatives: a physical phone with the **Expo Go** app, or a built APK.

## Run in the Android Studio emulator (primary scenario)

This is the intended demo scenario: everything runs on the laptop, the virtual phone
reaches the backend through the emulator's built-in host alias, and no Wi-Fi, LAN IP,
firewall rule or second device is involved.

From the project root:

```powershell
# 1. Backend (seeded, listening on all interfaces — scripts\dev.ps1 does the same)
cd backend
.venv\Scripts\python.exe seed.py --reset
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Start the virtual smartphone — either open **Device Manager** in Android Studio and press
Play on the AVD, or from PowerShell:

```powershell
& "$env:LOCALAPPDATA\Android\Sdk\emulator\emulator.exe" -avd Medium_Phone_API_37.0
```

Then start the app:

```powershell
# 2. App
cd ..\mobile
npm install
npx expo start --android
```

`npx expo start --android` starts Metro, downloads **Expo Go** into the emulator the first
time (needs internet once) and opens `exp://<laptop>:8081` there. On later runs,
`npx expo start` followed by pressing `a` (or `npm run android`) reopens the running
emulator. The backend and the emulator can be started in any order, but the app needs
the backend when you sign in.

### First launch: allow nearby devices

The first time Expo Go opens a project on Android 17+, it asks:

> Allow Expo Go to find, connect to, and determine the relative position of nearby
> devices?

Tap **Allow**. Without this permission, the app's request to `http://10.0.2.2:8000/api`
hangs until the client's 15 s timeout and the login screen shows “did not respond in
time”. Granting it once makes the default URL work immediately.

### Sign in

On the login screen:

- **Backend API URL**: `http://10.0.2.2:8000/api` (the default — leave it as is).
- **Demo owner access code**: `demo-owner` (pre-filled default; configured on the
  backend as `OWNER_ACCESS_CODE`).

`10.0.2.2` is the Android emulator's special alias for the laptop's loopback interface,
so the emulator reaches Uvicorn on the laptop without knowing the laptop's LAN IP. Do
not replace it with `localhost`/`127.0.0.1`: inside the emulator those mean the virtual
phone itself. To change the default, copy `mobile/.env.example` to `mobile/.env` and set
`EXPO_PUBLIC_API_URL`. Expo reads env files from `mobile/`, not from the monorepo root.
The login field is the quickest correction; the value is not a secret and is embedded in
the JS bundle.

### Emulator troubleshooting

- **Emulator stays `offline` in `adb devices` for more than ~2 minutes.** A stale Quick
  Boot snapshot can hang the boot. Close the emulator window and relaunch with
  `-no-snapshot-load` (cold boot reached `sys.boot_completed=1` in about 30 s on the
  verified machine):

  ```powershell
  & "$env:LOCALAPPDATA\Android\Sdk\emulator\emulator.exe" -avd Medium_Phone_API_37.0 -no-snapshot-load
  ```
- **“did not respond in time” on the login screen.** Check that Expo Go was granted the
  nearby-devices permission above (emulator Settings → Apps → Expo Go → Permissions), and
  that the backend answers on the laptop: `Invoke-RestMethod http://127.0.0.1:8000/api/health`.
- **Fallback without `10.0.2.2`.** With the emulator running, `adb reverse tcp:8000 tcp:8000`
  forwards the emulator's `127.0.0.1:8000` to the laptop's port 8000; enter
  `http://127.0.0.1:8000/api` on the login screen. This was verified as an alternative
  during the 2026-12-17 emulator check.
- **`ANDROID_HOME` is not set** on the machine: the SDK is at
  `%LOCALAPPDATA%\Android\Sdk` and `adb` is at
  `%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`. The CLI commands above pass full
  paths, so no environment variable is required for the Expo Go path.

### What the emulator run was verified with (2026-12-17)

- AVD `Medium_Phone_API_37.0` (Android 17, API 37, x86_64) on Windows 11 with WHPX.
- Backend listening on `0.0.0.0:8000`, seeded database (`/api/health` reported `ok`).
- Expo SDK 58.0.23 / React Native 0.88.1, JS bundle 744 modules.
- Expo Go installed into the AVD by `npx expo start --android`; sign-in with the default
  `http://10.0.2.2:8000/api` and `demo-owner` succeeded and the Dashboard loaded live
  counts from the backend.
- The `adb reverse` fallback with `http://127.0.0.1:8000/api` also signed in.
- Not exercised on the emulator during that check: the assignment/status and Partner
  Scout flows through the UI (covered by unit tests and the owner API flow), and the
  Android back button. A built APK on the emulator is also unverified.

## Alternative — physical phone

The same app runs on a real Android phone with Expo Go or a built APK. The phone's
`localhost` is the phone itself — **not** the laptop — so the login URL must be the
laptop's LAN address.

```powershell
# 1. Backend — must listen on all interfaces so the phone can reach it
cd backend
.venv\Scripts\python.exe seed.py --reset
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 2. Find the laptop's LAN IPv4 address (Wi-Fi adapter)
ipconfig

# 3. App
cd ..\mobile
npm install
npx expo start
```

Scan the QR code with Expo Go while both devices are on the same Wi-Fi network. On the
login screen enter:

```
http://<LAPTOP-LAN-IP>:8000/api
```

For example `http://192.168.1.20:8000/api`.

### Preconditions on a physical phone

Common failures:

1. Phone and laptop are on different networks or the Wi-Fi has client isolation.
2. The backend is bound to `127.0.0.1` instead of `0.0.0.0`.
3. Windows Firewall blocks inbound TCP 8000. Allow it for the **private** network
   profile only.
4. A VPN on either device routes LAN traffic elsewhere.
5. Expo Go was denied the nearby-devices/local-network permission (Android 13+); the
   app then times out instead of connecting.

Verify from the phone's browser first:

```
http://<LAPTOP-LAN-IP>:8000/api/health
```

If that fails, the app will fail too. Use the laptop browser at the same URL to confirm
the backend itself is healthy.

### Tunnel and deployed alternatives

- Metro can be tunnelled with `npx expo start --tunnel` if the laptop and phone cannot
  reach each other for the JS bundle. This does **not** tunnel the FastAPI backend.
- To expose the backend beyond the LAN, use a temporary HTTPS tunnel (for example
  `cloudflared tunnel --url http://localhost:8000` or `ngrok http 8000`) and enter its
  `/api` URL in the app. **Caveat:** a public tunnel exposes the demo API to anyone with
  the URL. The bearer token is a shared demo value and the backend has demo-only auth.
  Never put real data or credentials behind this setup; stop the tunnel after the demo.
- A deployed backend must be HTTPS, must include the app's origin where relevant in
  `CORS_ORIGINS`, and must still be treated as a synthetic demo.

### Cleartext HTTP

`app.json` enables `usesCleartextTraffic` through `expo-build-properties` so a built APK
can reach the laptop over plain HTTP. That is a deliberate **demo-only** weakening.
Remove it for any non-demo deployment and use HTTPS. Expo Go in the emulator already
permits cleartext development traffic.

## Build an APK

Neither path below is claimed as run: the development machine had no Expo/EAS login, and
the Android 17 emulator run used Expo Go rather than an APK. The JavaScript bundle was
produced successfully with `npx expo export --platform android`.

### Option A — EAS cloud build (recommended for a demo APK)

Requires a free Expo account and network access. EAS uploads the project source to
Expo's build service; the project contains only synthetic data, and no secrets belong in
it.

```powershell
cd mobile
npx eas-cli login
npx eas-cli build -p android --profile preview
```

The `preview` profile in `eas.json` produces an installable `.apk`. Download the artifact
from the printed build URL, then install it on the emulator or a phone:

```powershell
& "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" install -r <file>.apk
```

### Option B — local Android build

Requires Android Studio or the Android command-line tools, `ANDROID_HOME`, platform
tools (`adb`) and a JDK supported by the generated Gradle project (JDK 17+).

```powershell
cd mobile
npx expo prebuild --platform android
cd android
.\gradlew.bat assembleDebug
```

The debug APK is written to
`android/app/build/outputs/apk/debug/app-debug.apk`. Install it with:

```powershell
adb install -r android\app\build\outputs\apk\debug\app-debug.apk
```

A **release** APK needs a signing keystore. EAS manages signing automatically; a local
release build requires configuring `android/gradle.properties`/`build.gradle` with your
own keystore. Do not commit keystores or passwords.

## Verification checklist

Run this on the emulator (primary) or the physical phone; record real results.

**Emulator — verified 2026-12-17 unless noted**

- [x] Backend healthy: `/api/health` returns `status: ok`.
- [x] `npx expo start --android` installs Expo Go into the AVD and opens the project.
- [x] Login screen opens with the API URL defaulted to `http://10.0.2.2:8000/api`.
- [x] Nearby-devices permission allowed; sign-in succeeds with `demo-owner`.
- [ ] Wrong code shows an inline error and does not enter the app (unit-tested only;
      not clicked on the emulator).
- [x] Dashboard loads live counts from the backend (observed **6 pending, 2 in progress,
      1 completed, 0 partner leads** on a database that had one extra portal shipment;
      a freshly seeded base database shows 5 pending).
- [ ] Tapping "Pending requests" opens Shipments filtered to Requested.
- [ ] Filter "In transit" shows `S-1006`; "Delivered" shows `S-1008`.
- [ ] Pull-to-refresh completes without leaving a spinner stuck.
- [ ] Open `S-1002` (Assigned): carrier name and assignment status are shown.
- [ ] Open `S-1001` (Prague → Amsterdam): offers section explains that no capacity
      matches (empty state, not a crash).
- [ ] Create a new Prague → Rotterdam shipment in the web portal with pickup
      `2026-11-25` and volume **40 m³**, then open it in the app.
- [ ] Two offers appear (O-2001 and O-2003, ranked) with capacity, rate and reasons.
- [ ] Assigning shows a confirmation dialog naming the carrier and rate.
- [ ] Confirming changes the badge to Assigned and shows the carrier.
- [ ] "Mark as In transit" then "Mark as Delivered" work with confirmation; Delivered is
      terminal and offers no further actions.
- [ ] Cancelling another shipment asks for confirmation and shows Cancelled.
- [ ] Sign out removes the stored session; reopening shows login.
- [ ] Kill and reopen the app: the demo session resumes (URL + token stored).
- [ ] Stop the backend and pull-to-refresh: an error state appears with retry and the
      address explanation. Restart the backend; retry succeeds.
- [ ] Scout tab shows the empty-state explanation on the base seed (no leads).
- [ ] "Create demo campaign" then "Run local corpus scan" returns seven ranked leads; Van
      Dijk is top and every card shows evidence.
- [ ] Generate a draft: both languages are visible and labelled simulated/not sent.
- [ ] "Approve simulated send" asks for confirmation, then the mock thread shows the
      outbound message. Nothing appears in a real mailbox.
- [ ] "Load simulated reply" classifies the reply and shows extracted terms; approve or
      reject the partner with a second confirmation.
- [ ] Small-screen layout: all tabs reachable, no horizontal scrolling, text readable.

**Physical phone — not yet verified**

- [ ] Phone and laptop are on the same Wi-Fi (no client isolation, no conflicting VPN).
- [ ] Backend started with `--host 0.0.0.0`; `http://127.0.0.1:8000/api/health` works on
      the laptop. Use the IPv4 loopback explicitly; on Windows `localhost` may resolve to
      `::1` while Uvicorn listens on IPv4.
- [ ] Windows Firewall allows inbound TCP 8000 on the private profile.
- [ ] Phone browser opens `http://<LAPTOP-LAN-IP>:8000/api/health`.
- [ ] Expo Go (or a built APK) signs in with `http://<LAPTOP-LAN-IP>:8000/api`.
- [ ] The rest of the emulator checklist above passes on the phone.

## Checks run

```powershell
cd mobile
npm run typecheck      # tsc --noEmit, strict
npm test               # Vitest, 29 tests
npx expo export --platform android --output-dir dist
npx expo-doctor        # 20/20 checks passed
```

Results:

- TypeScript check passed.
- **29 tests passed** — URL normalization/validation, login and bearer headers, API error
  mapping, assignment and status payloads, Scout approval and reply payloads, filters,
  and formatting.
- Android JS bundle exported successfully (645 modules, Hermes bytecode); re-exported
  after the Scout screen changes.
- Expo Doctor reported 20/20 checks passed.
- **Verified 2026-12-17 on the Android Studio emulator:** Expo Go launch, nearby-devices
  permission, sign-in via `http://10.0.2.2:8000/api`, live Dashboard load; plus the
  `adb reverse` / `127.0.0.1` fallback.
- **Not verified:** APK build, APK install, physical-phone rendering, live backend calls
  from a phone, EAS build, the remaining emulator checklist items above, and Ollama (not
  used by this app).

## Architecture

```
App.tsx                     session bootstrap, tabs, Android back handling
src/api/client.ts           API client, errors, URL normalization
src/api/types.ts            TypeScript mirrors of the backend response schemas
src/storage.ts              AsyncStorage: demo API URL + token only
src/lib/status.ts           status labels, filters, allowed UI actions
src/lib/format.ts           deterministic date/number formatting
src/screens/                login, dashboard, list, detail, Scout
src/components/             buttons, badges, KPI cards, state views
```

Business logic stays in the backend; the app only presents data and invokes documented
endpoints. The API types are maintained by hand against `backend/app/schemas.py`; there
is no code generator in this project yet. Keep both sides in sync when the contract
changes.

## Known limitations

- Demo bearer-token authentication only — not production authentication.
- AsyncStorage is unencrypted. It holds only a synthetic demo token and the API URL; do
  not extend it to personal data without moving to secure storage.
- No push notifications, background refresh, offline cache or live tracking.
- Status actions exposed in the UI are a deliberate subset of the backend state machine:
  assignment is its own action, so Requested/Matched only offer cancellation.
- Partner Scout is a local simulation only. The app never sends email or contacts a
  carrier; the mock sent folder lives on the backend filesystem.
- The emulator run used Expo Go, not a built APK. The APK build/install path and a
  physical phone remain unverified; the expanded Scout UI has only been unit-tested and
  type-checked.
