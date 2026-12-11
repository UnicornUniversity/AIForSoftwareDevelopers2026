"""Grid maze generation, observability, and the three environment conditions.

The maze is a small grid of blocked (`#`) and open (`.`) cells.  Agents move
between open cells and carry a facing direction.  Every agent gets its own
`MazeEnvironment` built from the same immutable `MazeSpec`, so no agent can
observe or change another agent's copy.
"""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass
from typing import Iterable

WALL = "#"
OPEN = "."

NORTH, EAST, SOUTH, WEST = "NORTH", "EAST", "SOUTH", "WEST"
DIRECTIONS: tuple[str, ...] = (NORTH, EAST, SOUTH, WEST)
DELTAS: dict[str, tuple[int, int]] = {
    NORTH: (-1, 0),
    EAST: (0, 1),
    SOUTH: (1, 0),
    WEST: (0, -1),
}
ARROWS: dict[str, str] = {NORTH: "^", EAST: ">", SOUTH: "v", WEST: "<"}

Coordinate = tuple[int, int]


@dataclass(frozen=True)
class MazeSpec:
    """The immutable description from which every agent builds its own maze."""

    width: int
    height: int
    seed: int
    start: Coordinate
    start_orientation: str
    target: Coordinate
    walls: frozenset[Coordinate]
    events: tuple[dict, ...] = ()

    def to_dict(self) -> dict:
        return {
            "width": self.width,
            "height": self.height,
            "seed": self.seed,
            "start": list(self.start),
            "start_orientation": self.start_orientation,
            "target": list(self.target),
            "walls": [list(cell) for cell in sorted(self.walls)],
            "events": [dict(event) for event in self.events],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MazeSpec":
        return cls(
            width=int(data["width"]),
            height=int(data["height"]),
            seed=int(data["seed"]),
            start=tuple(data["start"]),
            start_orientation=data["start_orientation"],
            target=tuple(data["target"]),
            walls=frozenset(tuple(cell) for cell in data["walls"]),
            events=tuple(dict(event) for event in data.get("events", [])),
        )


@dataclass
class Observation:
    """What one agent is allowed to know at one decision point."""

    condition: str
    width: int
    height: int
    position: Coordinate
    facing: str
    target: Coordinate
    start: Coordinate
    step: int
    max_steps: int
    visible: dict[Coordinate, str]  # (row, col) -> "open" | "wall"
    front_open: bool
    back_open: bool
    left_open: bool = False
    right_open: bool = False
    history: tuple[dict, ...] = ()
    recent_events: tuple[dict, ...] = ()
    last_action: str | None = None
    last_result: str | None = None


@dataclass(frozen=True)
class ActionResult:
    action: str
    description: str
    moved: bool
    position: Coordinate
    facing: str
    at_target: bool


# ---------------------------------------------------------------------------
# Maze generation
# ---------------------------------------------------------------------------


def _in_bounds(width: int, height: int, r: int, c: int) -> bool:
    return 0 <= r < height and 0 <= c < width


def _neighbours(r: int, c: int) -> Iterable[Coordinate]:
    for dr, dc in DELTAS.values():
        yield r + dr, c + dc


def _reachable(grid: list[list[str]], start: Coordinate, target: Coordinate) -> bool:
    """Breadth-first reachability check on a generated grid."""
    height, width = len(grid), len(grid[0])
    if grid[start[0]][start[1]] != OPEN or grid[target[0]][target[1]] != OPEN:
        return False
    seen = {start}
    queue = deque([start])
    while queue:
        r, c = queue.popleft()
        if (r, c) == target:
            return True
        for nr, nc in _neighbours(r, c):
            if (
                _in_bounds(width, height, nr, nc)
                and (nr, nc) not in seen
                and grid[nr][nc] == OPEN
            ):
                seen.add((nr, nc))
                queue.append((nr, nc))
    return False


def _carve_maze(rng: random.Random, width: int, height: int) -> list[list[str]]:
    """Recursive-backtracker maze on odd coordinates."""
    grid = [[WALL] * width for _ in range(height)]
    grid[1][1] = OPEN
    stack: list[Coordinate] = [(1, 1)]

    while stack:
        r, c = stack[-1]
        candidates = []
        for dr, dc in DELTAS.values():
            nr, nc = r + dr * 2, c + dc * 2
            if _in_bounds(width, height, nr, nc) and grid[nr][nc] == WALL:
                candidates.append((nr, nc))

        if not candidates:
            stack.pop()
            continue

        nr, nc = rng.choice(candidates)
        grid[(r + nr) // 2][(c + nc) // 2] = OPEN
        grid[nr][nc] = OPEN
        stack.append((nr, nc))

    return grid


def _braid(
    rng: random.Random, grid: list[list[str]], width: int, height: int, factor: float
) -> None:
    """Remove a few walls so the maze has loops (needed for dynamic changes)."""
    candidates: list[Coordinate] = []
    for r in range(2, height - 2):
        for c in range(2, width - 2):
            if grid[r][c] != WALL:
                continue
            open_neighbours = sum(
                1
                for nr, nc in _neighbours(r, c)
                if _in_bounds(width, height, nr, nc) and grid[nr][nc] == OPEN
            )
            if open_neighbours >= 2:
                candidates.append((r, c))

    rng.shuffle(candidates)
    for r, c in candidates[: int(len(candidates) * factor)]:
        grid[r][c] = OPEN


def _plan_events(
    grid: list[list[str]],
    width: int,
    height: int,
    start: Coordinate,
    target: Coordinate,
    rng: random.Random,
    interval: int,
    max_steps: int,
) -> tuple[dict, ...]:
    """Plan deterministic wall changes that keep the target reachable.

    A change is applied at the *start* of a loop step.  Every agent receives
    the same schedule, so equivalent initial conditions are preserved.
    """
    working = [row[:] for row in grid]
    events: list[dict] = []
    used: set[Coordinate] = set()

    for at_step in range(interval, max_steps, interval):
        options: list[tuple[str, Coordinate]] = []
        for r in range(1, height - 1):
            for c in range(1, width - 1):
                cell = (r, c)
                if cell in used or cell in (start, target):
                    continue
                open_neighbours = sum(
                    1
                    for nr, nc in _neighbours(r, c)
                    if _in_bounds(width, height, nr, nc)
                    and working[nr][nc] == OPEN
                )
                if working[r][c] == OPEN and open_neighbours >= 2:
                    options.append(("closed", cell))
                elif working[r][c] == WALL and open_neighbours >= 2:
                    options.append(("opened", cell))

        rng.shuffle(options)
        for change, (r, c) in options[:60]:
            previous = working[r][c]
            working[r][c] = WALL if change == "closed" else OPEN
            if _reachable(working, start, target):
                events.append(
                    {"at_step": at_step, "cell": [r, c], "change": change}
                )
                used.add((r, c))
                break
            working[r][c] = previous

    return tuple(events)


def generate_maze(
    width: int = 15,
    height: int = 15,
    seed: int = 42,
    *,
    dynamic: bool = False,
    dynamic_change_interval: int = 20,
    max_steps: int = 300,
    loop_factor: float = 0.10,
) -> MazeSpec:
    """Generate one maze spec for a comparison run."""
    if width % 2 == 0 or height % 2 == 0:
        raise ValueError("Maze width and height must be odd numbers.")
    if min(width, height) < 5:
        raise ValueError("Maze width and height must be at least 5.")

    rng = random.Random(seed)
    grid = _carve_maze(rng, width, height)
    _braid(rng, grid, width, height, loop_factor)

    start = (1, 1)
    target = (height - 2, width - 2)

    events: tuple[dict, ...] = ()
    if dynamic:
        # Use a separate RNG stream so toggling dynamics does not change the
        # underlying maze for a given seed.
        events = _plan_events(
            grid,
            width,
            height,
            start,
            target,
            random.Random(seed + 10_000),
            dynamic_change_interval,
            max_steps,
        )

    walls = frozenset(
        (r, c)
        for r in range(height)
        for c in range(width)
        if grid[r][c] == WALL
    )
    return MazeSpec(
        width=width,
        height=height,
        seed=seed,
        start=start,
        start_orientation=NORTH,
        target=target,
        walls=walls,
        events=events,
    )


# ---------------------------------------------------------------------------
# Per-agent environment
# ---------------------------------------------------------------------------


class MazeEnvironment:
    """One agent's private copy of the maze."""

    def __init__(self, spec: MazeSpec):
        self.spec = spec
        self.walls: set[Coordinate] = set(spec.walls)
        self.position: Coordinate = spec.start
        self.facing: str = spec.start_orientation
        self.steps = 0
        self.applied_events: list[dict] = []
        self.history: list[dict] = []
        self.last_action: str | None = None
        self.last_result: str | None = None

    @property
    def at_target(self) -> bool:
        return self.position == self.spec.target

    def in_bounds(self, cell: Coordinate) -> bool:
        return _in_bounds(self.spec.width, self.spec.height, *cell)

    def passable(self, cell: Coordinate) -> bool:
        # The cell an agent already occupies always lets it move out, even if
        # a dynamic event closed that cell underneath it.
        return self.in_bounds(cell) and (cell == self.position or cell not in self.walls)

    def cell_ahead(self) -> Coordinate:
        dr, dc = DELTAS[self.facing]
        return self.position[0] + dr, self.position[1] + dc

    def cell_behind(self) -> Coordinate:
        dr, dc = DELTAS[self.facing]
        return self.position[0] - dr, self.position[1] - dc

    def cell_left(self) -> Coordinate:
        direction = DIRECTIONS[(DIRECTIONS.index(self.facing) - 1) % 4]
        dr, dc = DELTAS[direction]
        return self.position[0] + dr, self.position[1] + dc

    def cell_right(self) -> Coordinate:
        direction = DIRECTIONS[(DIRECTIONS.index(self.facing) + 1) % 4]
        dr, dc = DELTAS[direction]
        return self.position[0] + dr, self.position[1] + dc

    def apply_events(self, loop_step: int) -> list[dict]:
        """Apply every scheduled change for this step and return the changes."""
        applied: list[dict] = []
        for event in self.spec.events:
            if event["at_step"] != loop_step:
                continue
            cell = tuple(event["cell"])
            if event["change"] == "closed":
                self.walls.add(cell)
            else:
                self.walls.discard(cell)
            record = dict(event)
            applied.append(record)
            self.applied_events.append(record)
        return applied

    def observe(self, condition: str, radius: int) -> Observation:
        visible: dict[Coordinate, str] = {}
        fully_observable = condition != "partially_observable"

        if fully_observable:
            for r in range(self.spec.height):
                for c in range(self.spec.width):
                    visible[(r, c)] = "wall" if (r, c) in self.walls else "open"
        else:
            pr, pc = self.position
            for r in range(max(0, pr - radius), min(self.spec.height, pr + radius + 1)):
                for c in range(
                    max(0, pc - radius), min(self.spec.width, pc + radius + 1)
                ):
                    if abs(r - pr) + abs(c - pc) <= radius:
                        visible[(r, c)] = (
                            "wall" if (r, c) in self.walls else "open"
                        )

        # The agent's own cell is always traversable from its point of view.
        visible[self.position] = "open"

        return Observation(
            condition=condition,
            width=self.spec.width,
            height=self.spec.height,
            position=self.position,
            facing=self.facing,
            target=self.spec.target,
            start=self.spec.start,
            step=self.steps,
            max_steps=0,  # filled in by the runner
            visible=visible,
            front_open=self.passable(self.cell_ahead()),
            back_open=self.passable(self.cell_behind()),
            left_open=self.passable(self.cell_left()),
            right_open=self.passable(self.cell_right()),
            history=tuple(dict(item) for item in self.history[-6:]),
            recent_events=tuple(dict(e) for e in self.applied_events[-3:]),
            last_action=self.last_action,
            last_result=self.last_result,
        )

    def apply_action(self, action: str) -> ActionResult:
        action = action.strip().upper()
        if action not in {"MOVE_FORWARD", "MOVE_BACKWARD", "TURN_LEFT", "TURN_RIGHT", "STOP"}:
            raise ValueError(f"Unknown action: {action!r}")

        moved = False
        if action == "TURN_LEFT":
            self.facing = DIRECTIONS[(DIRECTIONS.index(self.facing) - 1) % 4]
            description = f"Turned left; now facing {self.facing}."
        elif action == "TURN_RIGHT":
            self.facing = DIRECTIONS[(DIRECTIONS.index(self.facing) + 1) % 4]
            description = f"Turned right; now facing {self.facing}."
        elif action == "MOVE_FORWARD":
            destination = self.cell_ahead()
            if self.passable(destination):
                self.position = destination
                moved = True
                description = f"Moved forward to {destination}."
            else:
                description = f"Blocked: {destination} is a wall."
        elif action == "MOVE_BACKWARD":
            destination = self.cell_behind()
            if self.passable(destination):
                self.position = destination
                moved = True
                description = f"Moved backward to {destination}."
            else:
                description = f"Blocked: {destination} is a wall."
        else:  # STOP
            description = "Stopped."

        self.steps += 1
        self.last_action = action
        self.last_result = description
        self.history.append(
            {
                "step": self.steps,
                "action": action,
                "result": description,
                "position": list(self.position),
                "facing": self.facing,
            }
        )
        self.history = self.history[-8:]
        return ActionResult(
            action=action,
            description=description,
            moved=moved,
            position=self.position,
            facing=self.facing,
            at_target=self.at_target,
        )


# ---------------------------------------------------------------------------
# Rendering helpers shared by prompts and the dashboard
# ---------------------------------------------------------------------------


def render_map(
    known: dict[Coordinate, str],
    width: int,
    height: int,
    position: Coordinate,
    facing: str,
    target: Coordinate,
    visited: set[Coordinate] | None = None,
) -> list[str]:
    """Render the agent's known map as text rows (used in LLM prompts).

    `o` marks a visited open cell so the model can see its own trail without
    receiving a long list of coordinates.
    """
    visited = visited or set()
    rows: list[str] = []
    for r in range(height):
        row: list[str] = []
        for c in range(width):
            cell = (r, c)
            status = known.get(cell)
            if cell == position:
                row.append(ARROWS[facing])
            elif status == "wall":
                row.append(WALL)
            elif cell == target and status == "open":
                row.append("T")
            elif status == "open":
                row.append("o" if cell in visited else OPEN)
            else:
                row.append("?")
        rows.append("".join(row))
    return rows
