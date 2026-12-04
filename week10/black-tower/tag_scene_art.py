#!/usr/bin/env python3
"""Tag every scene with a backdrop tile and enemy sprite overlays.

Reads ``scenes.json`` and writes ``game/scene-art.json`` (the map read by the
game server).  The tagger is deliberately heuristic: scene text is scored
against per-tile keyword patterns, and scenes with no clear setting blend that
weak signal with votes from the scenes that lead into them.  Hand corrections
belong in ``game/scene-art-overrides.json`` -- entries there win over the
heuristic, seed the propagation, and survive re-runs.

Usage (from this directory)::

    python tag_scene_art.py            # write game/scene-art.json
    python tag_scene_art.py --check    # print distribution, write nothing
    python tag_scene_art.py --diff     # show what would change, write nothing

Output is deterministic: scenes are emitted by numeric id, overlays keep the
order in which enemies appear in ``scenes.json``, and ties in propagation are
broken by lowest scene id.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCENES_PATH = ROOT / "scenes.json"
OUT_PATH = ROOT / "game" / "scene-art.json"
OVERRIDES_PATH = ROOT / "game" / "scene-art-overrides.json"

DEFAULT_TILE = "forest-path-day"

# Fallback setting when the text says nothing useful.  Each pattern contributes
# its weight; the highest-scoring tile wins.  Weights are hand-tuned so that a
# concrete noun ("swamp", "throne") outranks a vague one ("room", "trees").
TILE_PATTERNS: dict[str, list[tuple[str, int]]] = {
    "forest-path-day": [
        (r"\bforest\b", 5),
        (r"\b(?:enchanted|inhospitable|deep|dark) forest\b", 3),
        (r"\bwoods?\b|\bwooden\b", 2),
        (r"\btrees?\b", 3),
        (r"\bpath\b", 3),
        (r"\broad\b", 2),
        (r"\btrail\b", 3),
        (r"\bsunlight\b|\bdaylight\b", 2),
        (r"\bbirds?\b", 1),
    ],
    "forest-dense": [
        (r"\bdense (?:forest|wood)", 6),
        (r"\bdeep (?:forest|wood)", 6),
        (r"\bdeeper into the (?:forest|woods)\b", 6),
        (r"\bthick (?:forest|wood)", 5),
        (r"\bthicket\b|\bundergrowth\b", 6),
        (r"\bcanopy\b", 5),
        (r"\bbushes?\b", 3),
        (r"\bimpenetrable\b", 4),
        (r"\btangled\b", 2),
        (r"\bden\b", 5),
    ],
    "forest-clearing": [
        (r"\bclearing\b", 7),
        (r"\bglade\b", 7),
        (r"\bmeadow\b", 7),
        (r"\bopen space\b", 5),
        (r"\bopens? (?:up|out)\b", 3),
    ],
    "forest-night": [
        (r"\bmidnight\b", 6),
        (r"\bnight\b", 4),
        (r"\bmoon(?:light)?\b", 4),
        (r"\bstars?\b", 2),
        (r"\bevening\b|\bdusk\b|\bnightfall\b", 4),
        (r"\b(?:evening|dusk|nightfall)\b[^.!?]{0,40}\broad\b", 6),
        (r"\b(night|dark(?:ness)?) (?:forest|woods?)\b", 6),
    ],
    "swamp": [
        (r"\bswamp\b", 8),
        (r"\bmarsh(?:es|land)?\b", 7),
        (r"\bquagmire\b", 7),
        (r"\bbog\b", 6),
        (r"\bmire\b", 5),
        (r"\bslime\b", 2),
        (r"\breeds?\b", 2),
        (r"\bfetid\b|\bstagnant\b", 4),
        # Boggy ground is often described without the word "swamp".
        (r"\b(?:feet|foot|legs)\b[^.!?]{0,40}\bsuck(?:ed|ing)?\b", 6),
        (r"\bground under (?:your|the) feet\b", 6),
        (r"\bground gives? way\b", 6),
        (r"\bsink(?:ing)? (?:into|up to|beneath)\b", 5),
    ],
    "river-shore": [
        (r"\briver\b", 6),
        (r"\blake\b", 6),
        (r"\bshore\b", 6),
        (r"\b(river|lake) bank\b|\bbank of the (river|lake)\b", 7),
        (r"\bstream\b", 4),
        (r"\bboat\b", 5),
        (r"\bisland\b", 4),
        (r"\bswim(?:ming)?\b", 3),
        (r"\bford\b", 5),
        (r"\bbridge\b", 3),
        (r"\bwater\b", 2),
    ],
    "cave-mouth": [
        (r"\b(?:cave|cavern)[^.!?]{0,40}\b(?:entrance|mouth|opening)\b", 9),
        (r"\b(?:entrance|mouth|opening)[^.!?]{0,40}\b(?:cave|cavern)\b", 9),
        (r"\bmouth of the cave\b", 9),
        (r"\bcave\b|\bcavern\b", 2),
    ],
    "cave-interior": [
        (r"\bcave\b|\bcavern\b", 5),
        (r"\btunnel\b", 5),
        (r"\bgrotto\b", 5),
        (r"\bunderground\b|\bsubterranean\b", 5),
        (r"\bdark(?:ness)?\b", 2),
        (r"\becho(?:es|ing)?\b", 2),
    ],
    "castle-exterior": [
        (r"\bblack castle\b|\bblack tower\b", 5),
        # "the Black Castle" is a destination in many forest scenes; don't let
        # the generic rule double-count it there.
        (r"(?<!black )\bcastle\b", 4),
        (r"\bcitadel\b|\bfortress\b", 6),
        (r"\bbattlements?\b|\bramparts?\b", 6),
        (r"\bmoat\b", 6),
        (r"\btower\b", 3),
        (r"\bcourtyard\b", 4),
        (r"\bgate\b", 2),
    ],
    "castle-corridor": [
        (r"\bcorridor\b", 7),
        (r"\bhallway\b", 7),
        (r"\bpassage(?:way)?\b", 5),
        (r"\bstair(?:case|s|way)?\b", 4),
        (r"\blanding\b", 4),
        (r"\bgallery\b", 3),
        (r"\barchway\b", 3),
    ],
    "castle-chamber": [
        (r"\bchamber\b", 7),
        (r"\broom\b", 3),
        (r"\b(?:empty|small|large|dark) room\b", 4),
        (r"\bhall\b", 5),
        (r"\btower\b", 3),
        (r"\blibrary\b", 10),
        (r"\bbuffet\b|\bdining hall\b", 8),
        (r"\bcellar\b|\bdungeon\b", 5),
        (r"\bwindow\b", 1),
        (r"\bdoor\b", 0),
    ],
    "castle-throne": [
        (r"\bthrone\b", 9),
        (r"\bthrone room\b|\bgreat hall\b", 8),
        # Naming Barlad Dert alone is not evidence (he is discussed all over
        # the book), but the final confrontation opens with him addressing
        # the player in person.
        (r"\bbarlad dert (?:looks|looked|watches|watched)\b", 8),
    ],
    "village": [
        (r"\bvillage\b", 8),
        (r"\btown\b", 7),
        (r"\bsettlement\b", 7),
        (r"\btavern\b|\binn\b", 6),
        (r"\bmarket\b|\bmerchant\b", 4),
        (r"\bkitchen\b", 6),
        (r"\bcook\b", 5),
        (r"\bhuts?\b", 4),
        (r"\bhouse\b", 3),
        (r"\bpeasants?\b|\bbeggar\b", 3),
        (r"\bstreets?\b", 2),
    ],
    "special": [
        (r"\bdream\b", 6),
        (r"\bvision\b", 5),
        (r"\bghost\b|\bphantom\b|\bapparition\b", 8),
        (r"\bspirits?\b", 6),
        (r"\bvampire\b", 8),
        (r"\billusion\b", 5),
        (r"\bsupernatural\b|\botherworldly\b", 7),
        (r"\byou wake\b|\bwake up\b", 6),
        (r"\bsorcer(?:er|ess)\b", 3),
    ],
}

# A direct text signal must clear both bars before it is trusted; otherwise the
# scene inherits from a neighbour.  This is what keeps a stray "room" or
# "door" from turning a forest scene into a castle chamber.
MIN_SCORE = 5
MIN_MARGIN = 2

_COMPILED = {
    tile: [(re.compile(pat, re.IGNORECASE), weight) for pat, weight in pats]
    for tile, pats in TILE_PATTERNS.items()
}

# Choice-menu sentences name places the player may go *next* ("head for ...
# the river (4)"), not where they are now.  A sentence with two or more
# paragraph references is menu text, so drop it; a single trailing reference
# ("...blocked by a door - 24.") only needs trimming.  The opening sentences
# carry full weight; later ones are discounted so a passing mention in lore or
# dialogue ("the swamp swallowed the road") cannot outvote the real setting.
_REF = re.compile(r"\(\s*\d+\s*\)")
_REF_TAIL = re.compile(r"\s*[–—-]\s*\d+\.?\s*$")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")
SETTING_SENTENCES = 5
LATE_SENTENCE_WEIGHT = 0.75


def setting_segments(text: str) -> list[tuple[str, float]]:
    text = " ".join(text.split())
    segments: list[tuple[str, float]] = []
    for sentence in _SENTENCE.split(text):
        if len(_REF.findall(sentence)) >= 2:
            continue
        sentence = _REF_TAIL.sub("", _REF.sub(" ", sentence)).strip()
        if not sentence:
            continue
        weight = 1.0 if len(segments) < 2 else LATE_SENTENCE_WEIGHT
        segments.append((sentence, weight))
        if len(segments) >= SETTING_SENTENCES:
            break
    return segments


def setting_text(text: str) -> str:
    return " ".join(sentence for sentence, _ in setting_segments(text))


def score(text: str) -> dict[str, float]:
    segments = setting_segments(text)
    return {
        tile: sum(w * sentence_weight for rx, w in pats
                  for sentence, sentence_weight in segments if rx.search(sentence))
        for tile, pats in _COMPILED.items()
    }


def confident_tile(scores: dict[str, float]) -> str | None:
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top, top_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0
    if top_score >= MIN_SCORE and top_score - second_score >= MIN_MARGIN:
        return top
    return None


def direct_tile(text: str) -> str | None:
    return confident_tile(score(text))


def build_edges(scenes: list[dict]) -> tuple[dict[int, set[int]], dict[int, set[int]]]:
    """Return ``(predecessors, successors)`` for every scene.

    Choices are a projection of exits today, but include them so this keeps
    working if the two ever diverge.
    """
    ids = {sc["id"] for sc in scenes}
    preds: dict[int, set[int]] = {i: set() for i in ids}
    succs: dict[int, set[int]] = {i: set() for i in ids}
    for sc in scenes:
        src = sc["id"]
        targets = set(sc.get("exits") or [])
        for choice in sc.get("choices") or []:
            target = choice.get("target")
            if isinstance(target, int):
                targets.add(target)
        for tgt in targets:
            if tgt in ids and tgt != src:
                succs[src].add(tgt)
                preds[tgt].add(src)
    return preds, succs


# Vote weights: a tagged predecessor is the strongest evidence of "where you
# are", a tagged successor weaker, and a direct text signal is added on top.
# Directly-tagged neighbours count double a propagated one.
PRED_WEIGHT = 2
SUCC_WEIGHT = 1
DIRECT_BONUS = 2


def _blend(sid: int, assigned: dict[int, str], direct_ids: set[int],
           preds: dict[int, set[int]], succs: dict[int, set[int]],
           text_scores: dict[int, dict[str, float]], use_succs: bool) -> Counter[str]:
    totals: Counter[str] = Counter()
    for pred in preds[sid]:
        if pred in assigned:
            totals[assigned[pred]] += PRED_WEIGHT * (DIRECT_BONUS if pred in direct_ids else 1)
    if use_succs:
        for succ in succs[sid]:
            if succ in assigned:
                totals[assigned[succ]] += SUCC_WEIGHT * (DIRECT_BONUS if succ in direct_ids else 1)
    for tile, value in text_scores[sid].items():
        if value:
            totals[tile] += value
    return totals


def _fill_rounds(remaining: set[int], assigned: dict[int, str], direct_ids: set[int],
                 preds: dict[int, set[int]], succs: dict[int, set[int]],
                 text_scores: dict[int, dict[str, float]], eligible, *,
                 use_succs: bool) -> None:
    while remaining:
        new: dict[int, str] = {}
        for sid in sorted(remaining):
            if not eligible(sid):
                continue
            totals = _blend(sid, assigned, direct_ids, preds, succs, text_scores, use_succs)
            if totals:
                # Highest score wins; ties break alphabetically for determinism.
                new[sid] = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]
        if not new:
            break
        assigned.update(new)
        remaining.difference_update(new)


def propagate(assigned: dict[int, str], direct_ids: set[int],
              preds: dict[int, set[int]], succs: dict[int, set[int]],
              ids: list[int], text_scores: dict[int, dict[str, float]]) -> None:
    """Fill unassigned scenes by blending their own (weak) text score with
    votes from already-tagged neighbours.

    Scenes resolve in layers so a branch never inherits before the scene that
    leads into it: first scenes whose predecessors are all tagged, then scenes
    with at least one tagged predecessor, and only then scenes with no tagged
    predecessor that can lean on their successors.  Predecessors outrank
    successors because the scene you *came from* says where you are, while the
    exits name places you may go next.
    """
    remaining = set(ids) - assigned.keys()
    _fill_rounds(remaining, assigned, direct_ids, preds, succs, text_scores,
                 lambda sid: all(p in assigned for p in preds[sid]), use_succs=False)
    _fill_rounds(remaining, assigned, direct_ids, preds, succs, text_scores,
                 lambda sid: any(p in assigned for p in preds[sid]), use_succs=False)
    _fill_rounds(remaining, assigned, direct_ids, preds, succs, text_scores,
                 lambda sid: any(s in assigned for s in succs[sid]), use_succs=True)

    for sid in sorted(remaining):
        nearest = min(assigned, key=lambda k: (abs(k - sid), k), default=None)
        assigned[sid] = assigned[nearest] if nearest is not None else DEFAULT_TILE


def overlays_for(scene: dict) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for enemy in scene.get("enemies") or []:
        name = enemy.get("name") if isinstance(enemy, dict) else enemy
        if not name:
            continue
        sprite = f"sprite:{name}"
        if sprite not in seen:
            seen.add(sprite)
            out.append(sprite)
    return out


def load_json(path: Path):
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="print the tile distribution and confidence stats; write nothing")
    mode.add_argument("--diff", action="store_true",
                      help="print scenes whose backdrop would change; write nothing")
    args = parser.parse_args(argv)

    if not SCENES_PATH.exists():
        print(f"error: {SCENES_PATH} not found", file=sys.stderr)
        return 1

    scenes = load_json(SCENES_PATH)
    ids = [sc["id"] for sc in scenes]

    assigned: dict[int, str] = {}
    direct_ids: set[int] = set()
    text_scores: dict[int, dict[str, float]] = {}
    for sc in scenes:
        scores = score(sc.get("text") or "")
        text_scores[sc["id"]] = scores
        tile = confident_tile(scores)
        if tile:
            assigned[sc["id"]] = tile
            direct_ids.add(sc["id"])
    via_text = len(direct_ids)

    overrides = load_json(OVERRIDES_PATH) if OVERRIDES_PATH.exists() else {}
    applied_overrides = 0
    known_ids = set(ids)
    for key, patch in overrides.items():
        try:
            sid = int(key)
        except (TypeError, ValueError):
            print(f"warning: ignoring non-numeric override key {key!r}", file=sys.stderr)
            continue
        if sid not in known_ids:
            print(f"warning: override for unknown scene {key}", file=sys.stderr)
            continue
        # Seed propagation with the hand tag so neighbours inherit it too.
        if patch.get("backdrop"):
            assigned[sid] = patch["backdrop"]
            direct_ids.add(sid)
        applied_overrides += 1

    preds, succs = build_edges(scenes)
    propagate(assigned, direct_ids, preds, succs, ids, text_scores)

    art: dict[int, dict] = {}
    for sc in scenes:
        art[sc["id"]] = {
            "backdrop": assigned[sc["id"]],
            "overlays": overlays_for(sc),
        }
    for key, patch in overrides.items():
        try:
            sid = int(key)
        except (TypeError, ValueError):
            continue
        if sid not in art:
            continue
        if patch.get("backdrop"):
            art[sid]["backdrop"] = patch["backdrop"]
        if "overlays" in patch:
            art[sid]["overlays"] = list(patch["overlays"])

    dist = Counter(v["backdrop"] for v in art.values())
    with_overlays = sum(1 for v in art.values() if v["overlays"])

    old = load_json(OUT_PATH) if OUT_PATH.exists() else {}
    changed = [
        sid for sid in ids
        if (old.get(str(sid)) or {}).get("backdrop") != art[sid]["backdrop"]
    ]

    if args.check:
        print(f"scenes: {len(ids)}")
        print(f"direct from text: {via_text}, added by override: {len(direct_ids) - via_text}, "
              f"propagated: {len(ids) - len(direct_ids)}")
        print(f"overrides applied: {applied_overrides}")
        print(f"scenes with sprite overlays: {with_overlays}")
        print("tile distribution:")
        for tile, count in sorted(dist.items(), key=lambda kv: (-kv[1], kv[0])):
            print(f"  {count:4d}  {tile}")
        return 0

    if args.diff:
        print(f"backdrop changes vs {OUT_PATH.relative_to(ROOT)}: {len(changed)}")
        for sid in changed[:80]:
            old_tile = (old.get(str(sid)) or {}).get("backdrop") or "-"
            print(f"  {sid:3d}  {old_tile} -> {art[sid]['backdrop']}")
        if len(changed) > 80:
            print(f"  ... and {len(changed) - 80} more")
        return 0

    payload = {str(sid): art[sid] for sid in ids}
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    print(f"wrote {OUT_PATH.relative_to(ROOT)}: {len(payload)} scenes, "
          f"{with_overlays} with overlays, {applied_overrides} override(s)")
    print("tiles:", ", ".join(f"{t}={c}" for t, c in sorted(dist.items(), key=lambda kv: (-kv[1], kv[0]))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
