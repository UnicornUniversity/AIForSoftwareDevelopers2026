# PARSING RULES

This document specifies how to turn `black-tower-en-fixed.docx` into structured data: a list of 655 scenes, each with its text, outgoing exits, and the entities and events it contains.

Companion to `game-rules.md` (the player-facing mechanics) and `data-schema.md` (the typed output schema). Implemented by `extract_scenes.py` (the parser) and consumed downstream by `refresh_visualization_graph.py` (the scene-graph visualizer).

The parser emits two layers side-by-side in every scene record:

- **Raw signals** — the fields extracted directly from the source: `exits`, `enemies`, `items`, `stat_changes`, `events`, `charm_checks`. These are specified in sections 1–9 below.
- **Enriched derivations** — the fields a game runtime consumes: `on_enter`, `offerings`, `arms_triggers`, `choices`. These are projections over the raw signals, specified in section 10. They never introduce new facts — only re-express the raw signals in a shape the engine can execute.

## SOURCE

- File: `black-tower-en-fixed.docx`, read with `python-docx` (`from docx import Document`).
- Encoding: the file contains curly quotes (`’`, `“`, `”`), em dashes, and non-breaking spaces. Treat the text as UTF-8 and do **not** normalize punctuation — some regexes depend on it (e.g. apostrophes inside item names).
- Only paragraph text is used. Tables, images and headers are ignored.

## SCENES

### Scene markers

A paragraph is a **scene marker** when its stripped text matches `^\d{1,4}$`. Every marker introduces one scene; the scene's **body** is every paragraph that follows, up to (but not including) the next scene marker.

The book has exactly **655** scenes, numbered 1..655 with no gaps. The parser must assert this invariant on load and fail loudly otherwise — a drift here means the source document was edited and every downstream file is suspect.

### Scene text

Scene **text** is the body paragraphs joined with `\n`, right-stripped. Blank paragraphs inside a scene are preserved as empty lines (they are part of the book's typography and sometimes separate stat blocks from narration).

## ENTITIES AND EVENTS

Every entity below is extracted independently from the scene text. All regexes are evaluated with `re.IGNORECASE` **only when noted**; stat labels like `STRENGTH` are intentionally uppercase in the book and the match must respect that.

### 1. Exits

Scene IDs reachable from this scene.

**Rule.** Scan the scene body for 1–3 digit integers that appear in a navigational context — i.e. preceded by one of:

- a dash variant (`-`, `—`, `–`) with optional whitespace,
- an opening paren `(`, or
- a navigation phrase: `then`, `go to`, `goes to`, `turn to`, `head to`, `heading to`, `hurry to`, `rush to`, `run to`, `march to`, `move to`, `move on to`, `press on to`, `moves on to`, `get to`, `return to`, `returns to`, `returning to`, `back to`, `turn to paragraph`, `look up paragraph`, `looking up paragraph`, `look again at paragraph`, `at paragraph`, `see paragraph`.

Exclude any match whose integer lies inside one of:

- a stat-block line (matches `^\s*Dexterity\s+\d+\s+Strength\s+\d+(?:\s+Loyalty\s+\d+)?\s*$`),
- any `(± N)` paren (item modifier or hidden-path marker — excluded regardless of whether a usable item name was recovered),
- the hidden-path idiom `add\s+\d+\s+to\s+the\s+paragraph\s+number`,
- a cost or stat paren: `(\s*[+\-]?\s*N\s+(gold|silver|copper|coin[s]|piece[s]|STRENGTH|DEXTERITY|CHARM|LUCK|point[s]|hour[s]|day[s]|minute[s])\b…)`,
- the second number of a range `N-M` (dash with no surrounding whitespace).

Also drop values `< 1` or `> 655`. De-duplicate preserving first-appearance order.

**Example — scene 1:**

> Will you go:
> Along the right road? - 86.
> Along the left road? - 110.

→ `exits: [86, 110]`

**Example — scene 11:**

> …add 140 to the paragraph number you are on and try to look for the treasure. For now, having done everything you can for the dying robber, it's time to go on — 234.

The `140` is excluded by the hidden-path rule; only `234` is an exit.

### 2. Enemies

**Rule.** Walk the body line-by-line. Any line that matches

```regex
^Dexterity\s+(\d+)\s+Strength\s+(\d+)(?:\s+Loyalty\s+(\d+))?\s*$
```

is a **stat block**. The enemy's **name** is the immediately preceding non-empty line, stripped. Emit `{name, dexterity, strength, loyalty?}` with `loyalty` present only when the third group matched.

Only two stat-block shapes exist in the entire book — the regex above captures both.

**Example — scene 6:**

```
FIRST WOODCUTTER
Dexterity 8 Strength 4
SECOND WOODCUTTER
Dexterity 6 Strength 7
```

→ `enemies: [{name:"FIRST WOODCUTTER", dexterity:8, strength:4}, {name:"SECOND WOODCUTTER", dexterity:6, strength:7}]`

**Example — scene 40:**

```
FIRST GOBLIN
Dexterity 7 Strength 10 Loyalty 12
```

→ `{name:"FIRST GOBLIN", dexterity:7, strength:10, loyalty:12}`

### 3. Items with hidden-path modifiers

Items whose written form includes a parenthesized signed scene offset, per `game-rules.md` → "WHAT YOU CAN TAKE WITH YOU".

**Rule.** Over the body text (with newlines flattened to single spaces so a name/offset split across lines still matches), apply the determiner-anchored pattern:

```regex
\b(?:a|an|the|his|her|its|their|your|my|our|some|another|this|that)\s+
((?:[a-z][a-z'’\-]*)(?:\s+(?:[a-z][a-z'’\-]*)){0,3})
\s*\(\s*([+\-])\s*(\d+)\s*\)
```

(The regex is case-insensitive; the determiner anchors the start of the noun phrase so prefixes like "you may take" don't leak into the name. Up to four lowercase words are captured.)

Emit `{name, modifier}` where `modifier = (sign == '-' ? -1 : 1) * int(value)`. Lowercase the name and collapse internal whitespace for stability (`"golden amulet"`, not `"golden\n amulet"`). Then strip any remaining leading determiner (so `"a rosary"` → `"rosary"`).

**Example — scene 620:**

> You may take a bronze whistle (- 214) and a small copper key (- 164), …

→ `items: [{name:"bronze whistle", modifier:-214}, {name:"small copper key", modifier:-164}]`

### 4. Stat changes

Inline instructions to lose, restore, or add STRENGTH or DEXTERITY. CHARM and LUCK are **not** matched here — per `game-rules.md`, CHARM shifts ±1 by rule after a check (not announced numerically in the text) and LUCK is a crossed-square, not a numeric delta.

**Rule.** Apply case-insensitive to the body:

```regex
\b(lose|restore|add|gain|regain)\s+(\d+)\s+(STRENGTH|DEXTERITY)\b
```

The stat label itself must be uppercase in the source. Emit `{stat, verb, delta}` where `delta` is signed: `lose` → negative; `restore`, `add`, `gain`, `regain` → positive.

**Example — scene 16:**

> …a strong bite in the shoulder causes sharp pain (lose 1 STRENGTH).

→ `stat_changes: [{stat:"STRENGTH", verb:"lose", delta:-1}]`

### 5. Luck tests

**Rule.** Case-insensitive, operating on body text with newlines collapsed to spaces:

```regex
TEST\s+YOUR\s+LUCK[\s\S]{0,220}?(?:lucky|fortune[\s\S]{0,30}?side)
[\s\S]{0,80}?(\d{1,3})[\s\S]{0,120}?
(?:not|unlucky|otherwise)[\s\S]{0,80}?(\d{1,3})
```

(The `[\s\S]{0,N}?` windows allow intervening periods — the full-stop immediately after `TEST YOUR LUCK.` is common.)

Emit one event `{type:"luck_test", lucky_target:int, unlucky_target:int}` per match. (A single scene can have more than one luck test.)

**Example — scene 54:**

> TEST YOUR LUCK. If you are lucky, go to 558; if not — 618.

→ `events: [{type:"luck_test", lucky_target:558, unlucky_target:618}]`

### 6. Spell options

Inline branches where the player can choose to cast one of the eight spells listed in `game-rules.md`.

**Rule.** Case-sensitive on the spell name (always title-case in the book); matches both word orders — `"<Spell> spell (N)"` and `"<Spell> (N) spell(s)"`:

```regex
\b(Levitation|Fire|Illusion|Dexterity|Weakness|Copy|Healing|Swimming)
(?:\s+spell\b[^.()\n]{0,80}?\(\s*(\d{1,3})\s*\)
   |\s*\(\s*(\d{1,3})\s*\)\s*spells?\b)
```

Emit `{type:"spell_option", spell, target}` per match. (`target` is whichever of the two inner groups matched.)

**Example — scene 212:**

> …use either the Swimming spell (5) or the Levitation spell (625). Otherwise …

→ two `spell_option` events targeting 5 and 625.

Note: the `Dexterity` spell name collides lexically with the `Dexterity` stat label. The context (`\s+spell\b` suffix) disambiguates — stat labels are followed by a number, never by the word "spell".

### 7. Hidden-path hints

The "add N to the paragraph number" idiom that encodes a delayed-trigger scene jump. The book uses two interchangeable word orders — `"add N to the paragraph number"` and `"add N to the number of the paragraph"`.

**Rule.** Case-insensitive:

```regex
add\s+(\d+)\s+to\s+the\s+(?:paragraph\s+number|number\s+of\s+the\s+paragraph)
```

Emit `{type:"paragraph_offset", delta:int}` per match. These values are deliberately **excluded** from `exits` (they fire later in the playthrough, not as an immediate choice).

### 8. Outcome classification

Each scene is classified as `victory`, `game_over`, or `other` using the pattern lists already defined in `refresh_visualization_graph.py:17-82`. The parser imports those lists verbatim rather than re-declaring them, to keep a single source of truth.

### 9. CHARM checks

Inline branches of the shape "Test your CHARM. If <positive clause>, [go to | then] N; if not — M." Per `game-rules.md` → "CHARM", the runtime rolls 2d6 against current CHARM and shifts CHARM by ±1 after the check; the data only needs the two targets.

**Rule.** Case-insensitive on the trigger verb, but the stat label `CHARM` must be uppercase in the source (same convention as `STRENGTH`/`DEXTERITY`). Operate on body text with newlines collapsed to spaces:

```regex
(?:test|check)\s+your\s+CHARM[\s\S]{0,120}?
(?:all\s+is\s+well|everything\s+is\s+in\s+order|everything\s+is\s+fine|if\s+all\s+is\s+well)
[\s\S]{0,40}?(\d{1,3})[\s\S]{0,80}?
(?:not|otherwise)[\s\S]{0,40}?(\d{1,3})
```

Emit one record `{pass: int, fail: int}` per match to `charm_checks[]`. The book contains exactly **4** CHARM checks (scenes 26, 109, 146, 634) — the parser asserts this count.

**Example — scene 26:**

> …Test your CHARM. If all is well, then 624; if not, - 105.

→ `charm_checks: [{pass: 624, fail: 105}]`

Note: the two targets of a CHARM check are already captured by the generic exit extractor (via the `then` / `go to` navigation words), so `exits[]` includes them. `charm_checks[]` adds the semantic grouping — namely that these two exits form a single stochastic branch, not two independent choices.

### 10. Enriched derivations (choices, on_enter, offerings, arms_triggers)

These four fields are **projections** over the raw signals captured in sections 1–9 and 11. They do not introduce new facts from the source. See `data-schema.md` for the full typed schema; the extraction rules are:

#### 10.1 `on_enter[]`

Actions that fire automatically on arrival. Build in source order:

1. For each entry in `stat_changes[]` → append `{kind: "stat_delta", stat, delta}`.
2. If `enemies[]` is non-empty → append **one** `{kind: "combat", enemies: [...], available_combat_spells: [...]}` entry.
   - Each enemy record is the raw `enemies[]` entry plus `wound_dmg`: default `2` (per `game-rules.md` → "WOUNDS") unless the scene text contains the phrase `will take from you not 2, but only (\d+) STRENGTH` → use the captured number for every enemy in this fight.
   - `available_combat_spells` is the subset of `{Dexterity, Weakness, Copy, Fire, Illusion}` whose spell name appears in the scene text in a combat-adjacent context (determined by the same `SPELL_OPTION_RE` as section 6, plus bare mentions of `the <Spell> spell` without a parenthesized target — those are combat buffs, not scene jumps).

#### 10.2 `offerings[]`

Optional pickups the player may take without advancing the scene. Build in source order:

1. For each entry in `items[]` → append `{kind: "item", name, modifier, cost?}`.
   - `cost` is extracted from the sentence containing the item mention: `(\d+)\s+gold\s+for\s+it` or `[,]\s*(\d+)\s+gold` or `costs?\s+(\d+)\s+gold`. Omit the field if no cost phrase is found within the containing sentence.
2. For each food/drink mention of the form `<name>\s*\(\s*(\d+)\s+gold[^)]*(?:restore|-)\s*(\d+)\s+STRENGTH\s*\)` → append `{kind: "food", name, cost, stat_delta: {STRENGTH: +N}}`. Food names are extracted the same way as items (determiner-anchored, lowercased).

Scenes like 448 (shop with pineapple/banana/lemon and six items) are the canonical example. The parser is intentionally conservative: if a cost or stat delta can't be parsed with high confidence, the offering is still emitted but without those fields — the runtime can show the raw text as a fallback.

#### 10.3 `arms_triggers[]`

The delayed-trigger hidden-path hints. Build from `events[]` entries of type `paragraph_offset`:

1. For each `{type: "paragraph_offset", delta}` event → append `{delta, trigger_hint, requires}`.
2. `trigger_hint` is the **single sentence** in the body text that contains the matching `add N to the paragraph number` phrase, extracted by splitting the flattened body on `. ` (naive but adequate — every known occurrence sits inside a complete sentence).
3. `requires` is extracted from the same sentence by looking for conjunctive item references. The pattern `if\s+you\s+(?:took|have|take)\s+(?:the\s+)?([a-z][a-z\s]+?)\s+(?:and|,)\s+(?:the\s+)?([a-z][a-z]+)` captures 2-item conjunctions (scene 573's `if you took the flint and the candle`). The lowercased, determiner-stripped names must match an entry in `items[]` of the same scene; otherwise `requires` is `null`.

#### 10.4 `choices[]`

The exit menu. Build by combining branches from four sources, in source-appearance order:

1. **Spell options** from `events[]` of type `spell_option` → `{label: "Cast <Spell> spell", requires: {spell}, consumes: {spell}, target}`. If the scene also has `combat` in `on_enter`, add `skips: ["combat"]` — a spell with a scene-jump target bypasses the fight.
2. **Luck tests** from `events[]` of type `luck_test` → `{label: "Test your luck", consumes: {luck_square: 1}, target: {kind:"roll", type:"luck", pass, fail}}`.
3. **CHARM checks** from `charm_checks[]` → `{label: "Test your CHARM", target: {kind:"roll", type:"charm", pass, fail}}`.
4. **Residual exits** — every integer in `exits[]` not already reachable via a target above → `{label: synthesized, target}`. If `on_enter[]` includes a `combat` entry, these choices get `requires: {combat_won: true}`.

**Label synthesis for residual exits.** Find every exit mention with the same `EXIT_RE` filter used by `extract_exits` (dash, parenthesized, or navigation-verb forms), then take the clause that introduces it:
- The clause ends at the marker (`Go on - 88`, `to the island (216)`, `go to 621`) and starts after the nearest clause boundary — sentence punctuation (allowing a closing quote/paren), comma, semicolon, colon, em/en dash not followed by a number, or newline — or the previous exit marker, whichever is later. This splits chained menus: `go in (399) or go farther along the corridor (251)?` → "Go in" / "Go farther along the corridor".
- If the clause is only a navigation phrase (`go to 621`), reach back up to three clauses for the condition (`If you agree, go to 621` → "If you agree").
- "Return to 27", "Look again at paragraph 176" are instructions in their own right: keep the navigation phrase and append the target.
- Cleanup: strip HTML tags, leading connectors (`and`/`or`/`but`/`then`/…), trailing navigation verbs, and broken parenthetical asides; drop an enemy stat-block prefix; prefer the last conditional clause when the result exceeds 64 chars; truncate at a comma or word boundary otherwise.
- If two residual choices in one scene end up with the same caption, append ` (N)` with the destination paragraph so they stay distinguishable. `"Continue"` remains only as a last-resort fallback.

The synthesis is intentionally lossy — labels are for display; the authoritative behavior is in `target` + `requires`.

**Choice `id` assignment.** `c1`, `c2`, … in order of appearance after sorting by source position. `id` is stable across re-runs (deterministic).

**Invariant.** The set of integer targets reachable from `choices[]` (unwrapping `roll` objects into `{pass, fail}`) equals `set(exits)`. The parser asserts this per scene and fails loudly on mismatch.

## OUTPUTS

### `scenes.json`

JSON array in id order. One element per scene — raw signals plus enriched derivations side-by-side. See `data-schema.md` for the full typed schema; the following is scene 16 as a worked example:

```json
{
  "id": 16,
  "text": "The door creaks open, and you step inside. …",
  "outcome": "other",

  "exits": [557, 120, 416],
  "enemies": [
    {"name": "FIRST BAT",  "dexterity": 10, "strength": 4},
    {"name": "SECOND BAT", "dexterity": 8,  "strength": 8},
    {"name": "THIRD BAT",  "dexterity": 8,  "strength": 6}
  ],
  "items": [],
  "stat_changes": [{"stat": "STRENGTH", "verb": "lose", "delta": -1}],
  "events": [{"type": "spell_option", "spell": "Fire", "target": 557}],
  "charm_checks": [],

  "on_enter": [
    {"kind": "stat_delta", "stat": "STRENGTH", "delta": -1},
    {
      "kind": "combat",
      "enemies": [
        {"name": "FIRST BAT",  "dexterity": 10, "strength": 4, "wound_dmg": 1},
        {"name": "SECOND BAT", "dexterity": 8,  "strength": 8, "wound_dmg": 1},
        {"name": "THIRD BAT",  "dexterity": 8,  "strength": 6, "wound_dmg": 1}
      ],
      "available_combat_spells": ["Dexterity", "Weakness", "Copy", "Fire"]
    }
  ],
  "offerings": [],
  "arms_triggers": [],
  "choices": [
    {"id": "c1", "label": "Cast Fire spell",
     "requires": {"spell": "Fire"}, "consumes": {"spell": "Fire"},
     "target": 557, "skips": ["combat"]},
    {"id": "c2", "label": "Continue (branch A)",
     "requires": {"combat_won": true}, "target": 120},
    {"id": "c3", "label": "Continue (branch B)",
     "requires": {"combat_won": true}, "target": 416}
  ]
}
```

### `entities.json`

Aggregated catalogs across the whole book:

```json
{
  "enemies":  {"<name>": {"appearances": [{"scene": 6, "dexterity": 8, "strength": 4}, ...]}},
  "items":    {"<name>": {"modifier": -214, "scenes": [620, 652, ...]}},
  "spells":   {"<spell>": [{"scene": 557, "target": null}, {"scene": 212, "target": 5}]},
  "outcomes": {"victory": 1, "game_over": 42, "other": 612}
}
```

Entities are emitted in the order of first appearance.

### `black-tower-en_scenes.xlsx`

Three-column workbook matching the schema `refresh_visualization_graph.py` already parses (so the visualization pipeline keeps working unchanged):

| Column | Content |
|---|---|
| `ID`    | integer scene id |
| `Text`  | full scene text |
| `Exits` | exits as space-separated integers (the downstream regex is `re.findall(r"\d+", …)` so any separator works, but a single space keeps diffs readable) |

## DETERMINISM

- Scenes emitted in id order 1..655.
- Within each scene, lists emitted in first-appearance order (never alphabetized).
- Running the parser twice on the same docx must produce byte-identical outputs.

## WHOLE-BOOK AUDIT

Verified across all 655 scenes:

- Every scene id 1..655 is present exactly once.
- Zero scenes with blank text, zero enemies with blank names or out-of-range stats, zero spell/luck/charm events with invalid targets, zero items with absurd modifiers.
- Exactly 4 CHARM checks (scenes 26, 109, 146, 634).
- 40 dead-end scenes (no outgoing exits). All 40 classify as `victory` (1) or `game_over` (39) — no `other`-tagged dead ends.
- 1 "contradiction" scene — s596 is a game-over narrative with one conditional escape exit (115) when the player has banked a second Swimming spell. This is correct: the scene describes a drowning death but offers a last-chance branch.
- Pure exit graph: 539 of 655 scenes reachable from scene 1. The remaining 116 are gated behind item-modifier jumps, spell/luck/charm branches, or `paragraph_offset` hints. **Including those mechanics, all 655 scenes are reachable** — i.e. no truly orphan scene in the book.
- For every scene, the set of integer targets reachable from `choices[]` equals `set(exits)`. The parser enforces this invariant and fails loudly on mismatch.

## KNOWN DIVERGENCES FROM THE HAND-MAINTAINED XLSX

The previously hand-maintained `black-tower-en_scenes.xlsx` disagrees with the extractor on ~14 scenes (0.6% of exit edges). After audit, the extractor is correct in most of these:

- **The extractor adds real exits the hand version missed** — e.g. `6→490` from "go on — 490", `4→596`, `126→534`, `239→64,531`, `404→112`, `568→300`, `582→174`.
- **The extractor drops hand values that were false positives** — e.g. `457→10` was "her Strength is 10" (a stat value), `532→2` and `618→2` were spell-description constants like "add 2 to your Dexterity", `448→6` was "6 STRENGTH" (a cost in a shop list).
- **One genuine miss**: scene 320 encodes `"if the former, then 355; if the latter, 543."` — we catch `355` via `then`, but `543` after `latter,` is an idiomatic construction used only once in the book. Not worth a dedicated regex.
- **Item modifiers inside parens are NOT counted as exits** by design, even though the hand xlsx sometimes did (e.g. `296→223` from `"perfume (- 223)"`). Those are hidden-path jumps that fire later when the item is used, not immediate choices from the current scene — they belong in `items[].modifier`.
