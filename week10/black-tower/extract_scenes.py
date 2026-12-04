"""Extract scenes, exits, and entities from the Black Tower gamebook docx.

Reads black-tower-en-fixed.docx and emits:
  - scenes.json       : one record per scene (raw signals + enriched derivations)
  - entities.json     : aggregated catalogs (enemies, items, spells, outcome tallies)
  - black-tower-en_scenes.xlsx : 3-column (ID, Text, Exits) workbook consumed by refresh_visualization_graph.py

Each scene record carries two layers side-by-side:
  - raw signals     : exits, enemies, items, stat_changes, events, charm_checks
  - enriched fields : on_enter, offerings, arms_triggers, choices (projections over the raw signals)

See parsing-rules.md for the extraction rules and data-schema.md for the typed output schema.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

from docx import Document
import openpyxl

from refresh_visualization_graph import classify

BASE_DIR = Path(__file__).parent
DOCX_FILE = BASE_DIR / "black-tower-en-fixed.docx"
SCENES_JSON = BASE_DIR / "scenes.json"
ENTITIES_JSON = BASE_DIR / "entities.json"
SCENES_XLSX = BASE_DIR / "black-tower-en_scenes.xlsx"

EXPECTED_SCENE_COUNT = 655

SCENE_MARKER_RE = re.compile(r"^\s*(\d{1,4})\s*$")
STAT_BLOCK_RE = re.compile(
    r"^\s*Dexterity\s+(\d+)\s+Strength\s+(\d+)(?:\s+Loyalty\s+(\d+))?\s*$"
)
# Item mentions always have the shape "...(+/- N)" where N is 1-3 digits.
# This loose regex finds EVERY such paren; a stricter name regex (below) tries
# to recover the noun phrase. Even when the name regex misses, the paren span
# is still excluded from exit extraction via ITEM_PAREN_RE.
ITEM_PAREN_RE = re.compile(r"\(\s*([+\-])\s*(\d+)\s*\)")
# Item name: starts at a determiner (a/an/the/his/your/…) then up to 4
# lowercase words, then "(+/- N)". The determiner anchors the start of the
# noun phrase cleanly, avoiding verb/preposition prefixes.
ITEM_MODIFIER_RE = re.compile(
    r"\b(?:a|an|the|his|her|its|their|your|my|our|some|another|this|that)\s+"
    r"((?:[a-z][a-z'’\-]*)(?:\s+(?:[a-z][a-z'’\-]*)){0,3})"
    r"\s*\(\s*([+\-])\s*(\d+)\s*\)",
    re.IGNORECASE,
)
ITEM_NAME_LEADER_RE = re.compile(
    r"^(?:a\s+|an\s+|the\s+|his\s+|her\s+|its\s+|their\s+|your\s+|my\s+|our\s+)+",
    re.IGNORECASE,
)
STAT_CHANGE_RE = re.compile(
    r"\b(lose|restore|add|gain|regain)\s+(\d+)\s+(STRENGTH|DEXTERITY)\b",
    re.IGNORECASE,
)
# Exits appear in navigational contexts: after a dash variant, an opening
# paren, or a navigation verb. We match these positively then drop any match
# whose number lies inside a stat-block, an item-modifier span, or a
# "paragraph offset" span.
NAV_WORDS = (
    r"then|go to|goes to|turn to|turning to|head to|heading to|"
    r"hurry to|rush to|run to|march to|move to|moves to|move on to|"
    r"press on to|moves on to|get to|returns? to|returning to|"
    r"return to|back to|"
    r"turn to paragraph|look up paragraph|looking up paragraph|"
    r"look again at paragraph|at paragraph|see paragraph|"
    r"if\s+the\s+(?:former|latter),"
)
EXIT_RE = re.compile(
    rf"(?:[\-—–]\s*|\(\s*|\b(?:{NAV_WORDS})\s+)(\d{{1,3}})(?!\d)",
    re.IGNORECASE,
)
# Parens whose content is a cost or stat delta — not an exit.
# Matches "(2 gold)", "(1 gold and 1 STRENGTH)", "(+2 STRENGTH)", etc.
COST_PAREN_RE = re.compile(
    r"\(\s*[+\-]?\s*\d+\s+(?:gold|silver|copper|coin|coins|piece|pieces|"
    r"STRENGTH|DEXTERITY|CHARM|LUCK|points?|hours?|days?|minutes?)\b"
    r"[^()]*\)",
    re.IGNORECASE,
)
# Numeric range like "15-20", "15–20" (no spaces around the dash).
# Second number is not an exit. A spaced dash (e.g. "by 2 - 183") is a
# navigation separator, not a range.
NUMBER_RANGE_RE = re.compile(r"\b\d+[\-–—](\d+)\b")
LUCK_TEST_RE = re.compile(
    r"TEST\s+YOUR\s+LUCK[\s\S]{0,220}?(?:lucky|fortune[\s\S]{0,30}?side)"
    r"[\s\S]{0,80}?(\d{1,3})[\s\S]{0,120}?"
    r"(?:not|unlucky|otherwise)[\s\S]{0,80}?(\d{1,3})",
    re.IGNORECASE,
)
# Spell option: "<Spell> spell (N)" OR "<Spell> (N) spell(s)"
SPELL_OPTION_RE = re.compile(
    r"\b(Levitation|Fire|Illusion|Dexterity|Weakness|Copy|Healing|Swimming)"
    r"(?:\s+spell\b[^.()\n]{0,80}?\(\s*(\d{1,3})\s*\)"
    r"|\s*\(\s*(\d{1,3})\s*\)\s*spells?\b)"
)
PARAGRAPH_OFFSET_RE = re.compile(
    r"add\s+(\d+)\s+to\s+the\s+(?:paragraph\s+number|number\s+of\s+the\s+paragraph)",
    re.IGNORECASE,
)
POSITIVE_VERBS = {"restore", "add", "gain", "regain"}

# CHARM check: "Test/Check your CHARM. If <positive>, [then|go to] N; if not — M."
# CHARM must be uppercase in the source (same convention as STRENGTH/DEXTERITY).
CHARM_CHECK_RE = re.compile(
    r"(?:test|check)\s+your\s+CHARM[\s\S]{0,120}?"
    r"(?:all\s+is\s+well|everything\s+is\s+in\s+order|everything\s+is\s+fine)"
    r"[\s\S]{0,40}?(\d{1,3})[\s\S]{0,80}?"
    r"(?:not|otherwise)[\s\S]{0,40}?(\d{1,3})",
    re.IGNORECASE,
)
# Per-wound damage override, e.g. scene 16: "will take from you not 2, but only 1 STRENGTH".
WOUND_DMG_RE = re.compile(
    r"take\s+from\s+you\s+not\s+2[,]?\s+but\s+only\s+(\d+)\s+STRENGTH",
    re.IGNORECASE,
)
# Food/drink shop entries. Two shapes in the source:
#   (a) "<name> (which costs N gold and will restore M STRENGTH)" — scene 448 pineapple
#   (b) "<name> (N gold - M STRENGTH)"                             — scene 448 banana, lemon
# Both yield cost + stat_delta.
FOOD_RE = re.compile(
    r"\b(?:a|an|the)\s+"
    r"((?:[a-z][a-z'’\-]*)(?:\s+(?:[a-z][a-z'’\-]*)){0,3})"
    r"\s*\(\s*(?:"
    r"(?:which\s+)?costs?\s*(\d+)\s+gold[^)]*?(?:restore|[-])\s*(\d+)\s+STRENGTH"
    r"|"
    r"(\d+)\s+gold\s*[-—–]\s*(\d+)\s+STRENGTH"
    r")\s*\)",
    re.IGNORECASE,
)
# Price for an item: "(<N> gold)" or "<N> gold for it" or ", <N> gold" inside
# the parenthesized clause that already contains "(+/- N)" + "(<cost> gold)".
# We scan a short window after the item paren.
ITEM_COST_WINDOW = 60  # chars to look ahead for a "(N gold)" cost paren
ITEM_COST_RE = re.compile(r"\(\s*(\d+)\s+gold[^)]*\)", re.IGNORECASE)
# Conjunctive item requirement for arms_triggers:
# "if you took the <A> and (the) <B>", "if you have <A> and <B>".
ARMS_REQUIRES_RE = re.compile(
    r"\bif\s+you\s+(?:took|have|take)\s+(?:the\s+)?"
    r"([a-z][a-z'’\s\-]{1,40}?)\s+and\s+(?:the\s+)?"
    r"([a-z][a-z'’\-]{2,30})\b",
    re.IGNORECASE,
)
# Combat buff spells: spell name used anywhere in the scene text in a spell
# context. Two shapes are present in the source:
#   (a) "the <Spell> spell"           — singular: scene 16's "the Dexterity spell"
#   (b) "<Spell> and <Spell> spells"  — plural noun phrase: scene 16's "Copy and Fire ... spells"
# A spell with a scene-jump target still goes in the list — the player may
# choose to cast it in combat instead of jumping (same spell slot either way).
# `_collect_combat_spells` builds the list by scanning both shapes.
SPELL_NAMES = ("Levitation", "Fire", "Illusion", "Dexterity", "Weakness", "Copy", "Healing", "Swimming")
COMBAT_SPELL_SINGULAR_RE = re.compile(
    rf"\b({'|'.join(SPELL_NAMES)})\s+spell\b"
)
# Match a run of SPELL_NAMES separated by commas / "and", ending in "spells".
# We first find the "spells" plural tail and then scan backwards.
COMBAT_SPELL_PLURAL_TAIL_RE = re.compile(
    rf"((?:{'|'.join(SPELL_NAMES)})"
    rf"(?:\s*(?:\([^)]*\))?\s*(?:,|and)\s*(?:{'|'.join(SPELL_NAMES)})"
    rf"(?:\s*\([^)]*\))?)+)\s+spells\b"
)
# Residual-exit label synthesis: the clause that introduces each exit number.
# Exits appear in three shapes — "text - 86", "text (199)", and navigation
# phrases ("go to 621") — and the menu sentence often chains several exits
# with "or"/"and" ("go in (399) or go farther (251)"), so the label must stop
# at the previous exit marker as well as at clause punctuation. A label is the
# text between the last boundary and the marker, with filler connectors and
# dangling navigation verbs trimmed.
LABEL_CLAUSE_BOUNDARY_RE = re.compile(
    r"""[.!?;:,][”"’')\]]*\s+|[—–](?!\s*\d)\s*|\n"""
)
LABEL_LEADING_FILLER_RE = re.compile(
    r"^(?:(?:and|or|but|then|so|also|else|now|well)\b[,\s]*)+",
    re.IGNORECASE,
)
# A candidate that is only a navigation verb ("go to") is not a usable label.
LABEL_NAV_ONLY_RE = re.compile(
    r"^(?:then\s+)?(?:go|goes|turn|head|hurry|rush|run|march|move|move on|"
    r"press|press on|get|return|back)\s+(?:to|on to|toward|towards)?\s*$",
    re.IGNORECASE,
)
# "If you agree, go to 621" — the "go to" tail adds nothing to the button.
LABEL_TRAILING_NAV_RE = re.compile(
    r"\s*(?:[,;:]?\s*)?(?:and\s+)?(?:go|turn|head|hurry|rush|run|march|move|"
    r"press|get|return|back)\s+(?:to|on to)\s*$",
    re.IGNORECASE,
)
LABEL_TRAILING_FILLER_RE = re.compile(
    r"(?:^|[\s,;:])(?:and|or|but|then|so)\s*$", re.IGNORECASE
)
# Conditional clauses are the meat of a branch — prefer them over whatever
# scene-setting narration precedes them ("... Strength 6 If you killed ...").
LABEL_CONDITIONAL_RE = re.compile(r"\b(?:if|when|unless|should)\b", re.IGNORECASE)
# Enemy stat blocks sit right before branches ("DRAGON Dexterity 10 Strength 6
# If you killed the Dragon") and must not leak into the caption.
LABEL_STAT_BLOCK_RE = re.compile(
    r"\b(?:Dexterity|Strength|Loyalty)\s+\d+\b", re.IGNORECASE
)
LABEL_HTML_TAG_RE = re.compile(r"<[^>]+>")
LABEL_MAX_LEN = 64
EXPECTED_CHARM_CHECK_COUNT = 4


def load_paragraphs(docx_path: Path) -> list[str]:
    doc = Document(str(docx_path))
    return [p.text for p in doc.paragraphs]


def segment_scenes(paragraphs: list[str]) -> "OrderedDict[int, str]":
    scenes: "OrderedDict[int, str]" = OrderedDict()
    current_id: int | None = None
    buffer: list[str] = []
    for p in paragraphs:
        m = SCENE_MARKER_RE.fullmatch(p)
        if m:
            if current_id is not None:
                scenes[current_id] = "\n".join(buffer).rstrip()
            current_id = int(m.group(1))
            buffer = []
        else:
            if current_id is not None:
                buffer.append(p)
    if current_id is not None:
        scenes[current_id] = "\n".join(buffer).rstrip()
    return scenes


def _stat_block_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    offset = 0
    for line in text.splitlines(keepends=True):
        if STAT_BLOCK_RE.match(line):
            spans.append((offset, offset + len(line)))
        offset += len(line)
    return spans


def _in_any_span(pos: int, spans: list[tuple[int, int]]) -> bool:
    return any(start <= pos < end for start, end in spans)


def _exit_mentions(flat: str) -> list[tuple[int, int, int]]:
    """Filtered EXIT_RE matches as (value, match_start, match_end).

    Shared by `extract_exits` (which dedupes values) and label synthesis
    (which needs the marker positions to find the introducing clause).
    """
    excluded_spans: list[tuple[int, int]] = []
    # Stat-block lines contain Dexterity/Strength — detect them in flat text:
    for m in re.finditer(
        r"Dexterity\s+\d+\s+Strength\s+\d+(?:\s+Loyalty\s+\d+)?", flat
    ):
        excluded_spans.append(m.span())
    # Every (+N) / (-N) paren is an item/hidden-path marker, not an exit —
    # whether or not we successfully captured its item name.
    for m in ITEM_PAREN_RE.finditer(flat):
        excluded_spans.append(m.span())
    for m in PARAGRAPH_OFFSET_RE.finditer(flat):
        excluded_spans.append(m.span())
    for m in COST_PAREN_RE.finditer(flat):
        excluded_spans.append(m.span())
    range_second_positions = {m.start(1) for m in NUMBER_RANGE_RE.finditer(flat)}

    mentions: list[tuple[int, int, int]] = []
    for m in EXIT_RE.finditer(flat):
        number_start = m.start(1)
        if _in_any_span(number_start, excluded_spans):
            continue
        if number_start in range_second_positions:
            continue
        value = int(m.group(1))
        if value < 1 or value > EXPECTED_SCENE_COUNT:
            continue
        mentions.append((value, m.start(), m.end()))
    return mentions


def extract_exits(text: str) -> list[int]:
    # Collapse any whitespace run (including newlines) to a single space before
    # scanning. This lets multi-word nav phrases (e.g. "return to", "look up
    # paragraph") match even when the gamebook line-wraps between the words.
    # Character counts stay close enough that stat-block spans mapped from the
    # original lines still align — but we recompute spans against the flat
    # text to be safe.
    flat = re.sub(r"\s+", " ", text)
    exits: list[int] = []
    seen: set[int] = set()
    for value, _start, _end in _exit_mentions(flat):
        if value in seen:
            continue
        seen.add(value)
        exits.append(value)
    return exits


def extract_enemies(text: str) -> list[dict]:
    enemies: list[dict] = []
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = STAT_BLOCK_RE.match(line)
        if not m:
            continue
        name = ""
        for j in range(i - 1, -1, -1):
            candidate = lines[j].strip()
            if candidate:
                name = candidate
                break
        enemy: dict = {
            "name": name,
            "dexterity": int(m.group(1)),
            "strength": int(m.group(2)),
        }
        if m.group(3) is not None:
            enemy["loyalty"] = int(m.group(3))
        enemies.append(enemy)
    return enemies


def extract_items(text: str) -> list[dict]:
    stat_spans = _stat_block_spans(text)
    flat = text.replace("\n", " ")
    items: list[dict] = []
    for m in ITEM_MODIFIER_RE.finditer(flat):
        # map back to original text spans is unnecessary since item regex
        # won't match across stat-block lines (they contain digits, not words
        # ending in "(")
        name_raw = m.group(1)
        name = re.sub(r"\s+", " ", name_raw).strip().lower()
        name = ITEM_NAME_LEADER_RE.sub("", name).strip()
        if not name:
            continue
        sign = -1 if m.group(2) == "-" else 1
        modifier = sign * int(m.group(3))
        items.append({"name": name, "modifier": modifier})
    _ = stat_spans
    return items


def extract_stat_changes(text: str) -> list[dict]:
    changes: list[dict] = []
    for m in STAT_CHANGE_RE.finditer(text):
        verb = m.group(1).lower()
        magnitude = int(m.group(2))
        stat = m.group(3).upper()
        delta = magnitude if verb in POSITIVE_VERBS else -magnitude
        changes.append({"stat": stat, "verb": verb, "delta": delta})
    return changes


def extract_events(text: str) -> list[dict]:
    flat = text.replace("\n", " ")
    events: list[dict] = []
    for m in LUCK_TEST_RE.finditer(flat):
        events.append({
            "type": "luck_test",
            "lucky_target": int(m.group(1)),
            "unlucky_target": int(m.group(2)),
        })
    for m in SPELL_OPTION_RE.finditer(flat):
        target = m.group(2) or m.group(3)
        events.append({
            "type": "spell_option",
            "spell": m.group(1),
            "target": int(target),
        })
    for m in PARAGRAPH_OFFSET_RE.finditer(flat):
        events.append({"type": "paragraph_offset", "delta": int(m.group(1))})
    return events


def extract_charm_checks(text: str) -> list[dict]:
    flat = re.sub(r"\s+", " ", text)
    return [
        {"pass": int(m.group(1)), "fail": int(m.group(2))}
        for m in CHARM_CHECK_RE.finditer(flat)
    ]


# ---------------------------------------------------------------------------
# Enriched derivations: on_enter, offerings, arms_triggers, choices
# ---------------------------------------------------------------------------


def _available_combat_spells(text: str) -> list[str]:
    """Spells mentioned in the scene text as combat buffs.

    Any `<Spell> spell` mention qualifies — if it also had a scene-jump target,
    the player can still cast it in combat (same spell slot). First-appearance
    order, de-duplicated.
    """
    seen: list[str] = []
    name_re = re.compile(rf"\b({'|'.join(SPELL_NAMES)})\b")
    # Collect (position, name) tuples, then emit in position order.
    positions: list[tuple[int, str]] = []
    for m in COMBAT_SPELL_SINGULAR_RE.finditer(text):
        positions.append((m.start(1), m.group(1)))
    for m in COMBAT_SPELL_PLURAL_TAIL_RE.finditer(text):
        # Walk the matched run and extract each spell name.
        run = m.group(1)
        offset = m.start(1)
        for nm in name_re.finditer(run):
            positions.append((offset + nm.start(), nm.group(1)))
    positions.sort(key=lambda t: t[0])
    for _, name in positions:
        if name not in seen:
            seen.append(name)
    return seen


def _wound_dmg(text: str) -> int:
    m = WOUND_DMG_RE.search(text)
    return int(m.group(1)) if m else 2


def _offering_paren_spans(text: str) -> list[tuple[int, int]]:
    """Character ranges in `text` of parens that belong to an offering.

    Stat deltas inside these parens describe the *offering's* effect when taken
    (e.g. "pineapple (which costs 2 gold and will restore 3 STRENGTH)"), not an
    automatic on-arrival effect. They are excluded from on_enter.stat_delta.
    """
    spans: list[tuple[int, int]] = []
    for m in FOOD_RE.finditer(text):
        # The capture starts at the determiner; the paren itself is further in.
        # Use the whole match span to be safe.
        spans.append(m.span())
    return spans


def build_on_enter(stat_changes: list[dict], enemies: list[dict], text: str) -> list[dict]:
    """Build on_enter entries.

    Stat changes that occur inside an offering paren (e.g. shop food in scene
    448: "pineapple (which costs 2 gold and will restore 3 STRENGTH)") describe
    the offering's effect, not an automatic on-arrival mutation. Exclude them.
    """
    offering_spans = _offering_paren_spans(text)
    entries: list[dict] = []
    # Re-match stat changes in text so we have their positions, then filter.
    stat_match_positions = [m.start() for m in STAT_CHANGE_RE.finditer(text)]
    for sc, pos in zip(stat_changes, stat_match_positions):
        if any(start <= pos < end for start, end in offering_spans):
            continue
        entries.append({"kind": "stat_delta", "stat": sc["stat"], "delta": sc["delta"]})
    if enemies:
        dmg = _wound_dmg(text)
        combat_enemies = []
        for e in enemies:
            rec = dict(e)
            rec["wound_dmg"] = dmg
            combat_enemies.append(rec)
        entries.append({
            "kind": "combat",
            "enemies": combat_enemies,
            "available_combat_spells": _available_combat_spells(text),
        })
    return entries


def build_offerings(items: list[dict], text: str) -> list[dict]:
    offerings: list[dict] = []
    flat = text.replace("\n", " ")
    # Food/drink parens come first (shop lists like scene 448), so they often
    # precede item entries in source order — but we rebuild in deterministic
    # order: scan `flat` once and emit in source order.
    occurrences: list[tuple[int, dict]] = []
    for m in FOOD_RE.finditer(flat):
        name = re.sub(r"\s+", " ", m.group(1)).strip().lower()
        name = ITEM_NAME_LEADER_RE.sub("", name).strip()
        if not name:
            continue
        # Shape (a) populates groups 2+3; shape (b) populates groups 4+5.
        cost = int(m.group(2) or m.group(4))
        strength = int(m.group(3) or m.group(5))
        occurrences.append((m.start(), {
            "kind": "food",
            "name": name,
            "cost": cost,
            "stat_delta": {"STRENGTH": strength},
        }))
    # Items: locate each by its (+/- N) paren in `flat`, then look ahead a short
    # window for a (N gold) cost paren.
    for item in items:
        modifier = item["modifier"]
        sign = "+" if modifier > 0 else "-"
        mag = abs(modifier)
        # Match the exact modifier paren (allow flexible whitespace).
        paren_re = re.compile(
            rf"\(\s*{re.escape(sign)}\s*{mag}\s*\)"
        )
        offering: dict = {"kind": "item", "name": item["name"], "modifier": modifier}
        position = 0
        for pm in paren_re.finditer(flat):
            tail = flat[pm.end() : pm.end() + ITEM_COST_WINDOW]
            cost_match = ITEM_COST_RE.search(tail)
            if cost_match:
                offering = dict(offering)
                offering["cost"] = int(cost_match.group(1))
            position = pm.start()
            break
        occurrences.append((position, offering))
    occurrences.sort(key=lambda t: t[0])
    offerings = [rec for _, rec in occurrences]
    return offerings


def build_arms_triggers(events: list[dict], items: list[dict], text: str) -> list[dict]:
    triggers: list[dict] = []
    # Split body into sentences (naive): on ". " and newlines flattened.
    flat = re.sub(r"\s+", " ", text).strip()
    sentences = re.split(r"(?<=[.!?])\s+", flat)
    scene_item_names = {item["name"] for item in items}
    for ev in events:
        if ev["type"] != "paragraph_offset":
            continue
        delta = ev["delta"]
        # Find the sentence that contains "add <delta> to the ... paragraph ...".
        hint_sentence = ""
        for s in sentences:
            if re.search(
                rf"\badd\s+{delta}\s+to\s+the\s+(?:paragraph\s+number|number\s+of\s+the\s+paragraph)",
                s,
                re.IGNORECASE,
            ):
                hint_sentence = s.strip()
                break
        requires: dict | None = None
        if hint_sentence:
            rm = ARMS_REQUIRES_RE.search(hint_sentence)
            if rm:
                a_raw = re.sub(r"\s+", " ", rm.group(1)).strip().lower()
                a = ITEM_NAME_LEADER_RE.sub("", a_raw).strip()
                b_raw = rm.group(2).strip().lower()
                b = ITEM_NAME_LEADER_RE.sub("", b_raw).strip()
                # Only honor the requires-clause if BOTH names map to items
                # mentioned in this scene — otherwise the match is spurious.
                if a in scene_item_names and b in scene_item_names:
                    requires = {"items_all": sorted({a, b})}
        triggers.append({
            "delta": delta,
            "trigger_hint": hint_sentence,
            "requires": requires,
        })
    return triggers


def _trim_broken_parens(label: str) -> str:
    """Drop a parenthetical aside that was cut open by an earlier trim."""
    if label.count(")") > label.count("("):
        label = label[label.rfind(")") + 1:]
    elif label.count("(") > label.count(")"):
        label = label[:label.find("(")]
    return label.strip(" \t\n,;:.!?—–-")


def _clean_label(raw: str) -> str:
    """Normalize a raw clause into a button caption."""
    label = LABEL_HTML_TAG_RE.sub(" ", raw)
    label = re.sub(r"\s+", " ", label).strip(" \t\n,;:.!?—–-")
    label = LABEL_LEADING_FILLER_RE.sub("", label)
    label = LABEL_TRAILING_NAV_RE.sub("", label)
    label = LABEL_TRAILING_FILLER_RE.sub("", label)
    label = _trim_broken_parens(label)
    # Enemy stats occasionally precede the branch in the same sentence.
    stats = list(LABEL_STAT_BLOCK_RE.finditer(label))
    if stats and stats[-1].end() < len(label) - 8:
        label = label[stats[-1].end():].lstrip(" ,;:.")
    # Over-long clauses are usually narration followed by the actual branch
    # condition — cut to the last conditional when that leaves a usable tail.
    if len(label) > LABEL_MAX_LEN:
        matches = list(LABEL_CONDITIONAL_RE.finditer(label))
        if matches:
            tail = label[matches[-1].start():]
            trimmed = _trim_broken_parens(tail)
            if len(trimmed) >= 12:
                label = trimmed
    if len(label) > LABEL_MAX_LEN:
        # Prefer the last comma-separated clause ("If you want, at your own
        # risk, try to continue exploring" -> "try to continue exploring");
        # otherwise keep the tail, which holds the distinguishing detail.
        comma = label.rfind(", ")
        if comma != -1 and len(label) - comma - 2 >= 12:
            label = label[comma + 2:]
        else:
            tail = label[-LABEL_MAX_LEN:]
            space = tail.find(" ")
            if space != -1:
                tail = tail[space + 1:]
            label = tail
    label = _trim_broken_parens(label)
    if not label:
        return ""
    return label[0].upper() + label[1:]


def _clause_start(flat: str, floor: int, end: int) -> int:
    """Start of the last clause that ends at or before `end`."""
    start = floor
    for b in LABEL_CLAUSE_BOUNDARY_RE.finditer(flat, floor, end):
        start = b.end()
    return start


def _synth_labels(text: str) -> dict[int, str]:
    """Map each exit target to the clause that introduces it in the scene text.

    The clause ends at the exit marker (dash / opening paren / navigation
    phrase) and starts after the nearest clause boundary or the previous exit
    marker, whichever is later, so chained menus split cleanly:

        "Go on - 88, turn toward the lake - 12."
            -> {88: "Go on", 12: "Turn toward the lake"}
        "go in (399) or go farther along the corridor (251)?"
            -> {399: "Go in", 251: "Go farther along the corridor"}
    """
    flat = re.sub(r"\s+", " ", text).strip()
    labels: dict[int, str] = {}
    prev_end = 0
    for value, marker_start, marker_end in _exit_mentions(flat):
        # Skip the closing paren of a "(N)" marker so the next label does not
        # begin with stray punctuation.
        if flat.startswith(")", marker_end):
            marker_end += 1
        if value in labels:
            prev_end = marker_end
            continue

        number_len = len(str(value))
        marker_prefix = flat[marker_start:marker_end - number_len].strip(" \t-—–()")
        # "Return to 27", "Look again at paragraph 176" are instructions in
        # their own right; the preceding narration is not the branch.
        is_recall = re.match(
            r"(?i)^(?:now\s+)?(?:return|go\s+back|back|look|see)\b", marker_prefix
        )

        floor = max(prev_end, 0)
        start = _clause_start(flat, floor, marker_start)

        if is_recall:
            # Keep the navigation verb — _clean_label would strip it as noise.
            phrase = re.sub(r"\s+", " ", marker_prefix).strip()
            label = f"{phrase[0].upper()}{phrase[1:]} {value}" if phrase else ""
        else:
            raw = flat[start:marker_start]
            label = _clean_label(raw)
            # "If you agree, go to 621": the clause before the navigation verb
            # is just "go to" — reach back clause by clause for a usable
            # caption (bounded, in case of a run of filler clauses).
            if not label or LABEL_NAV_ONLY_RE.match(raw.strip()):
                wider = start
                for _ in range(3):
                    if wider <= floor:
                        break
                    wider = max(floor, _clause_start(flat, floor, wider - 1))
                    wider_label = _clean_label(flat[wider:marker_start])
                    if wider_label:
                        label = wider_label
                        break

        if not label and marker_prefix:
            # Nothing usable before the navigation phrase — fall back to the
            # instruction itself ("Go to 621").
            phrase = _clean_label(marker_prefix)
            label = f"{phrase} {value}" if phrase else ""

        if label:
            labels[value] = label
        prev_end = marker_end
    return labels


def build_choices(
    *,
    text: str,
    exits: list[int],
    events: list[dict],
    charm_checks: list[dict],
    on_enter: list[dict],
) -> list[dict]:
    has_combat = any(e["kind"] == "combat" for e in on_enter)
    choices: list[dict] = []
    reached: set[int] = set()

    for ev in events:
        if ev["type"] == "spell_option":
            choice: dict = {
                "label": f"Cast {ev['spell']} spell",
                "requires": {"spell": ev["spell"]},
                "consumes": {"spell": ev["spell"]},
                "target": ev["target"],
            }
            if has_combat:
                choice["skips"] = ["combat"]
            choices.append(choice)
            reached.add(ev["target"])
        elif ev["type"] == "luck_test":
            choices.append({
                "label": "Test your luck",
                "consumes": {"luck_square": 1},
                "target": {
                    "kind": "roll",
                    "type": "luck",
                    "pass": ev["lucky_target"],
                    "fail": ev["unlucky_target"],
                },
            })
            reached.update([ev["lucky_target"], ev["unlucky_target"]])

    for cc in charm_checks:
        choices.append({
            "label": "Test your CHARM",
            "target": {
                "kind": "roll",
                "type": "charm",
                "pass": cc["pass"],
                "fail": cc["fail"],
            },
        })
        reached.update([cc["pass"], cc["fail"]])

    # Residual exits — plain scene jumps not already reached by a mechanic above.
    labels = _synth_labels(text)
    residual = [t for t in exits if t not in reached]
    label_counts: dict[str, int] = {}
    for target in residual:
        label = labels.get(target, "Continue")
        label_counts[label] = label_counts.get(label, 0) + 1
    for target in residual:
        choice = {
            "label": labels.get(target, "Continue"),
            "target": target,
        }
        # Two branches with the same caption are indistinguishable — append the
        # paragraph number to the later one(s) so the player can tell them apart.
        if label_counts[choice["label"]] > 1:
            choice["label"] = f"{choice['label']} ({target})"
        if has_combat:
            choice["requires"] = {"combat_won": True}
        choices.append(choice)
        reached.add(target)

    # Assign stable ids.
    for idx, c in enumerate(choices, start=1):
        c["id"] = f"c{idx}"
    # Move id to the front for readability.
    choices = [
        {"id": c["id"], **{k: v for k, v in c.items() if k != "id"}}
        for c in choices
    ]
    return choices


def _choice_targets(choices: list[dict]) -> set[int]:
    targets: set[int] = set()
    for c in choices:
        t = c["target"]
        if isinstance(t, int):
            targets.add(t)
        elif isinstance(t, dict) and t.get("kind") == "roll":
            targets.add(int(t["pass"]))
            targets.add(int(t["fail"]))
    return targets


def build_scene(scene_id: int, text: str) -> dict:
    exits = extract_exits(text)
    enemies = extract_enemies(text)
    items = extract_items(text)
    stat_changes = extract_stat_changes(text)
    events = extract_events(text)
    charm_checks = extract_charm_checks(text)

    on_enter = build_on_enter(stat_changes, enemies, text)
    offerings = build_offerings(items, text)
    arms_triggers = build_arms_triggers(events, items, text)
    choices = build_choices(
        text=text,
        exits=exits,
        events=events,
        charm_checks=charm_checks,
        on_enter=on_enter,
    )

    # Invariant: targets reachable from choices[] must equal set(exits).
    choice_targets = _choice_targets(choices)
    exit_set = set(exits)
    if choice_targets != exit_set:
        missing = exit_set - choice_targets
        extra = choice_targets - exit_set
        raise AssertionError(
            f"scene {scene_id}: choices<->exits mismatch "
            f"(missing from choices: {sorted(missing)}; extra in choices: {sorted(extra)})"
        )

    return {
        "id": scene_id,
        "text": text,
        "outcome": classify(text),
        "exits": exits,
        "enemies": enemies,
        "items": items,
        "stat_changes": stat_changes,
        "events": events,
        "charm_checks": charm_checks,
        "on_enter": on_enter,
        "offerings": offerings,
        "arms_triggers": arms_triggers,
        "choices": choices,
    }


def build_entities(scenes: list[dict]) -> dict:
    enemies: "OrderedDict[str, dict]" = OrderedDict()
    items: "OrderedDict[str, dict]" = OrderedDict()
    spells: "OrderedDict[str, list[dict]]" = OrderedDict()
    outcomes = {"victory": 0, "game_over": 0, "other": 0}

    for scene in scenes:
        outcomes[scene["outcome"]] += 1

        for enemy in scene["enemies"]:
            name = enemy["name"]
            rec = enemies.setdefault(name, {"appearances": []})
            appearance = {"scene": scene["id"],
                          "dexterity": enemy["dexterity"],
                          "strength": enemy["strength"]}
            if "loyalty" in enemy:
                appearance["loyalty"] = enemy["loyalty"]
            rec["appearances"].append(appearance)

        for item in scene["items"]:
            name = item["name"]
            rec = items.setdefault(name, {"modifier": item["modifier"], "scenes": []})
            if scene["id"] not in rec["scenes"]:
                rec["scenes"].append(scene["id"])

        for event in scene["events"]:
            if event["type"] != "spell_option":
                continue
            spells.setdefault(event["spell"], []).append(
                {"scene": scene["id"], "target": event["target"]}
            )

    return {
        "enemies": dict(enemies),
        "items": dict(items),
        "spells": dict(spells),
        "outcomes": outcomes,
    }


def write_xlsx(scenes: list[dict], path: Path) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "scenes"
    ws.append(["ID", "Text", "Exits"])
    for s in scenes:
        exits_cell = " ".join(str(x) for x in s["exits"])
        ws.append([s["id"], s["text"], exits_cell])
    wb.save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="Print summary without writing output files")
    args = parser.parse_args()

    if not DOCX_FILE.exists():
        raise SystemExit(f"Source docx not found: {DOCX_FILE}")

    paragraphs = load_paragraphs(DOCX_FILE)
    scenes_map = segment_scenes(paragraphs)

    missing = [i for i in range(1, EXPECTED_SCENE_COUNT + 1) if i not in scenes_map]
    if missing or len(scenes_map) != EXPECTED_SCENE_COUNT:
        raise SystemExit(
            f"Expected {EXPECTED_SCENE_COUNT} scenes, found {len(scenes_map)}; "
            f"missing: {missing[:10]}{'...' if len(missing) > 10 else ''}"
        )

    scenes = [build_scene(i, scenes_map[i]) for i in range(1, EXPECTED_SCENE_COUNT + 1)]
    entities = build_entities(scenes)

    total_exits = sum(len(s["exits"]) for s in scenes)
    total_enemies = sum(len(s["enemies"]) for s in scenes)
    total_items = sum(len(s["items"]) for s in scenes)
    total_stat_changes = sum(len(s["stat_changes"]) for s in scenes)
    total_events = sum(len(s["events"]) for s in scenes)
    total_charm = sum(len(s["charm_checks"]) for s in scenes)
    total_choices = sum(len(s["choices"]) for s in scenes)
    total_offerings = sum(len(s["offerings"]) for s in scenes)
    total_arms = sum(len(s["arms_triggers"]) for s in scenes)

    if total_charm != EXPECTED_CHARM_CHECK_COUNT:
        charm_scenes = [s["id"] for s in scenes if s["charm_checks"]]
        raise SystemExit(
            f"Expected {EXPECTED_CHARM_CHECK_COUNT} CHARM checks, "
            f"found {total_charm} (in scenes {charm_scenes})"
        )

    print(f"scenes: {len(scenes)}")
    print(f"exit edges: {total_exits}")
    print(f"outcome totals: victory={entities['outcomes']['victory']} "
          f"game_over={entities['outcomes']['game_over']} "
          f"other={entities['outcomes']['other']}")
    print(f"enemies (unique names): {len(entities['enemies'])}")
    print(f"enemy appearances: {total_enemies}")
    print(f"items (unique names): {len(entities['items'])}")
    print(f"item mentions: {total_items}")
    print(f"stat_changes: {total_stat_changes}")
    print(f"events: {total_events}")
    print(f"charm_checks: {total_charm}")
    print(f"choices: {total_choices}")
    print(f"offerings: {total_offerings}")
    print(f"arms_triggers: {total_arms}")

    if args.check:
        return

    SCENES_JSON.write_text(
        json.dumps(scenes, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    ENTITIES_JSON.write_text(
        json.dumps(entities, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    write_xlsx(scenes, SCENES_XLSX)
    print(f"\nwrote: {SCENES_JSON.name}, {ENTITIES_JSON.name}, {SCENES_XLSX.name}")


if __name__ == "__main__":
    main()
