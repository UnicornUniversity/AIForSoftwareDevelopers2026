# AI Game Studio — Claude CLI Agents

A set of Claude Code agents that mimic a small game studio.
Three roles collaborate to design, build, and test a 2D game — the pipeline
can target one of two platforms per run:

- **Python desktop** (default) — Python 3.11+ with `pygame`, launched with `python -m aigamestudio.<gameslug>`.
- **Android** — Kotlin + Jetpack Compose + `SurfaceView`, built with Gradle.

The three roles are:

- **Architect** — turns a game concept into a technical specification (game design, screens/scenes, data model, module layout).
- **Developer** — implements the code from the spec, in the language of the chosen platform.
- **Tester** — writes automated tests and a manual test plan appropriate to the platform.

## Folder layout

```
claude-cli-solution/
├── agents/            # Thin agent pointer cards (Claude Code subagents)
│   ├── architect-agent.md
│   ├── developer-agent.md
│   └── tester-agent.md
├── role-cards/        # Full role specifications (platform-neutral)
│   ├── PROJECT_CONTEXT_ANDROID.md   # Shared knowledge base — Android target
│   ├── PROJECT_CONTEXT_PYTHON.md    # Shared knowledge base — Python-desktop target
│   ├── ARCHITECT_AGENT.md
│   ├── DEVELOPER_AGENT.md
│   └── TESTER_AGENT.md
└── commands/          # Slash commands that orchestrate the pipeline
    ├── new-game.md             # Architect → Developer → Tester (full pipeline)
    └── new-feature.md          # Add a feature to an existing game
```

The role cards are **platform-neutral** — each run, the orchestration command
tells the agents which `PROJECT_CONTEXT_*` file to load. That context file is
what fixes the language, folder layout, dependencies, and quality-gate
commands for the run.

## Tech stacks (fictional studio conventions)

### Python-desktop (default)

- **Language:** Python 3.11+
- **UI:** `pygame` — one window, scene-based state machine
- **Architecture:** pure `update(state, dt, events) -> state` + `render(surface, state)`
- **State:** frozen `@dataclass`
- **Testing:** `pytest` (+ `pytest-mock`); integration tests run under `SDL_VIDEODRIVER=dummy`
- **Delivery:** `python -m aigamestudio.<gameslug>` (optionally PyInstaller one-file build)

### Android

- **Language:** Kotlin
- **Platform:** Android SDK, minSdk 26 (Android 8.0), target latest stable
- **Build:** Gradle Kotlin DSL
- **UI:** Jetpack Compose for menus & settings; `SurfaceView` + `Canvas` for gameplay rendering
- **Architecture:** MVVM (ViewModel + StateFlow)
- **Testing:** JUnit 5 (unit), Robolectric (Android unit), Espresso (UI/instrumented)

Target genre in both stacks: 2D casual games (arcade, puzzle, endless runner).

## Usage

Run the pipelines from Claude Code. The first argument to `/new-game` may
be a **platform token** (`python` or `android`); if omitted, the platform
defaults to `python`. The remainder is a free-form game concept.

```
# Python-desktop (default — no token needed)
/new-game "Pong — classic MS-DOS-style ping-pong: two paddle rectangles bat a circular ball across the field; first to 11 wins. All graphics are colored shapes (rectangles, circle) — no bitmap assets."

# Explicit Python
/new-game python "SkyDrop — one-tap parachute descent; drift left/right through gaps in scrolling walls; distance = score."

# Android
/new-game android "Match-3 Gems — 6×8 grid, swap adjacent gems to make lines of ≥ 3, 60-second timer, combo multiplier."
/new-game android "TinyTanks — top-down arena; drag to move, tap to fire; three enemy waves; last tank standing wins."

# Feature addition (platform auto-detected from repo layout)
/new-feature "Add a two-digit scoreboard rendered as colored rectangles"
```

Each command orchestrates the appropriate agents in sequence and stops if a
quality gate fails. The canonical example is the Pong concept above, because
its shape-only graphics exercise the primitive draw path (`drawRect` /
`drawCircle` on Android, `pygame.draw.*` on Python) end-to-end without any
bitmap assets — but the pipeline is not tied to Pong or to a single platform.

## What this studio leaves out

- No issue-tracker integration — game concepts come from the command argument as free-form text.
- No log-analysis or pipeline-health commands.
- Only 3 roles (Architect, Developer, Tester) — no separate DB/Frontend/DevOps agents.
- Dual-platform: a single set of role cards drives either a Python-desktop or an Android build.
