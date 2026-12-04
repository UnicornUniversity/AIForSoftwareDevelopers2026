"""Capability-driven mission planning.

The raw best-first search is good at *routes* but bad at *errands*: the golden
orange sits on a lake branch whose only reward is a gate 40 paragraphs later.
A plain distance-to-victory heuristic will walk straight past it.

This module derives the errands from the graph.  A backward pass labels every
scene with the persistent capabilities (items and flags) needed to reach a
victory scene, plus a cost that penalises combat and spell use.  The labels at
the start scene name the item sets worth trying; each set becomes a plan:

    fetch item 1 -> fetch item 2 -> ... -> search for a victory scene

Every leg is an ordinary rule-following search from the state the previous leg
ended in, so the plan is executable, not just a sketch of one.
"""
from __future__ import annotations

import heapq
import math
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Iterable

from .combat import FightSimulator
from .rules import State, has_modifier
from .search import (
    SearchResult,
    UNREACHABLE,
    distance_to_goal,
    distance_to_scenes,
    graph_edges,
    path_of,
    search,
)
from .world import World

COMBAT_PENALTY = 2.0      # a fight we cannot avoid is worth about e^-2
SPELL_PENALTY = 0.2       # one of the ten spell casts
LABEL_LIMIT = 24          # Pareto labels kept per scene
MAX_POPS = 100_000        # backward relaxation budget
MAX_LEGS = 6              # sanity cap on a plan

Capability = tuple[str, object]   # ("item", modifier) | ("flag", name)


# ---------------------------------------------------------------------------
# backward capability labels
# ---------------------------------------------------------------------------

def _choice_cost(choice) -> tuple[frozenset[Capability], float]:
    caps: set[Capability] = set()
    cost = 0.0
    requires = choice.requires or {}
    if requires.get("flag"):
        caps.add(("flag", requires["flag"]))
    if requires.get("modifier") is not None:
        caps.add(("item", int(requires["modifier"])))
    if requires.get("combat_won"):
        cost += COMBAT_PENALTY
    if requires.get("spell"):
        cost += SPELL_PENALTY
    return frozenset(caps), cost


def _gate_cost(gate) -> tuple[frozenset[Capability], float]:
    caps: set[Capability] = set()
    if gate.requires_flag:
        caps.add(("flag", gate.requires_flag))
    if gate.requires_modifier is not None:
        caps.add(("item", int(gate.requires_modifier)))
    return frozenset(caps), 0.0


def _predecessors(world: World) -> dict[int, list[tuple[int, frozenset, float]]]:
    """``target -> [(source scene, caps, cost)]`` for every modelled edge."""
    reverse: dict[int, list[tuple[int, frozenset, float]]] = defaultdict(list)
    for scene_id in world.cartridge.scenes:
        for choice in world.choices(scene_id):
            caps, cost = _choice_cost(choice)
            if isinstance(choice.target, int):
                targets = [choice.target]
            elif isinstance(choice.target, dict):
                targets = [
                    int(choice.target[key])
                    for key in ("pass", "fail")
                    if choice.target.get(key)
                ]
            else:
                targets = []
            for target in targets:
                reverse[target].append((scene_id, caps, cost))
        for gate in world.gates(scene_id):
            caps, cost = _gate_cost(gate)
            reverse[gate.target].append((scene_id, caps, cost))
    return reverse


def requirement_labels(world: World) -> dict[int, list[tuple[frozenset, float]]]:
    """Pareto-minimal capability sets needed to reach a victory scene.

    A label ``(caps, cost)`` says: arrive at this scene already holding
    ``caps`` and the rest of the way costs about ``cost`` nats of risk.
    Item-gate hops are free; combat hops pay ``COMBAT_PENALTY``.
    """
    reverse = _predecessors(world)
    labels: dict[int, list[tuple[frozenset, float]]] = {
        scene_id: [(frozenset(), 0.0)] for scene_id in world.cartridge.victory_ids
    }
    heap: list[tuple[float, int, int, frozenset]] = [
        (0.0, index, scene_id, frozenset())
        for index, scene_id in enumerate(world.cartridge.victory_ids)
    ]
    heapq.heapify(heap)
    pops = 0
    while heap and pops < MAX_POPS:
        cost, _, scene_id, caps = heapq.heappop(heap)
        pops += 1
        current = labels.get(scene_id, [])
        if (caps, cost) not in current:
            continue
        for source, edge_caps, edge_cost in reverse.get(scene_id, ()):
            new_caps = caps | edge_caps
            new_cost = cost + edge_cost
            bucket = labels.setdefault(source, [])
            if any(
                known <= new_caps and known_cost <= new_cost + 1e-12
                for known, known_cost in bucket
            ):
                continue
            bucket[:] = [
                (known, known_cost)
                for known, known_cost in bucket
                if not (new_caps <= known and new_cost <= known_cost)
            ]
            bucket.append((new_caps, new_cost))
            bucket.sort(key=lambda entry: (len(entry[0]), entry[1]))
            del bucket[LABEL_LIMIT:]
            heapq.heappush(heap, (new_cost, pops, source, new_caps))
    return labels


def capability_providers(world: World) -> dict[Capability, set[int]]:
    providers: dict[Capability, set[int]] = defaultdict(set)
    for scene_id in world.cartridge.scenes:
        for raw in world.offerings(scene_id):
            modifier = raw.get("modifier")
            if modifier is not None:
                providers[("item", int(modifier))].add(scene_id)
        for flag in world.grants(scene_id):
            providers[("flag", flag)].add(scene_id)
    return providers


# ---------------------------------------------------------------------------
# plan construction
# ---------------------------------------------------------------------------

@dataclass
class Leg:
    kind: str                       # "item" | "goal"
    capability: Capability | None
    result: SearchResult

    @property
    def nodes(self):
        return path_of(self.result.goal) if self.result.goal else []


@dataclass
class Plan:
    start: State
    items: frozenset[int]
    legs: list[Leg] = field(default_factory=list)
    label_cost: float = math.inf

    @property
    def end_state(self) -> State | None:
        nodes = self.nodes()
        return nodes[-1].state if nodes else self.start

    @property
    def risk(self) -> float:
        return sum(leg.result.risk for leg in self.legs)

    @property
    def probability(self) -> float:
        return math.exp(-self.risk) if math.isfinite(self.risk) else 0.0

    @property
    def depth(self) -> int:
        return sum(len(leg.nodes) for leg in self.legs)

    def nodes(self):
        out = []
        for leg in self.legs:
            out.extend(leg.nodes)
        return out

    def journeys(self) -> list[tuple[Leg, list]]:
        return [(leg, leg.nodes) for leg in self.legs]


def item_sets(
    world: World,
    labels: dict[int, list[tuple[frozenset, float]]],
    scene_id: int = 1,
    limit: int = 6,
) -> list[tuple[frozenset[int], float]]:
    """Distinct item sets from the best labels at ``scene_id``."""
    seen: set[frozenset[int]] = set()
    out: list[tuple[frozenset[int], float]] = []
    for caps, cost in sorted(labels.get(scene_id, ()), key=lambda e: (e[1], len(e[0]))):
        items = frozenset(int(value) for kind, value in caps if kind == "item")
        if items in seen:
            continue
        seen.add(items)
        out.append((items, cost))
        if len(out) >= limit:
            break
    # The no-errand plan is a useful control: it shows where combat alone leads.
    if frozenset() not in seen:
        out.append((frozenset(), math.inf))
    return out


def forward_reachable(world: World, scene_id: int) -> set[int]:
    seen = {scene_id}
    queue = deque([scene_id])
    while queue:
        current = queue.popleft()
        for target in graph_edges(world, current):
            if target not in seen:
                seen.add(target)
                queue.append(target)
    return seen


class Planner:
    def __init__(self, world: World, fights: FightSimulator):
        self.world = world
        self.fights = fights
        self.labels = requirement_labels(world)
        self.providers = capability_providers(world)
        self.goal_distance = distance_to_goal(world)
        self._provider_distance: dict[Capability, dict[int, int]] = {}
        self._reachable: dict[int, set[int]] = {}
        self._missions: dict[tuple, SearchResult] = {}

    # -- lookups -----------------------------------------------------------

    def provider_distance(self, capability: Capability) -> dict[int, int]:
        if capability not in self._provider_distance:
            scenes = self.providers.get(capability) or set()
            self._provider_distance[capability] = distance_to_scenes(
                self.world, set(scenes)
            ) if scenes else {}
        return self._provider_distance[capability]

    def reachable(self, scene_id: int) -> set[int]:
        if scene_id not in self._reachable:
            self._reachable[scene_id] = forward_reachable(self.world, scene_id)
        return self._reachable[scene_id]

    # -- missions ----------------------------------------------------------

    def fetch_item(
        self,
        state: State,
        modifier: int,
        max_expansions: int,
        time_limit: float,
    ) -> SearchResult:
        key = (state.key(), modifier, "item")
        cached = self._missions.get(key)
        if cached is not None:
            return cached
        capability: Capability = ("item", modifier)
        distance = self.provider_distance(capability)
        result = search(
            self.world,
            state,
            self.fights,
            max_expansions=max_expansions,
            time_limit=time_limit,
            goal=lambda candidate: has_modifier(candidate, modifier),
            distance=distance,
        )
        self._missions[key] = result
        return result

    def reach_goal(
        self,
        state: State,
        max_expansions: int,
        time_limit: float,
    ) -> SearchResult:
        key = (state.key(), "goal")
        cached = self._missions.get(key)
        if cached is not None:
            return cached
        result = search(
            self.world,
            state,
            self.fights,
            max_expansions=max_expansions,
            time_limit=time_limit,
            distance=self.goal_distance,
        )
        self._missions[key] = result
        return result

    # -- plans -------------------------------------------------------------

    def attempt(
        self,
        start: State,
        items: frozenset[int],
        label_cost: float,
        max_expansions: int,
        time_limit: float,
    ) -> Plan | None:
        plan = Plan(start=start, items=items, label_cost=label_cost)
        state = start
        pending = set(items)
        failures: set[int] = set()

        while pending:
            if len(plan.legs) >= MAX_LEGS:
                return None
            reachable = self.reachable(state.scene)
            options = []
            for modifier in pending - failures:
                providers = self.providers.get(("item", modifier)) or set()
                if not (providers & reachable):
                    failures.add(modifier)
                    continue
                distance = self.provider_distance(("item", modifier)).get(
                    state.scene, UNREACHABLE
                )
                options.append((distance, modifier))
            if not options:
                return None
            options.sort()
            _, modifier = options[0]
            result = self.fetch_item(
                state, modifier, max_expansions=max_expansions, time_limit=time_limit
            )
            if not result.goal:
                failures.add(modifier)
                continue
            plan.legs.append(Leg("item", ("item", modifier), result))
            pending.discard(modifier)
            failures.clear()
            state = plan.end_state or state

        result = self.reach_goal(
            state, max_expansions=max_expansions, time_limit=time_limit
        )
        if not result.goal:
            return None
        plan.legs.append(Leg("goal", None, result))
        return plan

    def _used_modifiers(self, plan: Plan) -> set[int]:
        """Item modifiers the finished route actually spends."""
        used: set[int] = set()
        for node in plan.nodes():
            step = node.step
            if step.kind == "gate":
                modifier = (step.payload or {}).get("requires_modifier")
                if modifier is not None:
                    used.add(int(modifier))
            elif step.kind == "choice" and step.target is not None:
                for choice in self.world.choices(step.scene):
                    if isinstance(choice.target, int) and choice.target == step.target:
                        modifier = (choice.requires or {}).get("modifier")
                        if modifier is not None:
                            used.add(int(modifier))
        return used

    def solve(
        self,
        start: State,
        max_candidates: int = 6,
        max_expansions: int = 250_000,
        time_limit: float = 40.0,
        on_candidate=None,
    ) -> Plan | None:
        best: Plan | None = None
        for items, cost in item_sets(self.world, self.labels, start.scene, max_candidates):
            plan = self.attempt(
                start,
                items,
                cost,
                max_expansions=max_expansions,
                time_limit=time_limit,
            )
            if plan is not None:
                fetched = {
                    int(leg.capability[1])
                    for leg in plan.legs
                    if leg.kind == "item" and leg.capability is not None
                }
                if not fetched <= self._used_modifiers(plan):
                    # The detour was unnecessary: the final route found another way.
                    plan = None
            if on_candidate is not None:
                on_candidate(items, cost, plan)
            if plan is None:
                continue
            if best is None or plan.risk < best.risk - 1e-9 or (
                abs(plan.risk - best.risk) <= 1e-9 and plan.depth < best.depth
            ):
                best = plan
        return best
