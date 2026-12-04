"""Recover item-gate edges that `scenes.json` does not encode.

`game-rules.md` says an item's parenthesized number is added to the current
paragraph number *when the item is needed*.  The parser records the modifier but
cannot see the edge, because the prompt ("if you have the mirror, try to use
it") carries no paragraph number.  This module reconstructs those edges:

    target = scene_id + item.modifier

A candidate is kept only when (a) the prompt names an item that exists in the
catalog (or a hand-written alias) and (b) the target scene's text names that
item.  Arithmetic alone produces coincidences — the fox pelt prompt at scene 31
lands on scene 245, which is another fox-pelt prompt — so the catalog check is
what makes the derivation trustworthy.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .data import Cartridge, clean_text

_SPELLS = {
    "levitation", "fire", "illusion", "dexterity", "weakness", "copy",
    "healing", "swimming",
}

# Words that can start an "if you have ..." clause but are not items.
_NOT_ITEMS = {
    "already", "none", "something", "nothing", "pass", "it", "them", "any",
    "both", "defeated", "not", "what", "which", "no", "one", "all", "these",
    "those", "this", "that", "enough", "anything", "everything", "and", "you",
    "of", "anyway", "path", "lead", "there", "here", "time", "been",
}

_IF_HAVE = re.compile(
    r"if you (?:have|carry|possess|took|take)\s+"
    r"(?:a|an|the|any)?\s*(?P<np>.+?)"
    r"(?=,|;|\.|\s+then\b|\s+you may\b|\s+if\b|\s+otherwise\b|\s+and you\b|$)",
    re.IGNORECASE,
)

_USE_VERB = re.compile(
    r"(?:try to use|you may use|you may, if you wish, try to use|"
    r"you can try to use|use)\s+(?:the\s+)?(?P<np>[a-z][a-z'\- ]{2,40}?)"
    r"(?=,|;|\.|\s+if\b|\s+and\b|\s+then\b|$)",
    re.IGNORECASE,
)

_LIST_CUE = re.compile(
    r"(?:what will you show|what do you want to give|"
    r"what(?:, in your opinion,)? could serve as a pass)",
    re.IGNORECASE,
)

_ITEM_QUESTION = re.compile(
    r"(?i)(?<![a-z])(?:a|an|the)\s+"
    r"(?P<np>[a-z][a-z'\-]*(?:\s+(?:of\s+)?[a-z][a-z'\-]*){0,3})"
    r"(?=\s*[?,]|\s+or\b)",
)

_EXPLICIT_TARGET = re.compile(
    r"(?:go to|then|look up|turn to|add|subtract)\s+(\d{1,3})", re.IGNORECASE
)
_FAIL_CUE = re.compile(r"(?:if not|otherwise|if you (?:do not|don't))", re.IGNORECASE)


@dataclass(frozen=True)
class ItemGate:
    scene: int
    phrase: str          # item as the prompt names it, e.g. "silver vessel"
    modifier: int        # the signed number from the item's parentheses
    target: int
    prompt: str          # the sentence that invites the player to use the item
    source: str = "derived"

    def as_dict(self) -> dict:
        return {
            "scene": self.scene,
            "phrase": self.phrase,
            "modifier": self.modifier,
            "target": self.target,
            "prompt": self.prompt,
            "source": self.source,
        }


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean_text(text)) if s.strip()]


def _clean_phrase(phrase: str) -> str | None:
    phrase = re.sub(r"^(?:a|an|the|any)\s+", "", phrase.strip().lower())
    phrase = re.sub(r"\s+(?:with you|in your|from|to|as|and)\b.*$", "", phrase)
    phrase = phrase.strip(" .,;:?!'\"")
    if not phrase:
        return None
    words = phrase.split()
    if not 1 <= len(words) <= 4:
        return None
    if words[0] in _NOT_ITEMS:
        return None
    if any(w in _SPELLS or w in {"spell", "spells", "paragraph"} for w in words):
        return None
    if not re.fullmatch(r"[a-z][a-z'\- ]*", phrase):
        return None
    return phrase


def _phrases_from_sentence(sentence: str) -> list[str]:
    phrases: list[str] = []
    for match in _IF_HAVE.finditer(sentence):
        for part in re.split(r"\s+or\s+", match.group("np")):
            cleaned = _clean_phrase(part)
            if cleaned:
                phrases.append(cleaned)
    for match in _USE_VERB.finditer(sentence):
        cleaned = _clean_phrase(match.group("np"))
        if cleaned:
            phrases.append(cleaned)
    return phrases


def _phrases_from_list(text: str) -> list[str]:
    cue = _LIST_CUE.search(text)
    if not cue:
        return []
    tail = text[cue.end():]
    # Stop at the "if you do not have any" fallback.
    stop = re.search(r"(?i)if you (?:do not|don't) have", tail)
    if stop:
        tail = tail[: stop.start()]
    phrases: list[str] = []
    for match in _ITEM_QUESTION.finditer(tail):
        cleaned = _clean_phrase(match.group("np"))
        if cleaned:
            phrases.append(cleaned)
    return phrases


def _has_explicit_target(text: str, phrase: str) -> bool:
    """True when the success clause already gives a paragraph number."""
    lowered = clean_text(text).lower()
    at = lowered.find(phrase)
    if at < 0:
        return False
    tail = lowered[at + len(phrase): at + len(phrase) + 180]
    fail = _FAIL_CUE.search(tail)
    head = tail[: fail.start()] if fail else tail[:80]
    return bool(_EXPLICIT_TARGET.search(head))


def build_catalog(cartridge: Cartridge) -> dict[str, set[int]]:
    """item name -> every modifier the book attaches to it."""
    catalog: dict[str, set[int]] = {}
    for scene in cartridge.scenes.values():
        for item in scene.items:
            if "modifier" in item:
                catalog.setdefault(item["name"], set()).add(int(item["modifier"]))
    for name, entry in cartridge.entities.get("items", {}).items():
        if "modifier" in entry:
            catalog.setdefault(name, set()).add(int(entry["modifier"]))
    return catalog


def _match_catalog(phrase: str, catalog: dict[str, set[int]]) -> set[int]:
    """Modifiers for the catalog entry that the prompt phrase names."""
    if phrase in catalog:
        return set(catalog[phrase])
    # singular / plural
    if phrase.endswith("s") and phrase[:-1] in catalog:
        return set(catalog[phrase[:-1]])
    if phrase + "s" in catalog:
        return set(catalog[phrase + "s"])
    # The prompt may use the item's head noun ("a comb", "the ring")
    # or may qualify the catalog name ("Green Knight's sword").
    for name, mods in catalog.items():
        if name.endswith(" " + phrase) or phrase.endswith(" " + name):
            return set(mods)
    return set()


def derive_item_gates(
    cartridge: Cartridge,
    aliases: dict[str, list[int]] | None = None,
) -> list[ItemGate]:
    catalog = build_catalog(cartridge)
    aliases = aliases or {}
    gates: list[ItemGate] = []
    seen: set[tuple[int, int]] = set()

    for scene in cartridge.scenes.values():
        text = clean_text(scene.text)
        prompts: list[str] = []
        phrases: list[str] = []

        for sentence in _sentences(text):
            found = _phrases_from_sentence(sentence)
            if found:
                prompts.append(sentence)
                phrases.extend(found)

        listing = _phrases_from_list(text)
        if listing:
            prompts.append(_LIST_CUE.search(text).group(0))
            phrases.extend(listing)

        for phrase in dict.fromkeys(phrases):
            if _has_explicit_target(text, phrase):
                continue
            modifiers = set(aliases.get(phrase, ())) or _match_catalog(phrase, catalog)
            if not modifiers:
                continue
            for modifier in sorted(modifiers):
                target = scene.id + modifier
                if not 1 <= target <= 655 or target == scene.id:
                    continue
                target_text = clean_text(cartridge.scenes[target].text).lower()
                if phrase in target_text:
                    key = (scene.id, target)
                    if key in seen:
                        continue
                    seen.add(key)
                    gates.append(
                        ItemGate(
                            scene=scene.id,
                            phrase=phrase,
                            modifier=modifier,
                            target=target,
                            prompt=prompts[0] if prompts else "",
                        )
                    )
    gates.sort(key=lambda g: (g.scene, g.target))
    return gates
