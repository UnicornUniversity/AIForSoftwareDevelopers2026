"""Risk-aware best-first search.

Cost is ``-log(p)``: winning two 50% fights costs the same as one 25% fight.
A tiny step penalty breaks ties in favour of shorter journeys.  States are
pruned with Pareto dominance (more STRENGTH/DEXTERITY/CHARM/gold/luck/flags,
fewer spell slots spent, same inventory).
"""
from __future__ import annotations

import heapq
import math
import time
from collections import deque
from dataclasses import dataclass, field

from .combat import FightSimulator
from .rules import State, Step, Transition, expand, search_starts
from .world import World

STEP_PENALTY = 0.004
MAX_FRONTIER = 120
MAX_DEPTH = 400
DISTANCE_WEIGHT = 0.05
UNREACHABLE = 999


def graph_edges(world: World, scene_id: int) -> set[int]:
    """Every outgoing edge, ignoring requirements.

    ``scenes.json`` keeps the flat ``exits`` as a lossless projection of
    ``choices``.  Using both would turn every gated branch into a free edge, so
    the enriched ``choices`` (plus hand-audited gates) are the authority here.
    """
    targets: set[int] = set()
    for choice in world.choices(scene_id):
        if isinstance(choice.target, int):
            targets.add(choice.target)
        elif isinstance(choice.target, dict):
            if choice.target.get("pass"):
                targets.add(int(choice.target["pass"]))
            if choice.target.get("fail"):
                targets.add(int(choice.target["fail"]))
    for gate in world.gates(scene_id):
        targets.add(gate.target)
    return targets


def _reverse_edges(world: World) -> dict[int, set[int]]:
    reverse: dict[int, set[int]] = {}
    for scene_id in world.cartridge.scenes:
        for target in graph_edges(world, scene_id):
            reverse.setdefault(target, set()).add(scene_id)
    return reverse


def _distances_to(roots: set[int], reverse: dict[int, set[int]]) -> dict[int, int]:
    distance = {scene_id: 0 for scene_id in roots}
    queue = deque(roots)
    while queue:
        current = queue.popleft()
        for parent in reverse.get(current, ()):
            if parent not in distance:
                distance[parent] = distance[current] + 1
                queue.append(parent)
    return distance


def distance_to_goal(world: World) -> dict[int, int]:
    """Optimistic paragraph distance to a victory scene (reverse BFS)."""
    return _distances_to(set(world.cartridge.victory_ids), _reverse_edges(world))


def distance_to_scenes(world: World, roots: set[int]) -> dict[int, int]:
    """Optimistic paragraph distance to any of ``roots`` (reverse BFS)."""
    return _distances_to(roots, _reverse_edges(world))


@dataclass
class Node:
    state: State
    parent: "Node | None" = None
    step: Step | None = None
    risk: float = 0.0
    depth: int = 0
    heuristic: float = 0.0

    @property
    def priority(self) -> float:
        return self.risk + STEP_PENALTY * self.depth + self.heuristic


@dataclass
class SearchResult:
    start: State
    goal: Node | None
    expansions: int
    elapsed: float
    risk: float
    probability: float
    depth: int
    frontier_size: int = 0
    exhausted: bool = False
    seen_scenes: set[int] = field(default_factory=set)
    best_distance: int = 999
    closest: tuple[int, int] | None = None   # (distance, scene)


@dataclass
class _Frontier:
    buckets: dict[tuple, list[tuple[State, float]]] = field(default_factory=dict)

    @staticmethod
    def _key(state: State) -> tuple:
        return (state.scene, state.phase, state.combat_won, state.offerings_taken)

    def dominates(self, a: State, b: State) -> bool:
        if a.max_strength != b.max_strength:
            return False
        if a.inventory != b.inventory:
            return False
        return (
            a.strength >= b.strength
            and a.dexterity >= b.dexterity
            and a.charm >= b.charm
            and a.gold >= b.gold
            and len(a.food) >= len(b.food)
            and a.food_restore >= b.food_restore
            and a.flask >= b.flask
            and a.spells_used <= b.spells_used
            and a.luck >= b.luck
            and a.flags >= b.flags
        )

    def add(self, state: State, risk: float) -> bool:
        """Return True when the state is worth queueing."""
        bucket = self.buckets.setdefault(self._key(state), [])
        for other, _ in bucket:
            if self.dominates(other, state):
                return False
        bucket[:] = [(s, r) for s, r in bucket if not self.dominates(state, s)]
        bucket.append((state, risk))
        if len(bucket) > MAX_FRONTIER:
            bucket.sort(key=lambda item: item[1])
            del bucket[MAX_FRONTIER:]
        return True

    @property
    def size(self) -> int:
        return sum(len(bucket) for bucket in self.buckets.values())


def search(
    world: World,
    start: State,
    fights: FightSimulator,
    max_expansions: int = 400_000,
    time_limit: float = 90.0,
    distance_weight: float = DISTANCE_WEIGHT,
    goal: callable | None = None,
    distance: dict[int, int] | None = None,
    heuristic: callable | None = None,
) -> SearchResult:
    begun = time.perf_counter()
    counter = 0
    goal = goal or (lambda state: state.scene in set(world.cartridge.victory_ids))
    distance = distance if distance is not None else distance_to_goal(world)

    def default_heuristic(state: State) -> float:
        return distance_weight * distance.get(state.scene, UNREACHABLE)

    heuristic = heuristic or default_heuristic

    root = Node(state=start, heuristic=heuristic(start))
    queue: list[tuple[float, int, Node]] = [(root.priority, counter, root)]
    frontier = _Frontier()
    frontier.add(start, 0.0)
    visited: dict[tuple, float] = {start.key(): 0.0}
    expansions = 0
    exhausted = True
    seen_scenes: set[int] = set()
    best_distance = 999
    closest: tuple[int, int] | None = None

    while queue:
        if expansions >= max_expansions or time.perf_counter() - begun > time_limit:
            exhausted = False
            break
        _, _, node = heapq.heappop(queue)
        if goal(node.state):
            return SearchResult(
                start=start,
                goal=node,
                expansions=expansions,
                elapsed=time.perf_counter() - begun,
                risk=node.risk,
                probability=math.exp(-node.risk),
                depth=node.depth,
                frontier_size=frontier.size,
                seen_scenes=seen_scenes,
                best_distance=best_distance,
                closest=closest,
            )
        if node.depth >= MAX_DEPTH:
            continue
        # A cheaper path to the same state has already been expanded.
        if visited.get(node.state.key(), math.inf) < node.risk - 1e-12:
            continue
        expansions += 1
        seen_scenes.add(node.state.scene)
        scene_distance = distance.get(node.state.scene, 999)
        if scene_distance < best_distance:
            best_distance = scene_distance
            closest = (scene_distance, node.state.scene)

        for transition in expand(world, node.state, fights):
            if transition.probability <= 0:
                continue
            risk = node.risk - math.log(transition.probability)
            child = Node(
                state=transition.state,
                parent=node,
                step=transition.step,
                risk=risk,
                depth=node.depth + 1,
                heuristic=heuristic(transition.state),
            )
            key = child.state.key()
            if visited.get(key, math.inf) <= risk:
                continue
            if not frontier.add(child.state, risk):
                continue
            visited[key] = risk
            counter += 1
            heapq.heappush(queue, (child.priority, counter, child))

    return SearchResult(
        start=start,
        goal=None,
        expansions=expansions,
        elapsed=time.perf_counter() - begun,
        risk=math.inf,
        probability=0.0,
        depth=0,
        frontier_size=frontier.size,
        exhausted=exhausted,
        seen_scenes=seen_scenes,
        best_distance=best_distance,
        closest=closest,
    )


def search_all(
    world: World,
    fights: FightSimulator,
    starts: list[State] | None = None,
    max_expansions: int = 250_000,
    time_limit: float = 90.0,
) -> list[SearchResult]:
    starts = starts or search_starts()
    results = []
    for index, start in enumerate(starts, 1):
        result = search(
            world,
            start,
            fights,
            max_expansions=max_expansions,
            time_limit=time_limit,
        )
        results.append(result)
        status = (
            f"p={result.probability:.4f} depth={result.depth}"
            if result.goal
            else "no route"
        )
        print(
            f"  start {index:2}/{len(starts)}  "
            f"STR {start.max_strength:2} DEX {start.dexterity:2} CHARM {start.charm:2}  "
            f"exp={result.expansions:7}  {result.elapsed:5.1f}s  {status}",
            flush=True,
        )
    return results


def path_of(node: Node) -> list[Node]:
    nodes = []
    while node.parent is not None:
        nodes.append(node)
        node = node.parent
    nodes.reverse()
    return nodes


def probability_of(nodes: list[Node]) -> float:
    if not nodes:
        return 1.0
    return math.exp(-nodes[-1].risk)
