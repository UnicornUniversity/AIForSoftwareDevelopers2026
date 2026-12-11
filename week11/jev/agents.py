"""The three navigation agents.

* JevAgent       - Jev makes each decision; low confidence escalates to DeepSeek.
* DeepSeekAgent  - DeepSeek decides every step on its own.
* AStarAgent     - ordinary A* over the cells the agent has actually discovered.

The agents share no memory object and no maze object.  Each one owns an
`AgentMemory` and receives observations from its own `MazeEnvironment`.
"""

from __future__ import annotations

import heapq
import itertools
import json
import os
import time
from dataclasses import dataclass
from typing import Callable, Iterable, Mapping, Protocol

import requests

# Use the operating system trust store for HTTPS.  This matters on machines
# behind a corporate TLS-inspecting proxy: without it, Python's certifi bundle
# can reject the proxy certificate even though the OS trusts it.
try:
    import truststore

    truststore.inject_into_ssl()
except Exception:  # pragma: no cover - only relevant on unusual TLS setups
    pass

from config import (
    ACTIONS,
    DEEPSEEK_BASE_URL,
    DEEPSEEK_MODEL,
    JEV_MODEL,
    TYPESAFE_BASE_URL,
    Settings,
)
from maze import DELTAS, DIRECTIONS, ActionResult, Observation, render_map

Coordinate = tuple[int, int]

_OPPOSITE = {
    "NORTH": "SOUTH",
    "SOUTH": "NORTH",
    "EAST": "WEST",
    "WEST": "EAST",
}


class AgentError(RuntimeError):
    """Raised when an agent cannot produce a valid action."""


class DeepSeekError(AgentError):
    """Raised when the DeepSeek response cannot be validated."""


# ---------------------------------------------------------------------------
# Shared prompt / memory helpers
# ---------------------------------------------------------------------------


class AgentMemory:
    """Private, in-memory navigation history for one agent.

    Nothing here is shared with another agent, persisted between runs, or
    populated from anything except this agent's own observations and action
    results.  The full structure is small enough to dump into the run JSON;
    the LLM request receives only a compact summary plus a visited overlay on
    the map.
    """

    def __init__(self) -> None:
        self.known: dict[Coordinate, str] = {}
        self.visited: set[Coordinate] = set()
        self.actions: list[dict] = []
        self.dead_ends: set[Coordinate] = set()
        self.attempted: dict[Coordinate, dict[str, str]] = {}
        self.revisits: list[dict] = []
        self.start: Coordinate | None = None
        self.target: Coordinate | None = None
        self.width = 0
        self.height = 0

    @property
    def size(self) -> int:
        return len(self.known)

    def update_observation(self, observation: Observation) -> None:
        """Merge only what this agent can currently see into memory."""
        self.known.update(observation.visible)
        self.visited.add(observation.position)
        self.start = observation.start
        self.target = observation.target
        self.width = observation.width
        self.height = observation.height
        self._refresh_dead_ends()

    # Backwards-compatible alias used by older tests.
    def update(self, observation: Observation) -> None:
        self.update_observation(observation)

    def record_result(
        self,
        decision: "Decision",
        result: ActionResult,
        origin: Coordinate,
    ) -> None:
        """Record the outcome of one action after the environment applies it."""
        destination = result.position
        was_visited = destination in self.visited
        self.visited.add(destination)

        if decision.action in ("MOVE_FORWARD", "MOVE_BACKWARD"):
            direction = (
                result.facing
                if decision.action == "MOVE_FORWARD"
                else _OPPOSITE[result.facing]
            )
            self.attempted.setdefault(origin, {})[direction] = (
                "moved" if result.moved else "wall"
            )
            if result.moved and was_visited:
                self.revisits.append(
                    {
                        "step": len(self.actions) + 1,
                        "from": list(origin),
                        "to": list(destination),
                        "action": decision.action,
                    }
                )

        self.actions.append(
            {
                "step": len(self.actions) + 1,
                "action": decision.action,
                "source": decision.source,
                "origin": list(origin),
                "position": list(destination),
                "facing": result.facing,
                "moved": result.moved,
                "result": result.description,
            }
        )
        self._refresh_dead_ends()

    def _refresh_dead_ends(self) -> None:
        """A visited cell is an explored dead end when it has at most one exit
        and that exit has already been visited.  Cells with two or more open
        neighbours are corridors/junctions, not dead ends.  Unknown neighbours
        prevent the conclusion in a partial maze.
        """
        dead: set[Coordinate] = set()
        for cell in self.visited:
            if self.target is not None and cell == self.target:
                continue
            neighbours = []
            for dr, dc in DELTAS.values():
                neighbour = (cell[0] + dr, cell[1] + dc)
                if 0 <= neighbour[0] < self.height and 0 <= neighbour[1] < self.width:
                    neighbours.append(neighbour)
            # An unknown neighbour might be an exit; do not call it a dead end.
            if any(neighbour not in self.known for neighbour in neighbours):
                continue
            open_neighbours = [
                neighbour
                for neighbour in neighbours
                if self.known.get(neighbour) == "open"
            ]
            if len(open_neighbours) <= 1 and all(
                neighbour in self.visited for neighbour in open_neighbours
            ):
                dead.add(cell)
        self.dead_ends = dead

    def prompt_summary(self, current: Coordinate) -> dict:
        """Compact memory for an LLM request; never includes unknown cells."""
        return {
            "visited_count": len(self.visited),
            "known_wall_count": sum(
                1 for status in self.known.values() if status == "wall"
            ),
            "known_free_count": sum(
                1 for status in self.known.values() if status == "open"
            ),
            "dead_end_count": len(self.dead_ends),
            "dead_ends": [list(cell) for cell in sorted(self.dead_ends)][:10],
            "current_cell_is_dead_end": current in self.dead_ends,
            "revisit_count": len(self.revisits),
            "current_cell_attempts": dict(self.attempted.get(current, {})),
            "recent_revisits": [
                list(item["to"]) for item in self.revisits[-5:]
            ],
        }

    def snapshot(self, current: Coordinate) -> dict:
        """Full JSON-friendly memory for inspection after a run."""
        return {
            "visited_cells": [list(cell) for cell in sorted(self.visited)],
            "known_walls": [
                list(cell)
                for cell, status in sorted(self.known.items())
                if status == "wall"
            ],
            "known_free": [
                list(cell)
                for cell, status in sorted(self.known.items())
                if status == "open"
            ],
            "actions": [dict(action) for action in self.actions],
            "dead_ends": [list(cell) for cell in sorted(self.dead_ends)],
            "attempted_directions": {
                f"{row},{col}": dict(directions)
                for (row, col), directions in sorted(self.attempted.items())
            },
            "revisits": [dict(item) for item in self.revisits],
            "summary": self.prompt_summary(current),
        }


def build_observation_payload(
    observation: Observation,
    memory: AgentMemory,
    *,
    legal_actions: Iterable[str] = ACTIONS,
) -> dict:
    """A compact JSON observation plus this agent's private memory summary."""
    blocked_moves = []
    if not observation.front_open:
        blocked_moves.append("MOVE_FORWARD")
    if not observation.back_open:
        blocked_moves.append("MOVE_BACKWARD")

    # Turns and STOP are always legal by default.  A move into a wall is not
    # offered.  The anti-stall exclusions below may also remove a move that
    # would undo the last move, or turns that repeat in place.
    base_legal = [action for action in legal_actions if action not in blocked_moves]

    condition_notes = {
        "fully_observable": "The complete maze is visible.",
        "partially_observable": (
            "Only nearby cells are visible. '?' cells are undiscovered; "
            "discovered cells remain in memory. Exploration may be required."
        ),
        "dynamic": (
            "The complete maze is visible, but walls can change between steps. "
            "The map below is the current map."
        ),
    }

    map_rows = render_map(
        memory.known,
        observation.width,
        observation.height,
        observation.position,
        observation.facing,
        observation.target,
        visited=memory.visited,
    )

    recent_history = [dict(item) for item in memory.actions[-5:]]

    # The cell the agent came from on its most recent move.  Turns after that
    # move do not change the position, so this remains the cell to avoid.
    previous_cell: list[int] | None = None
    for item in reversed(memory.actions):
        if item.get("action") in ("MOVE_FORWARD", "MOVE_BACKWARD"):
            previous_cell = list(item["origin"])
            break

    dr, dc = DELTAS[observation.facing]
    ahead = (observation.position[0] + dr, observation.position[1] + dc)
    behind = (observation.position[0] - dr, observation.position[1] - dc)
    backtrack_move: str | None = None
    if previous_cell is not None:
        previous = tuple(previous_cell)
        if observation.front_open and ahead == previous:
            backtrack_move = "MOVE_FORWARD"
        elif observation.back_open and behind == previous:
            backtrack_move = "MOVE_BACKWARD"

    last_two = memory.actions[-2:]
    two_turns = (
        len(last_two) == 2
        and all(
            item.get("action") in ("TURN_LEFT", "TURN_RIGHT") for item in last_two
        )
    )
    turn_loop = two_turns and all(
        tuple(item.get("position", [])) == observation.position
        for item in last_two
    )

    positions = [observation.start] + [
        tuple(item["position"]) for item in memory.actions
    ]
    ping_pong = (
        len(positions) >= 3
        and positions[-1] == positions[-3]
        and positions[-2] != positions[-1]
    )

    memory_summary = memory.prompt_summary(observation.position)
    memory_warning = None
    if memory_summary["current_cell_is_dead_end"]:
        memory_warning = (
            "This cell is a known dead end from earlier exploration. Leave it "
            "and avoid re-entering it unless no other route is available."
        )

    # Anti-stall legal-action policy (local, uses only this agent's history):
    # * do not undo the last move when another route can reach a different cell
    #   (the other move is open, or a side turn leads to an open cell);
    # * after two turns in place, require a move if one is legal.
    legal = list(base_legal)
    excluded: list[str] = []
    other_route = (
        (backtrack_move == "MOVE_FORWARD" and observation.back_open)
        or (backtrack_move == "MOVE_BACKWARD" and observation.front_open)
        or observation.left_open
        or observation.right_open
    )
    if (
        backtrack_move is not None
        and other_route
        and backtrack_move in legal
    ):
        legal.remove(backtrack_move)
        excluded.append(backtrack_move)
    if two_turns and any(
        move in legal for move in ("MOVE_FORWARD", "MOVE_BACKWARD")
    ):
        removed_turns = [
            action
            for action in ("TURN_LEFT", "TURN_RIGHT")
            if action in legal
        ]
        legal = [action for action in legal if action not in removed_turns]
        excluded.extend(removed_turns)

    stuck_warning = None
    if turn_loop:
        stuck_warning = (
            "You have turned in place for two steps without moving. "
            "Choose an action that changes your position: use the open move "
            "in legal_actions. Do not alternate turns again."
        )
    elif ping_pong:
        stuck_warning = (
            "You moved away and immediately returned to the same cell. "
            "Do not undo your last move. Choose a legal action that explores a "
            "different cell; continue through the corridor instead of "
            "ping-ponging back to previous_cell."
        )

    return {
        "task": "Navigate the grid maze to the target cell T.",
        "condition": observation.condition,
        "condition_note": condition_notes.get(observation.condition, ""),
        "step": observation.step + 1,
        "steps_remaining": max(observation.max_steps - observation.step, 0),
        "maze": {
            "width": observation.width,
            "height": observation.height,
            "target": list(observation.target),
            "coordinates": "[row, col]; row 0 is the top row",
            "map": map_rows,
            "map_columns": "".join(
                str(col % 10) for col in range(observation.width)
            ),
            "map_rows_numbered": [
                f"{row:2d} {line}" for row, line in enumerate(map_rows)
            ],
            "legend": (
                "^ > v < = agent and facing direction; T = target; "
                "# = wall; . = open unvisited; o = visited open; "
                "? = undiscovered"
            ),
        },
        "agent": {
            "row": observation.position[0],
            "col": observation.position[1],
            "facing": observation.facing,
        },
        "local_view": {
            "ahead": "open" if observation.front_open else "wall",
            "behind": "open" if observation.back_open else "wall",
            "left": "open" if observation.left_open else "wall",
            "right": "open" if observation.right_open else "wall",
        },
        "previous_cell": previous_cell,
        "last_step": (
            {
                "action": observation.last_action,
                "result": observation.last_result,
            }
            if observation.last_action
            else None
        ),
        "recent_history": recent_history,
        "stuck_warning": stuck_warning,
        "memory": memory_summary,
        "memory_warning": memory_warning,
        "recent_environment_changes": list(observation.recent_events),
        "legal_actions": legal,
        "blocked_moves": blocked_moves,
        "excluded_actions": excluded,
        "movement_rules": {
            "MOVE_FORWARD": "Move one cell in the facing direction if open.",
            "MOVE_BACKWARD": "Move one cell opposite the facing direction if open.",
            "TURN_LEFT": "Rotate 90 degrees counter-clockwise in place.",
            "TURN_RIGHT": "Rotate 90 degrees clockwise in place.",
            "STOP": "End the run. A STOP before the target is a failure.",
        },
        "navigation_rules": [
            "MOVE_FORWARD and MOVE_BACKWARD change your position; "
            "TURN_LEFT and TURN_RIGHT do not.",
            "Prefer MOVE_FORWARD when the cell ahead is open.",
            "If forward is blocked, turn toward an open side cell (left or "
            "right) and move forward on the next step, or use MOVE_BACKWARD "
            "if behind is open.",
            "Do not return to previous_cell if it is the cell ahead or behind "
            "and another legal action exists. Continue through the corridor "
            "instead of undoing your last move.",
            "Do not alternate TURN_LEFT and TURN_RIGHT in place. If "
            "recent_history or stuck_warning shows repeated turns or "
            "ping-ponging, choose an action that explores a different cell.",
            "Actions in excluded_actions are unavailable for this step because "
            "they would undo progress or repeat turns. Choose only from "
            "legal_actions.",
            "The memory summary lists visited counts, known dead ends, and the "
            "directions already attempted from this cell. Avoid re-entering a "
            "known dead end when another route exists.",
        ],
    }


@dataclass
class Decision:
    """One validated action plus the evidence behind it."""

    action: str
    source: str  # "jev" | "deepseek" | "astar"
    reason: str = ""
    jev: dict | None = None
    escalation: dict | None = None
    deepseek: dict | None = None


class Agent(Protocol):
    """The tiny interface the runner needs from every agent."""

    memory: AgentMemory
    api_calls: dict[str, int]
    models: dict[str, str]
    usage: dict[str, int]
    latencies: dict[str, list[float]]

    def decide(self, observation: Observation) -> Decision: ...

    def close(self) -> None: ...


# ---------------------------------------------------------------------------
# Jev + DeepSeek hybrid
# ---------------------------------------------------------------------------

JEV_CRITERIA: dict[str, str] = {
    "MOVE_FORWARD": "Move one cell forward in the facing direction if that cell is open. Prefer this when the cell ahead is open.",
    "MOVE_BACKWARD": "Move one cell backward, opposite the facing direction, if that cell is open. Use this mainly to back out of a dead end or when a side turn would not help.",
    "TURN_LEFT": "Rotate 90 degrees counter-clockwise in place. Prefer turning toward an open side cell so the next forward move can proceed.",
    "TURN_RIGHT": "Rotate 90 degrees clockwise in place. Prefer turning toward an open side cell so the next forward move can proceed.",
    "STOP": "End navigation now. Only use this when no useful progress is possible.",
}

JEV_INSTRUCTIONS = (
    "You are choosing the single next action for an agent navigating a grid maze. "
    "The state contains the agent's position and facing direction, the known map, "
    "local_view with the status of the cells ahead/behind/left/right, "
    "previous_cell, recent_history, a possible stuck_warning, the target T, and "
    "the current step budget. legal_actions is the current allowed set; "
    "excluded_actions lists actions removed by the anti-stall policy. "
    "MOVE_FORWARD and MOVE_BACKWARD change position; turns do not. Prefer forward "
    "movement when it is open. If forward is blocked, turn toward an open side "
    "cell and move next step, or move backward. Do not return to previous_cell "
    "when another legal action exists, and do not alternate TURN_LEFT and "
    "TURN_RIGHT in place. Choose exactly one action."
)


class JevAgent:
    """Hybrid agent: Jev first, DeepSeek only when Jev's confidence is low."""

    name = "jev"

    def __init__(
        self,
        settings: Settings,
        *,
        jev_call: Callable[[dict], dict] | None = None,
        deepseek: "DeepSeekClient | None" = None,
    ) -> None:
        self.settings = settings
        self.memory = AgentMemory()
        self._jev_call = jev_call
        self._client = None
        self.deepseek = deepseek or DeepSeekClient()
        self.api_calls = {"jev": 0, "deepseek": 0}
        self.latencies: dict[str, list[float]] = {
            "jev": [],
            "deepseek": [],
        }
        self.models: dict[str, str] = {}
        self.usage = {
            "jev_input_tokens": 0,
            "jev_output_tokens": 0,
            "deepseek_prompt_tokens": 0,
            "deepseek_completion_tokens": 0,
        }

    # -- model wrappers -----------------------------------------------------

    def _call_jev(self, payload: dict) -> dict:
        if self._jev_call is not None:
            return self._jev_call(payload)

        # Imported lazily so the rest of the app (and the tests) work even
        # before `pip install -r requirements.txt` has been run.
        from typesafe_sdk import Choice, RetryPolicy, TypeSafeClient

        if self._client is None:
            api_key = os.environ.get("TYPESAFE_API_KEY", "").strip()
            if not api_key:
                raise AgentError(
                    "TYPESAFE_API_KEY is not set. Create .env from "
                    ".env.example in the project root and add a key from https://console.typesafe.ai/keys."
                )
            self._client = TypeSafeClient(
                api_key=api_key,
                model=JEV_MODEL,
                base_url=TYPESAFE_BASE_URL,
                retry=RetryPolicy(max_retries=0),  # one attempt per step
                timeout=60.0,
            )

        question = Choice(
            instructions=JEV_INSTRUCTIONS,
            criteria=dict(JEV_CRITERIA),
        )
        response = self._client.system_one(
            state=payload,
            questions={"action": question},
            model=JEV_MODEL,
        )
        answer = response.choices["action"]
        choice = str(answer.choice).strip().upper()
        if choice not in ACTIONS:
            raise AgentError(f"Jev returned an unknown action: {choice!r}")

        usage = response.usage
        return {
            "choice": choice,
            "confidence": float(answer.confidence),
            "probabilities": {
                str(name): float(value)
                for name, value in answer.probabilities.items()
            },
            "model": response.model,
            "usage": {
                "input_tokens": getattr(usage, "input_tokens", None),
                "output_tokens": getattr(usage, "output_tokens", None),
            },
        }

    def _record_jev(self, result: dict) -> None:
        if result.get("model"):
            self.models["jev"] = result["model"]
        usage = result.get("usage") or {}
        self.usage["jev_input_tokens"] += int(usage.get("input_tokens") or 0)
        self.usage["jev_output_tokens"] += int(usage.get("output_tokens") or 0)

    def _record_deepseek(self, result: dict) -> None:
        if result.get("model"):
            self.models["deepseek"] = result["model"]
        usage = result.get("usage") or {}
        self.usage["deepseek_prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
        self.usage["deepseek_completion_tokens"] += int(
            usage.get("completion_tokens") or 0
        )

    # -- decision policy ----------------------------------------------------

    def decide(self, observation: Observation) -> Decision:
        self.memory.update_observation(observation)
        payload = build_observation_payload(observation, self.memory)
        threshold = self.settings.jev_confidence_threshold

        self.api_calls["jev"] += 1
        jev_result: dict | None = None
        jev_error: str | None = None
        jev_started = time.perf_counter()
        try:
            jev_result = self._call_jev(payload)
            self._record_jev(jev_result)
        except Exception as exc:  # network, auth, malformed response, ...
            jev_error = f"{type(exc).__name__}: {exc}"
        finally:
            self.latencies["jev"].append(time.perf_counter() - jev_started)

        legal = set(payload.get("legal_actions", ACTIONS))
        jev_choice_legal = (
            jev_result is not None and jev_result["choice"] in legal
        )

        if (
            jev_result is not None
            and jev_choice_legal
            and jev_result["confidence"] >= threshold
        ):
            confidence = jev_result["confidence"]
            return Decision(
                action=jev_result["choice"],
                source="jev",
                reason=(
                    f"Jev confidence {confidence:.2f} is at or above the "
                    f"threshold {threshold:.2f}."
                ),
                jev=jev_result,
            )

        # --- escalation ----------------------------------------------------
        if jev_error is not None:
            escalation = {
                "reason": "Jev call failed; escalating to DeepSeek.",
                "detail": jev_error,
                "threshold": threshold,
                "outcome": "pending",
            }
        elif jev_result is not None and not jev_choice_legal:
            confidence = jev_result["confidence"]
            escalation = {
                "reason": (
                    f"Jev chose {jev_result['choice']}, which is not legal here "
                    "(blocked, or excluded by the anti-stall policy); "
                    "escalating to DeepSeek."
                ),
                "threshold": threshold,
                "jev_action": jev_result["choice"],
                "jev_confidence": confidence,
                "jev_probabilities": jev_result["probabilities"],
                "jev_action_legal": False,
                "outcome": "pending",
            }
        else:
            assert jev_result is not None
            confidence = jev_result["confidence"]
            escalation = {
                "reason": (
                    f"Jev confidence {confidence:.2f} is below the threshold "
                    f"{threshold:.2f}; escalating to DeepSeek."
                ),
                "threshold": threshold,
                "jev_action": jev_result["choice"],
                "jev_confidence": confidence,
                "jev_probabilities": jev_result["probabilities"],
                "jev_action_legal": True,
                "outcome": "pending",
            }

        self.api_calls["deepseek"] += 1
        deepseek_started = time.perf_counter()
        try:
            deepseek_result = self.deepseek.decide(payload, escalation=escalation)
            self._record_deepseek(deepseek_result)
        except Exception as exc:
            escalation["deepseek_error"] = f"{type(exc).__name__}: {exc}"
            if jev_result is None:
                escalation["outcome"] = "both_models_failed"
                raise AgentError(
                    "Jev failed and the DeepSeek escalation also failed. "
                    f"Jev error: {jev_error}. "
                    f"DeepSeek error: {escalation['deepseek_error']}"
                ) from exc

            if not jev_choice_legal:
                escalation["outcome"] = "deepseek_failed_jev_action_illegal"
                raise AgentError(
                    "DeepSeek escalation failed, and Jev's action was not legal "
                    "in this state. "
                    f"DeepSeek error: {escalation['deepseek_error']}"
                ) from exc

            escalation["outcome"] = "deepseek_failed_fallback_to_jev"
            return Decision(
                action=jev_result["choice"],
                source="jev",
                reason=(
                    "DeepSeek escalation failed; falling back to Jev's "
                    "low-confidence action."
                ),
                jev=jev_result,
                escalation=escalation,
            )
        finally:
            self.latencies["deepseek"].append(
                time.perf_counter() - deepseek_started
            )

        escalation["outcome"] = "deepseek_action_used"
        return Decision(
            action=deepseek_result["action"],
            source="deepseek",
            reason="Jev confidence was insufficient; DeepSeek chose the action.",
            jev=jev_result,
            escalation=escalation,
            deepseek=deepseek_result,
        )

    def close(self) -> None:
        client = self._client
        self._client = None
        if client is not None and hasattr(client, "close"):
            try:
                client.close()
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Standalone DeepSeek agent
# ---------------------------------------------------------------------------

DEEPSEEK_SYSTEM_PROMPT = """You are an independent maze-navigation agent.
At each step you receive a JSON observation describing the maze, the agent's
position and facing direction, local_view (ahead/behind/left/right), legal
actions, recent history, and any stuck warning. Choose exactly one action from
legal_actions.

Navigation rules:
- MOVE_FORWARD and MOVE_BACKWARD change your position; TURN_LEFT and TURN_RIGHT
  do not.
- Prefer MOVE_FORWARD when the cell ahead is open.
- If forward is blocked, turn toward an open side cell (left or right) and move
  forward on the next step, or use MOVE_BACKWARD if behind is open.
- Do not return to previous_cell when it is the cell ahead or behind and another
  legal action exists. Continue through the corridor instead of undoing your
  last move.
- Never alternate TURN_LEFT and TURN_RIGHT in place. If recent_history or
  stuck_warning shows repeated turns or ping-ponging, choose an action that
  explores a different cell if one is legal.
- Some actions may appear in excluded_actions because they would undo your last
  move or repeat turns. They are not available; choose only from legal_actions.

Respond with JSON only, in exactly this shape:
{"action": "MOVE_FORWARD", "reason": "one short sentence"}

The action must be exactly one of the legal_actions. Do not output markdown,
code fences, or any text outside the JSON object."""


class DeepSeekClient:
    """Minimal direct HTTP client for the official DeepSeek chat endpoint.

    `requests` is used directly (rather than an OpenAI SDK) because the
    DeepSeek API documents its own contract and no automatic retries are wanted.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str = DEEPSEEK_MODEL,
        base_url: str = DEEPSEEK_BASE_URL,
        timeout: float = 60.0,
        transport: Callable[[str, dict, dict, float], dict] | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.transport = transport

    def decide(self, observation: dict, escalation: dict | None = None) -> dict:
        api_key = (self.api_key or os.environ.get("DEEPSEEK_API_KEY", "")).strip()
        if not api_key and self.transport is None:
            raise AgentError(
                "DEEPSEEK_API_KEY is not set. Create .env from "
                ".env.example in the project root and add a key from the DeepSeek platform."
            )

        user_payload = dict(observation)
        if escalation is not None:
            user_payload["escalation"] = escalation
            if escalation.get("jev_action"):
                user_payload["jev_decision"] = {
                    "action": escalation["jev_action"],
                    "confidence": escalation["jev_confidence"],
                    "probabilities": escalation["jev_probabilities"],
                }
            user_payload["instruction"] = (
                "Jev proposed an action with low confidence (or failed). "
                "Evaluate the observation independently and choose the single "
                "best legal action. Do not simply copy the proposal."
            )

        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": DEEPSEEK_SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": json.dumps(user_payload, ensure_ascii=False),
                },
            ],
            "response_format": {"type": "json_object"},
            # A maze step needs a short JSON action, not a long chain of
            # thought.  DeepSeek's thinking mode is on by default; disabling it
            # keeps the response inside max_tokens and avoids empty content
            # with finish_reason="length".  Both fields are documented ways to
            # turn thinking off.
            "thinking": {"type": "disabled"},
            "reasoning_effort": "none",
            "temperature": 0.0,
            "max_tokens": 512,
            "stream": False,
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        url = f"{self.base_url}/chat/completions"

        if self.transport is not None:
            response = self.transport(url, headers, body, self.timeout)
        else:
            http_response = requests.post(
                url,
                headers=headers,
                json=body,
                timeout=self.timeout,
            )
            if not http_response.ok:
                raise DeepSeekError(
                    f"DeepSeek HTTP {http_response.status_code}: "
                    f"{http_response.text[:300]}"
                )
            try:
                response = http_response.json()
            except ValueError as exc:
                raise DeepSeekError(
                    f"DeepSeek returned non-JSON HTTP content: {http_response.text[:300]}"
                ) from exc

        try:
            message = response["choices"][0]["message"]
            content = message.get("content")
        except (KeyError, IndexError, TypeError) as exc:
            raise DeepSeekError(
                f"Unexpected DeepSeek response shape: {str(response)[:300]}"
            ) from exc

        if not content or not content.strip():
            finish_reason = response.get("choices", [{}])[0].get("finish_reason")
            raise DeepSeekError(
                "DeepSeek returned empty JSON content "
                f"(finish_reason={finish_reason!r}); no retry is performed."
            )

        cleaned = content.strip()
        if cleaned.startswith("```"):
            # Be tolerant of a code fence even though JSON mode should not add one.
            cleaned = cleaned.removeprefix("```json").removeprefix("```")
            cleaned = cleaned.removesuffix("```").strip()

        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise DeepSeekError(
                f"DeepSeek content is not valid JSON: {cleaned[:300]}"
            ) from exc

        if not isinstance(data, dict):
            raise DeepSeekError("DeepSeek JSON must be an object.")

        action = str(data.get("action", "")).strip().upper()
        if action not in ACTIONS:
            raise DeepSeekError(
                f"DeepSeek returned an invalid action: {data.get('action')!r}"
            )

        legal = observation.get("legal_actions")
        if not isinstance(legal, list) or not legal:
            legal = list(ACTIONS)
        if action not in legal:
            raise DeepSeekError(
                f"DeepSeek returned an action that is not legal in this state: "
                f"{action!r}; legal actions are {legal}."
            )

        reason = data.get("reason", "")
        return {
            "action": action,
            "reason": str(reason)[:500],
            "model": response.get("model"),
            "usage": response.get("usage"),
            "raw_content": content,
        }


class DeepSeekAgent:
    """A standalone DeepSeek navigation agent with its own memory."""

    name = "deepseek"

    def __init__(self, client: DeepSeekClient | None = None) -> None:
        self.memory = AgentMemory()
        self.client = client or DeepSeekClient()
        self.api_calls = {"deepseek": 0}
        self.latencies: dict[str, list[float]] = {"deepseek": []}
        self.models: dict[str, str] = {}
        self.usage = {
            "deepseek_prompt_tokens": 0,
            "deepseek_completion_tokens": 0,
        }

    def decide(self, observation: Observation) -> Decision:
        self.memory.update_observation(observation)
        payload = build_observation_payload(observation, self.memory)

        self.api_calls["deepseek"] += 1
        started = time.perf_counter()
        try:
            result = self.client.decide(payload)
        except Exception as exc:
            raise AgentError(f"DeepSeek call failed: {exc}") from exc
        finally:
            self.latencies["deepseek"].append(time.perf_counter() - started)

        if result.get("model"):
            self.models["deepseek"] = result["model"]
        usage = result.get("usage") or {}
        self.usage["deepseek_prompt_tokens"] += int(usage.get("prompt_tokens") or 0)
        self.usage["deepseek_completion_tokens"] += int(
            usage.get("completion_tokens") or 0
        )

        return Decision(
            action=result["action"],
            source="deepseek",
            reason=result.get("reason", ""),
            deepseek=result,
        )

    def close(self) -> None:
        pass


# ---------------------------------------------------------------------------
# A* agent
# ---------------------------------------------------------------------------


def _passable(known: Mapping[Coordinate, str], cell: Coordinate, start: Coordinate) -> bool:
    return known.get(cell) == "open" or cell == start


def _heuristic(cell: Coordinate, goals: set[Coordinate]) -> int:
    r, c = cell
    return min(abs(r - gr) + abs(c - gc) for gr, gc in goals)


def astar_actions(
    known: Mapping[Coordinate, str],
    width: int,
    height: int,
    start: Coordinate,
    facing: str,
    goals: set[Coordinate],
) -> list[str] | None:
    """Return the cheapest action sequence from start to any goal.

    States are (row, col, direction), so turns cost one step just like moves.
    Only cells present in `known` as "open" are traversable; this is what keeps
    A* inside the same observability constraints as the other agents.
    """
    if start in goals:
        return []

    start_state = (start[0], start[1], DIRECTIONS.index(facing))
    queue: list[tuple[int, int, int, tuple[int, int, int]]] = []
    counter = itertools.count()
    heapq.heappush(queue, (_heuristic(start, goals), 0, next(counter), start_state))
    best_cost = {start_state: 0}
    came_from: dict[tuple[int, int, int], tuple[tuple[int, int, int], str]] = {}
    goal_state: tuple[int, int, int] | None = None

    while queue:
        _, cost, _, state = heapq.heappop(queue)
        if cost > best_cost.get(state, 10**9):
            continue
        r, c, direction = state
        if (r, c) in goals:
            goal_state = state
            break

        successors: list[tuple[tuple[int, int, int], str]] = [
            ((r, c, (direction - 1) % 4), "TURN_LEFT"),
            ((r, c, (direction + 1) % 4), "TURN_RIGHT"),
        ]
        dr, dc = DELTAS[DIRECTIONS[direction]]
        forward = (r + dr, c + dc)
        if _passable(known, forward, start):
            successors.append(((forward[0], forward[1], direction), "MOVE_FORWARD"))
        backward = (r - dr, c - dc)
        if _passable(known, backward, start):
            successors.append(((backward[0], backward[1], direction), "MOVE_BACKWARD"))

        for next_state, action in successors:
            nr, nc, _ = next_state
            if not (0 <= nr < height and 0 <= nc < width):
                continue
            next_cost = cost + 1
            if next_cost >= best_cost.get(next_state, 10**9):
                continue
            best_cost[next_state] = next_cost
            came_from[next_state] = (state, action)
            heapq.heappush(
                queue,
                (
                    next_cost + _heuristic((nr, nc), goals),
                    next_cost,
                    next(counter),
                    next_state,
                ),
            )

    if goal_state is None:
        return None

    actions: list[str] = []
    state = goal_state
    while state != start_state:
        previous, action = came_from[state]
        actions.append(action)
        state = previous
    actions.reverse()
    return actions


def frontier_cells(
    known: Mapping[Coordinate, str], width: int, height: int
) -> set[Coordinate]:
    """Known open cells that touch at least one undiscovered cell."""
    frontiers: set[Coordinate] = set()
    for (r, c), status in known.items():
        if status != "open":
            continue
        for dr, dc in DELTAS.values():
            nr, nc = r + dr, c + dc
            if 0 <= nr < height and 0 <= nc < width and (nr, nc) not in known:
                frontiers.add((r, c))
                break
    return frontiers


class AStarAgent:
    """Ordinary A* using only the cells this agent has discovered."""

    name = "astar"

    def __init__(self) -> None:
        self.memory = AgentMemory()
        self.api_calls: dict[str, int] = {}
        self.latencies: dict[str, list[float]] = {}
        self.models: dict[str, str] = {}
        self.usage: dict[str, int] = {}
        self.last_plan: list[str] = []

    def decide(self, observation: Observation) -> Decision:
        self.memory.update_observation(observation)
        known = self.memory.known
        target = observation.target

        if known.get(target) == "open":
            plan = astar_actions(
                known,
                observation.width,
                observation.height,
                observation.position,
                observation.facing,
                {target},
            )
            if plan:
                self.last_plan = plan
                return Decision(
                    action=plan[0],
                    source="astar",
                    reason=f"A*: moving along a {len(plan)}-action path to the target.",
                )
            if plan == []:
                # Already at the target (the runner normally handles this).
                return Decision(
                    action="STOP",
                    source="astar",
                    reason="A*: already at the target.",
                )
            # `plan is None`: the target is visible but not yet connected in
            # the discovered map, so fall through and explore a frontier.

        frontiers = frontier_cells(known, observation.width, observation.height)
        if frontiers:
            plan = astar_actions(
                known,
                observation.width,
                observation.height,
                observation.position,
                observation.facing,
                frontiers,
            )
            if plan:
                self.last_plan = plan
                return Decision(
                    action=plan[0],
                    source="astar",
                    reason=(
                        "A*: target is not reachable in the discovered map; "
                        f"moving toward a frontier ({len(plan)} actions)."
                    ),
                )

        return Decision(
            action="STOP",
            source="astar",
            reason="A*: no known path or frontier remains.",
        )

    def close(self) -> None:
        pass
