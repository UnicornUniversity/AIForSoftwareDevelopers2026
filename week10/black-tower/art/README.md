# Art deliverables

Entity lists for the Black Tower game's placeholder-to-final art pipeline. The game runs with placeholders throughout; you can drop in final assets a file at a time without touching code, as long as filenames match the IDs in these lists.

## Files

| List | Count | What it contains |
|---|---|---|
| [enemies.md](enemies.md) | 44 sprites | Every combat enemy from `entities.json`, grouped for art-reuse |
| [items.md](items.md) | ~43 icons (49 catalog − 6 artifacts) | Every pickup item, with hidden-path modifier shown for context |
| [spells.md](spells.md) | 8 icons | All spells from `game-rules.md`, tagged by phase (combat / out-of-combat) |
| [characters.md](characters.md) | 5 portraits | Named story NPCs (king, Mailin, princess, herald, Barlad Dert) |
| [backdrops.md](backdrops.md) | 14 backdrops | First-person tileset; a scene-to-tile map is generated separately |
| [ui.md](ui.md) | Frames, buttons, panels, HUD icons, dice | Chrome around the scene view |

## Workflow

1. You produce art for any file above, naming assets after the **ID** column.
2. Drop them in the folder each file points to (e.g. enemies → `game/public/assets/enemies/`).
3. The engine picks them up at next page load — no code change required.

Placeholders are flat-color panels with text labels. The game is playable end-to-end with placeholders in place.

## Totals (rough asset budget)

- 44 enemy sprites
- 43 item icons
- 8 spell icons
- 5 character portraits
- 14 backdrops
- ~20 UI pieces (frames + buttons + panels + HUD + dice)
- **~134 asset files for a fully-finished V1.**
