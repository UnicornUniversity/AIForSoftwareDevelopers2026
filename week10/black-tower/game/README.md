# Black Tower — browser dungeon crawler

Browser runtime for the *Black Tower* gamebook (655 numbered paragraphs). Consumes `../scenes.json` and `../entities.json`. First-person static backdrop, menu-driven interaction, turn-based combat.

See [`../game-plan.md`](../game-plan.md) for the full spec.

## How to run the game

### Prerequisites

- **Node.js 20 or newer** — check with `node --version`. npm ships with Node.
- `../scenes.json` and `../entities.json` in the project root. Both are committed; if they are missing, regenerate them with `python extract_scenes.py` from the project root (see the top-level README for Python setup).

### Start it

From the project root:

```bash
cd game
npm install        # first run only
npm start
```

The server prints `Black Tower runtime on http://localhost:3000`. Open that URL in a browser, click **Begin a new adventure**, allocate up to 10 spell slots (each slot is one casting), give the save a name, and click **Begin**. Stop the server with `Ctrl+C`.

The first page is the save menu; existing saves are listed there with **Resume / Restart / Delete**.

### Development mode

```bash
npm run dev        # restarts the server when server files change
```

### Use a different port

```bash
PORT=8080 npm start                    # bash / Git Bash
$env:PORT=8080; npm start              # PowerShell
```

Then open `http://localhost:8080`.

### If something does not work

- **`EADDRINUSE` on startup** — port 3000 is taken. Start on another port as shown above.
- **`ENOENT ... scenes.json` / `entities.json`** — run the server from the `game` folder and make sure those files exist in the project root.
- **A scene shows a `Scene N` caption instead of a backdrop** — `scene-art.json` has no entry for that scene, or the server was started before the map was regenerated. From the project root, run `python tag_scene_art.py`, then restart the server (`scene-art.json` is loaded at boot).
- **Missing or broken sprites** — art is optional; absent files are skipped. To copy generated art into the game, run `python art-generator/copy_to_game.py` from the project root.

## Project layout

```
game/
├── server/
│   ├── index.js            Express boot
│   ├── data.js             loads scenes.json + entities.json
│   ├── saveStore.js        file-based save slots
│   ├── routes/{saves,session}.js
│   └── engine/             pure game logic
│       ├── index.js        orchestration (enterScene, handleAction, viewModel)
│       ├── save.js         save creation + spell bookkeeping
│       ├── onEnter.js      stat_delta + combat triggers
│       ├── choices.js      requires/consumes evaluation
│       ├── offerings.js    pickups + food
│       ├── armsTriggers.js hidden-path hints
│       ├── combat.js       2d6 round loop, LOYALTY, spells
│       ├── rolls.js        luck + charm checks
│       └── constants.js    starting kit, roll tables
├── public/
│   ├── index.html
│   ├── css/retro.css
│   ├── js/
│   │   ├── main.js         app shell / router
│   │   ├── net.js
│   │   └── view/
│   │       ├── menu.js
│   │       ├── charCreate.js
│   │       └── game.js
│   └── assets/             placeholder art (keyed by entity id)
├── scene-art.json          generated backdrop/overlay map for all 655 scenes
├── scene-art-overrides.json  hand corrections (win over the tagger)
├── saves/                  runtime save slots (gitignored)
└── tests/engine.test.js    node --test
```

## Tests

```bash
npm test
```

## What's wired

- M1–M9 engine milestones (per `game-plan.md`): engine skeleton, choice evaluation, saves, combat, luck/charm rolls, offerings, arms_triggers, first-person view (placeholder-art), scene-art hook, end-to-end run.
- Flask (2 sips × +2 STR), food slot (+4 STR), Healing spell (+8 STR), spell slot cap of 10.
- Cookie-based `playerId`, no login.
- Server does all `requires` filtering; client is dumb.
- Victory and `game_over` outcomes close the save.

## What's deferred

- SSE for round pacing — the UI calls `/action` per round and animates client-side (M4 polish).
- Scene art is tagged heuristically, not painted per paragraph. Regenerate the map from the parent directory with `python tag_scene_art.py` (`--check` prints the tile distribution, `--diff` shows what would change). Hand fixes go in `game/scene-art-overrides.json`; they also seed the neighbours during propagation. Expect to sweep outliers — the tagger reads scene text, so it can mistake a place mentioned in dialogue or a choice menu for the current setting.
- Final art — drop into `public/assets/{backdrops,enemies,items,spells,portraits,ui}/` by id (or run `../art-generator/copy_to_game.py`). The client is already wired for every category.
- `combat-routing.json` for scene-40-style multi-outcome routing — hand-authored as encountered during playtesting.
