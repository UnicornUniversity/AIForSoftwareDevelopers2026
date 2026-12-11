---
description: Add a feature to an existing AI Game Studio game (Architect delta spec → Developer patch → Tester). Platform is auto-detected from the repo layout. Usage: /new-feature "Add coin pickups with a HUD counter"
argument-hint: "<feature request>"
allowed-tools: Read,Write,Edit,Bash,Task,Glob
---

**Studio root:** `week11/ai-game-studio/` — the working root for this run. The role cards, the `ai-specs/` outputs, and the generated game projects all live under it.

**Feature request for this run:** `$ARGUMENTS`

This file is only a registered entry point. Read `week11/ai-game-studio/commands/new-feature.md` and execute it as the producer for this run, with these resolutions:

1. Wherever it refers to `$ARGUMENTS`, use the feature request above.
2. Scan for the target game under the studio root only — `week11/ai-game-studio/src/aigamestudio/<slug>/__main__.py` (Python) or `week11/ai-game-studio/app/src/main/kotlin/com/aigamestudio/<slug>/` (Android).
3. Resolve every other relative path in it from the studio root — e.g. `[CONTEXT]` becomes `week11/ai-game-studio/role-cards/PROJECT_CONTEXT_PYTHON.md` (or `..._ANDROID.md`).
4. `cd week11/ai-game-studio` before every Bash gate, build, and test command, and before `git diff`.
5. When composing each step's Task prompt, state the studio root and pass fully studio-relative paths — a subagent starts with no context beyond that prompt.
6. Where it says to use the `task` tool, use the `Task` tool. Prefer the registered agents `architect-agent`, `developer-agent`, `tester-agent` if they exist; otherwise use `general-purpose` as the file says.
