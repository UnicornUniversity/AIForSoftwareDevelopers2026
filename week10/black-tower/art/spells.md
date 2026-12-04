# Spell icons

8 spells from `game-rules.md`. Each needs **one 48×48 icon** (transparent PNG) and a short name label the UI will render under it.

The **Phase** column shows where the spell appears in the UI — this matters for art tone (a combat spell wants a dramatic icon, an out-of-combat utility wants a calmer one).

The **In data** column shows how many times the spell is explicitly offered as a scene choice in `scenes.json`. Spells with 0 appearances in that column are only usable inside the combat panel (never as a scene exit).

| ID | Phase | In data (scene offers) | Icon suggestion |
|---|---|---|---|
| Levitation | Out-of-combat choice | 5 scenes: 70, 78, 212, 517, 566 | Rising figure / wings |
| Fire | Combat **and** scene choice (can `skip: combat`) | 4 scenes: 16, 37, 370, 513 | Fireball |
| Illusion | Out-of-combat choice | 2 scenes: 409, 538 | Fading / mirror / mask |
| Swimming | Out-of-combat choice (water scenes) | 2 scenes: 4, 212 | Waves / fish |
| Dexterity | Combat-only (buff) | 0 (combat panel only) | Agile stance / arrow |
| Weakness | Combat-only (debuff enemy) | 0 (combat panel only) | Drooping figure |
| Copy | Combat-only (summon duplicate) | 0 (combat panel only) | Mirrored silhouettes |
| Healing | Out-of-combat utility | 0 (inventory/HUD action) | Cross / herb / glow |

## Deliverable checklist

- [ ] 8 icons, 48×48, transparent PNG
- [ ] Filenames: `levitation.png`, `fire.png`, `illusion.png`, `swimming.png`, `dexterity.png`, `weakness.png`, `copy.png`, `healing.png`
- [ ] Consistent visual language (same stroke weight, same color temperature per "school" if you want to group them)

Drop in `game/public/assets/spells/`.

A full-screen **cast animation** per spell is **not** V1 scope — reserve for post-launch polish.
