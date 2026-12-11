"""Pure playback-frame generation for the dashboard.

Everything here works from a saved run dict: no Streamlit, no API calls.  The
dashboard calls these functions once per playback tick, so the recorded action
sequence is the only source of motion.

Key visual rules:
* In the partial condition an agent-specific map shows only cells that agent
  has discovered.  Unknown cells stay "?" forever until the agent sees them.
* Dynamic wall changes are derived from the shared, step-indexed event schedule.
  A finished agent's independent copy is frozen at its final step.
* The complete maze is rendered only by `render_reference_html`, which is a
  separate reference map and is never used by an agent.
"""

from __future__ import annotations

import html
from typing import Any

from config import AGENT_LABELS, AGENT_ORDER

Coordinate = tuple[int, int]

DISPLAY_ARROWS = {"NORTH": "↑", "EAST": "→", "SOUTH": "↓", "WEST": "←"}
AGENT_COLORS = {
    "jev": "#7c3aed",
    "deepseek": "#0891b2",
    "astar": "#16a34a",
}

STATUS_TEXT = {
    "success": "Success",
    "stopped": "Stopped early",
    "max_steps": "Step limit",
    "error": "Error",
    "running": "Running",
    "waiting": "Waiting",
}
STATUS_ICON = {
    "success": "✅",
    "stopped": "⏹️",
    "max_steps": "⏱️",
    "error": "❌",
}

SPEEDS: tuple[float, ...] = (0.5, 1.0, 2.0)
SPEED_INTERVALS: dict[float, float] = {0.5: 0.5, 1.0: 0.25, 2.0: 0.125}


def playback_max_step(run: dict) -> int:
    """The longest recorded action sequence in this comparison."""
    return max(
        (len(result.get("actions", [])) for result in run.get("agents", {}).values()),
        default=0,
    )


def cell_size(width: int) -> int:
    """Keep three maze panels readable and side-by-side on a wide screen."""
    if width <= 15:
        return 20
    if width <= 21:
        return 16
    return 14


def visible_cells(
    center: Coordinate, radius: int, width: int, height: int
) -> set[Coordinate]:
    """The same Manhattan-radius visibility model used by the simulation."""
    pr, pc = center
    cells: set[Coordinate] = set()
    for r in range(max(0, pr - radius), min(height, pr + radius + 1)):
        for c in range(max(0, pc - radius), min(width, pc + radius + 1)):
            if abs(r - pr) + abs(c - pc) <= radius:
                cells.add((r, c))
    return cells


def discovered_cells(
    result: dict,
    maze: dict,
    condition: str,
    radius: int,
    agent_step: int,
) -> set[Coordinate] | None:
    """Cells this agent has seen up to `agent_step`.

    Returns None for fully observable conditions (everything is known).  For the
    partial condition the result is the union of the visibility disks around
    every position the agent has occupied, so the explored area grows exactly
    with the recorded path.
    """
    if condition != "partially_observable":
        return None

    path = result.get("path") or [list(maze["start"])]
    discovered: set[Coordinate] = set()
    for position in path[: agent_step + 1]:
        discovered.update(
            visible_cells(
                tuple(position),
                radius,
                int(maze["width"]),
                int(maze["height"]),
            )
        )
    if path:
        discovered.add(tuple(path[min(agent_step, len(path) - 1)]))
    return discovered


def environment_at(
    maze: dict, step: int
) -> tuple[set[Coordinate], set[Coordinate], set[Coordinate], set[Coordinate]]:
    """Walls at a simulation step plus the visual categories of changes.

    Returns `(walls, dynamic_walls, opened_walls, event_cells)`:
    * `dynamic_walls` were closed by the dynamic schedule.
    * `opened_walls` were originally walls and have been opened.
    * `event_cells` changed immediately before the given action step.
    """
    initial = {tuple(cell) for cell in maze["walls"]}
    walls = set(initial)
    event_cells: set[Coordinate] = set()

    for event in maze.get("events", []):
        at_step = int(event["at_step"])
        cell = tuple(event["cell"])
        if at_step < step:
            if event["change"] == "closed":
                walls.add(cell)
            else:
                walls.discard(cell)
        if at_step == step - 1:
            event_cells.add(cell)

    return walls, walls - initial, initial - walls, event_cells


def dead_end_cells(
    discovered: set[Coordinate] | None,
    visited: set[Coordinate],
    walls: set[Coordinate],
    width: int,
    height: int,
    target: Coordinate,
) -> set[Coordinate]:
    """Known dead ends at this playback step, from the agent's own view.

    A visited cell is an explored dead end when every neighbour is known, it has
    at most one open neighbour, and that exit is already visited.  A cell with
    two or more open neighbours is a corridor/junction, not a dead end.  In a
    partial maze, an unknown neighbour means the cell is not yet confirmed.
    """
    dead: set[Coordinate] = set()
    for cell in visited:
        if cell == target:
            continue
        row, col = cell
        confirmed = True
        open_neighbours: list[Coordinate] = []
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = row + dr, col + dc
            if not (0 <= nr < height and 0 <= nc < width):
                continue  # the border is a wall
            neighbour = (nr, nc)
            if discovered is not None and neighbour not in discovered:
                confirmed = False
                break
            if neighbour not in walls:
                open_neighbours.append(neighbour)
        if (
            confirmed
            and len(open_neighbours) <= 1
            and all(neighbour in visited for neighbour in open_neighbours)
        ):
            dead.add(cell)
    return dead


def frame_state(run: dict, key: str, global_step: int) -> dict[str, Any]:
    """Everything needed to draw one agent at one shared playback step."""
    maze = run["maze"]
    result = run["agents"][key]
    actions = result.get("actions", [])
    agent_steps = len(actions)
    agent_step = min(max(int(global_step), 0), agent_steps)

    path = result.get("path") or [list(maze["start"])]
    if not path:
        path = [list(maze["start"])]
    position = tuple(path[min(agent_step, len(path) - 1)])
    if agent_step > 0:
        facing = actions[agent_step - 1].get(
            "facing", maze.get("start_orientation", "NORTH")
        )
        last_action = actions[agent_step - 1]
    else:
        facing = maze.get("start_orientation", "NORTH")
        last_action = None

    walls, dynamic_walls, opened_walls, event_cells = environment_at(maze, agent_step)
    condition = run.get("condition", "fully_observable")
    radius = int(run.get("settings", {}).get("visibility_radius", 2))
    discovered = discovered_cells(result, maze, condition, radius, agent_step)

    target = tuple(maze["target"])
    visited = {tuple(pos) for pos in path[: agent_step + 1]}
    return {
        "key": key,
        "result": result,
        "agent_steps": agent_steps,
        "agent_step": agent_step,
        "global_step": global_step,
        "position": position,
        "facing": facing,
        "last_action": last_action,
        "walls": walls,
        "dynamic_walls": dynamic_walls,
        "opened_walls": opened_walls,
        "event_cells": event_cells,
        "discovered": discovered,
        "target": target,
        "target_known": discovered is None or target in discovered,
        "start": tuple(maze["start"]),
        "visited": visited,
        "dead_ends": dead_end_cells(
            discovered,
            visited,
            walls,
            int(maze["width"]),
            int(maze["height"]),
            target,
        ),
        "last_cells": {position} if last_action is not None else set(),
        "partial": condition == "partially_observable",
    }


def _cell_html(
    *,
    row: int,
    col: int,
    walls: set[Coordinate],
    dynamic_walls: set[Coordinate],
    opened_walls: set[Coordinate],
    discovered: set[Coordinate] | None,
    position: Coordinate | None,
    facing: str,
    target: Coordinate,
    target_known: bool,
    start: Coordinate,
    visited: set[Coordinate],
    dead_ends: set[Coordinate],
    last_cells: set[Coordinate],
    event_cells: set[Coordinate],
) -> str:
    cell = (row, col)
    classes = ["jev-cell"]
    glyph = ""
    visible = discovered is None or cell in discovered

    if position is not None and cell == position:
        classes.append("jev-agent")
        glyph = DISPLAY_ARROWS.get(facing, "?")
    elif not visible:
        classes.append("jev-unknown")
        glyph = "?"
    elif cell in dynamic_walls:
        classes.append("jev-dynwall")
        glyph = "◆"
    elif cell in walls:
        classes.append("jev-wall")
    elif cell == target and target_known:
        classes.append("jev-target")
        glyph = "★"
    elif cell == start:
        classes.append("jev-visited" if cell in visited else "jev-open")
        classes.append("jev-start")
        glyph = "S"
    elif cell in visited:
        classes.append("jev-visited")
    elif discovered is not None:
        classes.append("jev-explored")
    else:
        classes.append("jev-open")

    if visible:
        if cell in dead_ends and cell not in walls and cell != target:
            classes.append("jev-deadend")
            if not glyph:
                glyph = "×"
        if cell in opened_walls:
            classes.append("jev-opened")
        if cell in last_cells:
            classes.append("jev-last")
        if cell in event_cells:
            classes.append("jev-event")

    return f'<div class="{" ".join(classes)}">{glyph}</div>'


def render_grid(
    *,
    width: int,
    height: int,
    walls: set[Coordinate],
    dynamic_walls: set[Coordinate],
    opened_walls: set[Coordinate],
    discovered: set[Coordinate] | None,
    position: Coordinate | None,
    facing: str,
    target: Coordinate,
    target_known: bool,
    start: Coordinate,
    visited: set[Coordinate],
    dead_ends: set[Coordinate],
    last_cells: set[Coordinate],
    event_cells: set[Coordinate],
    cell: int,
) -> str:
    cells = [
        _cell_html(
            row=r,
            col=c,
            walls=walls,
            dynamic_walls=dynamic_walls,
            opened_walls=opened_walls,
            discovered=discovered,
            position=position,
            facing=facing,
            target=target,
            target_known=target_known,
            start=start,
            visited=visited,
            dead_ends=dead_ends,
            last_cells=last_cells,
            event_cells=event_cells,
        )
        for r in range(height)
        for c in range(width)
    ]
    return (
        f'<div class="jev-grid" '
        f'style="grid-template-columns:repeat({width},{cell}px);--jev-cell:{cell}px">'
        + "".join(cells)
        + "</div>"
    )


def _confidence_text(jev: dict | None) -> str:
    if not jev or jev.get("confidence") is None:
        return ""
    try:
        return f" · Jev confidence {float(jev['confidence']):.2f}"
    except (TypeError, ValueError):
        return ""


def _action_caption(frame: dict) -> str:
    action = frame["last_action"]
    if action is None:
        r, c = frame["position"]
        return (
            f"Start at ({r},{c}), facing "
            f"{html.escape(str(frame['facing']))}. Press Start or Step."
        )

    action_name = html.escape(str(action.get("action", "")))
    result_text = html.escape(str(action.get("result", "")))
    source = str(action.get("source", ""))
    jev = action.get("jev") or {}
    escalation = action.get("escalation") or {}

    if source == "jev":
        source_text = "Jev" + _confidence_text(jev)
    elif source == "deepseek":
        source_text = ("DeepSeek escalation" if jev else "DeepSeek") + _confidence_text(
            jev
        )
    elif source == "astar":
        source_text = "A*"
    else:
        source_text = html.escape(source)

    lines = [
        f"<b>Step {frame['agent_step']}: {action_name}</b> → {result_text}",
        f"Source: <b>{source_text}</b>",
    ]
    reason = str(action.get("reason", "")).strip()
    if reason:
        lines.append(f'<span class="jev-dim">{html.escape(reason[:170])}</span>')
    if escalation:
        escalation_reason = str(escalation.get("reason", "")).strip()
        if escalation_reason:
            lines.append(
                f'<span class="jev-dim">Escalation: '
                f"{html.escape(escalation_reason[:170])}</span>"
            )
    return "<br>".join(lines)


def render_panel(run: dict, frame: dict, grid: str) -> str:
    key = frame["key"]
    result = frame["result"]
    status = result.get("status", "error")
    agent_steps = frame["agent_steps"]
    agent_step = frame["agent_step"]
    global_step = frame["global_step"]

    if status == "waiting":
        badge_text, badge_class = "Waiting", "frozen"
    elif status == "running":
        badge_text, badge_class = "Running", "running"
    elif global_step < agent_steps:
        if global_step == 0 and agent_step == 0:
            badge_text, badge_class = "Ready", "frozen"
        else:
            badge_text, badge_class = "Running", "running"
    elif agent_steps == 0:
        badge_text = STATUS_TEXT.get(status, "No steps")
        badge_class = "error" if status == "error" else "frozen"
    else:
        badge_text = STATUS_TEXT.get(status, status)
        badge_class = status

    target_r, target_c = frame["target"]
    target_note = "visible" if frame["target_known"] else "cell not yet discovered"
    step_text = (
        f"Agent step {agent_step}"
        if status in ("running", "waiting")
        else f"Agent step {agent_step}/{agent_steps}"
    )
    subtitle = (
        f"{step_text} · Target ({target_r},{target_c}) — {target_note}"
    )

    frozen_note = ""
    if global_step > agent_steps:
        frozen_note = (
            f'<div class="jev-frozen">Finished at step {agent_steps}; this '
            "independent copy is frozen at that step.</div>"
        )

    return (
        f'<div class="jev-panel" style="border-top:4px solid {AGENT_COLORS[key]}">'
        f'<div class="jev-head"><span class="jev-dot" '
        f'style="background:{AGENT_COLORS[key]}"></span>'
        f'<span class="jev-name">{AGENT_LABELS[key]}</span>'
        f'<span class="jev-badge {badge_class}">{badge_text}</span></div>'
        f'<div class="jev-sub">{subtitle}</div>'
        f"{grid}"
        f'<div class="jev-caption">{_action_caption(frame)}</div>'
        f"{frozen_note}"
        "</div>"
    )


def _css() -> str:
    return """<style>
.jev-playback,.jev-reference{font-family:"Segoe UI",system-ui,-apple-system,sans-serif;color:#0f172a;background:#f8fafc;border:1px solid #e2e8f0;border-radius:14px;padding:12px;overflow-x:auto;}
.jev-reference{margin-top:10px;}
.jev-note{font-size:12px;line-height:1.5;color:#475569;margin:0 0 8px 0;}
.jev-ref-note{font-size:12px;line-height:1.5;color:#92400e;background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:7px 9px;margin:0 0 9px 0;}
.jev-legend{display:flex;flex-wrap:wrap;gap:5px 13px;font-size:11px;color:#334155;margin:0 0 9px 0;}
.jev-legend span{display:inline-flex;align-items:center;gap:4px;white-space:nowrap;}
.jev-swatch{width:14px;height:14px;border-radius:3px;display:inline-flex;align-items:center;justify-content:center;font-size:10px;font-weight:700;box-sizing:border-box;border:1px solid #cbd5e1;background:#fff;color:#334155;flex:0 0 auto;}
.jev-row{display:flex;gap:14px;flex-wrap:wrap;align-items:flex-start;}
.jev-panel{background:#fff;border:1px solid #e2e8f0;border-radius:12px;padding:10px;box-shadow:0 1px 2px rgba(15,23,42,.04);}
.jev-head{display:flex;align-items:center;gap:7px;font-weight:700;font-size:14px;color:#0f172a;}
.jev-name{white-space:nowrap;}
.jev-dot{width:10px;height:10px;border-radius:50%;display:inline-block;flex:0 0 auto;}
.jev-badge{font-size:10px;font-weight:800;letter-spacing:.02em;padding:2px 7px;border-radius:999px;margin-left:auto;white-space:nowrap;}
.jev-badge.running{background:#dbeafe;color:#1d4ed8;}
.jev-badge.success{background:#dcfce7;color:#15803d;}
.jev-badge.stopped,.jev-badge.max_steps{background:#fef3c7;color:#b45309;}
.jev-badge.error{background:#fee2e2;color:#b91c1c;}
.jev-badge.frozen{background:#e2e8f0;color:#475569;}
.jev-sub{font-size:11px;color:#64748b;margin:2px 0 7px 0;line-height:1.35;}
.jev-grid{display:grid;gap:2px;background:#fff;padding:8px;border-radius:10px;border:1px solid #e2e8f0;width:max-content;}
.jev-cell{width:var(--jev-cell);height:var(--jev-cell);display:flex;align-items:center;justify-content:center;border-radius:4px;font-weight:700;font-size:calc(var(--jev-cell)*.58);line-height:1;box-sizing:border-box;color:#0f172a;}
.jev-wall{background:#334155;border:1px solid #334155;}
.jev-dynwall{background:#c2410c;color:#ffedd5;border:1px solid #9a3412;}
.jev-open{background:#f8fafc;border:1px solid #e2e8f0;}
.jev-explored{background:#dcfce7;border:1px solid #bbf7d0;}
.jev-visited{background:#bfdbfe;border:1px solid #93c5fd;}
.jev-deadend{color:#991b1b;border:2px solid #dc2626 !important;font-weight:900;}
.jev-unknown{background:#e5e7eb;color:#9ca3af;border:1px solid #d1d5db;}
.jev-target{background:#fbbf24;color:#78350f;border:1px solid #f59e0b;}
.jev-start{color:#475569;}
.jev-agent{background:#dc2626;color:#fff;border:1px solid #b91c1c;font-size:calc(var(--jev-cell)*.72);}
.jev-opened{border:2px solid #22c55e !important;}
.jev-last{outline:3px solid #2563eb;outline-offset:-3px;}
.jev-event{box-shadow:inset 0 0 0 3px #f97316;}
.jev-caption{font-size:11.5px;color:#334155;margin-top:7px;max-width:390px;line-height:1.45;overflow-wrap:anywhere;}
.jev-caption b{color:#0f172a;}
.jev-dim{color:#64748b;}
.jev-frozen{font-size:10.5px;color:#b45309;margin-top:4px;line-height:1.35;}
.jev-ref-scroll{overflow-x:auto;max-width:100%;}
</style>"""


def _legend(partial: bool, dynamic: bool) -> str:
    items = ['<span><i class="jev-swatch jev-wall"></i>Wall</span>']
    if dynamic:
        items.append(
            '<span><i class="jev-swatch jev-dynwall">◆</i>Dynamic obstacle</span>'
        )
    items.append('<span><i class="jev-swatch jev-open"></i>Free corridor</span>')
    if partial:
        items.append(
            '<span><i class="jev-swatch jev-explored"></i>Discovered</span>'
        )
    items.append('<span><i class="jev-swatch jev-visited"></i>Visited</span>')
    items.append('<span><i class="jev-swatch jev-deadend" style="background:#fff">×</i>Dead end</span>')
    if partial:
        items.append('<span><i class="jev-swatch jev-unknown">?</i>Unknown</span>')
    items.extend(
        [
            '<span><i class="jev-swatch jev-visited jev-start">S</i>Start</span>',
            '<span><i class="jev-swatch jev-target">★</i>Target</span>',
            '<span><i class="jev-swatch jev-agent">↑</i>Agent</span>',
            '<span><i class="jev-swatch jev-last" style="background:#fff"></i>Last action</span>',
        ]
    )
    if dynamic:
        items.append(
            '<span><i class="jev-swatch jev-event" style="background:#fff"></i>Dynamic change</span>'
        )
    return '<div class="jev-legend">' + "".join(items) + "</div>"


def render_playback_html(
    run: dict, global_step: int, live: bool = False
) -> str:
    """The three independent agent panels at one shared simulation step.

    In live mode each panel uses its own recorded action count: the running
    agent updates, finished agents freeze, and not-yet-started agents wait.
    """
    maze = run["maze"]
    size = cell_size(int(maze["width"]))
    is_live = live or bool(run.get("live"))
    frames = [
        frame_state(
            run,
            key,
            len(run["agents"][key].get("actions", [])) if is_live else global_step,
        )
        for key in AGENT_ORDER
    ]

    panels = []
    for frame in frames:
        grid = render_grid(
            width=int(maze["width"]),
            height=int(maze["height"]),
            walls=frame["walls"],
            dynamic_walls=frame["dynamic_walls"],
            opened_walls=frame["opened_walls"],
            discovered=frame["discovered"],
            position=frame["position"],
            facing=frame["facing"],
            target=frame["target"],
            target_known=frame["target_known"],
            start=frame["start"],
            visited=frame["visited"],
            dead_ends=frame["dead_ends"],
            last_cells=frame["last_cells"],
            event_cells=frame["event_cells"],
            cell=size,
        )
        panels.append(render_panel(run, frame, grid))

    condition = run.get("condition", "fully_observable")
    if is_live:
        note = (
            "<b>Live run.</b> Agents execute sequentially to keep per-agent "
            "timing accurate: the current agent updates one action at a time, "
            "finished agents stay frozen, and not-yet-started agents show "
            "Waiting. The full side-by-side replay appears after the run."
        )
    else:
        note = (
            "<b>Independent copies.</b> Each panel is one agent's own maze and "
            "memory. The shared clock is the simulation step; an agent that "
            "finishes early is frozen at its final step."
        )
    if condition == "partially_observable":
        note += (
            " Unknown cells (?) stay hidden until that agent discovers them; "
            "the reference map is separate."
        )
    if condition == "dynamic":
        note += (
            " Dynamic wall changes use the same step-indexed schedule in every "
            "active copy."
        )

    return (
        _css()
        + '<div class="jev-playback">'
        + f'<div class="jev-note">{note}</div>'
        + _legend(
            condition == "partially_observable",
            condition == "dynamic",
        )
        + '<div class="jev-row">'
        + "".join(panels)
        + "</div></div>"
    )


def render_reference_html(run: dict, global_step: int) -> str:
    """The complete maze, clearly separated from the agent-specific maps."""
    maze = run["maze"]
    size = cell_size(int(maze["width"]))
    walls, dynamic_walls, opened_walls, event_cells = environment_at(
        maze, global_step
    )
    grid = render_grid(
        width=int(maze["width"]),
        height=int(maze["height"]),
        walls=walls,
        dynamic_walls=dynamic_walls,
        opened_walls=opened_walls,
        discovered=None,  # reference map: every cell is visible
        position=None,
        facing=maze.get("start_orientation", "NORTH"),
        target=tuple(maze["target"]),
        target_known=True,
        start=tuple(maze["start"]),
        visited=set(),
        dead_ends=set(),
        last_cells=set(),
        event_cells=event_cells,
        cell=size,
    )
    return (
        _css()
        + '<div class="jev-reference">'
        + '<div class="jev-ref-note"><b>Reference map — complete maze.</b> '
        + f"Environment at simulation step {global_step}. This reveals every "
        + "cell and is never used by any agent; the panels above are the "
        + "agent-specific discovered maps.</div>"
        + f'<div class="jev-ref-scroll">{grid}</div>'
        + "</div>"
    )
