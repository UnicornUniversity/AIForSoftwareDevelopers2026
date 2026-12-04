"""Player state and legal actions, following ``game-rules.md``.

The world is a graph, but the robot is not a graph walker: it carries STRENGTH,
DEXTERITY, CHARM, a luck sheet, a backpack, food, a flask, spell slots, gold,
and learned passwords.  This module turns one state into the transitions the
book allows.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Iterator

from .combat import COMBAT_SPELLS, Enemy, FightSimulator
from .data import clean_text
from .world import Gate, World

STAT_TABLE: dict[int, tuple[int, int, int]] = {
    2: (8, 22, 8),
    3: (10, 20, 6),
    4: (12, 16, 5),
    5: (9, 18, 8),
    6: (11, 20, 6),
    7: (9, 20, 7),
    8: (10, 16, 7),
    9: (8, 24, 7),
    10: (9, 22, 6),
    11: (10, 18, 7),
    12: (11, 20, 5),
}
SPELL_LIMIT = 10
BACKPACK_CAP = 7
START_GOLD = 15
START_FOOD = 3
FOOD_RESTORE = 4
FLASK_SIPS = 2
FLASK_RESTORE = 2
HEALING_RESTORE = 8


@dataclass(frozen=True)
class State:
    scene: int = 1
    phase: str = "open"            # open | combat
    combat_won: bool = False
    offerings_taken: frozenset[int] = frozenset()

    strength: int = 0
    max_strength: int = 0
    dexterity: int = 0
    charm: int = 0
    luck: frozenset[int] = frozenset({1, 2, 3, 4, 5, 6})

    gold: int = START_GOLD
    food: tuple[int, ...] = (FOOD_RESTORE,) * START_FOOD
    flask: int = FLASK_SIPS
    spells_used: int = 0
    inventory: frozenset[tuple[str, int]] = frozenset()
    flags: frozenset[str] = frozenset()
    steps: int = 0

    def key(self) -> tuple:
        """Identity for duplicate detection; the step counter is excluded."""
        return (
            self.scene, self.phase, self.combat_won, self.offerings_taken,
            self.strength, self.max_strength, self.dexterity, self.charm,
            self.luck, self.gold, tuple(sorted(self.food)), self.flask,
            self.spells_used, self.inventory, self.flags,
        )

    @property
    def food_restore(self) -> int:
        return sum(self.food)

    @property
    def bag_used(self) -> int:
        return len(self.inventory) + (1 if self.food else 0)


@dataclass(frozen=True)
class Step:
    kind: str                       # start | choice | gate | fight | offering | recover | roll
    label: str
    scene: int
    target: int | None = None
    source: str = "data"            # data | derived | override | rules
    probability: float = 1.0
    detail: str = ""
    spell: str | None = None
    roll: str | None = None
    alternatives: tuple[str, ...] = ()
    payload: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        out = {
            "kind": self.kind,
            "label": self.label,
            "scene": self.scene,
            "target": self.target,
            "source": self.source,
            "probability": round(self.probability, 6),
            "detail": self.detail,
        }
        if self.spell:
            out["spell"] = self.spell
        if self.roll:
            out["roll"] = self.roll
        if self.alternatives:
            out["alternatives"] = list(self.alternatives)
        if self.payload:
            out["payload"] = self.payload
        return out


@dataclass(frozen=True)
class Transition:
    state: State
    step: Step
    probability: float


# ---------------------------------------------------------------------------
# starting characters
# ---------------------------------------------------------------------------

def start_state(sum_roll: int, pair: tuple[int, int] | None = None) -> State:
    dex, strength, charm = STAT_TABLE[sum_roll]
    if pair is None:
        # Best luck for that stat line: doubles cross only one square.
        options = [(a, sum_roll - a) for a in range(1, 7) if 1 <= sum_roll - a <= 6]
        options.sort(key=lambda ab: (ab[0] != ab[1], ab))
        pair = options[0]
    crossed = {pair[0], pair[1]}
    return State(
        scene=1,
        strength=strength,
        max_strength=strength,
        dexterity=dex,
        charm=charm,
        luck=frozenset({1, 2, 3, 4, 5, 6} - crossed),
    )


def initial_states() -> list[State]:
    return [start_state(a + b, (a, b)) for a in range(1, 7) for b in range(1, 7)]


def search_starts() -> list[State]:
    """One start per stat line, using the luckiest dice pair for that sum."""
    return [start_state(total) for total in range(2, 13)]


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def charm_probability(charm: int) -> float:
    """P(2d6 <= charm)."""
    if charm >= 12:
        return 1.0
    if charm <= 1:
        return 0.0
    weights = {2: 1, 3: 2, 4: 3, 5: 4, 6: 5, 7: 6, 8: 5, 9: 4, 10: 3, 11: 2, 12: 1}
    return sum(w for face, w in weights.items() if face <= charm) / 36


def has_modifier(state: State, modifier: int) -> bool:
    return any(mod == modifier for _, mod in state.inventory)


def has_item_name(state: State, name: str) -> bool:
    wanted = clean_text(name).lower()
    return any(item_name.lower() == wanted for item_name, _ in state.inventory)


def add_item(state: State, name: str, modifier: int) -> State:
    return replace(state, inventory=state.inventory | {(name, modifier)})


def remove_modifier(state: State, modifier: int) -> State | None:
    for item in sorted(state.inventory):
        if item[1] == modifier:
            return replace(state, inventory=state.inventory - {item})
    return None


def _apply_stat(state: State, stat: str, delta: int) -> State:
    stat = stat.upper()
    if stat == "STRENGTH":
        value = state.strength + delta
        if delta > 0:
            value = min(state.max_strength, value)
        return replace(state, strength=value)
    if stat == "DEXTERITY":
        return replace(state, dexterity=max(1, state.dexterity + delta))
    if stat == "CHARM":
        return replace(state, charm=min(12, max(1, state.charm + delta)))
    return state


def requires_ok(state: State, requires: dict | None) -> bool:
    if not requires:
        return True
    for key, value in requires.items():
        if key == "combat_won":
            if bool(state.combat_won) != bool(value):
                return False
        elif key == "spell":
            # The player allocates any mix of the eight spells; the only
            # constraint is the total number of casts.
            if state.spells_used >= SPELL_LIMIT:
                return False
        elif key == "flag":
            if value not in state.flags:
                return False
        elif key == "not_flag":
            if value in state.flags:
                return False
        elif key == "item":
            if not has_item_name(state, str(value)):
                return False
        elif key == "modifier":
            if not has_modifier(state, int(value)):
                return False
        elif key == "gold":
            if state.gold < int(value):
                return False
        elif key == "food":
            if len(state.food) < int(value):
                return False
        else:
            # Unknown requirement: refuse rather than let the robot cheat.
            return False
    return True


def apply_consumes(state: State, consumes: dict | None, roll: dict | None = None) -> State:
    if not consumes:
        return state
    out = state
    if "spell" in consumes:
        out = replace(out, spells_used=out.spells_used + 1)
    if "item" in consumes:
        wanted = clean_text(str(consumes["item"])).lower()
        item = next((i for i in out.inventory if i[0].lower() == wanted), None)
        if item is not None:
            out = replace(out, inventory=out.inventory - {item})
    if "modifier" in consumes:
        removed = remove_modifier(out, int(consumes["modifier"]))
        if removed is not None:
            out = removed
    if "gold" in consumes:
        out = replace(out, gold=max(0, out.gold - int(consumes["gold"])))
    # "luck_square" is the cost of a luck test; the branch handles it.
    return out


# ---------------------------------------------------------------------------
# scene entry
# ---------------------------------------------------------------------------

def enter_scene(world: World, state: State, target: int) -> State | None:
    if target not in world.cartridge.scenes:
        return None
    scene = world.scene(target)
    child = replace(
        state,
        scene=target,
        phase="open",
        combat_won=False,
        offerings_taken=frozenset(),
        flags=state.flags | frozenset(world.grants(target)),
        steps=state.steps + 1,
    )
    for entry in scene.on_enter:
        if entry.get("kind") == "stat_delta":
            child = _apply_stat(child, entry.get("stat", ""), int(entry.get("delta", 0)))
    if child.strength <= 0:
        return None
    if scene.outcome == "game_over":
        return None
    if scene.outcome == "victory":
        return child
    if scene.combat is not None:
        child = replace(child, phase="combat")
    return child


# ---------------------------------------------------------------------------
# expansion
# ---------------------------------------------------------------------------

def expand(world: World, state: State, fights: FightSimulator) -> Iterator[Transition]:
    scene = world.scene(state.scene)
    if scene.outcome in ("victory", "game_over"):
        return

    if state.phase == "combat":
        yield from _fight_transitions(world, state, fights)
        yield from _choice_transitions(world, state, combat_only=True)
        yield from _gate_transitions(world, state)
        return

    yield from _choice_transitions(world, state, combat_only=False)
    yield from _gate_transitions(world, state)
    yield from _offering_transitions(world, state)
    yield from _recover_transitions(state)


def _fight_transitions(
    world: World, state: State, fights: FightSimulator
) -> Iterator[Transition]:
    scene = world.scene(state.scene)
    combat = scene.combat
    if not combat:
        return
    enemies = tuple(Enemy.from_dict(raw) for raw in combat.get("enemies") or ())
    if not enemies:
        return

    available = {s for s in combat.get("available_combat_spells") or () if s in COMBAT_SPELLS}
    remaining = SPELL_LIMIT - state.spells_used
    combos: list[frozenset[str]] = [frozenset()]
    if available and remaining > 0:
        priority = [s for s in ("Copy", "Dexterity", "Weakness") if s in available]
        if priority:
            single = frozenset({priority[0]})
            if len(single) <= remaining:
                combos.append(single)
        full = frozenset(available)
        if len(full) <= remaining and full not in combos:
            combos.append(full)

    results: list[tuple[frozenset[str], object]] = []
    for combo in combos:
        result = fights.result(state.strength, state.dexterity, enemies, combo)
        results.append((combo, result))

    for combo, result in results:
        if result.win_probability <= 0 or result.strength_after is None:
            continue
        child = replace(
            state,
            strength=max(1, result.strength_after),
            phase="open",
            combat_won=True,
            spells_used=state.spells_used + len(combo),
            steps=state.steps + 1,
        )
        spell_text = ", ".join(sorted(combo)) if combo else "no spells"
        alternatives = []
        for other, other_result in results:
            if other == combo:
                continue
            other_text = ", ".join(sorted(other)) if other else "no spells"
            alternatives.append(
                f"{other_text}: p={other_result.win_probability:.3f}, "
                f"STR {other_result.strength_after}"
            )
        names = ", ".join(e.name for e in enemies)
        yield Transition(
            child,
            Step(
                kind="fight",
                label=f"Fight {names} ({spell_text})",
                scene=state.scene,
                target=None,
                source="rules",
                probability=result.win_probability,
                detail=(
                    f"estimated win chance {result.win_probability:.1%}; "
                    f"median STR after a win {result.strength_after} "
                    f"(IQR {result.p25}–{result.p75})"
                ),
                spell=", ".join(sorted(combo)) or None,
                alternatives=tuple(alternatives),
                payload={
                    "enemies": [e.name for e in enemies],
                    "win_probability": round(result.win_probability, 6),
                    "strength_after": result.strength_after,
                },
            ),
            result.win_probability,
        )


def _choice_transitions(
    world: World, state: State, combat_only: bool
) -> Iterator[Transition]:
    for choice in world.choices(state.scene):
        skips_combat = "combat" in choice.skips
        if combat_only != skips_combat:
            continue
        if not requires_ok(state, choice.requires):
            continue

        base = apply_consumes(state, choice.consumes)
        target = choice.target

        if isinstance(target, dict) and target.get("kind") == "roll":
            roll_type = target.get("type", "luck")
            if roll_type == "luck":
                p = len(state.luck) / 6
                if p > 0:
                    used = frozenset(sorted(state.luck)[1:])
                    child = enter_scene(world, replace(base, luck=used), int(target["pass"]))
                    if child is not None:
                        yield Transition(
                            child,
                            Step(
                                kind="roll",
                                label=f"Test LUCK ({choice.label}) → {target['pass']}",
                                scene=state.scene,
                                target=int(target["pass"]),
                                source="data",
                                probability=p,
                                detail=(
                                    f"{len(state.luck)} of 6 luck squares still clear; "
                                    f"success {p:.1%}, failure → {target['fail']}"
                                ),
                                roll="luck",
                                payload={"luck_remaining": len(state.luck) - 1},
                            ),
                            p,
                        )
                if p < 1:
                    child = enter_scene(world, base, int(target["fail"]))
                    if child is not None:
                        yield Transition(
                            child,
                            Step(
                                kind="roll",
                                label=f"Test LUCK ({choice.label}) → {target['fail']}",
                                scene=state.scene,
                                target=int(target["fail"]),
                                source="data",
                                probability=1 - p,
                                detail=f"failure branch of the luck test ({1 - p:.1%})",
                                roll="luck",
                                payload={"luck_remaining": len(state.luck)},
                            ),
                            1 - p,
                        )
                # The rules let the player decline and count as unlucky.
                if p > 0:
                    child = enter_scene(world, base, int(target["fail"]))
                    if child is not None:
                        yield Transition(
                            child,
                            Step(
                                kind="choice",
                                label=f"Decline the luck test → {target['fail']}",
                                scene=state.scene,
                                target=int(target["fail"]),
                                source="data",
                                probability=1.0,
                                detail="declined the luck test; the book counts it as unlucky",
                            ),
                            1.0,
                        )
            elif roll_type == "charm":
                p = charm_probability(state.charm)
                if p > 0:
                    child = enter_scene(
                        world, replace(base, charm=min(12, state.charm + 1)), int(target["pass"])
                    )
                    if child is not None:
                        yield Transition(
                            child,
                            Step(
                                kind="roll",
                                label=f"Test CHARM {state.charm} → {target['pass']}",
                                scene=state.scene,
                                target=int(target["pass"]),
                                source="data",
                                probability=p,
                                detail=(
                                    f"2d6 ≤ {state.charm} succeeds with p={p:.1%}; "
                                    "success raises CHARM by 1"
                                ),
                                roll="charm",
                                payload={"charm": state.charm, "charm_after": state.charm + 1},
                            ),
                            p,
                        )
                if p < 1:
                    child = enter_scene(
                        world, replace(base, charm=max(1, state.charm - 1)), int(target["fail"])
                    )
                    if child is not None:
                        yield Transition(
                            child,
                            Step(
                                kind="roll",
                                label=f"Test CHARM {state.charm} → {target['fail']}",
                                scene=state.scene,
                                target=int(target["fail"]),
                                source="data",
                                probability=1 - p,
                                detail=(
                                    f"failure branch; CHARM drops to "
                                    f"{max(1, state.charm - 1)}"
                                ),
                                roll="charm",
                                payload={"charm": state.charm, "charm_after": state.charm - 1},
                            ),
                            1 - p,
                        )
            continue

        child = enter_scene(world, base, int(target))
        if child is None:
            continue
        spell = (choice.consumes or {}).get("spell")
        yield Transition(
            child,
            Step(
                kind="choice",
                label=choice.label or f"Go to {target}",
                scene=state.scene,
                target=int(target),
                source="data",
                probability=1.0,
                detail=choice.id,
                spell=str(spell) if spell else None,
            ),
            1.0,
        )


def _gate_transitions(world: World, state: State) -> Iterator[Transition]:
    for gate in world.gates(state.scene):
        if gate.requires_flag and gate.requires_flag not in state.flags:
            continue
        if gate.requires_modifier is not None and not has_modifier(state, gate.requires_modifier):
            continue
        base = state
        if gate.consumes_item and gate.requires_modifier is not None:
            removed = remove_modifier(state, gate.requires_modifier)
            if removed is None:
                continue
            base = removed
        child = enter_scene(world, base, gate.target)
        if child is None:
            continue
        detail = gate.prompt or "the item's printed modifier points at this paragraph"
        if gate.requires_modifier is not None:
            detail = (
                f"{detail} [{state.scene} {gate.requires_modifier:+d} = {gate.target}]"
            )
        yield Transition(
            child,
            Step(
                kind="gate",
                label=gate.label,
                scene=state.scene,
                target=gate.target,
                source=gate.source,
                probability=1.0,
                detail=detail,
                payload=gate.as_dict(),
            ),
            1.0,
        )


def _offering_transitions(world: World, state: State) -> Iterator[Transition]:
    for index, offering in enumerate(world.offerings(state.scene)):
        if index in state.offerings_taken:
            continue
        kind = offering.get("kind")
        if kind not in ("item", "food"):
            continue
        cost = int(offering.get("cost") or 0)
        if cost > state.gold:
            continue
        taken = state.offerings_taken | {index}

        if kind == "food":
            # Three days of food share one backpack slot; extra portions do not
            # consume another one.
            needs_slot = 0 if state.food else 1
            if state.bag_used + needs_slot > BACKPACK_CAP:
                continue
            restore = int((offering.get("stat_delta") or {}).get("STRENGTH", FOOD_RESTORE))
            child = replace(
                state,
                gold=state.gold - cost,
                food=state.food + (restore,),
                offerings_taken=frozenset(taken),
                steps=state.steps + 1,
            )
            label = f"Buy {offering.get('name', 'food')}"
            detail = f"costs {cost} gold; restores {restore} STRENGTH when eaten"
        else:
            modifier = offering.get("modifier")
            if modifier is None:
                continue
            modifier = int(modifier)
            if has_modifier(state, modifier):
                continue
            if state.bag_used + 1 > BACKPACK_CAP:
                continue
            child = replace(
                state,
                gold=state.gold - cost,
                inventory=state.inventory | {(str(offering.get("name", "item")), modifier)},
                offerings_taken=frozenset(taken),
                steps=state.steps + 1,
            )
            label = f"Pick up {offering.get('name', 'item')}"
            detail = f"item modifier {modifier:+d}" + (f"; costs {cost} gold" if cost else "")
            for entry in (offering.get("stat_delta") or {}).items():
                child = _apply_stat(child, entry[0], int(entry[1]))

        yield Transition(
            child,
            Step(
                kind="offering",
                label=label,
                scene=state.scene,
                source="data",
                probability=1.0,
                detail=detail,
                payload={"index": index, "modifier": offering.get("modifier")},
            ),
            1.0,
        )


def _recover_transitions(state: State) -> Iterator[Transition]:
    if state.strength >= state.max_strength:
        return
    # Eat food: one action per distinct restore value.
    for value in sorted(set(state.food), reverse=True):
        index = state.food.index(value)
        food = state.food[:index] + state.food[index + 1:]
        yield Transition(
            replace(
                state,
                strength=min(state.max_strength, state.strength + value),
                food=food,
                steps=state.steps + 1,
            ),
            Step(
                kind="recover",
                label=f"Eat food (+{value} STRENGTH)",
                scene=state.scene,
                source="rules",
                probability=1.0,
                detail=f"{len(state.food)} portions left; eating is allowed outside a fight",
            ),
            1.0,
        )
    if state.flask > 0:
        yield Transition(
            replace(
                state,
                strength=min(state.max_strength, state.strength + FLASK_RESTORE),
                flask=state.flask - 1,
                steps=state.steps + 1,
            ),
            Step(
                kind="recover",
                label=f"Drink from the flask (+{FLASK_RESTORE} STRENGTH)",
                scene=state.scene,
                source="rules",
                probability=1.0,
                detail=f"{state.flask} sip(s) left",
            ),
            1.0,
        )
    if state.spells_used < SPELL_LIMIT:
        yield Transition(
            replace(
                state,
                strength=min(state.max_strength, state.strength + HEALING_RESTORE),
                spells_used=state.spells_used + 1,
                steps=state.steps + 1,
            ),
            Step(
                kind="recover",
                label=f"Cast Healing (+{HEALING_RESTORE} STRENGTH)",
                scene=state.scene,
                source="rules",
                probability=1.0,
                detail=f"{SPELL_LIMIT - state.spells_used} spell slot(s) left",
                spell="Healing",
            ),
            1.0,
        )
