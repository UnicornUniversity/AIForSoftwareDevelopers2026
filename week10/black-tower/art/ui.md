# UI elements

Chrome around the scene view: frames, buttons, panels, HUD icons, dice faces. All PNG with transparent backgrounds unless noted.

Placeholders are plain SVG rectangles with text labels — the engine runs fine without any of these; the UI just looks naked.

## Frames

| ID | Purpose | Size |
|---|---|---|
| `frame-main` | 9-slice ornamental border around the scene view | 9-slice; corners + edges sized to tile |
| `frame-portrait` | Border for the player's "self" portrait (bottom-left HUD) | 9-slice |
| `textbox-scroll` | Parchment-style background for the scene text block | 9-slice |

9-slice means: one PNG, split into 9 pieces by the engine (4 corners, 4 edges, 1 center) so the frame can scale to any size without stretching the ornamentation.

## Buttons

| ID | State | Note |
|---|---|---|
| `button-choice` | idle, hover, pressed | Primary menu button for exit choices |
| `button-choice-locked` | disabled with lock icon | Choice visible but `requires` not met — shown dimmed with reason text |

Three states per button means three PNGs (or one PNG with CSS tints). Your call.

## Panels

| ID | Purpose |
|---|---|
| `panel-inventory` | Side panel showing the 7-slot backpack |
| `panel-combat` | Dice tray + enemy list + action buttons during a fight |
| `panel-spells` | Spell list with remaining-uses count per slot |
| `panel-stats` | DEXTERITY / STRENGTH / CHARM / GOLD / FOOD readout |
| `panel-luck` | 6 LUCK squares (crossed / uncrossed states) |

Panels can be plain backgrounds — the content is rendered by the engine on top.

## HUD icons

| ID | Purpose |
|---|---|
| `icon-coin` | Gold counter |
| `icon-food` | Food (FOOD slots remaining) |
| `icon-flask` | Flask (sips remaining) |
| `icon-skull` | Game-over state |
| `icon-victory` | Victory state |
| `icon-heart` | STRENGTH (optional — the stat panel may just use text) |
| `icon-sword` | DEXTERITY (optional) |
| `icon-smile` | CHARM (optional) |

Target size: 32×32.

## Dice

| ID | Purpose |
|---|---|
| `dice-face-1` through `dice-face-6` | Reveal animation during rolls (combat, luck, charm) |

Six 128×128 PNGs showing a d6 face. The engine shuffles between them for the roll animation and freezes on the actual rolled value.

## Cursor (nice-to-have)

| ID | Purpose |
|---|---|
| `cursor-sword` | Custom cursor over interactive elements |

Not required; a browser default cursor works fine.

## Fonts

Two web fonts, loaded via `@font-face` in the stylesheet. Suggestion (no deliverable needed from you unless you want to override):

- **Headings / scene text:** `IM Fell English` (serif, period-appropriate)
- **UI / HUD / numbers:** `VT323` (monospace retro terminal)

Both are available on Google Fonts under permissive licenses.

## Deliverable checklist

- [ ] 3 frame 9-slice PNGs
- [ ] 2 button sets (idle/hover/pressed each → 6 PNGs; `button-choice-locked` adds 1)
- [ ] 5 panel background PNGs
- [ ] 5–8 HUD icons (32×32)
- [ ] 6 dice face PNGs (128×128)
- [ ] (optional) 1 cursor PNG

Drop in `game/public/assets/ui/` as flat files named after the IDs above (`frame-main.png`, `button-choice.png`, `panel-stats.png`, `dice-face-1.png`, …). `art-generator/copy_to_game.py` also writes CSS-ready derivatives to `game/public/assets/ui/_derived/` (cropped 9-slice sources and a 32×32 cursor) — those are generated, not authored.

## Priority

If you want to start small, the two UI things that affect the whole game are:

1. `textbox-scroll` — every scene uses it
2. `button-choice` — every scene uses it

Everything else can land incrementally.
