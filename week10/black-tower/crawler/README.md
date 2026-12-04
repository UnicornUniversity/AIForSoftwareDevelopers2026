# Black Tower crawler

A rule-following robot that explores the 655-scene gamebook *Black Tower* and
finds a route to the victory paragraph (scene 655). It reads the cartridge
(`../scenes.json`) and the hand-audited `knowledge.yaml`; it does **not** use
the `game/` runtime or its UI.

## Start modes

The crawler has two combat modes and several run modes. They compose freely —
for example, `--sweep --god-mode` sweeps all 36 starting rolls with every fight
auto-won.

### Combat modes

- **Realistic (default).** Fights are resolved by Monte Carlo over the real
  combat rules; the replay re-rolls dice and carries strength between fights.
  This is the honest answer to "does this route survive?".
- **God mode (`--god-mode`).** Every fight ends in player victory with
  strength preserved. Both the planner's estimate and the replay treat
  combat as free, so the only remaining risks are ability checks (LUCK /
  CHARM rolls) and gates. Use this to isolate the puzzle layer from the
  dice layer, or to confirm a route is reachable in principle.

### Run modes

```bash
python crawl.py --check                 # validate data + world model
python crawl.py                         # plan, replay 10k times, write report
python crawl.py --start 9 --replays 10000
python crawl.py --start 6 --pair 2,4    # reproduce one sweep row exactly
python crawl.py --sweep                 # evaluate all 36 starting rolls
python crawl.py --god-mode              # every fight auto-wins (realistic rolls elsewhere)
python crawl.py --sweep --god-mode      # 36-roll sweep with free combat
python crawl.py --no-report             # JSON + Markdown only
python crawl.py --open                  # open the report in a browser
```

Outputs land in `out/`:

| File | What it is |
| --- | --- |
| `journey.json` | route, per-step state, milestones, explanations, replay stats |
| `journey.md` | the same walkthrough as Markdown |
| `report/INDEX.html` | self-contained ECharts report (`file://` works) |
| `start-sweep.json` | one row per 2d6 starting roll (`--sweep`) |

The report accepts `?step=N` to jump to a paragraph on the route and `?world=1`
to open with the full scene graph instead of the route-only view.

## Model

Three design choices shape the result.

**Augmented world model.** The cartridge encodes ordinary exits and explicit
item jumps, but the parser cannot see jumps that exist only in prose. The
crawler merges two sources:

- `derived` gates — target = scene id + item modifier, restricted to the item
  catalog (`blacktower/derive.py`);
- `override` gates — hand-audited corrections in `knowledge.yaml` (flags,
  prose-only jumps, consumed items, choice patches).

Every gate reports its provenance (`data`, `derived`, `override`, `rules`), so a
reader can tell what the book says from what the model inferred.

**Maximum probability.** Search minimises risk, where each probabilistic event
costs `-log(p)`. Fights are priced by Monte Carlo over the real combat rules
(Strike Power = 2d6 + DEXTERITY, every enemy attacks, spells
Copy/Dexterity/Weakness). The
planner then replays the chosen paragraph list 10,000 times with dice re-rolled
and strength carried between fights. The report shows both numbers, because
they answer different questions: the estimate ranks routes, the replay says
how often this exact route actually survives.

**Best of 36.** `--sweep` tries every 2d6 starting roll. `search_starts()`
picks the luckiest dice pair for each stat line (doubles cross one luck square
instead of two); `initial_states()` keeps all 36 pairs.

## How a plan is built

`Planner` (`blacktower/planner.py`) runs three phases:

1. **Backward capability labels.** A Dijkstra-style pass over `choices` and
   gates labels each scene with the Pareto-minimal sets of items and flags
   needed to reach a victory scene. Combat and spell hops add cost.
2. **Item errands.** The labels at the start name candidate item sets, e.g.
   `{+200, +214}`. Each errand is an ordinary search whose goal is *carry the
   modifier*, so the leg is executable, not a sketch.
3. **Goal search.** From the state the last errand ended in, a risk-minimising
   best-first search reaches scene 655.

Plans whose fetched items are never spent are rejected, and ties are broken by
fewer steps.

## Modules

| Module | Responsibility |
| --- | --- |
| `blacktower/data.py` | load and normalise `scenes.json` |
| `blacktower/derive.py` | derive item-jump gates from the catalog |
| `blacktower/world.py` | merge cartridge + knowledge; one gate/choice API |
| `blacktower/combat.py` | rules-faithful Monte Carlo with a deterministic cache |
| `blacktower/rules.py` | `State`, step expansion, spells, offerings, recoveries |
| `blacktower/search.py` | risk-based best-first search, Pareto frontiers |
| `blacktower/planner.py` | capability labels, errands, plan assembly |
| `blacktower/journey.py` | milestones, explanations, Markdown |
| `blacktower/replay.py` | 10k-run dice replay and per-fight rates |
| `blacktower/report.py` | static ECharts site |
| `crawl.py` | CLI |

## The route it finds

The current winner uses the **right branch** and two items:

| Item | Where | Why |
| --- | --- | --- |
| golden orange `+200` | 336 | unlocks 275 → 475 (princess awake) |
| gold ring `+214` | 356 | unlocks 388 → 602 (Barlad dies) |

Then 475 gives `princess_awake`, 602 gives `wizard_dead`, and 169 → 655 ends
the book. The left branch (amulet `+217`) reaches the same gate at 275 but
cannot reach 336; branch exclusivity forces the choice early.

Combat is the real bottleneck: LION (257), TROLL (356), HARPY (553). The
planner's estimate is optimistic relative to the replay because it prices each
fight at the plan's median strength, while the replay carries actual losses
forward. Treat the replay number as the honest one.

The sweep changes which character the robot prefers. Strike Power is
`2d6 + DEXTERITY`; STRENGTH is hit points. The best roll is therefore **sum 6**
(dice 3+3): `STR 20 / DEX 11 / CHARM 6`, five luck squares. It is estimated at
**92.5%** and survives **85.7%** of 10,000 replays, with per-fight rates of
98.6% (lion), 97.7% (troll), and 89.0% (harpy). The obvious "strong" roll,
sum 9 (`STR 24 / DEX 8`), reaches only about 22% by estimate and 17.8% in
replay. The robot picks agility over muscle because the fight rules make
DEXTERITY the attack stat.

`auto` reads `out/start-sweep.json` when it exists and uses the winning roll;
without a sweep it falls back to sum 9. Ties go to more luck squares, then
higher CHARM, so the reported best start is `3+3` rather than an equally
likely pair with four luck squares. The sweep halves the fight samples
(`--samples 400` gives 200 per fight) to keep 36 solves tractable, so treat its
percentages as a ranking signal; the final crawl replays the winner at full
sample count, which is why the report says 92.5% where the sweep says 95.1%.

## Not modelled

- `arms_triggers` (delayed prose-triggered jumps) are not executed.
- Scene 40's phased knight sub-outcomes are not modelled.
- Luck-square restoration at 336 is rolled but not tracked as a resource.
- Free items without a printed `(+/- N)` are invisible to the model.
- `available_combat_spells` is trusted as the parser emits it.

The route never relies on any of these; they are listed in the report as
caveats rather than silently ignored.

## Tests

```bash
python -m pytest tests -q
```

The suite checks the cartridge invariants, the audited gate set, starting
stats, ring-gated expansion, deterministic combat, capability labels, and the
milestone summary format. It does not solve the book; that is `crawl.py`'s job.
