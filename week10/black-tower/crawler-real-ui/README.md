# Black Tower — real-UI crawler

A second crawler that walks the planned route through the **real browser UI**
served by `../game`. Where the Python crawler (`../crawler`) reads
`scenes.json` directly and solves the book in-memory, this one spawns the Node
game server, drives Chromium with Playwright, and clicks the actual choice
buttons. If the UI diverges from the plan — missing button, wrong target,
broken event wiring — this crawler sees it; the Python one cannot.

## Prerequisites

- Node 20+ (the game server requires it).
- The Python crawler must have been run once to produce
  `../crawler/out/journey.json`. The real-UI crawler reads that file as its
  script.

## Install

```bash
cd crawler-real-ui
npm install
npm run install-browsers    # downloads Chromium (one-time, ~150 MB)
```

## Run

```bash
# Generate a plan first (from the Python crawler folder):
cd ../crawler
python crawl.py --start 6 --pair 3,3

# Then walk it in the UI:
cd ../crawler-real-ui
npm start                           # headless, realistic combat
npm start -- --headed               # watch Chromium click
npm start -- --god-mode             # restart on fight loss / failed roll
npm start -- --screenshots          # dump a PNG per step into out/
npm start -- --journey ../crawler/out/journey.json
```

## Modes

- **Realistic (default).** The browser clicks exactly what the plan says.
  Combat is resolved by the server's real dice. A fight loss or a failed
  luck/charm roll stops the run — the UI reports why.
- **God mode (`--god-mode`).** On any defeat or UI divergence, the save is
  restarted (`POST /api/saves/:id/restart`) and the edge list is replayed from
  the top, up to `--max-retries` times (default 50). Spell slots and starting
  stats are re-rolled by the server on each restart, so even god mode is not a
  trivial walk — it is a brute-force "did a healthy run of this plan ever
  reach 655 through the real UI?".

Both modes share the same loop; god mode just turns off the hard stops.

## What the crawler does

1. Starts the game server (`node ../game/server/index.js`) on an ephemeral
   port.
2. Launches Chromium with Playwright and opens `http://localhost:<port>/`.
3. Loads `journey.json`, computes a spell allocation that covers every spell
   the plan casts, and creates a save via `POST /api/saves`.
4. For each edge in `journey.edges`:
   - Reads the current state via `/api/session/:id/state`.
   - Picks the matching UI button (by `target`, then by label, then by spell).
   - Clicks it via `/api/session/:id/action` (same endpoint the DOM uses).
   - If combat starts, attacks the weakest living enemy each round until the
     fight resolves, then resumes the edge list.
   - If the server pauses on a `charm_check`, resolves it with
     `{action:'resolveCharm'}`.
5. Writes `out/ui-trace.json` with every attempt, the steps taken, and the
   final outcome. Screenshots (if enabled) land next to the trace.

## Files

| File | What it is |
| --- | --- |
| `crawl-ui.js` | the crawler (single file; argv parser, server spawn, Playwright driver) |
| `package.json` | depends on `playwright` |
| `out/ui-trace.json` | per-attempt action log and outcome |
| `out/*.png` | per-step screenshots when `--screenshots` is passed |

## Why not Playwright MCP?

Playwright MCP is for interactive agent sessions — Claude Code driving a
browser live. This utility is a reusable committed script, so it uses the
plain `playwright` npm package. No MCP server, no live agent in the loop.

## Known limitations

- The server rolls initial stats randomly. The plan's probability numbers
  assume a specific stat line (`--start 6 --pair 3,3` sum = 20/11/6); if the
  live roll is weaker, realistic mode may fail at fights the plan rated as
  high-probability. That is the point: this crawler exposes variance the
  in-memory planner hides.
- Multi-enemy fights use a simple "attack weakest" policy; the Python crawler
  can model spells and copies the fast simulator does. Expect lower per-fight
  rates in the real UI than in the planner's replay.
- `arms_triggers` (prose-triggered hidden paths) are not armed. The plan does
  not rely on them either.
- Charm checks are rolled by the server; neither mode currently retries them
  the way it retries combat. In god mode a failed check will usually bounce
  the player to a game-over scene, which triggers the restart loop anyway.
