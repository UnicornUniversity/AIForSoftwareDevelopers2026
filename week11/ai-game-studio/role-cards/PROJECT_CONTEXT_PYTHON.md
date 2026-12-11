# PROJECT_CONTEXT_PYTHON — AI Game Studio (Python desktop target)

Shared knowledge base for every agent when the pipeline targets **Python
desktop** (Windows / macOS / Linux). Read this **first**, before your role
card. This document defines the studio's Python tech stack, conventions,
and standard project layout so that every agent produces consistent code.

> The Android counterpart lives in `PROJECT_CONTEXT_ANDROID.md`. The
> pipeline command chooses one context per run.

---

## 1. Studio profile

- **Product:** 2D casual desktop games (arcade, puzzle, endless runner, simple simulation).
- **Business model:** free, offline, single-binary. No ads, no in-app purchases.
- **Team size:** small — one Architect, one Developer, one Tester (mimicked by three agents).
- **Delivery target:** a runnable Python package launched with `python -m aigamestudio.<gameslug>`. Optional: a PyInstaller one-file executable.

---

## 2. Tech stack

| Layer            | Choice                                                              |
|------------------|---------------------------------------------------------------------|
| Language         | Python 3.11+                                                        |
| Platform         | Windows / macOS / Linux desktop, 1280×720 default window            |
| Package manager  | `pip` with `requirements.txt` (and `requirements-dev.txt` for tests)|
| UI (menus)       | `pygame` — rendered on the same window, no separate GUI toolkit     |
| UI (gameplay)    | `pygame` main loop with `pygame.Surface.blit` / `pygame.draw.*`     |
| Architecture     | Scene-based state machine — `MenuScene`, `GameScene`, `GameOverScene` |
| Concurrency      | Single-threaded main loop; background work via `threading` only if needed |
| Persistence      | JSON file at `~/.aigamestudio/<gameslug>/save.json` for high scores/settings |
| Sound            | `pygame.mixer` for both SFX (`Sound`) and music (`music`)           |
| Logging          | Stdlib `logging` with a per-module logger `logger = logging.getLogger(__name__)` |
| Testing (unit)   | `pytest` + `pytest-mock`                                            |
| Testing (headless)| `SDL_VIDEODRIVER=dummy` env var for CI-safe pygame tests           |
| Packaging        | PyInstaller (optional, one-file build)                              |

**Forbidden:** Python 2 syntax, `tkinter` for gameplay rendering, `pygame-ce`
mixing with `pygame` in the same project, blocking `input()` calls anywhere
in the game loop, wildcard imports.

---

## 3. Standard project layout

Every game the studio ships uses this layout at the repo root:

```
<repo-root>/
├── pyproject.toml                              # package metadata, entry point
├── requirements.txt                            # runtime deps: pygame
├── requirements-dev.txt                        # dev/test deps: pytest, pytest-mock
├── src/
│   └── aigamestudio/
│       └── <gameslug>/
│           ├── __init__.py
│           ├── __main__.py                     # `python -m aigamestudio.<gameslug>`
│           ├── app.py                          # scene manager + main loop
│           ├── scenes/                         # menu, gameplay, gameover, settings
│           │   ├── __init__.py
│           │   ├── menu_scene.py
│           │   ├── game_scene.py
│           │   ├── gameover_scene.py
│           │   └── settings_scene.py
│           ├── game/                           # gameplay engine
│           │   ├── __init__.py
│           │   ├── game_state.py               # dataclass, immutable copies via replace()
│           │   ├── update.py                   # pure update(state, dt, input) -> state
│           │   ├── render.py                   # render(surface, state) -> None
│           │   └── entities/                   # Player, Enemy, Ball, Paddle, ...
│           ├── data/
│           │   ├── __init__.py
│           │   ├── score_repository.py         # JSON file I/O for high score
│           │   └── settings_repository.py
│           ├── audio/
│           │   ├── __init__.py
│           │   └── sound_manager.py
│           └── balancing.py                    # every tunable constant lives here
├── assets/
│   ├── images/                                 # PNGs — optional; shape-only games skip this
│   └── sounds/                                 # .ogg / .wav SFX and music
└── tests/
    ├── __init__.py
    ├── unit/                                   # pure logic tests, no pygame display
    │   └── test_<entity>.py
    └── integration/                            # tests that init pygame in dummy mode
        └── test_scene_transitions.py
```

### Package convention

`aigamestudio.<gameslug>` — `<gameslug>` is lowercase, no hyphens
(e.g. `pong`, `blockpuzzle`). The runnable entry point is
`python -m aigamestudio.<gameslug>`.

---

## 4. Coding conventions

- **Python style:** PEP 8 with `black` defaults (line length 100). Type
  hints on every public function.
- **Immutability:** game state is a `@dataclass(frozen=True)`, updated via
  `dataclasses.replace(state, ...)`.
- **Nullability:** use `Optional[X]` explicitly; no bare `None` returns without
  a type hint.
- **Main loop:** never `time.sleep` inside the loop — pygame's clock handles
  frame pacing (`clock.tick(60)`).
- **Logging:** `logger = logging.getLogger(__name__)` at module top; no
  `print()` in shipped code.
- **Strings:** user-facing strings kept in the scene that renders them, or in
  a `strings.py` module if reused across scenes.
- **Colors & dimensions:** all magic numbers for layout go in `balancing.py`
  or `theme.py`.
- **Game loop target:** 60 FPS; frame time budget ≈ 16 ms.

---

## 5. Standard gameplay loop pattern

Every game uses the same skeleton (agents should not reinvent it):

```python
import pygame
from aigamestudio.<gameslug>.game.update import update
from aigamestudio.<gameslug>.game.render import render
from aigamestudio.<gameslug>.game.game_state import initial_state

def run() -> None:
    pygame.init()
    screen = pygame.display.set_mode((1280, 720))
    clock = pygame.time.Clock()
    state = initial_state()
    running = True
    while running:
        dt = clock.tick(60) / 1000.0
        input_events = []
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            else:
                input_events.append(event)

        state = update(state, dt, input_events)
        render(screen, state)
        pygame.display.flip()
    pygame.quit()
```

The Developer implements the game-specific `update` and `render`; the loop
skeleton stays the same across games. Scene switching lives inside `update`
by returning a new `GameState` whose `scene` field changed.

---

## 6. Common pitfalls (review checklist)

1. Doing heavy work inside `render` — rendering must be pure output; all
   simulation goes in `update`.
2. Calling `pygame.event.get()` in more than one place per frame — it drains
   the queue.
3. Forgetting `pygame.quit()` on exit → hangs on some platforms.
4. Hard-coded 60 FPS assumptions in physics — always integrate with `dt`.
5. Loading images / sounds inside the loop instead of once at startup.
6. Global mutable state instead of returning a new `GameState`.
7. Blocking I/O (network, file writes) on the main thread mid-frame.
8. Using `time.time()` for frame delta — use `clock.tick()` return value.
9. Forgetting to convert surfaces (`.convert_alpha()`) → slow blits.
10. `print()` debug statements left in shipped code — use `logging.debug`.
11. **Discrete UI input driven by `pygame.key.get_pressed()`** instead of
    `pygame.KEYDOWN` events. Menu navigation, pause toggles, confirm/back
    and any "one action per press" input MUST come from `KEYDOWN` events in
    the event queue — `get_pressed()` returns `True` every frame the key is
    held, so a single tap advances the cursor by dozens of steps and the
    menu appears unresponsive. Continuous input (paddle movement,
    hold-to-move, hold-to-charge) is the only correct use of
    `get_pressed()`. Mixing these is the single most common cause of
    "menu options skip" / "cursor flies" bugs.

---

## 7. Deliverable locations

- Architect writes the spec to `ai-specs/<gameslug>-spec.md`.
- Developer writes code to `src/aigamestudio/<gameslug>/`.
- Tester writes tests to `tests/unit/` and `tests/integration/`,
  and a manual playtest plan to `ai-specs/<gameslug>-test-plan.md`.
- Final pipeline summary goes to `ai-specs/<gameslug>-pipeline-results.md`.

---

## 8. Quality gates

| Gate       | Command                                                    | When              |
|------------|------------------------------------------------------------|-------------------|
| Install    | `pip install -r requirements.txt -r requirements-dev.txt`  | Bootstrap         |
| Import     | `python -c "import aigamestudio.<gameslug>"`               | After Developer   |
| Unit tests | `pytest tests/unit`                                        | After Tester      |
| Integration| `SDL_VIDEODRIVER=dummy pytest tests/integration`           | After Tester      |
| Smoke run  | `SDL_VIDEODRIVER=dummy timeout 3 python -m aigamestudio.<gameslug>` | Final review |

If any gate fails, the pipeline **stops** and reports the failure. Do not
proceed to the next stage until the previous gate passes.
