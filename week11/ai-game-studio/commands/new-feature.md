---
description: Add a feature to an existing game in the studio. Runs Architect (delta spec) → Developer (patch) → Tester (new tests). Auto-detects the target game's platform from the repo layout (Gradle → Android, `src/aigamestudio/` → Python). Usage: /new-feature "Add coin pickups with a HUD counter"
allowed-tools: Read,Write,Edit,Bash
---

**Feature request for this run:** `$ARGUMENTS`

Use this for adding a feature to an already-implemented game — smaller scope
than `/new-game`, but the same three roles apply.

## Setup

1. **Detect the target game and its platform** by scanning the repo:
   - If `src/aigamestudio/<slug>/__main__.py` exists → `[PLATFORM] = python`,
     `[GAMESLUG] = <slug>`.
   - Else if `app/src/main/kotlin/com/aigamestudio/<slug>/` exists →
     `[PLATFORM] = android`, `[GAMESLUG] = <slug>`.
   - If more than one candidate is found under either layout, ask the user
     which one to target.
2. **Resolve the context file path** based on `[PLATFORM]`:
   - `python`  → `[CONTEXT] = role-cards/PROJECT_CONTEXT_PYTHON.md`
   - `android` → `[CONTEXT] = role-cards/PROJECT_CONTEXT_ANDROID.md`
3. Assign a short **feature slug** derived from `$ARGUMENTS`
   (e.g. `"Add coin pickups..."` → `coin-pickups`). Call it `[FEATURE_SLUG]`.
4. **Announce**: print `▶ Feature: [FEATURE_SLUG] on [PLATFORM]/[GAMESLUG]`.

## Orchestration rules

Same as `/new-game`: stop on gate failure, max 3 retries, never hand a broken
build to the next agent.

---

## Step 1 — Architect (delta spec)

Use the `task` tool with this prompt:

> You are the **ArchitectAgent** for the AI Game Studio.
>
> **Platform for this run:** `[PLATFORM]`
> **Shared knowledge base:** read `[CONTEXT]` first, then read your role card
> at `role-cards/ARCHITECT_AGENT.md`.
>
> **Feature request:** `$ARGUMENTS`
> **Target game:** `[GAMESLUG]` (existing on `[PLATFORM]`).
>
> **Steps:**
> 1. Read the original spec at `ai-specs/[GAMESLUG]-spec.md` if present, and
>    scan the existing code to understand the current gameplay loop.
> 2. Produce a **delta specification** (not a full re-spec). Include only the
>    sections that change:
>    - **1. Feature summary** (1 paragraph, states the target platform)
>    - **2. Gameplay impact** — how it changes the core loop
>    - **3. New / changed entities** (with fields, spawn, update, collisions)
>    - **4. New / changed files** (mapped to the layout in `[CONTEXT] §3`)
>    - **5. New balancing constants**
>    - **6. Acceptance criteria** — 3+ testable statements
>    - **7. Non-goals** — what this feature does NOT do
> 3. Save to `ai-specs/[GAMESLUG]-[FEATURE_SLUG]-spec.md`.
>
> **Quality gate:** the delta spec must reference specific existing files it
> touches. If the feature is too large for a delta spec (>5 new files), STOP
> and recommend `/new-game` instead.

---

## Step 2 — Developer (patch)

Use the `task` tool with this prompt:

> You are the **DeveloperAgent** for the AI Game Studio.
>
> **Platform for this run:** `[PLATFORM]`
> **Shared knowledge base:** read `[CONTEXT]` first, then read your role card
> at `role-cards/DEVELOPER_AGENT.md`.
>
> Read the delta spec at `ai-specs/[GAMESLUG]-[FEATURE_SLUG]-spec.md`.
>
> **Pre-flight:** confirm the existing code builds cleanly before you change
> anything — run the build/import gate for `[PLATFORM]` from `[CONTEXT] §8`.
>
> **Implement only what the delta spec requires.** Do not refactor unrelated
> code. Do not rename existing symbols unless the spec asks for it. Add new
> balancing constants to the existing constants file
> (`Balancing.kt` on Android; `balancing.py` on Python).
>
> **Quality gate:** re-run the same build/import gate. Must succeed with zero
> errors. Maximum 3 fix attempts. If still failing, STOP and report
> `❌ BUILD FAILED` with full error output.

---

## Step 3 — Tester (new tests)

Use the `task` tool with this prompt:

> You are the **TesterAgent** for the AI Game Studio.
>
> **Platform for this run:** `[PLATFORM]`
> **Shared knowledge base:** read `[CONTEXT]` first, then read your role card
> at `role-cards/TESTER_AGENT.md`.
>
> Read the delta spec at `ai-specs/[GAMESLUG]-[FEATURE_SLUG]-spec.md` and
> inspect the code changes with `git diff`.
>
> **Write tests for the new feature only.** Do not rewrite existing tests
> unless a change to shared code broke them.
>
> - Unit tests for new entities and state changes.
> - Android-only: Robolectric tests if the feature touches persistence or
>   `Context`.
> - Integration/UI tests only if the feature adds a new screen/scene or a
>   new UI element on an existing one.
> - Append feature-specific manual cases to
>   `ai-specs/[GAMESLUG]-test-plan.md` (or create it if missing).
>
> **Coverage requirement:** every AC in the delta spec section 6 must map to
> a test or a manual step.
>
> **Quality gate:** run the test gate for `[PLATFORM]` from `[CONTEXT] §8`.
> All tests pass (both new and pre-existing). Android: zero lint errors.
> Max 3 fix attempts. If a pre-existing test now fails because of the
> feature change, that is a regression — STOP and report `❌ REGRESSION`
> with the failing test name.

---

## Final output

Print a compact summary to the user:

```
Feature: [FEATURE_SLUG] in game [GAMESLUG] ([PLATFORM])

Files changed:
  - <list from git diff --stat>

Build/Import: ✅ / ❌
Tests: ✅ (added N) / ❌
Lint:  ✅ / ⚠ / ❌   (Android only)

Delta spec: ai-specs/[GAMESLUG]-[FEATURE_SLUG]-spec.md
```
