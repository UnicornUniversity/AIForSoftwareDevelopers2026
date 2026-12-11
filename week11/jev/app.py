"""Streamlit dashboard for the Jev Maze Benchmark.

Run from this directory:
    streamlit run app.py

The live playback is driven entirely by the recorded run data: three independent
agent panels are rendered at one shared simulation step, and every tick advances
exactly one recorded action.  No API calls are made during playback.
"""

from __future__ import annotations

import json
import time

import altair as alt
import streamlit as st

from benchmark import AGENT_ORDER, run_benchmark
from config import (
    CONDITIONS,
    Settings,
    api_key_status,
    load_env,
)
from visualization import (
    SPEEDS,
    SPEED_INTERVALS,
    STATUS_ICON,
    STATUS_TEXT,
    playback_max_step,
    render_playback_html,
    render_reference_html,
)

st.set_page_config(page_title="Jev Maze Benchmark", page_icon="🧭", layout="wide")
load_env()


def _status_text(status: str) -> str:
    return STATUS_TEXT.get(status, status)


def playback_section(run: dict) -> None:
    """Side-by-side, step-by-step playback with a shared simulation clock."""
    max_step = playback_max_step(run)
    state_key = f"playback_{run.get('run_id', 'run')}"

    if state_key not in st.session_state:
        st.session_state[state_key] = {
            "step": 0,
            "playing": False,
            "speed": 1.0,
            "last_advance": 0.0,
        }
    state = st.session_state[state_key]
    state["step"] = max(0, min(int(state.get("step", 0)), max_step))
    if float(state.get("speed", 1.0)) not in SPEEDS:
        state["speed"] = 1.0

    st.subheader("Live navigation playback")
    st.caption(
        "Watch the recorded decisions, one action at a time. Each panel is a "
        "separate maze copy; the shared clock is the simulation step."
    )

    speed_col, hint_col = st.columns([1, 3])
    with speed_col:
        speed = st.selectbox(
            "Playback speed",
            options=list(SPEEDS),
            index=SPEEDS.index(float(state.get("speed", 1.0))),
            format_func=lambda value: f"{value:g}×",
            key=f"speed_{state_key}",
        )
        state["speed"] = float(speed)
    with hint_col:
        st.caption(
            "Every tick advances exactly one recorded action. A finished run can "
            "be replayed from its saved JSON without any API calls."
        )

    interval = SPEED_INTERVALS.get(float(state.get("speed", 1.0)), 0.25)

    def body(auto: bool) -> None:
        state = st.session_state[state_key]

        if auto:
            if not state.get("playing"):
                st.rerun()

            # A fragment also reruns when a widget inside it is used.  Without
            # this guard, clicking Pause would advance one extra step before
            # pausing.  Advance only when the playback interval has elapsed
            # (or on the very first tick after Start).
            now = time.monotonic()
            last_advance = float(state.get("last_advance", 0.0))
            due = last_advance == 0.0 or (now - last_advance) >= interval * 0.6
            if due and state["step"] < max_step:
                state["step"] += 1
                state["last_advance"] = now

            if state["step"] >= max_step:
                state["playing"] = False
                st.rerun()  # switch to the static branch and show the final frame

        controls = st.columns([1.2, 1, 1])
        with controls[0]:
            if state.get("playing"):
                if st.button(
                    "⏸ Pause",
                    key=f"pause_{state_key}",
                    width="stretch",
                ):
                    state["playing"] = False
                    st.rerun()
            else:
                if state["step"] >= max_step and max_step > 0:
                    play_label = "▶ Replay"
                elif state["step"] == 0:
                    play_label = "▶ Start"
                else:
                    play_label = "▶ Resume"
                if st.button(
                    play_label,
                    key=f"play_{state_key}",
                    type="primary",
                    width="stretch",
                    disabled=max_step == 0,
                ):
                    if state["step"] >= max_step:
                        state["step"] = 0
                    state["playing"] = True
                    state["last_advance"] = 0.0
                    st.rerun()

        with controls[1]:
            if st.button(
                "⏭ Step",
                key=f"step_{state_key}",
                width="stretch",
                disabled=max_step == 0 or state["step"] >= max_step,
            ):
                state["playing"] = False
                state["step"] = min(state["step"] + 1, max_step)
                st.rerun()

        with controls[2]:
            if st.button(
                "⏮ Restart",
                key=f"restart_{state_key}",
                width="stretch",
                disabled=max_step == 0,
            ):
                state["playing"] = False
                state["step"] = 0
                st.rerun()

        st.progress(
            state["step"] / max_step if max_step else 1.0,
            text=f"Simulation step {state['step']} / {max_step}",
        )

        st.markdown(
            render_playback_html(run, state["step"]),
            unsafe_allow_html=True,
        )

        if st.toggle(
            "Show complete maze (reference map — not any agent's observation)",
            key=f"reference_{state_key}",
            value=False,
        ):
            st.markdown(
                render_reference_html(run, state["step"]),
                unsafe_allow_html=True,
            )

    if state.get("playing"):
        st.fragment(run_every=interval)(body)(True)
    else:
        body(False)


def render_decision_logs(run: dict) -> None:
    """Full recorded history for each agent (no maze rendering here)."""
    st.subheader("Decision logs")
    st.caption(
        "The playback above is driven by exactly these recorded actions. "
        "Expand a tab to inspect every decision."
    )
    tabs = st.tabs(
        [
            f"{STATUS_ICON.get(run['agents'][key]['status'], '')} "
            f"{run['agents'][key]['label']}"
            for key in AGENT_ORDER
        ]
    )

    for tab, key in zip(tabs, AGENT_ORDER):
        with tab:
            result = run["agents"][key]
            if result.get("error"):
                st.error(result["error"])

            rows = []
            for action in result.get("actions", []):
                escalation = action.get("escalation") or {}
                jev = action.get("jev") or {}
                deepseek = action.get("deepseek") or {}
                rows.append(
                    {
                        "Step": action["step"],
                        "Action": action["action"],
                        "Source": action["source"],
                        "Jev action": jev.get("choice", ""),
                        "Jev confidence": (
                            round(jev["confidence"], 3)
                            if "confidence" in jev
                            else ""
                        ),
                        "Escalation": str(escalation.get("reason", ""))[:220],
                        "DeepSeek action": deepseek.get("action", ""),
                        "Result": action["result"],
                        "Reason": str(action.get("reason", ""))[:220],
                    }
                )
            if rows:
                st.dataframe(rows, hide_index=True, width="stretch")
            else:
                st.info("No decisions were executed.")

            st.caption(
                f"{result.get('status_detail', '')} · "
                f"{result.get('duration_seconds', 0)} s · "
                f"API calls: {result.get('api_calls', {})}"
            )

            memory = result.get("memory") or {}
            if memory:
                with st.expander("Agent memory (final)", expanded=False):
                    summary = memory.get("summary", {})
                    metric_columns = st.columns(4)
                    metric_columns[0].metric(
                        "Visited", summary.get("visited_count", 0)
                    )
                    metric_columns[1].metric(
                        "Known walls", summary.get("known_wall_count", 0)
                    )
                    metric_columns[2].metric(
                        "Known free", summary.get("known_free_count", 0)
                    )
                    metric_columns[3].metric(
                        "Dead ends", summary.get("dead_end_count", 0)
                    )
                    st.caption(
                        f"Revisits: {summary.get('revisit_count', 0)}. "
                        "This memory contains only cells this agent observed; "
                        "it is not shared with the other agents."
                    )
                    dead_ends = memory.get("dead_ends", [])
                    if dead_ends:
                        st.caption(
                            "Known dead ends: "
                            + ", ".join(
                                f"({row},{col})" for row, col in dead_ends[:12]
                            )
                        )
                    revisits = memory.get("revisits", [])
                    if revisits:
                        st.caption(
                            "Recent revisits: "
                            + ", ".join(
                                f"({item['to'][0]},{item['to'][1]})"
                                for item in revisits[-6:]
                            )
                        )
                    attempts = summary.get("current_cell_attempts", {})
                    if attempts:
                        st.caption(
                            "Directions already attempted from the final cell: "
                            + ", ".join(
                                f"{direction}: {outcome}"
                                for direction, outcome in attempts.items()
                            )
                        )


def render_run(run: dict) -> None:
    settings = run.get("settings", {})
    st.subheader(
        f"{run.get('condition_label', run.get('condition', 'Run'))} · "
        f"seed {settings.get('seed')} · "
        f"{settings.get('width')}×{settings.get('height')}"
    )
    st.caption(
        f"Run `{run.get('run_id')}` · {run.get('created_at')} · "
        f"Jev threshold {settings.get('jev_confidence_threshold')} · "
        f"max {settings.get('max_steps')} steps"
    )

    # Metric cards ---------------------------------------------------------
    st.caption("Each card: final status · steps to target · wall-clock time.")
    columns = st.columns(3)
    for column, key in zip(columns, AGENT_ORDER):
        result = run["agents"][key]
        seconds = float(result.get("duration_seconds", 0))
        with column:
            st.metric(
                label=result["label"],
                value=f"{STATUS_ICON.get(result['status'], '')} "
                f"{_status_text(result['status'])}",
                delta=f"{result['steps']} steps · {seconds:.2f} s",
                delta_color="off",
            )

    # Live playback is the primary visualization --------------------------
    playback_section(run)

    st.divider()

    # Summary table --------------------------------------------------------
    rows = []
    for key in AGENT_ORDER:
        result = run["agents"][key]
        models = result.get("models", {})
        rows.append(
            {
                "Agent": result["label"],
                "Status": _status_text(result["status"]),
                "Steps to target": result["steps"],
                "Wall-clock time (s)": result.get("duration_seconds", 0),
                "Jev calls": result.get("api_calls", {}).get("jev", 0),
                "DeepSeek calls": result.get("api_calls", {}).get("deepseek", 0),
                "Actual model id(s)": ", ".join(
                    f"{name}: {model}" for name, model in models.items()
                )
                or "—",
                "Error": result.get("error") or "",
            }
        )
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption(
        "**Steps to target** measures navigation quality. **Wall-clock time** "
        "is the agent's recorded execution duration, including API network "
        "latency but excluding live-view rendering; it is not a controlled "
        "latency benchmark."
    )

    latency_rows = []
    for key in AGENT_ORDER:
        result = run["agents"][key]
        latency = result.get("latency") or {}
        for model in ("jev", "deepseek"):
            summary = latency.get(model)
            if not summary or not summary.get("calls"):
                continue
            latency_rows.append(
                {
                    "Agent": result["label"],
                    "Model": "Jev" if model == "jev" else "DeepSeek",
                    "Calls": summary.get("calls", 0),
                    "Avg (ms)": round(
                        float(summary.get("avg_seconds", 0)) * 1000, 1
                    ),
                    "Median (ms)": round(
                        float(summary.get("median_seconds", 0)) * 1000, 1
                    ),
                    "Min (ms)": round(
                        float(summary.get("min_seconds", 0)) * 1000, 1
                    ),
                    "Max (ms)": round(
                        float(summary.get("max_seconds", 0)) * 1000, 1
                    ),
                }
            )

    with st.expander("Per-call latency (API round-trip)", expanded=False):
        if latency_rows:
            st.dataframe(latency_rows, hide_index=True, width="stretch")
            st.caption(
                "Measured around each individual API call in this run. It "
                "includes network and provider latency; single-run values are "
                "noisy. A* makes no API calls."
            )
        else:
            st.info(
                "This run has no per-call latency data. It predates latency "
                "recording; run a new benchmark to populate it."
            )

    usage_rows = []
    for key in AGENT_ORDER:
        result = run["agents"][key]
        usage = result.get("usage", {})
        usage_rows.append(
            {
                "Agent": result["label"],
                **{
                    name: value
                    for name, value in usage.items()
                    if isinstance(value, (int, float))
                },
            }
        )
    with st.expander("Token usage returned by the APIs", expanded=False):
        st.dataframe(usage_rows, hide_index=True, width="stretch")
        st.caption(
            "A* makes no API calls. Token counts are the values reported by the "
            "services; pricing is not estimated because it changes."
        )

    chart_columns = st.columns(2)
    with chart_columns[0]:
        st.caption("Steps to target")
        st.bar_chart(
            {
                "Steps to target": {
                    run["agents"][k]["label"]: run["agents"][k]["steps"]
                    for k in AGENT_ORDER
                }
            }
        )
    with chart_columns[1]:
        st.caption("API calls")
        st.bar_chart(
            {
                "API calls": {
                    run["agents"][k]["label"]: sum(
                        run["agents"][k].get("api_calls", {}).values()
                    )
                    for k in AGENT_ORDER
                }
            }
        )

    st.caption("Time vs steps (log time axis; lower-left is better)")
    scatter_rows = [
        {
            "Agent": run["agents"][key]["label"],
            "Steps to target": run["agents"][key]["steps"],
            "Wall-clock time (s)": max(
                float(run["agents"][key].get("duration_seconds", 0)), 0.0001
            ),
            "API calls": sum(
                run["agents"][key].get("api_calls", {}).values()
            ),
        }
        for key in AGENT_ORDER
    ]
    time_steps_chart = (
        alt.Chart(alt.Data(values=scatter_rows))
        .mark_circle(size=220, opacity=0.85)
        .encode(
            x=alt.X(
                "Wall-clock time (s):Q",
                scale=alt.Scale(type="log"),
                title="Wall-clock time (s, log scale)",
            ),
            y=alt.Y("Steps to target:Q", title="Steps to target"),
            color=alt.Color("Agent:N", title="Agent"),
            tooltip=[
                alt.Tooltip("Agent:N"),
                alt.Tooltip("Steps to target:Q"),
                alt.Tooltip("Wall-clock time (s):Q", format=".3f"),
                alt.Tooltip("API calls:Q"),
            ],
        )
        .interactive()
    )
    st.altair_chart(time_steps_chart, width="stretch")
    st.caption(
        "Wall-clock time includes network/provider latency for this single run. "
        "A* makes no API calls; its point is planning time only."
    )

    st.divider()
    render_decision_logs(run)

    # Escalations ----------------------------------------------------------
    st.subheader("Jev escalations")
    escalations = run["agents"]["jev"].get("escalations", [])
    st.caption(
        f"{len(escalations)} of {run['agents']['jev']['steps']} decisions were "
        "escalated to DeepSeek. A low Jev confidence means the probability "
        "distribution was not concentrated — it is not a calibrated probability "
        "that the selected action is correct."
    )
    if escalations:
        st.dataframe(
            [
                {
                    "Step": action["step"],
                    "Jev action": (action.get("jev") or {}).get("choice", ""),
                    "Confidence": round(
                        (action.get("jev") or {}).get("confidence", 0), 3
                    ),
                    "Jev probabilities": ", ".join(
                        f"{name}={value:.2f}"
                        for name, value in sorted(
                            (action.get("jev") or {})
                            .get("probabilities", {})
                            .items()
                        )
                    ),
                    "Reason": (action.get("escalation") or {}).get("reason", ""),
                    "DeepSeek action": (
                        action.get("deepseek") or {}
                    ).get("action", ""),
                    "Final source": action["source"],
                    "Outcome": (action.get("escalation") or {}).get("outcome", ""),
                }
                for action in escalations
            ],
            hide_index=True,
            width="stretch",
        )
    else:
        st.info("No escalations in this run.")

    with st.expander("Run notes", expanded=False):
        for note in run.get("notes", []):
            st.markdown(f"- {note}")

    st.download_button(
        "Download run JSON",
        data=json.dumps(run, indent=2, ensure_ascii=False),
        file_name=run.get("_filename", f"{run.get('run_id', 'run')}.json"),
        mime="application/json",
    )

    with st.expander("Raw JSON", expanded=False):
        st.json(run)


def sidebar(live_view=None) -> dict | None:
    with st.sidebar:
        # The primary action stays at the top so it is visible without scrolling.
        st.header("Start")
        run_clicked = st.button("Run benchmark", type="primary", width="stretch")

        keys = api_key_status()
        st.caption(
            "API keys: "
            f"Jev {'✓' if keys['TYPESAFE_API_KEY'] else 'missing'} · "
            f"DeepSeek {'✓' if keys['DEEPSEEK_API_KEY'] else 'missing'}"
        )
        if not all(keys.values()):
            st.caption(
                "Missing keys record errors for those agents; A* still runs. "
                "Add keys to `.env` and restart."
            )

        st.divider()
        with st.expander("Run settings", expanded=False):
            st.caption("These settings apply to the next run.")
            condition = st.selectbox(
                "Environment",
                options=list(CONDITIONS),
                format_func=lambda key: CONDITIONS[key],
                help="Each agent gets its own copy of the same maze.",
            )
            size = st.selectbox("Maze size", options=[11, 15, 21, 25], index=1)
            seed = st.number_input(
                "Seed", min_value=0, max_value=1_000_000, value=42
            )
            max_steps = st.slider(
                "Maximum steps", min_value=50, max_value=600, value=300, step=10
            )
            threshold = st.slider(
                "Jev confidence threshold",
                min_value=0.0,
                max_value=1.0,
                value=0.60,
                step=0.01,
                help=(
                    "At or above this value Jev's action is accepted. Below it "
                    "the decision is escalated to DeepSeek."
                ),
            )
            radius = st.slider(
                "Visibility radius (partial maze)",
                min_value=1,
                max_value=4,
                value=2,
                disabled=condition != "partially_observable",
                help=(
                    "Manhattan distance of visible cells in the partially "
                    "observable maze."
                ),
            )
            interval = st.slider(
                "Wall-change interval (dynamic maze)",
                min_value=5,
                max_value=60,
                value=20,
                step=5,
                disabled=condition != "dynamic",
            )

        settings = Settings(
            condition=condition,
            width=size,
            height=size,
            seed=int(seed),
            max_steps=int(max_steps),
            jev_confidence_threshold=float(threshold),
            visibility_radius=int(radius),
            dynamic_change_interval=int(interval),
        )

        def _on_live(live_run: dict, step: int, max_steps: int) -> None:
            if live_view is None:
                return
            label = live_run.get("live_label", "")
            header = (
                '<div style="font:700 14px/1.4 \'Segoe UI\',system-ui,sans-serif;'
                "color:#0f172a;background:#eff6ff;border:1px solid #bfdbfe;"
                "border-radius:10px;padding:8px 10px;margin-bottom:8px;\">"
                f"Live run — {label} · step {step}/{max_steps}</div>"
            )
            live_view.markdown(
                header + render_playback_html(live_run, step, live=True),
                unsafe_allow_html=True,
            )

        if run_clicked:
            if not all(keys.values()):
                st.warning(
                    "Running with a missing key will record an error for that "
                    "agent. A* still runs."
                )
            try:
                with st.status("Running benchmark...", expanded=True) as status:
                    result = run_benchmark(
                        settings,
                        progress=lambda message: status.write(message),
                        on_live=_on_live,
                    )
                    status.update(
                        label="Benchmark complete", state="complete", expanded=False
                    )
                st.session_state["current_run"] = result
                st.rerun()
            except Exception as exc:  # pragma: no cover - defensive UI path
                st.error(f"Benchmark failed: {type(exc).__name__}: {exc}")

        return st.session_state.get("current_run")


def main() -> None:
    st.title("🧭 Jev Maze Benchmark")
    st.caption(
        "Three independent agents navigate the same maze under the same "
        "conditions: Jev + DeepSeek, standalone DeepSeek, and A*. Watch them "
        "side by side, one recorded action at a time."
    )

    with st.expander("How the comparison works", expanded=False):
        st.markdown(
            """
- **Fully observable** — every agent sees the complete map from the start.
- **Partially observable** — an agent sees only cells within a fixed Manhattan
  radius and remembers every cell it has discovered. Unknown cells stay hidden
  in that agent's panel until it discovers them.
- **Dynamic** — the map is visible, but deterministic wall changes occur every
  *N* steps. Every agent receives the same change schedule and must replan.

**Fairness:** each agent runs on its own fresh copy of the maze. The agents share
no memory, routes, observations, or decisions. A* plans only over the cells it has
discovered, exactly like the model-backed agents.

**Playback:** the shared clock is the simulation step. Start, pause, resume, step
forward, restart, or change speed. A finished agent's copy is frozen at its final
step. The complete maze can be revealed in a clearly separated reference
map; it is never shown in an agent-specific map.

**Jev confidence** is a distribution-concentration signal. It is *not* a
calibrated probability that the selected action is correct. The hybrid policy
accepts Jev when confidence is at least the configured threshold and otherwise
asks DeepSeek to decide independently.
            """
        )

    live_view = st.empty()
    current_run = sidebar(live_view)

    if current_run is None:
        st.info(
            "No run is displayed yet. Press **Run benchmark** in the sidebar. "
            "While a benchmark runs, its mazes appear live in this area; the "
            "full side-by-side playback and controls appear when it finishes. "
            "A live run needs `TYPESAFE_API_KEY` and `DEEPSEEK_API_KEY` in "
            "`.env` in the project root (A* runs without keys)."
        )
        return

    render_run(current_run)


main()
