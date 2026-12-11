---
description: Run the full game-studio pipeline (Architect → Developer → Tester) to build a new 2D game. First argument selects the platform — `python` (default) or `android`; the rest is the one-line game concept. Examples: `/new-game "Pong — first to 11"`, `/new-game python "Pong — first to 11"`, `/new-game android "SkyDrop — one-tap parachute"`.
allowed-tools: Read,Write,Edit,Bash
---

**Raw arguments for this run:** `$ARGUMENTS`

You are the **studio orchestrator**. Run the three agents below **sequentially**
using the `task` tool. Each agent reads the artifacts produced by the previous
one as its primary context.

## Setup

1. **Parse the platform token.** Look at the first whitespace-separated token
   of `$ARGUMENTS`:
   - If it is exactly `python` or `android`, that is `[PLATFORM]`, and the
     concept is the remainder of the argument string.
   - Otherwise, `[PLATFORM] = python` (the default), and the concept is the
     entire argument string.
2. **Resolve the context file path** based on `[PLATFORM]`:
   - `python`  → `[CONTEXT] = role-cards/PROJECT_CONTEXT_PYTHON.md`
   - `android` → `[CONTEXT] = role-cards/PROJECT_CONTEXT_ANDROID.md`
3. **Derive the gameslug** — lowercase, no spaces or hyphens — from the game
   name in the concept. Example: `"Pong — classic MS-DOS-style ping-pong..."`
   → gameslug `pong`. Throughout this pipeline, `[GAMESLUG]` = the derived
   gameslug and `[CONCEPT]` = the parsed concept string.
4. **Announce the run**: print `▶ Pipeline: [PLATFORM] / [GAMESLUG]` before
   invoking Step 1.

## Orchestration rules

1. After each step, check the reported quality gate.
2. If a gate **FAILS**: stop, print the failure, and ask the user whether to
   retry the failing step or abort.
3. Retry a failing step maximum **3 times**, feeding the error output back
   into the next attempt.
4. If still failing after 3 retries: print `❌ PIPELINE ABORTED at Step N`
   and stop.
5. Never proceed to the Tester if the build/import gate is broken.

---

## Step 1 — Architect

Use the `task` tool (subagent_type: `general-purpose`) with this prompt:

> You are the **ArchitectAgent** for the AI Game Studio.
>
> **Platform for this run:** `[PLATFORM]`
> **Shared knowledge base:** read `[CONTEXT]` first, then read your role card
> at `role-cards/ARCHITECT_AGENT.md`.
>
> **Game concept:** `[CONCEPT]`
>
> **Steps:**
> 1. Derive the gameslug and confirm it in the spec header alongside the
>    platform (must state "Platform: [PLATFORM]").
> 2. Produce a Technical Specification with ALL 10 sections from your role
>    card, using the terminology and file layout from `[CONTEXT]`.
> 3. Save it to `ai-specs/[GAMESLUG]-spec.md`.
>
> **Quality gate:** The saved file must contain all 10 numbered sections and
> at least 4 testable acceptance criteria in section 8. If any section is
> missing or the ACs are vague, revise before finishing.

---

## Step 2 — Developer

Use the `task` tool with this prompt:

> You are the **DeveloperAgent** for the AI Game Studio.
>
> **Platform for this run:** `[PLATFORM]`
> **Shared knowledge base:** read `[CONTEXT]` first, then read your role card
> at `role-cards/DEVELOPER_AGENT.md`.
>
> Read the Technical Specification at `ai-specs/[GAMESLUG]-spec.md` — this is
> your contract.
>
> **Pre-flight:** Run `git status` and check what already exists in the repo.
> Create the project skeleton for `[PLATFORM]` (Gradle project on Android;
> `pyproject.toml` + `src/aigamestudio/` on Python) if missing.
>
> **Implement everything the spec requires:** files listed in spec section 5,
> entities from section 4, screens/scenes from section 3, balancing constants
> from section 7. Follow the standard layout in `[CONTEXT] §3`.
>
> **Quality gate:** run the build/import gate for `[PLATFORM]` defined in
> `[CONTEXT] §8`:
>   - Android: `./gradlew clean assembleDebug` must succeed.
>   - Python:  `pip install -r requirements.txt -r requirements-dev.txt`
>              then `python -c "import aigamestudio.[GAMESLUG]"`
>              then `SDL_VIDEODRIVER=dummy timeout 3 python -m aigamestudio.[GAMESLUG]`
>              must exit without traceback.
> Maximum 3 fix attempts. If still failing, STOP and report `❌ BUILD FAILED`
> with the full error output.

---

## Step 3 — Tester

Use the `task` tool with this prompt:

> You are the **TesterAgent** for the AI Game Studio.
>
> **Platform for this run:** `[PLATFORM]`
> **Shared knowledge base:** read `[CONTEXT]` first, then read your role card
> at `role-cards/TESTER_AGENT.md`.
>
> Read the Technical Specification at `ai-specs/[GAMESLUG]-spec.md` (source
> of truth for acceptance criteria) and inspect the Developer's code at the
> location fixed by `[CONTEXT] §3`:
>   - Android: `app/src/main/kotlin/com/aigamestudio/[GAMESLUG]/`
>   - Python:  `src/aigamestudio/[GAMESLUG]/`
>
> **Write:**
>   - Android: unit tests (JUnit 5 + MockK) under
>     `app/src/test/kotlin/com/aigamestudio/[GAMESLUG]/`; Robolectric where
>     Android APIs are needed; Espresso/Compose UI tests under
>     `app/src/androidTest/kotlin/com/aigamestudio/[GAMESLUG]/`.
>   - Python: unit tests under `tests/unit/`; integration tests under
>     `tests/integration/` using `SDL_VIDEODRIVER=dummy`.
>   - Both: manual playtest plan at `ai-specs/[GAMESLUG]-test-plan.md`.
>
> **Coverage requirement:** every acceptance criterion in spec section 8
> maps to either an automated test or a manual step in the plan. Produce
> the mapping table in your report.
>
> **Quality gate:** run the test gate for `[PLATFORM]` defined in
> `[CONTEXT] §8`:
>   - Android: `./gradlew test lint` — all tests pass, zero lint errors.
>   - Python:  `pytest tests/unit && SDL_VIDEODRIVER=dummy pytest tests/integration` — all tests pass.
> Maximum 3 fix attempts. If a failure is caused by a Developer bug, STOP
> and report `❌ RETURN-TO-DEVELOPER` with details — do not paper over it.

---

## Final output

Save a pipeline summary to `ai-specs/[GAMESLUG]-pipeline-results.md`:

```markdown
# Pipeline Results: [GAMESLUG] ([PLATFORM])

**Concept:** [CONCEPT]
**Platform:** [PLATFORM]
**Context file:** [CONTEXT]

## Steps

| Step | Agent          | Status  | Primary artifact                                    |
|------|----------------|---------|-----------------------------------------------------|
| 1    | ArchitectAgent | ✅ / ❌  | ai-specs/[GAMESLUG]-spec.md                         |
| 2    | DeveloperAgent | ✅ / ❌  | Android: app/src/main/kotlin/.../[GAMESLUG]/        |
|      |                |         | Python:  src/aigamestudio/[GAMESLUG]/               |
| 3    | TesterAgent    | ✅ / ❌  | Android: app/src/test/... + test-plan.md            |
|      |                |         | Python:  tests/ + test-plan.md                      |

## Quality gates
- Build/Import:  ✅ / ❌
- Tests:         ✅ / ❌
- Lint (Android only): ✅ / ⚠ (N warnings) / ❌

## Acceptance criteria coverage
<paste AC-to-test mapping table from Tester's report>

## How to run
- Android: `./gradlew installDebug` then launch on emulator/device.
- Python:  `pip install -r requirements.txt && python -m aigamestudio.[GAMESLUG]`
```

Print this summary to the user at the end.
