# Jev Maze Benchmark

A small application that compares three independent agents navigating
the same maze under three environmental conditions:

| Agent | Decision maker | API cost |
| --- | --- | --- |
| **Jev + DeepSeek** | Jev decides each step; DeepSeek decides when Jev's confidence is below the threshold, when Jev returns an illegal action, or when Jev fails | Jev on every step; DeepSeek on escalations |
| **DeepSeek** | DeepSeek decides every step, independently | DeepSeek on every step |
| **A\*** | Ordinary orientation-aware A\* over the cells it has discovered | None |

Every agent navigates its **own independent copy** of the maze. Agents never share
a maze object, memory, route, observation, or decision. The Streamlit dashboard
replays the recorded run as a live, step-by-step, side-by-side animation — including
partial discovery and dynamic obstacles — without making any API calls.

---

## The three environments

| Condition | What the agent can see | What changes |
| --- | --- | --- |
| `fully_observable` | The complete map from step 1 | Nothing |
| `partially_observable` | Only cells within a fixed Manhattan radius (default 2). Discovered cells stay in the agent's memory | Nothing |
| `dynamic` | The complete map | Deterministic wall changes every *N* steps (default 20). All agents receive the same change schedule and replan |

The A\* agent obeys the same rules. In the partially observable maze it plans only
over discovered cells, using a frontier-exploration policy when the target is not
yet reachable in its known map. It never receives the hidden maze.

---

## Quick start

Requires **Python 3.10+** (the minimum for `typesafe-sdk`).

From the project root:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
# edit .env and add both keys
.venv\Scripts\streamlit.exe run app.py
```

At startup the dashboard displays **no run**. Press **Run benchmark** in the
sidebar to create an experiment; its playback appears when the run finishes.
Launching the app does not execute any agents or make API calls.

Create keys at:

- TypeSafe AI: <https://console.typesafe.ai/keys>
- DeepSeek: <https://platform.deepseek.com/api_keys>

Keys are read from `.env` and are never written to results, logs, or the browser.

You can also run one benchmark from the terminal without Streamlit:

```powershell
.venv\Scripts\python.exe benchmark.py --condition partially_observable --seed 7 --radius 2
.venv\Scripts\python.exe benchmark.py --condition dynamic --seed 42 --change-interval 15
.venv\Scripts\python.exe benchmark.py --condition fully_observable --size 21 --threshold 0.65
```

Results are saved to `results/<timestamp>_<condition>_seed<seed>_<id>.json`.

---

## How every agent decides

All three agents run the same outer loop in `benchmark.run_agent`; only
`agent.decide(observation)` differs.

1. If the agent already stands on the target, the run ends with `success`.
2. The runner applies any wall change scheduled for this loop step, then builds
   a fresh `Observation` from that agent's own `MazeEnvironment`.
3. `agent.decide(observation)` returns one `Decision`: the action, its source
   (`jev`, `deepseek`, or `astar`), a human-readable reason, and the raw model
   evidence behind it.
4. The runner applies the action, then calls `agent.memory.record_result(...)`
   with the action, the origin cell, and the result.
5. The step is appended to the run log. The loop continues until the target is
   reached, the agent chooses `STOP`, the step budget is exhausted, or an error
   stops that agent.

The two model-backed agents share `build_observation_payload` and the
`AgentMemory` class, but each owns a separate instance. Nothing observed by one
agent can reach another agent's prompt.

### The observation payload

Every Jev and DeepSeek request carries the same JSON object:

| Field | Contents |
| --- | --- |
| `task`, `condition`, `condition_note` | What to do and which of the three environments is active |
| `step`, `steps_remaining` | 1-based step number and remaining budget |
| `maze` | Width, height, target coordinates, a text map, a column header, numbered rows, and a legend |
| `agent` | Current `row`, `col`, and `facing` |
| `local_view` | Whether the cells `ahead`, `behind`, `left`, and `right` are open or walls |
| `previous_cell` | The cell the agent came from on its most recent move; turns do not change it |
| `last_step` | The previous action and its result text |
| `recent_history` | The last five recorded actions with positions and facings |
| `stuck_warning` | Set for two turns in place or an immediate move-and-return |
| `memory` | Compact private summary: visited/known counts, dead ends, directions attempted from this cell, recent revisits |
| `memory_warning` | Set when the current cell is a confirmed dead end |
| `recent_environment_changes` | The last dynamic wall events |
| `legal_actions` | The actions allowed in this state |
| `blocked_moves`, `excluded_actions` | What was removed (walls; anti-stall rules) |
| `movement_rules`, `navigation_rules` | Canonical action semantics and anti-loop guidance |

In the map, `#` is a wall, `.` an open unvisited cell, `o` a visited open cell,
`?` an undiscovered cell, `T` the target when known, and `^ > v <` the agent
with its facing direction. In a partially observable maze the map contains only
cells the agent has discovered; even the target is drawn as `?` until found.

---

## How Jev + DeepSeek decide

`JevAgent.decide` has three moments per step: **ask Jev**, **gate the answer on
legality and confidence**, and **escalate to DeepSeek only when the gate
fails**.

![How Jev makes fast decisions](How%20Jev%20Makes%20Fast%20Decisions.png)

### 1. Ask Jev one multiple-choice question

Jev is used as a choice model, not as a chat model. The agent sends one
`system_one` request whose `state` is the observation payload and whose single
question is a `Choice` named `action`:

- `instructions` (`JEV_INSTRUCTIONS`) restate the position, facing, map, local
  view, previous cell, recent history, stuck warning, target, and step budget,
  then require exactly one action, forward preference when open, and no
  backtracking or alternating turns;
- `criteria` (`JEV_CRITERIA`) are exactly the five actions below, in the
  canonical order, each with its own definition.

| Order | Criterion | Definition sent to Jev |
| ---: | --- | --- |
| 1 | `MOVE_FORWARD` | Move one cell forward in the facing direction if that cell is open. Prefer this when the cell ahead is open. |
| 2 | `MOVE_BACKWARD` | Move one cell backward, opposite the facing direction, if that cell is open. Use this mainly to back out of a dead end or when a side turn would not help. |
| 3 | `TURN_LEFT` | Rotate 90 degrees counter-clockwise in place. Prefer turning toward an open side cell so the next forward move can proceed. |
| 4 | `TURN_RIGHT` | Rotate 90 degrees clockwise in place. Prefer turning toward an open side cell so the next forward move can proceed. |
| 5 | `STOP` | End navigation now. Only use this when no useful progress is possible. |

The call requests `jev-1.14.0`, uses `RetryPolicy(max_retries=0)`, and has a
60-second timeout. One step produces exactly one Jev call; a transient failure
is not retried automatically.

Jev answers the `action` question with:

- `choice` — the selected action;
- `confidence` — a single float;
- `probabilities` — a value for every alternative.

`_call_jev` uppercases `choice`, checks it against the five canonical actions,
converts the confidence and probabilities to floats, and records the actual
`model` identifier and token usage returned by the API. A choice outside the
canonical five raises an error, which is handled as a Jev failure and therefore
triggers escalation.

### 2. Gate the answer

`decide` accepts Jev's answer only when **both** conditions hold:

- the chosen action is in the payload's `legal_actions`, so it is neither a move
  into a wall nor an action removed by the anti-stall policy;
- `confidence >= jev_confidence_threshold` (default **0.60**).

| Situation | Gate result | Escalation reason recorded |
| --- | --- | --- |
| Jev request raises (auth, network, malformed response, unknown action) | Escalate | `Jev call failed; escalating to DeepSeek.` plus the exception text |
| Jev's action is not in `legal_actions` | Escalate, **even with high confidence** | Jev chose an action "not legal here (blocked, or excluded by the anti-stall policy)" |
| Action is legal and confidence is at or above the threshold | Accept | None; `source="jev"`, no DeepSeek call |
| Action is legal and confidence is below the threshold | Escalate | Jev confidence "is below the threshold" |

Legality is checked before confidence, so a concentrated distribution can never
make an illegal action executable. Conversely, an illegal answer is never
accepted just because Jev was sure of it.

### 3. Escalate to DeepSeek

On escalation the same observation payload is sent to DeepSeek with up to three
extra pieces:

- `escalation` — the trigger reason and the threshold, plus Jev's action,
  confidence, probability distribution, and `jev_action_legal` when Jev
  produced an answer;
- `jev_decision` — action, confidence, and probabilities, included when Jev
  produced an answer (absent when the Jev call itself failed);
- `instruction` — tells DeepSeek that Jev proposed an action with low confidence
  (or failed) and that it must evaluate the observation independently rather
  than copy the proposal.

DeepSeek returns one validated legal action; the DeepSeek-only section below
describes exactly how that response is checked. The `Decision` keeps both sides
of the exchange:
`jev` is the original answer, `deepseek` is the escalation answer, and
`escalation.outcome` records which one was used.

### 4. Escalation outcomes

| Outcome | When | Final action |
| --- | --- | --- |
| `deepseek_action_used` | The escalation returned a valid action | DeepSeek's action |
| `deepseek_failed_fallback_to_jev` | DeepSeek failed, but Jev had returned a legal action | Jev's low-confidence action |
| `deepseek_failed_jev_action_illegal` | DeepSeek failed and Jev's action was illegal | Error; this agent stops |
| `both_models_failed` | The Jev call failed and the escalation also failed | Error; this agent stops |

The fallback exists only when Jev's own answer is executable. A failed
escalation never causes an illegal move. When an agent stops on an error, the
other two agents keep running and the error is persisted in the result JSON.

### 5. Record and apply

The runner applies the final action, then `AgentMemory.record_result` stores the
source (`jev` or `deepseek`), origin, destination, facing, whether the move
succeeded, and the result text. Dead ends and revisit counts are refreshed. The
per-step JSON entry keeps `jev` (choice, confidence, probabilities, model,
usage), `escalation` (trigger and outcome), and `deepseek` (action, reason,
model, usage) side by side. Call counts and per-call latencies are recorded
separately for `jev` and `deepseek`, including failed calls.

### What Jev's confidence means

**Jev confidence is a distribution-concentration signal — not a calibrated
probability that the selected action is correct.** A concentrated distribution
produces high confidence even when the best action is wrong, and a nearly tied
distribution produces low confidence even when the selected action happens to be
right. The threshold is a policy knob that trades speed and cost against extra
DeepSeek calls; it is not a correctness guarantee. The dashboard repeats this
caveat.

Confidence is also a separate return value rather than simply the selected
action's probability: in the example below, step 5 selected `MOVE_FORWARD` with
`confidence = 0.90` while that action's probability was `0.92`. Treat the two
numbers as related but distinct signals.

### Worked example

Fully observable, 15 × 15, seed 42, threshold 0.60. The hybrid made 34 Jev calls
and one DeepSeek call:

| Step | Jev choice | Confidence | Gate | Final action |
| ---: | --- | ---: | --- | --- |
| 1 | `TURN_RIGHT` | 0.99 | accepted | `TURN_RIGHT` |
| 2 | `MOVE_FORWARD` | 1.00 | accepted | `MOVE_FORWARD` |
| 3 | `MOVE_FORWARD` | 0.98 | accepted | `MOVE_FORWARD` |
| 4 | `MOVE_FORWARD` | 1.00 | accepted | `MOVE_FORWARD` |
| 5 | `MOVE_FORWARD` | 0.90 | accepted | `MOVE_FORWARD` |
| 6 | `TURN_RIGHT` | 0.92 | accepted | `TURN_RIGHT` |
| … | … | … | accepted | … |
| 9 | `TURN_LEFT` | 0.42 | escalated | `TURN_LEFT` (DeepSeek) |

At step 9 the distribution was `TURN_LEFT 0.54`, `TURN_RIGHT 0.44`,
`MOVE_BACKWARD 0.02`: a near tie, so confidence fell below 0.60. DeepSeek
received the observation, Jev's proposal, and the instruction to decide
independently, and also chose `TURN_LEFT`, with the reason "Forward is blocked;
turning left toward the open cell to continue exploring." Decision ownership
moved to DeepSeek even though the action matched Jev's proposal — an escalation
means "the fast path declined to commit", not "the answer must change".

---

## How the DeepSeek-only agent decides

`DeepSeekAgent` uses no Jev. It asks DeepSeek for one action at **every** step
and executes the validated answer. There is no confidence value, no threshold,
and no fallback model.

### 1. Build the request

The agent updates its own `AgentMemory` from the observation, builds the same
payload with `build_observation_payload`, and sends one direct HTTPS request:

| Part | Value |
| --- | --- |
| Endpoint | `POST https://api.deepseek.com/chat/completions` |
| Model | `deepseek-flash` (the pinned request identifier; the response's `model` is what the result records) |
| `messages[0]` | `DEEPSEEK_SYSTEM_PROMPT` |
| `messages[1]` | `json.dumps(observation_payload)` |
| `response_format` | `{"type": "json_object"}` |
| `thinking` | `{"type": "disabled"}` |
| `reasoning_effort` | `"none"` |
| `temperature` | `0.0` |
| `max_tokens` | `512` |
| `stream` | `false` |

The system prompt fixes the output contract:

```json
{"action": "MOVE_FORWARD", "reason": "one short sentence"}
```

It restates the navigation rules: moves change position, turns do not; prefer
forward when open; turn toward an open side when forward is blocked; do not undo
the last move or alternate turns; choose only from `legal_actions`; return JSON
only, with no markdown or extra text.

Thinking is disabled deliberately. A maze step needs a short JSON object, and
reasoning tokens would consume the `max_tokens` budget and risk empty `content`
with `finish_reason="length"`.

### 2. Validate the answer

`DeepSeekClient.decide` checks every response locally, in this order:

1. HTTP status must be OK; a non-2xx response raises `DeepSeekError` with the
   status and a truncated body.
2. The HTTP body must parse as JSON.
3. `choices[0].message.content` must exist and be non-empty. An empty response
   raises with the `finish_reason` included.
4. A surrounding Markdown code fence is tolerated and stripped.
5. The content must parse as a JSON **object**.
6. `action` is uppercased and must be one of the five canonical actions.
7. `action` must be in this step's `legal_actions` (falling back to the full
   action list only if the payload did not carry the field).

Any failure raises `DeepSeekError`; `DeepSeekAgent.decide` wraps it in
`AgentError`, and the runner records `status="error"` for that agent while the
other agents continue. There is no retry and, for the standalone agent, no
second model to fall back on.

### 3. Execute and record

The validated action is returned with its short `reason`, the actual response
`model`, and token usage. The runner applies it and records the result in this
agent's private memory — a different `AgentMemory` instance from the hybrid's.
The step entry has `source="deepseek"`, no `escalation`, and the DeepSeek
response under `deepseek`.

### Worked example (same scenario)

The standalone agent also needed 34 steps, but it made **34 DeepSeek calls**
where the hybrid made one. Its first actions were:

| Step | Action | Model's reason |
| ---: | --- | --- |
| 1 | `TURN_RIGHT` | "Facing north into a wall; the open cell is to the right, so turn right to face it." |
| 2 | `MOVE_FORWARD` | "Ahead is open, so continue east through the corridor." |
| 3 | `MOVE_FORWARD` | "Ahead is open, so continue east along the corridor." |
| 4 | `MOVE_FORWARD` | "Ahead is open, so continue east along the corridor." |
| 5 | `MOVE_FORWARD` | "Ahead is open, so continue east through the corridor." |
| … | … | … |
| 34 | `MOVE_FORWARD` | "Ahead is open and leads toward the target at (13,13)." |

In this run DeepSeek used 56,140 prompt tokens and 960 completion tokens and
averaged 1.11 s per call, while Jev averaged 0.168 s per call and was escalated
once (1.24 s). All three agents reached the target in 34 steps and followed the
same route; the difference was the cost of deciding, not the quality of the
route. The hybrid paid for 34 fast classification calls plus one DeepSeek call;
the standalone agent paid for 34 slower generation calls.

### Comparison at a glance

| Property | Jev + DeepSeek | DeepSeek only |
| --- | --- | --- |
| Decision unit | one choice among five options | free-form JSON generation |
| Output | action + confidence + full distribution | action + one-sentence reason |
| Every step | one Jev call | one DeepSeek call |
| Extra calls | one DeepSeek call per escalation | none |
| Gate | legality and confidence threshold | local JSON/action validation only |
| Fallback | DeepSeek, then Jev if DeepSeek fails | none |
| Failure behavior | recorded per step; the agent may stop or fall back | the agent stops with `status="error"` |
| Planning | none; one action at a time | none; one action at a time |
| Typical per-call latency (this run) | ~0.17 s | ~1.11 s |

---

## Shared navigation rules and memory

### Navigation observation and anti-loop rules

Both model-backed agents receive the same structured observation:

- `local_view` — whether the cells ahead, behind, left, and right are open or
  walls, relative to the current facing;
- `previous_cell` — the cell the agent came from on its most recent move;
- `recent_history` — the last few actions with their positions and facings;
- `stuck_warning` — set for repeated turns in place or immediate ping-ponging;
- `legal_actions` and `excluded_actions` — the currently allowed actions and the
  actions removed by the anti-stall policy;
- numbered map rows and a column header, alongside the plain map.

The Jev instructions and the DeepSeek system prompt both say: prefer forward
movement when it is open; at a dead end, turn toward an open side and then move,
or use `MOVE_BACKWARD`; never alternate `TURN_LEFT` and `TURN_RIGHT` in place.

The app also applies a **local anti-stall action policy** using only that
agent's own history and visible cells:

- a move that would immediately undo the last move is excluded when another
  route exists — either the other move is open or a side turn leads to an open
  cell;
- after two turns in place, both turns are excluded if a move is legal, so the
  agent must change position.

These are local navigation rules, not a pathfinding hint: no target route or
hidden cell is provided. Jev still receives its five canonical choice criteria;
if Jev selects a blocked or excluded action, the hybrid policy records the
reason and escalates that step to DeepSeek. This fixes both failure modes seen
in early live runs: alternating turns at a dead end and ping-ponging between two
corridor cells.

### Simple agent memory

Each LLM-backed agent owns a private `AgentMemory` (a small ordinary Python
class) during the run. It contains only information that agent actually
observed:

- visited cells;
- known walls and known free cells;
- every action with its origin, destination, facing, and result;
- known dead ends;
- directions already attempted from visited cells, including blocked moves;
- revisits (moves back into previously visited cells).

At each decision the agent updates memory from the observation, then builds a
compact prompt view: visited/known counts, known dead ends, the current cell's
attempted directions, recent revisits, and the recent action history. The map
marks visited open cells with `o`, so the model can see its own trail without a
long coordinate list. The full memory is **not** sent on every call.

The Jev agent's memory is included in both the Jev state and, if escalation
occurs, the DeepSeek payload alongside Jev's action, confidence, and probability
distribution. The standalone DeepSeek agent has a completely separate memory.
Memory is never shared between agents, never persisted between runs, and never
populated from anything except that agent's own observations and action results.
No vector database, embeddings, external memory service, or extra framework is
used.

A visited cell becomes a known dead end when all four neighbours are known and
every known-open neighbour is already visited. An unknown neighbour prevents
that conclusion, so a partially observable agent never learns about hidden
cells through memory. The JSON result contains a per-agent `memory` snapshot
(visited cells, known walls/free, actions, dead ends, attempted directions,
revisits, and a summary), and the playback marks known dead ends with a red `×`.

---

## Models and official APIs

Verified against the official documentation on **2026-11-22**:

| Service | Endpoint | Pinned identifier | Official docs |
| --- | --- | --- | --- |
| TypeSafe AI Jev | `POST https://api.typesafe.ai/v1/systemone` via the official `typesafe-sdk` | `jev-1.14.0` | <https://docs.typesafe.ai/api/system-one> · <https://docs.typesafe.ai/models.md> |
| DeepSeek | `POST https://api.deepseek.com/chat/completions` | `deepseek-flash` | <https://api-docs.deepseek.com/> |

The app uses the official TypeSafe Python SDK (`typesafe-sdk`) against
`https://api.typesafe.ai` and talks to the official DeepSeek endpoint
`https://api.deepseek.com` directly with `requests` (no OpenAI SDK assumptions,
no unofficial proxies). DeepSeek JSON mode
is requested with `response_format={"type": "json_object"}` and every response is
validated locally: it must be a JSON object with an `action` from the canonical
list that is legal in the current state. Invalid or empty content raises an error
and is **not** retried.

DeepSeek's thinking mode is disabled for maze decisions
(`"thinking": {"type": "disabled"}` and `"reasoning_effort": "none"`). A maze
step only needs a short JSON action; disabling thinking also prevents reasoning
tokens from consuming the `max_tokens` budget and returning empty content with
`finish_reason="length"`. HTTPS uses the operating system trust store through
`truststore`, so the app works behind a corporate TLS-inspecting proxy.

Automatic retries are disabled on both paths (`RetryPolicy(max_retries=0)` for Jev;
a single direct HTTP request for DeepSeek) so one benchmark step cannot silently
turn into several paid calls.

The JSON result records the actual `model` field returned by each API; the pinned
identifier is only what is requested. In practice TypeSafe returns `jev-1.14.0`
and DeepSeek returns `deepseek-flash`. With the anti-stall policy and private
memory in place, every agent follows the same recorded interaction format, and a
completed run is replayable in the dashboard without further API calls.

---

## Configuration

All settings are in the sidebar and in `config.Settings`:

| Setting | Default | Meaning |
| --- | --- | --- |
| `condition` | `fully_observable` | One of the three environments |
| `width`, `height` | 15 × 15 | Odd dimensions; start `(1,1)`, target `(height-2, width-2)` |
| `seed` | 42 | Maze and dynamic-event determinism |
| `max_steps` | 300 | Maximum actions per agent |
| `jev_confidence_threshold` | 0.60 | Jev acceptance threshold |
| `visibility_radius` | 2 | Manhattan radius in the partial maze |
| `dynamic_change_interval` | 20 | Steps between wall changes in the dynamic maze |

Dynamic events are planned ahead of time with a seeded RNG. Every event is checked
with BFS so the start can always still reach the target; events that would
disconnect the maze are skipped. The same schedule is replayed for every agent.

---

## Results and dashboard

Each run saves one JSON file containing:

- the run settings and the maze specification (walls, start, target, events);
- per-agent status (`success`, `stopped`, `max_steps`, or `error`);
- the executed action sequence, positions, facing directions, and path;
- for each step: the Jev choice, confidence, probabilities, escalation reason,
  DeepSeek JSON response, final source, and action result;
- API call counts, token usage returned by the APIs, actual model identifiers,
  and duration;
- the agent's final discovered map (especially useful in the partial maze);
- a per-agent `memory` snapshot: visited cells, known walls/free cells, all
  recorded actions with origins/destinations, known dead ends, attempted
  directions, revisits, and a compact summary;
- per-call API latency summaries under `latency`: call count, average, median,
  minimum, maximum, and the raw per-call samples in seconds.

The Streamlit dashboard starts with an empty state: no experiment is displayed
until you press **Run benchmark**. The primary action is at the top of the
sidebar; the maze settings are in the collapsible **Run settings** expander
below it.

Once a new benchmark finishes, the dashboard shows:

- metric cards and a comparison table with **Steps to target** and
  **Wall-clock time (s)** columns;
- a **live view during a new benchmark**, with mazes updating action by action;
- **live side-by-side playback** of all three agents after the run;
- steps-to-target and API-call bar charts;
- a **time-vs-steps** scatter chart with a logarithmic time axis;
- a **per-call latency** table (average, median, min, max) for Jev and DeepSeek;
- full decision logs, the escalation log, and raw JSON download.

### Live view while the benchmark runs

Pressing **Run benchmark** immediately fills the main area with the three maze
panels:

- all three start in **Waiting**;
- the currently running agent updates after every recorded action;
- finished agents freeze at their final state;
- agents execute **sequentially** (Jev + DeepSeek, then standalone DeepSeek, then
  A\*). This keeps every agent's per-call latency and wall-clock time honest —
  it never includes waiting for another agent's API call;
- live rendering time is subtracted from the recorded per-agent duration;
- when the run finishes, the result is saved and the full side-by-side replay
  with Start/Pause/Step/Restart controls replaces the live view.

### Reading the results: steps vs time

These are different metrics:

- **Steps to target** — navigation quality: how many maze actions the agent
  needed. Fewer is better.
- **Wall-clock time (s)** — total duration of that single run, including API
  network/provider latency. It is not a controlled latency benchmark.
- **Per-call latency** — measured around each individual API call. The JSON
  stores `calls`, `avg_seconds`, `median_seconds`, `min_seconds`,
  `max_seconds`, and `samples_seconds`.

Jev is typically much faster per call than DeepSeek, so the hybrid is usually
much faster in wall-clock time, but a faster local decision does not guarantee
fewer steps: Jev classifies one action at a time and does not plan a global
route like A\*. The time-vs-steps chart places agents on a logarithmic time
axis; lower-left is better. A\* makes no API calls, so its time is planning time
only.

For example, a fully observable run with seed 42 produced:

| Agent | Steps to target | Wall-clock time | Per-call latency |
| --- | ---: | ---: | --- |
| Jev + DeepSeek | 34 | 7.0 s | Jev avg 168 ms; DeepSeek escalation 1.24 s |
| DeepSeek | 34 | 37.7 s | DeepSeek avg 1109 ms |
| A\* | 34 | 0.008 s | no API calls |

Jev was much faster in time; all three found the same number of steps; A\* was
fastest overall because it plans the route instead of calling a model.

### Live navigation playback

The playback is the primary visualization. It is driven **only by the saved
action sequence** — no API calls are made while replaying a run.

- Three independent maze panels are shown side by side. Each panel uses only
  that agent's own recorded path, discovered cells, visited cells, and position.
- A shared simulation clock advances **exactly one recorded action per tick**.
  An agent that finishes early stays frozen at its final step while the others
  continue.
- Controls: **Start**, **Pause**, **Resume**, **Step**, **Restart**, and a
  **Playback speed** selector (`0.5×`, `1×`, `2×`). Every speed shows every
  action; only the timer interval changes.
- The step counter and the most recent action are shown in every panel. The
  agent's current cell is red with a directional arrow; the last action has a
  blue outline.
- **Partial maze:** unknown cells remain `?` in that agent's panel. The light
  green discovered area expands only around cells the agent has visited.
- **Dynamic maze:** closed walls appear as orange dynamic obstacles (`◆`),
  newly opened cells get a green border, and the latest change is highlighted.
  All active copies use the same step-indexed change schedule.
- The start (`S`), target (`★`, only when discovered in a partial maze), free
  corridors, walls, discovered cells, visited cells, unknown cells, and known
  dead ends each have a distinct visual style and a legend. Dead ends are marked
  with a red `×` as soon as the agent has confirmed them from its own view.
- A separate **"Show complete maze (reference map)"** toggle reveals the
  full environment. It is clearly labeled as not being any agent's observation
  and is never used by an agent.
- A completed run can be replayed from its recorded actions, offline.

The grids are plain CSS-grid HTML rendered by Streamlit. Timed playback uses
Streamlit's built-in `st.fragment(run_every=...)`; the time-vs-steps scatter
chart uses Altair, which ships with Streamlit. There is no Pygame, Plotly
animation, separate frontend, or WebSocket layer.

---

## File layout

```text
jev/
├── app.py             # Streamlit dashboard and playback controls
├── visualization.py   # pure frame/HTML generation for the playback
├── benchmark.py       # simulation loop, JSON persistence, CLI
├── agents.py          # Jev hybrid, standalone DeepSeek, A*
├── maze.py            # generation, observation, dynamics, rendering helpers
├── config.py          # settings, constants, .env loader
├── results/           # generated JSON (gitignored)
├── tests/             # offline unit tests
├── requirements.txt
└── .env.example
```

There is no database, ORM, orchestration framework, message broker, or plugin
system. The simulation is a single readable loop in `benchmark.py`.

---

## Tests

The tests are offline: they use fake Jev responses and a fake DeepSeek transport,
so no key or network is required.

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -t .
```

Coverage includes maze reachability and determinism, partial observability and
memory, dynamic-event fairness, A\* on all three conditions, the Jev escalation
policy (accept, low-confidence escalation, illegal-action escalation, failure
fallback), local DeepSeek JSON validation, the anti-stall observation
(`local_view`, `previous_cell`, ping-pong/turn warnings, excluded actions), the
private agent memory (visited/known/action records, dead-end detection, blocked
directions, revisits, JSON snapshots, and independence between agents), per-call
latency recording and summary statistics, live step snapshots (initial Waiting,
running, finished, and pending agents), and the playback frame logic
(discovered-cell expansion, hidden unknown cells, dynamic wall/opened-cell
classes, dead-end markers, last-action markers, and frozen finished agents).

---

## Troubleshooting

- **A key is reported missing after editing `.env`** — restart Streamlit. The
  dashboard reads `.env` when the script runs and does not override variables
  already set in the shell.
- **`ModuleNotFoundError: typesafe_sdk`** — install the requirements:
  `python -m pip install -r requirements.txt`.
- **A run shows an error for Jev or DeepSeek** — the error is stored in the JSON
  (`agents.<name>.error`) and shown in the dashboard. Common causes are a missing
  or invalid key, a network timeout, and (DeepSeek) an empty JSON response.
- **No wall changes in the dynamic maze** — the change interval must be smaller
  than the step budget. Lower the interval or raise the maximum steps.
- **DeepSeek returns an empty response** — JSON mode replaces non-JSON output
  with spaces, and a `finish_reason` of `length` means the response was
  truncated. Thinking mode is disabled in this app; if it still happens, inspect
  the raw JSON and rerun. The app does not retry automatically.
- **`SSL: CERTIFICATE_VERIFY_FAILED` / self-signed certificate** — the app uses
  `truststore` to follow the operating system certificate store. Install the
  requirements (including `truststore`) and restart the app.

## Guided walkthrough

1. Run the **fully observable** maze with the default seed. Press **Start** and
   watch all three panels advance one action at a time. A\* usually finds the
   shortest action sequence; the LLM agents often find a different but similarly
   short sequence, and their decision logs show the reasoning.
2. Switch to **partially observable**. Watch the light green discovered area grow
   in each panel. Note that unknown `?` cells remain hidden, and consider
   why "the algorithm that knows the whole map" is no longer at an advantage.
3. Switch to **dynamic**. Use **Step** to pause just before and after a wall
   change. The orange dynamic obstacle and the highlighted change cell show the
   replanning event; the decision log shows the new action.
4. Use **Restart** and a slower speed to replay the whole journey. Playback
   never makes API calls.
5. Open an agent's **Agent memory (final)** panel to inspect visited cells,
   known walls/free cells, dead ends, attempted directions, and revisits. The red
   `×` markers in the playback show when a dead end was confirmed. Consider
   how the memory summary changes the next decision.
6. Toggle the **reference map** to compare the agent-specific discovered
   maps with the complete maze. Note that the reference is not an agent
   observation.
7. Lower the Jev threshold to `0.30`, rerun, and compare the escalation count.
   Raise it to `0.90` and compare cost and behavior. Keep in mind that confidence
   is concentration, not correctness.

---

## Limitations

- One run per configuration; LLM outputs vary between runs even at temperature 0.
- The partial-observability model is intentionally simple: a Manhattan radius and
  no line-of-sight blocking.
- The dynamic condition is fully observable; it isolates replanning from partial
  observability.
- API latency dominates wall-clock time. A 300-step run can take a few minutes.
- Pricing is not estimated in the UI because it changes; token usage and call
  counts are recorded instead. Jev's documented price (2026-11-22) is $0.042 per
  million input tokens with output free.

---

## Official references

- <https://typesafe.ai/>
- <https://docs.typesafe.ai/>
- <https://docs.typesafe.ai/api/system-one>
- <https://console.typesafe.ai/keys>
- <https://www.deepseek.com/>
- <https://api-docs.deepseek.com/>
