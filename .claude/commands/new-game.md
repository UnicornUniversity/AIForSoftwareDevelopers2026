---
description: Run the AI Game Studio pipeline (Architect → Developer → Tester) to build a new 2D game. First argument selects the platform — `python` (default) or `android`; the rest is the game concept.
argument-hint: "[python|android] <game concept>"
allowed-tools: Read,Write,Edit,Bash,Task,Glob
---

**Studio root:** `week11/ai-game-studio/` — the working root for this run. The role cards, the `ai-specs/` outputs, and the generated game project all live under it.

**Raw arguments for this run:** `$ARGUMENTS`

This file is only a registered entry point. Read `week11/ai-game-studio/commands/new-game.md` and execute it as the producer for this run, with these resolutions:

1. Wherever it refers to `$ARGUMENTS`, use the raw arguments above, parsed exactly as its **Setup** section describes.
2. Resolve every relative path in it from the studio root, not the repo root — e.g. `[CONTEXT]` becomes `week11/ai-game-studio/role-cards/PROJECT_CONTEXT_PYTHON.md` (or `..._ANDROID.md`).
3. `cd week11/ai-game-studio` before every Bash gate, build, and test command.
4. When composing each step's Task prompt, state the studio root and pass fully studio-relative paths — a subagent starts with no context beyond that prompt.
5. Where it says to use the `task` tool, use the `Task` tool. Prefer the registered agents `architect-agent`, `developer-agent`, `tester-agent` if they exist; otherwise use `general-purpose` as the file says.
