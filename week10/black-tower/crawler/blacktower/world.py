"""The world model the crawler explores.

`scenes.json` gives us the menu edges.  Two other sources fill the gaps:

* **derived** — item gates recovered from the prose by `derive.py`
  (``target = scene + item modifier``);
* **override** — the hand-audited corrections in ``knowledge.yaml``.

Every edge handed to the search carries its provenance so the journey report can
say why the robot was allowed to take it.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

import yaml

from .data import Cartridge, Choice, Scene, load_cartridge
from .derive import ItemGate, derive_item_gates

KNOWLEDGE_PATH = Path(__file__).resolve().parents[1] / "knowledge.yaml"


@dataclass(frozen=True)
class Gate:
    scene: int
    target: int
    label: str
    requires_flag: str | None = None
    requires_modifier: int | None = None
    phrase: str = ""
    modifier: int | None = None
    prompt: str = ""
    source: str = "derived"       # derived | override
    consumes_item: bool = False

    def as_dict(self) -> dict:
        return {
            "scene": self.scene,
            "target": self.target,
            "label": self.label,
            "requires_flag": self.requires_flag,
            "requires_modifier": self.requires_modifier,
            "phrase": self.phrase,
            "modifier": self.modifier,
            "prompt": self.prompt,
            "source": self.source,
            "consumes_item": self.consumes_item,
        }


class World:
    def __init__(
        self,
        cartridge: Cartridge | None = None,
        knowledge: dict | None = None,
        knowledge_path: Path | None = None,
    ):
        self.cartridge = cartridge or load_cartridge()
        path = knowledge_path or KNOWLEDGE_PATH
        self.knowledge = knowledge if knowledge is not None else yaml.safe_load(
            path.read_text(encoding="utf-8")
        )
        self.aliases: dict[str, list[int]] = self.knowledge.get("item_aliases") or {}
        self.offering_renames: dict[str, str] = self.knowledge.get("offering_renames") or {}
        self.grants_by_scene: dict[int, tuple[str, ...]] = {
            int(scene): tuple(flags)
            for scene, flags in (self.knowledge.get("grants") or {}).items()
        }
        self.choice_overrides: dict[int, dict[str, dict]] = {
            int(scene): {cid: dict(patch) for cid, patch in patches.items()}
            for scene, patches in (self.knowledge.get("choice_overrides") or {}).items()
        }
        self.consumed_gates: set[str] = set(self.knowledge.get("consumed_item_gates") or ())

        self._choices = {
            sid: self._apply_choice_overrides(sid, scene.choices)
            for sid, scene in self.cartridge.scenes.items()
        }
        self._gates: dict[int, list[Gate]] = {}
        for gate in self._build_gates():
            self._gates.setdefault(gate.scene, []).append(gate)
        for gates in self._gates.values():
            gates.sort(key=lambda g: (g.target, g.label))

    # -- construction -----------------------------------------------------

    def _apply_choice_overrides(
        self, scene_id: int, choices: tuple[Choice, ...]
    ) -> tuple[Choice, ...]:
        patches = self.choice_overrides.get(scene_id)
        if not patches:
            return choices
        out = []
        for choice in choices:
            patch = patches.get(choice.id)
            if not patch:
                out.append(choice)
                continue
            fields = {}
            if "requires" in patch:
                fields["requires"] = patch["requires"]
            if "consumes" in patch:
                fields["consumes"] = patch["consumes"]
            if "effects" in patch:
                fields["effects"] = patch["effects"]
            if "skips" in patch:
                fields["skips"] = tuple(patch["skips"] or ())
            if "target" in patch:
                fields["target"] = patch["target"]
            out.append(replace(choice, **fields))
        return tuple(out)

    def _build_gates(self) -> list[Gate]:
        gates: list[Gate] = []
        seen: set[tuple[int, int]] = set()

        for raw in self.knowledge.get("gates") or ():
            scene = int(raw["scene"])
            target = int(raw["target"])
            key = (scene, target)
            if key in seen or target not in self.cartridge.scenes:
                continue
            seen.add(key)
            gates.append(
                Gate(
                    scene=scene,
                    target=target,
                    label=raw.get("label") or f"Use it to reach {target}",
                    requires_flag=raw.get("requires_flag"),
                    requires_modifier=raw.get("requires_modifier"),
                    source="override",
                    consumes_item=f"{scene}:{target}" in self.consumed_gates,
                )
            )

        for item_gate in derive_item_gates(self.cartridge, aliases=self.aliases):
            key = (item_gate.scene, item_gate.target)
            if key in seen:
                continue
            seen.add(key)
            gates.append(
                Gate(
                    scene=item_gate.scene,
                    target=item_gate.target,
                    label=f"Use the {item_gate.phrase}",
                    requires_modifier=item_gate.modifier,
                    phrase=item_gate.phrase,
                    modifier=item_gate.modifier,
                    prompt=item_gate.prompt,
                    source=item_gate.source,
                    consumes_item=f"{item_gate.scene}:{item_gate.target}" in self.consumed_gates,
                )
            )
        return gates

    # -- lookups ----------------------------------------------------------

    def scene(self, scene_id: int) -> Scene:
        return self.cartridge.scenes[scene_id]

    def choices(self, scene_id: int) -> tuple[Choice, ...]:
        return self._choices[scene_id]

    def gates(self, scene_id: int) -> tuple[Gate, ...]:
        return tuple(self._gates.get(scene_id, ()))

    def grants(self, scene_id: int) -> tuple[str, ...]:
        return self.grants_by_scene.get(scene_id, ())

    def offerings(self, scene_id: int) -> list[dict]:
        scene = self.scene(scene_id)
        out = []
        for index, raw in enumerate(scene.offerings):
            entry = dict(raw)
            renamed = self.offering_renames.get(f"{scene_id}:{index}")
            if renamed:
                entry["name"] = renamed
            out.append(entry)
        return out

    def offering_name(self, scene_id: int, index: int) -> str:
        return self.offerings(scene_id)[index].get("name", "item")

    def all_gates(self) -> list[Gate]:
        return [gate for gates in self._gates.values() for gate in gates]
