"""Turn a planned route into milestones a human can read.

The search produces a flat list of :class:`~blacktower.search.Node` objects.
This module folds that list into the story beats that matter — picks, fights,
gates, recoveries, awakenings — and explains each one with its alternatives,
its provenance, and the character sheet before and after.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

from .data import clean_text
from .rules import State
from .search import Node, path_of
from .world import World

PROVENANCE = {"data": "cartridge", "derived": "derived", "override": "hand-audited", "rules": "rules"}
KIND_LABEL = {
    "choice": "Choice",
    "leg": "Detour",
    "gate": "Hidden path",
    "fight": "Fight",
    "offering": "Pickup",
    "roll": "Ability test",
    "spell": "Spell",
    "recover": "Recovery",
    "start": "Start",
    "victory": "Victory",
}
NOT_MODELED = [
    "arms_triggers (delayed hidden-path jumps) are not executed; none occurs on this route",
    "scene 40's phased knight sub-outcomes are not modelled; the route does not pass it",
    "luck-square restoration at scene 336 is rolled but not tracked as a resource",
    "the parser's available_combat_spells whitelist is trusted; routes use only the branches it emits",
    "free items without a (+/- N) modifier are invisible to the model",
]


def item_name(world: World, modifier: int) -> str | None:
    """The catalog name behind a printed ``(+ N)`` modifier, if one exists."""
    for scene_id in world.cartridge.scenes:
        for offering in world.offerings(scene_id):
            if offering.get("modifier") is not None and int(offering["modifier"]) == modifier:
                name = clean_text(str(offering.get("name") or "")).strip()
                if name:
                    return name
    return None


def scene_text(world: World, scene_id: int, limit: int = 460) -> str:
    text = clean_text(world.scene(scene_id).text)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def state_snapshot(state: State) -> dict:
    return {
        "scene": state.scene,
        "strength": state.strength,
        "max_strength": state.max_strength,
        "dexterity": state.dexterity,
        "charm": state.charm,
        "luck_squares": sorted(state.luck),
        "gold": state.gold,
        "food": len(state.food),
        "food_restore": state.food_restore,
        "flask_sips": state.flask,
        "spells_used": state.spells_used,
        "spell_slots_left": 10 - state.spells_used,
        "inventory": [
            {"name": name, "modifier": modifier}
            for name, modifier in sorted(state.inventory)
        ],
        "flags": sorted(state.flags),
    }


@dataclass
class Milestone:
    index: int
    step_index: int
    title: str
    kind: str
    scene: int
    target: int | None
    summary: str
    why: list[str] = field(default_factory=list)
    detail: str = ""
    probability: float = 1.0
    cumulative_probability: float = 1.0
    risk: float = 0.0
    state_before: dict = field(default_factory=dict)
    state_after: dict = field(default_factory=dict)
    source: str = "data"
    edge: dict | None = None

    def as_dict(self) -> dict:
        return {
            "index": self.index,
            "step_index": self.step_index,
            "title": self.title,
            "kind": self.kind,
            "scene": self.scene,
            "target": self.target,
            "summary": self.summary,
            "why": list(self.why),
            "detail": self.detail,
            "probability": round(self.probability, 6),
            "cumulative_probability": round(self.cumulative_probability, 6),
            "risk": round(self.risk, 4),
            "state_before": self.state_before,
            "state_after": self.state_after,
            "source": self.source,
            "edge": self.edge,
        }


# ---------------------------------------------------------------------------
# explanations
# ---------------------------------------------------------------------------

def gate_reasons(world: World, gate: dict) -> list[str]:
    reasons: list[str] = []
    modifier = gate.get("requires_modifier")
    scene = int(gate["scene"])
    target = int(gate["target"])
    if gate.get("requires_flag"):
        reasons.append(
            f"the scene only opens with the “{gate['requires_flag']}” flag, "
            "which the data pipeline cannot store as an item"
        )
    if modifier is not None:
        reasons.append(
            f"item-gate arithmetic: {scene} + ({modifier:+d}) = {target}"
        )
    if gate.get("source") == "override":
        reasons.append(
            "hand-audited in knowledge.yaml: " + str(gate.get("source"))
        )
    elif gate.get("phrase"):
        reasons.append(
            f"derived from the prose phrase “{gate['phrase']}”"
        )
    if gate.get("consumes_item"):
        reasons.append("the item is given away at the destination, so the route spends it here")
    return reasons


def future_gates(world: World, modifier: int, after_scene: int) -> list[dict]:
    out = []
    for gate in world.all_gates():
        if gate.requires_modifier == modifier and gate.scene >= after_scene:
            out.append(gate.as_dict())
    return out


def _fight_reasons(node: Node) -> list[str]:
    step = node.step
    reasons = [step.detail]
    if step.alternatives:
        reasons.append("branches the engine considered: " + "; ".join(step.alternatives))
    else:
        reasons.append(
            "no spell branch is available at this paragraph, so the sword decides it"
        )
    return reasons


def _fight_summary(step) -> str:
    """``65.3% estimated win chance — median STR after a win 9 (IQR 3–13)``.

    ``Step.detail`` already carries the estimate, so using it verbatim would
    repeat the number in the milestone summary.
    """
    detail = (step.detail or "").strip()
    prefix = "estimated win chance"
    if detail.lower().startswith(prefix):
        rest = detail.split(";", 1)[1].strip() if ";" in detail else ""
        return f"{step.probability:.1%} estimated win chance" + (
            f" — {rest}" if rest else ""
        )
    return f"{step.probability:.1%} estimated win chance" + (
        f" — {detail}" if detail else ""
    )


def _offering_reasons(world: World, node: Node, future_steps=()) -> list[str]:
    payload = node.step.payload or {}
    modifier = payload.get("modifier")
    reasons = []
    if modifier is not None:
        # Prefer the gates this route actually crosses later: scene numbers do
        # not follow route order (the orange is found at 336 but spent at 275).
        uses = [
            step for step in future_steps
            if step.kind == "gate"
            and (step.payload or {}).get("requires_modifier") == int(modifier)
        ]
        if uses:
            for step in uses[:3]:
                reasons.append(
                    f"modifier {int(modifier):+d} unlocks scene {step.scene} → "
                    f"{step.target}: {step.label}"
                )
        else:
            gates = future_gates(world, int(modifier), node.step.scene)
            if gates:
                for gate in gates[:3]:
                    reasons.append(
                        f"modifier {int(modifier):+d} could unlock scene {gate['scene']} → "
                        f"{gate['target']}: {gate['label']}"
                    )
            else:
                reasons.append(
                    f"modifier {int(modifier):+d} is not used by any modelled gate "
                    "on the remainder of this route"
                )
    name = None
    for item_name, value in node.state.inventory:
        if value == modifier:
            name = item_name
    if name:
        reasons.append(f"carried in the backpack as “{name}”")
    return reasons


def _recovery_reasons(node: Node) -> list[str]:
    step = node.step
    before = node.parent.state.strength if node.parent else node.state.strength
    reasons = [f"STRENGTH {before} → {node.state.strength}"]
    if step.spell:
        reasons.append(f"spell slot spent: {step.spell}")
    if not step.spell and "food" in step.label.lower():
        reasons.append("food is the cheapest recovery; it cannot be eaten during a fight")
    return reasons


# ---------------------------------------------------------------------------
# journey construction
# ---------------------------------------------------------------------------

def build_journey(
    world: World,
    plan,
    start_label: str = "",
    objective: str = "Reach scene 655",
) -> dict:
    nodes: list[Node] = plan.nodes()
    route = [1 if not nodes else nodes[0].parent.state.scene]
    route.extend(node.state.scene for node in nodes)

    edges = []
    milestones: list[Milestone] = []
    counter = 0
    step_index = {id(node): index for index, node in enumerate(nodes, 1)}

    def add(
        title: str,
        kind: str,
        node: Node,
        summary: str,
        why: list[str],
        detail: str = "",
    ) -> None:
        nonlocal counter
        counter += 1
        before = node.parent.state if node.parent else node.state
        milestones.append(
            Milestone(
                index=counter,
                step_index=step_index.get(id(node), 0),
                title=title,
                kind=kind,
                scene=node.step.scene,
                target=node.step.target,
                summary=summary,
                why=[entry for entry in why if entry],
                detail=detail or scene_text(world, node.step.scene),
                probability=node.step.probability,
                cumulative_probability=math.exp(-node.risk),
                risk=node.risk,
                state_before=state_snapshot(before),
                state_after=state_snapshot(node.state),
                source=node.step.source,
                edge={
                    "from": node.step.scene,
                    "to": node.step.target,
                    "kind": node.step.kind,
                    "probability": round(node.step.probability, 6),
                    "label": node.step.label,
                    "detail": node.step.detail,
                },
            )
        )

    # Opening milestone.
    root_state = nodes[0].parent.state if nodes else plan.start
    milestones.append(
        Milestone(
            index=0,
            step_index=0,
            title="Enter the Black Tower",
            kind="start",
            scene=root_state.scene,
            target=None,
            summary=start_label or "Character rolled and ready.",
            why=[
                "the search chooses a starting stat line and a route, not a fixed walkthrough",
                f"objective: {objective}",
            ],
            detail=scene_text(world, root_state.scene),
            probability=1.0,
            cumulative_probability=1.0,
            risk=0.0,
            state_before=state_snapshot(root_state),
            state_after=state_snapshot(root_state),
            source="rules",
        )
    )

    known_flags = set(root_state.flags)
    held_modifiers = {modifier for _, modifier in root_state.inventory}
    leg_boundaries = {id(leg.nodes[0]): leg for leg in plan.legs if leg.nodes}

    for position, node in enumerate(nodes):
        future_steps = [
            other.step for other in nodes[position + 1:] if other.step.kind == "gate"
        ]
        leg = leg_boundaries.get(id(node))
        if leg is not None and leg.kind == "item":
            modifier = int(leg.capability[1])
            name = item_name(world, modifier)
            label = f"{name} ({modifier:+d})" if name else f"modifier {modifier:+d}"
            title = f"Detour: fetch {label}"
            add(
                title,
                "leg",
                node,
                "New leg: acquire the item that unlocks a later gate.",
                [
                    f"the backward pass marked {label} as a prerequisite",
                    f"leg starts at scene {node.parent.state.scene if node.parent else node.state.scene}",
                ],
            )

        step = node.step
        edges.append(
            {
                "from": step.scene,
                "to": step.target,
                "kind": step.kind,
                "source": step.source,
                "probability": round(step.probability, 6),
                "label": step.label,
                "detail": step.detail,
                "spell": step.spell,
                "roll": step.roll,
            }
        )

        if step.kind == "fight":
            enemies = ", ".join(
                enemy.get("name", "ENEMY")
                for enemy in (world.scene(step.scene).combat or {}).get("enemies", [])
            ) or "the enemy"
            add(
                f"Defeat {enemies}",
                "fight",
                node,
                _fight_summary(step),
                _fight_reasons(node),
                detail=scene_text(world, step.scene),
            )
        elif step.kind == "gate":
            gate = step.payload or {}
            add(
                gate.get("label", step.label),
                "gate",
                node,
                f"hidden path {step.scene} → {step.target} ("
                f"{PROVENANCE.get(step.source, step.source)})",
                gate_reasons(world, gate),
                detail=scene_text(world, step.scene),
            )
        elif step.kind == "offering":
            modifier = (step.payload or {}).get("modifier")
            add(
                step.label,
                "offering",
                node,
                f"item modifier {int(modifier):+d}" if modifier is not None else step.label,
                _offering_reasons(world, node, future_steps),
                detail=scene_text(world, step.scene),
            )
        elif step.kind == "roll":
            add(
                step.label,
                "roll",
                node,
                f"{step.probability:.1%} success — {step.detail}",
                [
                    "the branch is probabilistic; the plan carries the success probability",
                    "the failure branch leads elsewhere, so the risk is priced into the route",
                ],
                detail=scene_text(world, step.scene),
            )
        elif step.kind == "choice" and step.spell and step.target is not None:
            add(
                f"Cast {step.spell}",
                "spell",
                node,
                f"the spell opens the branch {step.scene} → {step.target}",
                [
                    f"spell slots used after this cast: {node.state.spells_used}/10",
                    "the branch is spell-gated; target, roll, and skip rules "
                    "come from the cartridge",
                ],
                detail=scene_text(world, step.scene),
            )
        elif step.kind == "recover":
            add(
                step.label,
                "recover",
                node,
                f"STRENGTH {node.state.strength}/{node.state.max_strength}",
                _recovery_reasons(node),
                detail=step.detail,
            )

        if step.target is not None:
            gained = set(node.state.flags) - known_flags
            if gained:
                known_flags |= gained
                add(
                    "Learn: " + ", ".join(sorted(gained)),
                    "flag",
                    node,
                    f"flag(s) acquired at scene {node.state.scene}",
                    [
                        "the flag is hand-audited knowledge: the book grants it on arrival",
                        "later choices test it; the parser stores it in knowledge.yaml",
                    ],
                    detail=scene_text(world, node.state.scene),
                )

        if node.state.scene in world.cartridge.victory_ids:
            add(
                "Victory",
                "victory",
                node,
                f"scene {node.state.scene} ends the book",
                [
                    "the goal scene is a dead end classified as victory",
                    f"final STRENGTH {node.state.strength}/{node.state.max_strength}",
                ],
                detail=scene_text(world, node.state.scene),
            )

    fights = [
        {
            "scene": node.step.scene,
            "label": node.step.label,
            "probability": round(node.step.probability, 6),
            "detail": node.step.detail,
        }
        for node in nodes
        if node.step.kind == "fight"
    ]
    final_state = nodes[-1].state if nodes else plan.start
    legs = [
        {
            "kind": leg.kind,
            "capability": list(leg.capability) if leg.capability else None,
            "risk": round(leg.result.risk, 4),
            "probability": round(leg.result.probability, 6),
            "nodes": len(leg.nodes),
            "start_scene": leg.nodes[0].parent.state.scene if leg.nodes and leg.nodes[0].parent else 1,
            "end_scene": leg.nodes[-1].state.scene if leg.nodes else 1,
        }
        for leg in plan.legs
    ]

    route_states = [state_snapshot(root_state)]
    route_states.extend(state_snapshot(node.state) for node in nodes)

    return {
        "objective": objective,
        "start_label": start_label,
        "start": state_snapshot(root_state),
        "final": state_snapshot(final_state),
        "route": route,
        "route_states": route_states,
        "edges": edges,
        "legs": legs,
        "milestones": [milestone.as_dict() for milestone in milestones],
        "fights": fights,
        "totals": {
            "steps": len(nodes),
            "risk": round(plan.risk, 4),
            "probability": round(plan.probability, 6),
            "fights": len(fights),
            "spell_casts": final_state.spells_used,
            "items": len(final_state.inventory),
            "milestones": len(milestones),
        },
        "not_modeled": NOT_MODELED,
    }


def journey_markdown(journey: dict) -> str:
    lines = [
        "# Black Tower — robot walkthrough",
        "",
        f"**Objective:** {journey['objective']}",
        "",
        f"**Estimated success probability:** {journey['totals']['probability']:.2%} "
        f"(risk {journey['totals']['risk']:.2f} nats over "
        f"{journey['totals']['steps']} steps)",
        "",
    ]
    replay = journey.get("replay")
    if replay:
        lines.extend(
            [
                f"**Replay:** {replay['wins']}/{replay['runs']} "
                f"({replay['rate']:.2%})",
                "",
            ]
        )
        for fight in replay.get("fights", ()):
            lines.append(
                f"- {fight['label'] or 'fight'} (scene {fight['scene']}): "
                f"{fight['wins']}/{fight['attempts']} ({fight['rate']:.1%})"
            )
        lines.append("")
    lines.extend(["## Milestones", ""])
    for milestone in journey["milestones"]:
        lines.append(
            f"### {milestone['index']}. {milestone['title']} "
            f"(scene {milestone['scene']})"
        )
        lines.append("")
        lines.append(milestone["summary"])
        lines.append("")
        if milestone["why"]:
            lines.append("Why:")
            for reason in milestone["why"]:
                lines.append(f"- {reason}")
            lines.append("")
        state = milestone["state_after"]
        lines.append(
            f"`STR {state['strength']}/{state['max_strength']} · "
            f"DEX {state['dexterity']} · CHARM {state['charm']} · "
            f"gold {state['gold']} · food {state['food']} · "
            f"spells {state['spells_used']}/10`"
        )
        lines.append("")
    lines.append("## Not modelled")
    lines.append("")
    for caveat in journey["not_modeled"]:
        lines.append(f"- {caveat}")
    lines.append("")
    return "\n".join(lines)


def write_journey(journey: dict, out_dir: Path) -> None:
    import json

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "journey.json").write_text(
        json.dumps(journey, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / "journey.md").write_text(journey_markdown(journey), encoding="utf-8")
