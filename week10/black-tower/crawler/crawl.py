"""Command-line entry point for the Black Tower crawler.

Examples
--------
    python crawl.py --check
    python crawl.py --start 9
    python crawl.py --start 9 --replays 10000
    python crawl.py --sweep --candidates 2 --time-limit 15
    python crawl.py --god-mode               # every fight auto-wins

Run from ``crawler`` (or point ``PYTHONPATH`` at it).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
import webbrowser
from pathlib import Path

from blacktower.combat import FightSimulator
from blacktower.journey import build_journey, write_journey
from blacktower.planner import Planner, requirement_labels
from blacktower.replay import replay_plan
from blacktower.report import write_report
from blacktower.rules import start_state
from blacktower.world import World

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE / "out"


def log(message: str) -> None:
    print(message, flush=True)


# ---------------------------------------------------------------------------
# --check
# ---------------------------------------------------------------------------

def check(world: World) -> int:
    from collections import Counter

    from blacktower.planner import capability_providers

    log(f"scenes: {len(world.cartridge.scenes)}")
    log(f"victory: {sorted(world.cartridge.victory_ids)}")
    log(f"game over: {len(world.cartridge.game_over_ids)} scenes")
    gates = world.all_gates()
    provenance = Counter(gate.source for gate in gates)
    log(f"gates: {len(gates)} ({dict(provenance)})")
    for gate in sorted(gates, key=lambda g: (g.scene, g.target)):
        log(
            f"  {gate.scene:3} -> {gate.target:3}  "
            f"{gate.source:8}  "
            f"{'flag ' + gate.requires_flag if gate.requires_flag else ''}"
            f"{'item ' + format(gate.requires_modifier, '+d') if gate.requires_modifier is not None else ''}"
            f"  {gate.label}"
        )
    providers = capability_providers(world)
    log(f"capability providers: {len(providers)}")
    for capability in (("item", 200), ("item", 214), ("item", 217), ("flag", "princess_awake")):
        log(f"  {capability}: {sorted(providers.get(capability, ()))}")
    labels = requirement_labels(world)
    log(f"requirement labels cover {len(labels)} scenes")
    start_labels = labels.get(1, [])
    log(f"start labels: {len(start_labels)}")
    for caps, cost in start_labels[:6]:
        log(f"  cost {cost:5.2f}  {sorted(caps)}")
    ok = (
        len(world.cartridge.scenes) == 655
        and bool(world.cartridge.victory_ids)
        and bool(gates)
        and bool(start_labels)
    )
    log(f"check: {'ok' if ok else 'FAILED'}")
    return 0 if ok else 1


# ---------------------------------------------------------------------------
# crawl
# ---------------------------------------------------------------------------

def _best_sweep_row(out_dir: Path) -> dict | None:
    """Pick the winner of a previous ``--sweep``, if one exists.

    Ties on probability go to the roll with more luck squares, then more CHRM.
    Rows produced before ``pair`` was recorded are reconstructed from ``luck``:
    the crossed squares are exactly the dice.
    """
    path = out_dir / "start-sweep.json"
    if not path.exists():
        return None
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    rows = [row for row in rows if row.get("probability") is not None]
    if not rows:
        return None
    for row in rows:
        if not row.get("pair"):
            missing = sorted(set(range(1, 7)) - set(row.get("luck") or ()))
            if len(missing) == 1:          # a double crosses one square
                missing = missing * 2
            row["pair"] = missing
    rows.sort(
        key=lambda row: (
            row["probability"],
            len(row.get("luck") or ()),
            row.get("charm", 0),
        ),
        reverse=True,
    )
    return rows[0]


def run_crawl(args, world: World) -> dict:
    fights = FightSimulator(samples=args.samples, seed=args.seed, god_mode=args.god_mode)
    planner = Planner(world, fights)
    pair = None
    if args.pair:
        try:
            first, second = (int(part) for part in args.pair.replace("+", ",").split(","))
        except ValueError:
            raise SystemExit("--pair must be two dice, e.g. 2,4") from None
        if not (1 <= first <= 6 and 1 <= second <= 6):
            raise SystemExit("--pair dice must be 1..6")
        pair = (first, second)
        if args.start != "auto" and first + second != int(args.start):
            raise SystemExit(f"--pair {first}+{second} does not sum to --start {args.start}")
    if args.start == "auto":
        best = _best_sweep_row(args.out)
        if best is not None:
            first, second = best["pair"]
            pair = (first, second)
            start = start_state(first + second, pair)
            start_label = (
                f"auto → best of 36: dice {first}+{second} "
                f"(STR {start.strength} / DEX {start.dexterity} / "
                f"CHARM {start.charm})"
            )
        else:
            start = start_state(9)          # fallback: strongest sword arm, STR 24
            start_label = "auto → sum 9 (STR 24 / DEX 8 / CHARM 7)"
    else:
        start = start_state(int(args.start), pair)
        dice = f" dice {pair[0]}+{pair[1]}" if pair else ""
        start_label = (
            f"sum {args.start}{dice} "
            f"(STR {start.strength} / DEX {start.dexterity} / CHARM {start.charm})"
        )

    attempts = []

    def on_candidate(items, cost, plan):
        entry = {
            "items": sorted(items),
            "label_cost": None if math.isinf(cost) else round(cost, 3),
            "success": plan is not None,
            "risk": None if plan is None else round(plan.risk, 4),
            "probability": None if plan is None else round(plan.probability, 6),
        }
        attempts.append(entry)
        log(
            f"  candidate items={sorted(items)} label_cost={entry['label_cost']} -> "
            + ("no plan" if plan is None else f"risk={entry['risk']:.3f} p={entry['probability']:.4f}")
        )

    began = time.perf_counter()
    plan = planner.solve(
        start,
        max_candidates=args.candidates,
        max_expansions=args.max_expansions,
        time_limit=args.time_limit,
        on_candidate=on_candidate,
    )
    elapsed = time.perf_counter() - began
    if plan is None:
        raise SystemExit("No plan found. Try --candidates or --max-expansions.")

    journey = build_journey(world, plan, start_label=start_label, objective=args.objective)
    if args.replays:
        replay = replay_plan(world, plan, runs=args.replays, seed=args.seed, god_mode=args.god_mode)
        journey["replay"] = replay.as_dict()
        journey["totals"]["empirical_probability"] = round(replay.rate, 6)
    journey["crawl"] = {
        "start": args.start,
        "pair": list(pair) if pair else None,
        "start_stats": {
            "strength": start.strength,
            "dexterity": start.dexterity,
            "charm": start.charm,
            "luck": sorted(start.luck),
        },
        "seed": args.seed,
        "samples": args.samples,
        "max_expansions": args.max_expansions,
        "time_limit": args.time_limit,
        "candidates": args.candidates,
        "god_mode": args.god_mode,
        "elapsed_seconds": round(elapsed, 2),
        "attempts": attempts,
    }
    return journey


def print_plan(journey: dict) -> None:
    totals = journey["totals"]
    log("")
    log(f"plan: {totals['steps']} steps, risk {totals['risk']:.3f}, "
        f"estimated p={totals['probability']:.2%}")
    if "replay" in journey:
        replay = journey["replay"]
        log(f"replay: {replay['wins']}/{replay['runs']} wins "
            f"({replay['rate']:.2%})")
        for fight in replay["fights"]:
            log(f"  fight {fight['scene']:3}: {fight['wins']}/{fight['attempts']} "
                f"({fight['rate']:.1%})")
    log("")
    for milestone in journey["milestones"]:
        log(f"  {milestone['index']:2}. {milestone['title']} "
            f"[{milestone['kind']}] scene {milestone['scene']}"
            f"{' -> ' + str(milestone['target']) if milestone['target'] else ''}")


def sweep(args, world: World) -> int:
    """Evaluate every 2d6 starting roll, one plan each."""
    fights = FightSimulator(samples=max(40, args.samples // 2), seed=args.seed, god_mode=args.god_mode)
    planner = Planner(world, fights)
    rows = []
    pairs = [(a, b) for a in range(1, 7) for b in range(1, 7)]
    for index, (a, b) in enumerate(pairs, 1):
        start = start_state(a + b, (a, b))
        began = time.perf_counter()
        plan = planner.solve(
            start,
            max_candidates=args.candidates,
            max_expansions=min(args.max_expansions, 80_000),
            time_limit=min(args.time_limit, 20.0),
        )
        row = {
            "start": index,
            "pair": [a, b],
            "sum": a + b,
            "strength": start.strength,
            "dexterity": start.dexterity,
            "charm": start.charm,
            "luck": sorted(start.luck),
            "probability": None if plan is None else round(plan.probability, 6),
            "risk": None if plan is None else round(plan.risk, 4),
            "steps": 0 if plan is None else plan.depth,
            "seconds": round(time.perf_counter() - began, 1),
        }
        rows.append(row)
        log(
            f"start {index:2}/36  STR {row['strength']:2} DEX {row['dexterity']:2} "
            f"CHARM {row['charm']:2}  luck {row['luck']} -> "
            + ("no plan" if plan is None else f"p={row['probability']:.2%}")
        )
    rows.sort(
        key=lambda entry: (
            entry["probability"] if entry["probability"] is not None else -1,
            len(entry["luck"]),
            entry["charm"],
        ),
        reverse=True,
    )
    out = args.out / "start-sweep.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    log("")
    log(f"best start: {rows[0]}")
    log(f"wrote {out}")
    return 0


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rule-following explorer for Black Tower")
    parser.add_argument("--check", action="store_true", help="validate data + world model and exit")
    parser.add_argument("--sweep", action="store_true", help="evaluate all 36 starting rolls")
    parser.add_argument("--start", default="auto", help="stat sum 2..12, or 'auto' (default)")
    parser.add_argument("--pair", default="", help="the two dice for --start, e.g. 2,4 (sets the luck squares)")
    parser.add_argument("--objective", default="Reach scene 655 and end the book")
    parser.add_argument("--seed", type=int, default=655)
    parser.add_argument("--samples", type=int, default=120, help="Monte Carlo samples per fight")
    parser.add_argument("--candidates", type=int, default=6, help="item-set plans to try")
    parser.add_argument("--max-expansions", type=int, default=150_000)
    parser.add_argument("--time-limit", type=float, default=30.0, help="seconds per search leg")
    parser.add_argument("--replays", type=int, default=10_000)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--god-mode", action="store_true", help="every fight is a guaranteed win (strength preserved)")
    parser.add_argument("--no-report", action="store_true")
    parser.add_argument("--open", action="store_true", help="open the report when done")
    args = parser.parse_args(argv)

    world = World()
    if args.check:
        return check(world)
    if args.sweep:
        return sweep(args, world)

    log(f"loaded {len(world.cartridge.scenes)} scenes, {len(world.all_gates())} gates "
        f"({sum(1 for g in world.all_gates() if g.source == 'override')} hand-audited)")
    journey = run_crawl(args, world)
    print_plan(journey)

    args.out.mkdir(parents=True, exist_ok=True)
    write_journey(journey, args.out)
    log(f"wrote {args.out / 'journey.json'} and {args.out / 'journey.md'}")

    if not args.no_report:
        index = write_report(world, journey, args.out / "report")
        log(f"wrote {index}")
        if args.open:
            webbrowser.open(index.as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
