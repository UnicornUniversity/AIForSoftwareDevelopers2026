# Enemy sprites

44 unique enemies from `entities.json`. Each needs **one side-view static sprite** (transparent PNG, placeholder = silhouette with name label is fine).

The **ID** column is the stable key the engine uses — exactly matches the name in `entities.json`. Keep it when naming final asset files (e.g. `FIRST_BAT.png`).

Enemies grouped by art-family so palette-swaps and base-reuse are obvious. The **Reuse hint** column suggests where one base can serve several records.

## Humans

| ID | Scenes | DEX / STR / LOYALTY (first appearance) | Reuse hint |
|---|---|---|---|
| FIRST WOODCUTTER | 6 | 8 / 4 / — | Woodcutter base |
| SECOND WOODCUTTER | 6 | 6 / 7 / — | Woodcutter base (palette-swap) |
| FIRST BANDIT | 123 | — | Bandit base |
| SECOND BANDIT | 123 | — | Bandit base (palette-swap) |
| THIRD BANDIT | 123 | — | Bandit base (palette-swap) |
| FIRST MAN | 374 | — | Generic man base |
| SECOND MAN | 374 | — | Generic man base |
| MERCHANT | 518 | — | — |
| COOK | 604 | — | — |
| CHIEF OF THE GUARD | 65 | — | — |
| FIRST KNIGHT | 628 | — | Knight base |
| SECOND KNIGHT | 628 | — | Knight base (palette-swap) |
| THIRD KNIGHT | 628 | — | Knight base (palette-swap) |
| CAPTAIN OF THE KNIGHTS | 628 | — | Knight base, slight variation |
| GREEN KNIGHT | 112, 309 | — | Green-tinted knight base |
| FIRST GREEN KNIGHT | 183 | — | Green-tinted knight base |
| SECOND GREEN KNIGHT | 183 | — | Green-tinted knight base |
| THE GREEN KNIGHT | 543, 567 | — | Green-tinted knight (named NPC — slight variation ok) |

## Humanoids (evil)

| ID | Scenes | DEX / STR / LOYALTY (first) | Reuse hint |
|---|---|---|---|
| ORC | 33, 499 | 9 / 8 / — | Orc base |
| FIRST ORC | 328, 487, 647 | — | Orc base |
| SECOND ORC | 328, 487, 647 | — | Orc base |
| THIRD ORC | 487, 647 | — | Orc base |
| GOBLIN | 33, 102, 192, 290, 539 | 7 / 8 / 6 | Goblin base |
| FIRST GOBLIN | 40, 532 | 7 / 10 / 12 | Goblin base |
| SECOND GOBLIN | 40, 532, 539 | 7 / 6 / 8 | Goblin base |
| WOOD GOBLIN | 563 | — | Goblin base (forest tint) |
| TROLL | 356 | — | — |

## Beasts

| ID | Scenes | Reuse hint |
|---|---|---|
| SHE-BEAR | 529 | — |
| LION | 257 | — |
| HYENA | 264 | — |
| MONKEY | 215, 651 | — |

## Winged / small

| ID | Scenes | Reuse hint |
|---|---|---|
| FIRST BAT | 16 | Bat base |
| SECOND BAT | 16 | Bat base |
| THIRD BAT | 16 | Bat base |
| HARPY | 553 | — |

## Spiders

| ID | Scenes | Reuse hint |
|---|---|---|
| GIANT SPIDER | 558, 618 | Spider base (large) |
| SPIDER | 606 | Spider base (small) |

## Supernatural

| ID | Scenes | Reuse hint |
|---|---|---|
| DRAGON | 37, 41, 316 | Shared art; stats vary |
| FEMALE VAMPIRE | 93 | — |
| WEREWOLF | 528 | — |
| GHOST | 243 | — |
| SPIRIT OF THE DEAD | 247 | — |
| WATERMAN | 326 | — |

## Boss

| ID | Scenes | Note |
|---|---|---|
| BARLAD DERT | 483 | Final antagonist; shares identity with the character portrait in `characters.md` |

## Deliverable checklist

- [ ] 44 sprites named exactly after the **ID** column (spaces → underscores, e.g. `FIRST_BAT.png`)
- [ ] Transparent background
- [ ] Consistent facing direction (side view, facing left recommended so the player faces right)
- [ ] Target resolution: 256×256 (sprites will be downscaled by the UI; higher-res source is fine)

When ready, drop them in `game/public/assets/enemies/` and the engine will pick them up automatically. Filenames use the ID uppercased with spaces changed to underscores (`FIRST BAT` → `FIRST_BAT.png`).
