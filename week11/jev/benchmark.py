"""Run the three agents on independent copies of one maze and save JSON.

Usage:
    python benchmark.py --condition fully_observable --seed 42
    python benchmark.py --condition partially_observable --seed 7 --radius 2
    python benchmark.py --condition dynamic --seed 42 --change-interval 15
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Callable

from agents import Agent, AStarAgent, DeepSeekAgent, JevAgent
from config import (
    AGENT_LABELS,
    AGENT_ORDER,
    CONDITIONS,
    RESULTS_DIR,
    Settings,
    load_env,
)
from maze import MazeEnvironment, MazeSpec, generate_maze

Progress = Callable[[str], None] | None
StepCallback = (
    Callable[[str, list[dict], list[list[int]], str, int], None] | None
)
LiveCallback = Callable[[dict, int, int], None] | None


def _notify_step(
    on_step: StepCallback,
    key: str,
    actions: list[dict],
    path: list[list[int]],
    status: str,
    step: int,
) -> float:
    """Send a live snapshot and return how long the callback took.

    The caller subtracts this from the agent duration so dashboard rendering
    does not inflate the wall-clock comparison.
    """
    if on_step is None:
        return 0.0
    started = time.perf_counter()
    try:
        on_step(key, actions, path, status, step)
    except Exception:
        pass
    return time.perf_counter() - started


def latency_summary(samples: list[float]) -> dict:
    """Summarize per-call API latency measurements in seconds."""
    values = [float(value) for value in samples if value is not None]
    if not values:
        return {"calls": 0}
    ordered = sorted(values)
    return {
        "calls": len(values),
        "avg_seconds": round(sum(values) / len(values), 4),
        "median_seconds": round(statistics.median(values), 4),
        "min_seconds": round(ordered[0], 4),
        "max_seconds": round(ordered[-1], 4),
        "samples_seconds": [round(value, 4) for value in values],
    }


def _agent_result(
    *,
    key: str,
    agent: Agent,
    status: str,
    actions: list[dict],
    path: list[list[int]],
    environment: MazeEnvironment,
    error: str | None,
    duration: float,
    final_observation,
) -> dict:
    # Include what the agent could see at its final position, then snapshot the
    # full private memory for the JSON result.
    agent.memory.update_observation(final_observation)
    known = dict(agent.memory.known)

    if status == "success":
        detail = f"Reached the target in {len(actions)} steps."
    elif status == "stopped":
        detail = "Stopped before reaching the target."
    elif status == "max_steps":
        detail = "Step budget exhausted."
    else:
        detail = error or "Run failed."

    return {
        "agent": key,
        "label": AGENT_LABELS[key],
        "status": status,
        "status_detail": detail,
        "steps": len(actions),
        "path": path,
        "actions": actions,
        "final_position": list(environment.position),
        "final_facing": environment.facing,
        "error": error,
        "duration_seconds": round(duration, 3),
        "api_calls": {k: int(v) for k, v in dict(getattr(agent, "api_calls", {})).items()},
        "latency": {
            model: latency_summary(samples)
            for model, samples in dict(getattr(agent, "latencies", {})).items()
            if samples
        },
        "usage": dict(getattr(agent, "usage", {})),
        "models": dict(getattr(agent, "models", {})),
        "escalations": [a for a in actions if a.get("escalation") is not None],
        "observed_map_final": [
            [r, c, status] for (r, c), status in sorted(known.items())
        ],
        "memory": agent.memory.snapshot(current=environment.position),
        "events_applied": [dict(e) for e in environment.applied_events],
    }


def run_agent(
    key: str,
    agent: Agent,
    spec: MazeSpec,
    settings: Settings,
    progress: Progress = None,
    on_step: StepCallback = None,
) -> dict:
    """Run one agent to completion on its own copy of the maze."""
    environment = MazeEnvironment(spec)
    actions: list[dict] = []
    path: list[list[int]] = [list(environment.position)]
    status = "running"
    error: str | None = None
    started = time.perf_counter()
    callback_overhead = 0.0

    try:
        for loop_step in range(settings.max_steps):
            if environment.at_target:
                status = "success"
                callback_overhead += _notify_step(
                    on_step, key, actions, path, status, len(actions)
                )
                break

            applied_events = environment.apply_events(loop_step)
            observation = environment.observe(
                settings.condition, settings.visibility_radius
            )
            observation.max_steps = settings.max_steps

            decision = agent.decide(observation)
            action_result = environment.apply_action(decision.action)
            agent.memory.record_result(
                decision, action_result, observation.position
            )

            actions.append(
                {
                    "step": loop_step + 1,
                    "loop_step": loop_step,
                    "action": decision.action,
                    "source": decision.source,
                    "reason": decision.reason,
                    "jev": decision.jev,
                    "escalation": decision.escalation,
                    "deepseek": decision.deepseek,
                    "result": action_result.description,
                    "moved": action_result.moved,
                    "position": list(action_result.position),
                    "facing": action_result.facing,
                    "at_target": action_result.at_target,
                    "events": applied_events,
                }
            )
            path.append(list(action_result.position))

            if progress and (loop_step + 1) % 10 == 0:
                progress(
                    f"{AGENT_LABELS.get(key, key)}: step {loop_step + 1}"
                    f"/{settings.max_steps}, at {list(action_result.position)}"
                )

            if action_result.at_target:
                status = "success"
            elif decision.action == "STOP":
                status = "stopped"
            else:
                status = "running"

            callback_overhead += _notify_step(
                on_step, key, actions, path, status, loop_step + 1
            )

            if status != "running":
                break
        else:
            status = "max_steps"
            callback_overhead += _notify_step(
                on_step, key, actions, path, status, len(actions)
            )
    except Exception as exc:  # keep the benchmark alive for the other agents
        status = "error"
        error = f"{type(exc).__name__}: {exc}"
        callback_overhead += _notify_step(
            on_step, key, actions, path, status, len(actions)
        )
    finally:
        duration = max(time.perf_counter() - started - callback_overhead, 0.0)
        try:
            agent.close()
        except Exception:
            pass

    final_observation = environment.observe(
        settings.condition, settings.visibility_radius
    )
    final_observation.max_steps = settings.max_steps
    return _agent_result(
        key=key,
        agent=agent,
        status=status,
        actions=actions,
        path=path,
        environment=environment,
        error=error,
        duration=duration,
        final_observation=final_observation,
    )


def _run_id() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]


def save_result(payload: dict) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    filename = (
        f"{payload['run_id']}_{payload['condition']}_seed{payload['settings']['seed']}.json"
    )
    path = RESULTS_DIR / filename
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return path


def run_benchmark(
    settings: Settings,
    progress: Progress = None,
    on_live: LiveCallback = None,
) -> dict:
    """Generate one maze and run all three agents on independent copies."""
    spec = generate_maze(
        width=settings.width,
        height=settings.height,
        seed=settings.seed,
        dynamic=settings.condition == "dynamic",
        dynamic_change_interval=settings.dynamic_change_interval,
        max_steps=settings.max_steps,
    )

    agents = {
        "jev": JevAgent(settings),
        "deepseek": DeepSeekAgent(),
        "astar": AStarAgent(),
    }
    results: dict[str, dict] = {}

    def _live_step(
        current_key: str,
        current_actions: list[dict],
        current_path: list[list[int]],
        current_status: str,
        current_step: int,
    ) -> None:
        if on_live is None:
            return
        live_agents: dict[str, dict] = {}
        for live_key in AGENT_ORDER:
            if live_key in results:
                live_agents[live_key] = results[live_key]
            elif live_key == current_key:
                live_agents[live_key] = {
                    "actions": list(current_actions),
                    "path": [list(position) for position in current_path],
                    "status": current_status,
                }
            else:
                live_agents[live_key] = {
                    "actions": [],
                    "path": [list(spec.start)],
                    "status": "waiting",
                }
        live_run = {
            "condition": settings.condition,
            "settings": settings.as_dict(),
            "maze": spec.to_dict(),
            "agents": live_agents,
            "live": True,
            "live_label": AGENT_LABELS[current_key],
        }
        try:
            on_live(live_run, current_step, settings.max_steps)
        except Exception:
            pass

    if on_live is not None:
        waiting_agents = {
            key: {
                "actions": [],
                "path": [list(spec.start)],
                "status": "waiting",
            }
            for key in AGENT_ORDER
        }
        initial_run = {
            "condition": settings.condition,
            "settings": settings.as_dict(),
            "maze": spec.to_dict(),
            "agents": waiting_agents,
            "live": True,
            "live_label": "starting",
        }
        try:
            on_live(initial_run, 0, settings.max_steps)
        except Exception:
            pass

    try:
        for key in AGENT_ORDER:
            if progress:
                progress(f"Running {AGENT_LABELS[key]} ...")
            results[key] = run_agent(
                key,
                agents[key],
                spec,
                settings,
                progress=progress,
                on_step=_live_step,
            )
            if progress:
                result = results[key]
                progress(
                    f"{AGENT_LABELS[key]}: {result['status']} "
                    f"({result['steps']} steps)"
                )
    finally:
        for agent in agents.values():
            try:
                agent.close()
            except Exception:
                pass

    payload = {
        "run_id": _run_id(),
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "condition": settings.condition,
        "condition_label": CONDITIONS[settings.condition],
        "settings": settings.as_dict(),
        "maze": spec.to_dict(),
        "agents": results,
        "notes": [
            "Each agent navigated its own independent copy of the maze.",
            "All agents received the same start, target, orientation, step budget, "
            "and (for the dynamic condition) the same wall-change schedule.",
            "Jev confidence is a distribution-concentration signal, not a "
            "calibrated probability that the selected action is correct.",
            "A* used only the cells visible to it under the same observation rules.",
        ],
    }
    path = save_result(payload)
    payload["result_file"] = str(path)
    return payload


def load_runs() -> list[dict]:
    """Load saved runs, newest first.  Corrupt files are ignored."""
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    runs: list[dict] = []
    paths = sorted(
        RESULTS_DIR.glob("*.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        data["_path"] = str(path)
        data["_filename"] = path.name
        runs.append(data)
    return runs


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the Jev Maze Benchmark.")
    parser.add_argument("--condition", choices=sorted(CONDITIONS), default="fully_observable")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--size", type=int, default=15, help="Odd width and height.")
    parser.add_argument("--max-steps", type=int, default=300)
    parser.add_argument("--threshold", type=float, default=0.60)
    parser.add_argument("--radius", type=int, default=2)
    parser.add_argument("--change-interval", type=int, default=20)
    return parser.parse_args()


def main() -> None:
    load_env()
    args = _parse_args()
    try:
        settings = Settings(
            condition=args.condition,
            width=args.size,
            height=args.size,
            seed=args.seed,
            max_steps=args.max_steps,
            jev_confidence_threshold=args.threshold,
            visibility_radius=args.radius,
            dynamic_change_interval=args.change_interval,
        )
    except ValueError as exc:
        raise SystemExit(f"Invalid settings: {exc}") from exc
    payload = run_benchmark(settings, progress=print)
    print(f"\nSaved: {payload['result_file']}")
    for key in AGENT_ORDER:
        result = payload["agents"][key]
        print(
            f"  {result['label']:<16} {result['status']:<10} "
            f"{result['steps']:>3} steps  "
            f"calls={result['api_calls']}  error={result['error'] or '-'}"
        )


if __name__ == "__main__":
    main()
