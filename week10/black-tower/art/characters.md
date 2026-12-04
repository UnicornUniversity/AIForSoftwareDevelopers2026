# Character portraits

Named non-combat NPCs the player interacts with. Each needs **one portrait** (256×256 recommended; placeholder = flat color panel with name).

Portraits appear in dialogue scenes layered over the backdrop. Combat enemies live in `enemies.md` instead — characters here are story NPCs.

| ID | Appears | Notes |
|---|---|---|
| king | Prologue (throne room, briefing) and palace framing scenes | Elgariol's monarch; dignified, royal |
| mailin | Prologue (spell training, before the forest) | White Circle mage, the astrologer who teaches the 10 spells |
| princess | Victory scene (waking from enchanted sleep) | The rescue objective |
| herald | Escort to the forest edge (prologue tail) | Minor NPC, one portrait |
| barlad-dert | Final confrontation scene(s) | **Also an enemy sprite** in `enemies.md` — same character. A separate full-face portrait is still useful for his pre-fight dialogue; the sprite handles the combat view. |

## Deliverable checklist

- [ ] 5 portraits, 256×256 (or larger — portraits are shown large, upscaling placeholders is fine)
- [ ] Transparent background preferred so UI frames can underlay them
- [ ] Filenames: `king.png`, `mailin.png`, `princess.png`, `herald.png`, `barlad_dert.png`

Drop in `game/public/assets/portraits/`.
