"""Replay a planned route with real dice.

The search prices a route with Monte Carlo estimates and a ``-log(p)`` risk
budget.  This module answers the other question: if the robot executes *this
exact list of paragraphs* ten thousand times, how often does it reach scene
655?  Fights are re-simulated with the strength carried between them; ability
tests are re-rolled; deterministic paragraphs replay their planned state.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field, replace

from .combat import Enemy, simulate
from .rules import State
from .world import World


@dataclass
class ReplayResult:
    runs: int
    wins: int
    seed: int
    fight_stats: list[dict] = field(default_factory=list)
    losses: dict[int, int] = field(default_factory=dict)   # scene -> count

    @property
    def rate(self) -> float:
        return self.wins / self.runs if self.runs else 0.0

    def as_dict(self) -> dict:
        return {
            "runs": self.runs,
            "wins": self.wins,
            "rate": round(self.rate, 6),
            "seed": self.seed,
            "fights": self.fight_stats,
            "losses": {str(scene): count for scene, count in sorted(self.losses.items())},
        }


def _enemies(world: World, scene_id: int) -> tuple[Enemy, ...]:
    combat = world.scene(scene_id).combat or {}
    return tuple(Enemy.from_dict(raw) for raw in combat.get("enemies", ()))


def _combo(spell: str | None) -> frozenset[str]:
    if not spell:
        return frozenset()
    return frozenset(part.strip() for part in spell.split(",") if part.strip())


def _strength_from_recovery(node, strength: int) -> int:
    """Apply the same recovery the planner used, starting from ``strength``."""
    budget = node.state.strength - (node.parent.state.strength if node.parent else node.state.strength)
    return min(node.state.max_strength, strength + max(0, budget))


def replay_plan(
    world: World,
    plan,
    runs: int = 10_000,
    seed: int = 655,
    god_mode: bool = False,
) -> ReplayResult:
    nodes = plan.nodes()
    rng = random.Random(seed)
    result = ReplayResult(runs=runs, wins=0, seed=seed)
    fight_wins: dict[int, int] = {}
    fight_seen: dict[int, int] = {}
    fight_scene: dict[int, str] = {}

    for _ in range(runs):
        state: State = plan.start
        strength = state.strength
        won = True
        for node in nodes:
            step = node.step
            if step.kind == "fight":
                enemies = _enemies(world, step.scene)
                combo = _combo(step.spell)
                fight_seen[step.scene] = fight_seen.get(step.scene, 0) + 1
                fight_scene[step.scene] = step.label
                if god_mode:
                    won_fight, strength_after = True, strength
                else:
                    won_fight, strength_after = simulate(
                        strength, state.dexterity, enemies, combo, rng
                    )
                if not won_fight:
                    fight_wins.setdefault(step.scene, 0)
                    result.losses[step.scene] = result.losses.get(step.scene, 0) + 1
                    won = False
                    break
                strength = strength_after
                fight_wins[step.scene] = fight_wins.get(step.scene, 0) + 1
            elif step.kind == "roll":
                if rng.random() >= step.probability:
                    result.losses[step.scene] = result.losses.get(step.scene, 0) + 1
                    won = False
                    break
                # The planned node carries the success branch's state.
                state = replace(node.state, strength=min(strength, node.state.max_strength))
            elif step.kind == "offering":
                # The planned node's inventory is authoritative for later gates.
                state = replace(state, inventory=node.state.inventory, flags=node.state.flags)
            elif step.kind == "recover":
                strength = _strength_from_recovery(node, strength)
                state = replace(node.state, strength=strength)
            else:
                state = replace(node.state, strength=min(strength, node.state.max_strength))
                strength = state.strength

        if won:
            result.wins += 1

    for scene, seen in fight_seen.items():
        result.fight_stats.append(
            {
                "scene": scene,
                "label": fight_scene.get(scene, ""),
                "attempts": seen,
                "wins": fight_wins.get(scene, 0),
                "rate": round(fight_wins.get(scene, 0) / seen, 6) if seen else 0.0,
            }
        )
    result.fight_stats.sort(key=lambda entry: entry["scene"])
    return result
