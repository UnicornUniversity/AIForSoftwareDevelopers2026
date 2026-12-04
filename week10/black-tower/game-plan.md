# GAME PLAN — Black Tower (browser dungeon crawler)

Spec for the computer-game runtime that will consume `scenes.json` / `entities.json` and present *Black Tower* as a browser-based first-person dungeon crawler in the style of **Land of Lore / Eye of the Beholder** (static first-person backdrop, menu-driven interaction, turn-based combat).

**Sibling specs** (already authoritative):

- `game-rules.md` — mechanics (DEXTERITY/STRENGTH/CHARM/LUCK/LOYALTY/combat/spells/food).
- `parsing-rules.md` — how `extract_scenes.py` turns the docx into the data files.
- `data-schema.md` — exact shape of `scenes.json` and `entities.json`.

This document covers everything **downstream of the data pipeline**: the engine, the API, the UI, and the art/content lists.

---

## 1. Goals and non-goals

### Goals
- Browser game, served by a Node.js backend, playable end-to-end for the whole 655-scene book.
- Faithful to `game-rules.md` combat and mechanics (2d6 strike power, LOYALTY, luck squares, 10 spell slots).
- First-person static view per scene (reusable tileset + overlays) — the Land-of-Lore reading room, not a 3D maze.
- Server-side JSON save slots (named, resumable across devices).
- Placeholder art everywhere; final art will be dropped in later, keyed by entity id (the lists in §9 are the deliverables for that).

### Non-goals (V1)
- No real walking/turning in a 3D grid — scene-to-scene is menu-driven exactly as the gamebook is.
- No multiplayer, no accounts, no database. One cookie-stored `playerId` is the whole auth model.
- No audio/voice-over (reserve for later; `TODO.md` tracks the idea).
- No automatic walkthrough / solver.
- No animated combat. Dice/log/HP bar UI only.
- No re-encoding of narrative-only enemy mentions or combat-sub-state routing (scene 40 three-way goblin outcome) — see `data-schema.md` §"Open design decisions deferred to the runtime".

---

## 2. Data inputs (immutable at runtime)

| File | What the engine uses it for |
|---|---|
| `scenes.json` | 655 scene records: `text`, `on_enter`, `offerings`, `arms_triggers`, `choices`, `outcome`. **This is the game cartridge.** |
| `entities.json` | Enemy / item / spell catalogs — used to resolve display names and look up art assets. |
| `game-rules.md` | Source for runtime constants (starting kit, roll tables, flask, FOOD, spell-slot cap of 10). The engine encodes these as code constants; the Markdown stays canonical. |

The engine **does not** mutate these files. Everything the player does writes to a save file (§8).

---

## 3. Architecture

```
┌─────────────────────────── Browser (vanilla JS, no framework) ───────────────────────────┐
│   public/                                                                                │
│   ├── index.html         single-page shell                                              │
│   ├── css/               retro CRT look                                                 │
│   ├── js/                                                                               │
│   │   ├── main.js        bootstraps, polls /state, dispatches intents                   │
│   │   ├── view/          scene renderer, inventory panel, combat panel, dice            │
│   │   └── net.js         fetch() wrapper + SSE client for combat/dice animations        │
│   └── assets/            placeholders now, final art later (keyed by entity id)         │
└─────────────────────────┬────────────────────────────────────────────────────────────────┘
                          │ HTTP + SSE
┌─────────────────────────▼────────────────────────────────────────────────────────────────┐
│   server/ (Node 20+, Express, no DB)                                                     │
│   ├── index.js            boots app, loads scenes.json + entities.json ONCE at startup   │
│   ├── routes/                                                                            │
│   │   ├── saves.js        /api/saves — list, create, delete, resume                     │
│   │   ├── session.js      /api/session/:id/state — current view model for the client   │
│   │   └── session.js      /api/session/:id/action — player intents                     │
│   ├── engine/             pure functions over (save, scene) → next save + events        │
│   │   ├── onEnter.js      applies on_enter[] (stat_delta, combat start)                 │
│   │   ├── offerings.js    accepting an offering mutates save                            │
│   │   ├── armsTriggers.js arm/disarm hidden-path flags on save                          │
│   │   ├── choices.js      evaluates requires/consumes/effects, resolves target          │
│   │   ├── combat.js       2d6 round loop per game-rules.md; LOYALTY, surrender, flee    │
│   │   ├── rolls.js        luck/charm checks; luck-square bookkeeping                    │
│   │   └── constants.js    starting kit, flask, spell cap, roll tables (from rules md)   │
│   ├── saves/              <playerId>.json (gitignored)                                   │
│   └── data/               symlink or require(..) to the parent folder's JSON cartridge  │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```

**Why no framework.** Content is static; the UI is screens and menus, so a vanilla setup keeps the client small and load time low.

**Why engine is pure.** `engine/*` takes `(saveState, sceneRecord, intent)` → `(nextSaveState, events[])`. No I/O inside. The route layer is the only thing that touches the filesystem. This makes it trivial to unit-test combat and choice resolution against fixtures.

---

## 4. Project layout (to be created)

```
game/                               ← new; sibling to extract_scenes.py
├── package.json                    ← type: module, Node 20+, Express
├── .env.example                    ← PORT, SAVES_DIR
├── server/
│   ├── index.js
│   ├── data.js                     ← loads scenes.json + entities.json
│   ├── routes/
│   │   ├── saves.js
│   │   └── session.js
│   └── engine/
│       ├── index.js                ← composes the per-turn pipeline
│       ├── onEnter.js
│       ├── offerings.js
│       ├── armsTriggers.js
│       ├── choices.js
│       ├── combat.js
│       ├── rolls.js
│       └── constants.js
├── public/
│   ├── index.html
│   ├── css/retro.css
│   ├── js/{main,net,view/*}.js
│   └── assets/                     ← placeholder art, replaced piecemeal
└── saves/                          ← runtime-created, gitignored
```

Keep `scenes.json` / `entities.json` where they are (sibling to the extractor). The game loads them with a relative `require('../scenes.json')`.

---

## 5. Backend API

Minimal and REST-ish. SSE only where the UX wants a stream (combat rounds, dice reveals).

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/saves` | Create a new save: rolls starting stats, prompts character creation (spell allocation). Returns `{saveId}`. |
| `GET`  | `/api/saves` | List saves for the current `playerId` cookie. |
| `DELETE` | `/api/saves/:id` | Delete a save slot. |
| `GET`  | `/api/session/:id/state` | **The view model.** Returns the current scene, visible choices (after `requires` filter), inventory, stats, pending combat state. See §6. |
| `POST` | `/api/session/:id/action` | Player intents (see §7). Returns updated state. |
| `GET`  | `/api/session/:id/events` (SSE) | Streamed round-by-round combat events, dice rolls — purely for UX pacing. Logic lives server-side. |

Everything is scoped by cookie-set `playerId` (UUID, 1-year expiry). No login.

### GET `/api/session/:id/state` — response shape

```jsonc
{
  "scene": {
    "id": 16,
    "text": "The door creaks open ...",
    "backdrop": "chamber-stone",       // tile id — see §9
    "overlays": ["bats-swarm"],        // entity sprites to layer on backdrop
    "outcome": "other"
  },
  "stats": {
    "DEXTERITY": 10, "STRENGTH": 14, "CHARM": 7,
    "DEXTERITY_INITIAL": 10, "STRENGTH_INITIAL": 16, "CHARM_INITIAL": 7,
    "LUCK_SQUARES": [true, false, true, true, false, true],  // true = available
    "GOLD": 13, "FOOD": 3
  },
  "inventory": [
    { "id": "flint", "name": "flint", "modifier": 111 },
    { "id": "candle", "name": "candle", "modifier": null }
  ],
  "spells": {
    "allocated": { "Fire": 2, "Healing": 2, "Swimming": 1, "Dexterity": 2, "Weakness": 1, "Illusion": 2 },
    "used":      { "Fire": 1 }
  },
  "flags": {
    "flaskSipsLeft": 2,
    "armedTriggers": [ { "delta": 10, "hint": "...flint and candle..." } ]
  },
  "offerings": [ /* from scene.offerings[], already filtered for affordability */ ],
  "choices":   [ /* from scene.choices[], already filtered by requires + annotated with disabled-reason */ ],
  "combat":    null | { /* see §7 */ },
  "log":       [ "You lost 1 STRENGTH.", "Three bats attack!" ]
}
```

The server does the `requires` filtering, so the client never has to understand `items_all` / `stat_min` / `combat_won`. Choices the player can't afford appear with `disabled: true` and a human reason (`"needs Fire spell"`) for UI dimming — the whole menu is still visible so the player can see what they're missing.

---

## 6. Scene execution order (per data-schema §"Design principles")

For each scene the server runs this pipeline, pausing when it needs the player:

1. **`on_enter[]`** — apply in order:
   - `stat_delta`: mutate save, append log line, continue.
   - `combat`: materialize a combat state block, **return to client** (combat is interactive).
2. **`charm_checks[]`** — if present, trigger the roll, apply ±1 CHARM, resolve to pass/fail target (bypasses the choice menu).
3. **`offerings[]`** — present as a side-panel; player may `take` any number subject to backpack cap of 7, gold, and FOOD slot sharing (see rules).
4. **`arms_triggers[]`** — present as "arm this?" toggles; player may arm any (or decline). Armed triggers persist as save flags. **Trigger-firing is manual**: each armed trigger is shown as a persistent reminder in the UI (showing `delta` and `hint`); when the player believes the cue applies at the current scene they click `Apply +N`, which replaces the next advance with `currentChoice.target + delta`. A keyword matcher is a possible post-V1 enhancement.
5. **`choices[]`** — present the exit menu with disabled reasons rendered inline.

A player action (`advance`, `takeOffering`, `armTrigger`, `combatRound`, `useFlask`, `cast`, `eatFood`) resumes the pipeline from where it paused.

---

## 7. Combat spec (faithful to `game-rules.md`)

Combat state block (returned inside `/state` when combat is active):

```jsonc
{
  "round": 3,
  "enemies": [
    { "id": "e1", "name": "FIRST BAT",  "dexterity": 10, "strength": 2, "loyalty": null, "wound_dmg": 1, "status": "alive" },
    { "id": "e2", "name": "SECOND BAT", "dexterity": 8,  "strength": 8, "loyalty": null, "wound_dmg": 1, "status": "alive" },
    { "id": "e3", "name": "THIRD BAT",  "dexterity": 8,  "strength": 6, "loyalty": null, "wound_dmg": 1, "status": "alive" }
  ],
  "available_combat_spells": ["Dexterity","Weakness","Copy","Fire"],
  "modifiers": {
    "player_dex_bonus": 0,                 // Dexterity spell active
    "enemy_dex_malus_by_id": {},           // Weakness spell active
    "copies": {},                          // Copy spell outstanding
    "wound_dmg_bonus_from_loyalty": {}     // +1 when enemy LOYALTY > 18
  },
  "lastRoll": null,
  "transcript": []
}
```

Per round, the player submits `{action: "attack", targetId: "e2"}` or `{action: "cast", spell: "Fire"}` or `{action: "surrender"}`. The server:

1. Rolls 2d6 for the player and each enemy (apply spell modifiers).
2. Computes STRIKE POWER = `(2 * d6) + dexterity`.
3. Resolves wounds (sword = 2 STRENGTH; override by `wound_dmg`).
4. For enemies with LOYALTY: adjusts per rules (−2 if wounded, +1 if they wound the player, −1 per two consecutive parries by player, surrender/flee at ≤3, blow +1 damage if >18).
5. Streams round events via SSE for the dice-reveal UX.
6. Returns next combat block, or completes combat with `combatResult: {outcome: "won"|"lost"|"fled"|"surrendered-enemy"}`.

Spells that end combat early (**Fire** in scene 16, for example) are offered as **choices** on the scene, not combat actions — the choice has `skips: ["combat"]`, which the engine honors by jumping straight to the choice's target. Combat spells (Dexterity, Weakness, Copy) are issued inside the combat loop.

Flask: usable **outside combat only**, 2 sips, each +2 STRENGTH.
Food: usable outside combat, consumes 1 FOOD slot, +4 STRENGTH.
Healing spell: outside combat, +8 STRENGTH, costs 1 spell slot.

Death (STRENGTH ≤ 0) ends the run; the save enters a `dead: true` state and the only valid action is `/api/saves/:id/restart`.

---

## 8. Save-game format (`saves/<saveId>.json`)

```jsonc
{
  "saveId": "a3f1-...",
  "playerId": "cookie-uuid",
  "name": "First attempt",
  "createdAt": "2026-10-18T10:00:00Z",
  "updatedAt": "2026-10-18T10:42:00Z",
  "sceneId": 16,
  "paused": "offerings" | "choices" | "combat" | "charm_check" | null,
  "stats": { "DEXTERITY": 10, "STRENGTH": 14, "CHARM": 7,
             "DEXTERITY_INITIAL": 10, "STRENGTH_INITIAL": 16, "CHARM_INITIAL": 7 },
  "luckSquares": [true, false, true, true, false, true],
  "gold": 13,
  "food": 3,
  "flaskSipsLeft": 2,
  "inventory": [ { "id": "flint", "name": "flint", "modifier": 111 } ],
  "spells": { "allocated": { "Fire": 2, "Healing": 2, "Swimming": 1 },
              "used":      { "Fire": 1 } },
  "armedTriggers": [ { "sourceScene": 573, "delta": 10,
                       "hint": "...flint and candle...",
                       "requires": { "items_all": ["candle","flint"] } } ],
  "combat": null,                 // active combat snapshot if paused on combat
  "visitedScenes": [1,86,16],     // for the player's own map, if we add one
  "log": [ "...", "..." ],        // tail, capped at ~200 lines
  "dead": false,
  "finished": false,              // true when a victory scene is reached
  "finishedOutcome": null
}
```

The player's `cookie-uuid` scopes which save slots they see. Lose the cookie → lose access to the saves (accepted trade-off for V1).

---

## 9. Entity catalogs — the lists you'll produce art for

The engine resolves assets by stable id. These lists are the deliverables you'll curate separately — one Markdown file per category under [`art/`](art/README.md):

| List | Count | Lives in |
|---|---|---|
| Enemy sprites | 44 | [art/enemies.md](art/enemies.md) |
| Item icons | ~43 (49 − 6 artifacts) | [art/items.md](art/items.md) |
| Spell icons | 8 | [art/spells.md](art/spells.md) |
| Character portraits | 5 | [art/characters.md](art/characters.md) |
| Background tiles | 14 | [art/backdrops.md](art/backdrops.md) |
| UI elements | Frames / buttons / panels / HUD / dice | [art/ui.md](art/ui.md) |

**Workflow.** You produce art per the ID columns in each file; drop assets into the folder each list names; the engine picks them up at next page load — no code change required.

**Fonts.** Default pairing: `IM Fell English` (serif body) + `VT323` (monospace HUD), both from Google Fonts. Override by swapping the `@font-face` block.

**Audio.** Not V1. Hooks will be stubbed so adding `sfx-sword`, `sfx-dice`, `sfx-door`, `music-forest`, `music-castle`, `music-combat`, `music-victory` later is one wire-up change.

---

## 10. Scene → art mapping

A separate file maps each of the 655 scenes to its tile and sprite overlays:

```jsonc
// scene-art.json  (generated by a new script `tag_scene_art.py`)
{
  "1":  { "backdrop": "forest-path-day", "overlays": [] },
  "16": { "backdrop": "castle-chamber",  "overlays": ["sprite:FIRST BAT","sprite:SECOND BAT","sprite:THIRD BAT"] }
}
```

The tagger starts heuristic (regex on `scenes.json#text` for "forest", "swamp", "castle", "cave", etc.) and emits every scene — you then hand-correct outliers.

This file is checked in and read by the server. It is **not** generated by `extract_scenes.py` (which stays about book → data); it's a separate step owned by the game.

---

## 11. Milestones

Each milestone is independently shippable. Placeholder art throughout; final art folds in at any point.

| # | Milestone | What runs |
|---|---|---|
| M1 | **Engine skeleton + scene 1** | Express boots, loads data, serves scene 1 text + exits as HTML. No combat, no inventory. Verifies the data pipeline is correctly wired. |
| M2 | **Full choice evaluation** | `requires` / `consumes` / `effects` honored; inventory tracked. All scenes without combat or stochastic targets are playable linearly. |
| M3 | **Saves + character creation** | Starting-stats roll table, spell allocation screen, save slots, resume. Cookie-based `playerId`. |
| M4 | **Combat** | Turn-based 2d6, LOYALTY, surrender, Dexterity/Weakness/Copy/Fire spells, flask + food + healing. All 44 combat scenes playable. |
| M5 | **Rolls** | Luck checks (13 stochastic choice targets), CHARM checks (4 scenes), luck-square bookkeeping, charm shifts. |
| M6 | **Offerings + arms_triggers** | Shop/pickup UI; "arm this hidden path" toggles; manual `Apply +N` button on armed triggers to redirect the next advance. |
| M7 | **First-person view** | Backdrop tileset wired, overlay sprites per scene, UI frames, inventory panel, dice tray. Placeholder art accepted. |
| M8 | **Scene-art tagger** | `tag_scene_art.py` produces `scene-art.json`; hand-pass sweeps outliers. |
| M9 | **End-to-end runs** | Victory scene celebration, game-over flow, log viewer. Smoke-test a full playthrough with the Fire-skip from scene 16 and a victory path. |
| M10 | **Final art drop** | You replace placeholders asset-by-asset using the lists in §9. No code changes required if the ids match. |

M1–M9 target a working whole game with placeholder art. M10 is open-ended polish.

---

## 12. Resolved design decisions

Locked in. Recorded here so the rationale survives when the engine is built.

**A. `arms_triggers` firing — manual.** The UI shows each armed trigger as a persistent card with `delta` + the verbatim `hint` sentence. When the player decides the cue applies, they click `Apply +N` on an outgoing choice; the engine adds `delta` to the resolved target scene id. No automatic cue-detection in V1. Simplest to implement, matches the gamebook's "the reader decides" feel. Keyword matching stays on the stretch list.

**B. `playerId` cookie is sufficient.** No save-code export/import in V1. Clearing cookies loses saves — accepted trade-off.

**C. Scene-40-style multi-outcome combat routing.** The data emits all continuation targets with `combat_won: true` and defers selection. The engine will carry a hand-authored `combat-routing.json` that maps `(sceneId, combatOutcomeKey) → targetSceneId`. Keyed by `all-killed` / `partial` / `all-fled` initially; populated as such scenes are encountered during playtesting. Not blocking V1.

**D. Starting-stats UX — show the roll only.** Player sees the 2d6 roll and the resulting (DEXTERITY, STRENGTH, CHARM) row with no re-roll button and no manual override. Faithful to the book.

**E. Combat UX pacing — animated with a toggle.** 400 ms per die reveal, 800 ms between actors in a round. A `fast` toggle in the HUD drops both to 0 ms. The toggle state persists in the save file so returning players don't have to re-set it.

---

## 13. Testing

- Unit tests for `engine/*` using fixture scenes (hand-built, not the full `scenes.json`): choice evaluation, combat with/without LOYALTY, luck square depletion, CHARM shift, flask/food/healing.
- One **"golden-path"** integration test that drives the engine through a known victory path (identified via the visualizer) and asserts the final save state.
- One **"death"** integration test on a known game-over path.

No framework prescribed — stdlib `node:test` is enough.
