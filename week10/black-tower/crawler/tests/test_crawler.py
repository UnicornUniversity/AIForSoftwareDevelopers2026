"""Smoke tests for the crawler's world model and rules.

These are fast (< 5 s) and deliberately stop short of solving the whole book;
the full plan is exercised by ``python crawl.py``.
"""
from __future__ import annotations

from dataclasses import dataclass

from blacktower.combat import Enemy, FightSimulator
from blacktower.journey import _fight_summary
from blacktower.planner import capability_providers, requirement_labels
from blacktower.rules import State, expand, has_modifier, start_state
from blacktower.world import World


def test_cartridge_has_every_scene() -> None:
    world = World()
    assert sorted(world.cartridge.scenes) == list(range(1, 656))
    assert set(world.cartridge.victory_ids) == {655}


def test_audited_gates_are_merged() -> None:
    world = World()
    gates = world.all_gates()
    assert len(gates) == 25
    assert sum(1 for gate in gates if gate.source == "override") == 6

    ring = [gate for gate in world.gates(388) if gate.requires_modifier == 214]
    assert [gate.target for gate in ring] == [602]

    orange = [gate for gate in world.gates(275) if gate.requires_modifier == 200]
    assert [gate.target for gate in orange] == [475]
    assert orange[0].consumes_item


def test_start_state_stats() -> None:
    state = start_state(9)
    assert (state.strength, state.dexterity, state.charm) == (24, 8, 7)
    assert sorted(state.luck) == [1, 2, 4, 5]
    assert state.spells_used == 0


def test_ring_opens_the_gate_only_when_carried() -> None:
    world = World()
    fights = FightSimulator(samples=60, seed=1)
    base = State(
        scene=388,
        strength=12,
        max_strength=12,
        dexterity=8,
        charm=7,
    )
    without = [
        t for t in expand(world, base, fights)
        if t.step.kind == "gate" and t.step.target == 602
    ]
    assert without == []

    with_ring = State(
        scene=388,
        strength=12,
        max_strength=12,
        dexterity=8,
        charm=7,
        inventory=frozenset({("gold ring", 214)}),
    )
    assert has_modifier(with_ring, 214)
    with_gate = [
        t for t in expand(world, with_ring, fights)
        if t.step.kind == "gate" and t.step.target == 602
    ]
    assert len(with_gate) == 1
    # The ring is not consumed: scene 388's gate is a pointer, not a cost.
    assert with_gate[0].state.inventory == with_ring.inventory


def test_combat_simulation_is_deterministic() -> None:
    world = World()
    enemies = tuple(
        Enemy.from_dict(raw)
        for raw in (world.scene(257).combat or {}).get("enemies", ())
    )
    first = FightSimulator(samples=200, seed=655)
    second = FightSimulator(samples=200, seed=655)
    a = first.result(12, 8, enemies, frozenset())
    b = second.result(12, 8, enemies, frozenset())
    assert a.win_probability == b.win_probability
    assert a.strength_after == b.strength_after
    assert 0 <= a.win_probability <= 1


def test_requirement_labels_name_the_winning_items() -> None:
    world = World()
    labels = requirement_labels(world)
    start_items = {
        int(value)
        for caps, _ in labels[1]
        for kind, value in caps
        if kind == "item"
    }
    assert {200, 214} <= start_items

    providers = capability_providers(world)
    assert 336 in providers[("item", 200)]
    assert 356 in providers[("item", 214)]
    assert providers[("flag", "princess_awake")] == {324, 475}


@dataclass
class FakeStep:
    probability: float
    detail: str


def test_fight_summary_does_not_repeat_the_estimate() -> None:
    step = FakeStep(
        probability=0.653,
        detail="estimated win chance 65.3%; median STR after a win 9 (IQR 3–13)",
    )
    assert _fight_summary(step) == (
        "65.3% estimated win chance — median STR after a win 9 (IQR 3–13)"
    )
