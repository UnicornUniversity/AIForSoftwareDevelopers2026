# Item icons

49 unique items from `entities.json`. Each needs **one 48×48 icon** (transparent PNG; placeholder = flat color square with text label).

The **ID** column is the engine key — exact `entities.json` name, lowercase, used verbatim for asset lookup (spaces → underscores, e.g. `bronze_whistle.png`).

The **Modifier** column is the hidden-path paragraph offset the book attaches to the item. It's shown here only so you can see which items are "mechanically live" (used by the parser) versus narrative-only.

## Weapons and tools

| ID | Modifier | Scenes |
|---|---|---|
| sword | -177 | 126, 414 |
| whip | -24 | 639 |
| rope | 172 | 639 |
| flint | 111 | 573 |
| tinderbox | 111 | 187 |
| lamp | 10 | 187 |
| is a candlestick | 277 | 639 |
| skeleton key | -156 | 448 |
| small copper key | -164 | 620 |
| black arrow | 55 | 471 |
| bronze whistle | -214 | 290, 484, 620, 626, 652 |
| elegant bronze whistle | -214 | 8, 623 |
| silver whistle | 313 | 239 |
| golden whistle | 156 | 34, 189, 520 |

> **Note.** `is a candlestick` is an extractor artifact (parsing picked up a leading verb). Render as "candlestick" in the UI; the ID stays as-is for data stability.

## Jewelry and treasure

| ID | Modifier | Scenes |
|---|---|---|
| silver ring | -105 | 187 |
| ruby on your finger | 49 | 196 |
| splendid diamond | -189 | 189 |
| gold necklace | 152 | 384 |
| silver bracelet | 76 | 448 |
| copper bracelet | 223 | 484 |
| golden amulet | 217 | 108 |
| amulet | -131 | 528 |
| gilded case | -251 | 187 |
| gold oyster | 193 | 448 |

## Charms and magical items

| ID | Modifier | Scenes |
|---|---|---|
| small mirror | -83 | 34 |
| little mirror | -83 | 520 |
| stork feather | -28 | 66, 335, 453 |
| peacock feather | 206 | 414, 436 |
| dragon's claw | -382 | 67 |
| flying falcon | 45 | 408 |
| golden orange | 200 | 336 |
| leaf of vendoria | 67 | 484 |
| goddess of death orroba | 109 | 335 |
| shape of a leaf | 29 | 563 |
| shiny piece of metal | -77 | 448 |

## Mundane finds

| ID | Modifier | Scenes |
|---|---|---|
| elegant ivory comb | -255 | 349 |
| horse blanket | 59 | 448 |
| fox pelt | 17 | 367 |
| deer hide | -81 | 464 |
| shabby crimson jacket | 58 | 187 |
| beautiful piece of wood | -46 | 448 |
| cup with dice | -78 | 484 |
| wealth is a rosary | -187 | 281 |

## Extractor artifacts (not real inventory items)

These appear in the item catalog because of regex over-matching in the parser. The engine will suppress them from the inventory UI — you do **not** need to produce icons for these:

| ID | Reason it's an artifact |
|---|---|
| black castle | Phrase from narrative, not an item |
| backpack | Starting-kit item, not a pickup (handled by rules) |
| flask with you | Starting-kit item, not a pickup |
| king's neck | Scene text, not an item |
| pockets | Scene text, not an item |
| finger | Scene text, not an item |

See `parsing-rules.md` → KNOWN DIVERGENCES for the full list.

## Deliverable checklist

- [ ] ~43 icons (49 total − 6 artifacts), 48×48, transparent PNG
- [ ] Filenames: lowercase ID with spaces → underscores and punctuation dropped (e.g. `bronze_whistle.png`, `dragons_claw.png`)
- [ ] Readable at 32×32 (the inventory panel may downscale)

Drop in `game/public/assets/items/`.
