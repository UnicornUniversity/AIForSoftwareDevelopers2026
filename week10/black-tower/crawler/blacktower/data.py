"""Load and normalize the gamebook cartridge (`scenes.json`, `entities.json`)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]  # project root

_PUNCT = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "�": "'"})


def normalize(text: str) -> str:
    """Normalize the handful of typographic oddities used by the source."""
    return text.translate(_PUNCT)


@dataclass(frozen=True)
class Choice:
    id: str
    label: str
    requires: dict | None
    consumes: dict | None
    effects: dict | None
    target: int | dict
    skips: tuple[str, ...] = ()


@dataclass(frozen=True)
class Scene:
    id: int
    text: str
    outcome: str
    exits: tuple[int, ...]
    enemies: tuple[dict, ...]
    items: tuple[dict, ...]
    stat_changes: tuple[dict, ...]
    events: tuple[dict, ...]
    charm_checks: tuple[dict, ...]
    on_enter: tuple[dict, ...]
    offerings: tuple[dict, ...]
    arms_triggers: tuple[dict, ...]
    choices: tuple[Choice, ...]

    @property
    def combat(self) -> dict | None:
        for entry in self.on_enter:
            if entry.get("kind") == "combat":
                return entry
        return None


def _choice(raw: dict) -> Choice:
    target = raw["target"]
    target = int(target) if not isinstance(target, dict) else target
    return Choice(
        id=raw.get("id", ""),
        label=raw.get("label", ""),
        requires=raw.get("requires"),
        consumes=raw.get("consumes"),
        effects=raw.get("effects"),
        target=target,
        skips=tuple(raw.get("skips") or ()),
    )


def _scene(raw: dict) -> Scene:
    return Scene(
        id=raw["id"],
        text=raw["text"],
        outcome=raw.get("outcome", "other"),
        exits=tuple(raw.get("exits") or ()),
        enemies=tuple(raw.get("enemies") or ()),
        items=tuple(raw.get("items") or ()),
        stat_changes=tuple(raw.get("stat_changes") or ()),
        events=tuple(raw.get("events") or ()),
        charm_checks=tuple(raw.get("charm_checks") or ()),
        on_enter=tuple(raw.get("on_enter") or ()),
        offerings=tuple(raw.get("offerings") or ()),
        arms_triggers=tuple(raw.get("arms_triggers") or ()),
        choices=tuple(_choice(c) for c in raw.get("choices") or ()),
    )


@dataclass
class Cartridge:
    scenes: dict[int, Scene]
    entities: dict
    raw: list[dict]

    @property
    def victory_ids(self) -> tuple[int, ...]:
        return tuple(s.id for s in self.scenes.values() if s.outcome == "victory")

    @property
    def game_over_ids(self) -> tuple[int, ...]:
        return tuple(s.id for s in self.scenes.values() if s.outcome == "game_over")

    def all_modifiers(self) -> tuple[int, ...]:
        """Every signed item modifier that appears anywhere in the book."""
        mods = set()
        for scene in self.scenes.values():
            for item in scene.items:
                if "modifier" in item:
                    mods.add(int(item["modifier"]))
        for entry in self.entities.get("items", {}).values():
            if "modifier" in entry:
                mods.add(int(entry["modifier"]))
        return tuple(sorted(mods))


def load_cartridge(base_dir: Path | None = None) -> Cartridge:
    base = base_dir or BASE_DIR
    raw = json.loads((base / "scenes.json").read_text(encoding="utf-8"))
    entities = json.loads((base / "entities.json").read_text(encoding="utf-8"))
    scenes = {entry["id"]: _scene(entry) for entry in raw}
    if len(scenes) != 655:
        raise SystemExit(f"expected 655 scenes, found {len(scenes)}")
    return Cartridge(scenes=scenes, entities=entities, raw=raw)


def clean_text(text: str) -> str:
    """Collapse whitespace and normalize quotes for matching."""
    return re.sub(r"\s+", " ", normalize(text)).strip()
