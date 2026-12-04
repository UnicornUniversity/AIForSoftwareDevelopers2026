"""Static ECharts site for a crawled journey.

The site mirrors ``visualization/graph`` (same local ``echarts.min.js``, same
"click a node for the paragraph" idea) and adds the two things the crawler
needs: the planned route drawn over the world, and a milestone panel that says
*why* each step was taken.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from .data import clean_text
from .world import World

ECHARTS_SOURCE = Path(__file__).resolve().parents[2] / "visualization" / "graph" / "echarts.min.js"

ROUTE_COLORS = {
    "start": "#58a6ff",
    "choice": "#1f6feb",
    "leg": "#8b949e",
    "fight": "#f85149",
    "gate": "#d29922",
    "offering": "#3fb950",
    "roll": "#bc8cff",
    "spell": "#db61a2",
    "recover": "#39c5cf",
    "flag": "#f0883e",
    "victory": "#2ecc71",
    "world": "#30363d",
    "game_over": "#0d1117",
}

EDGE_STYLES = {
    "fight": {"color": "#f85149", "width": 2.4},
    "gate": {"color": "#d29922", "width": 2.4, "type": "dashed"},
    "offering": {"color": "#3fb950", "width": 2, "type": "dotted"},
    "roll": {"color": "#bc8cff", "width": 2},
    "recover": {"color": "#39c5cf", "width": 1.6, "type": "dotted"},
    "choice": {"color": "#58a6ff", "width": 2},
}


def _outcome(world: World, scene_id: int) -> str:
    if scene_id in world.cartridge.victory_ids:
        return "victory"
    if scene_id in world.cartridge.game_over_ids:
        return "game_over"
    return "world"


def build_world_data(world: World, journey: dict) -> dict:
    route_nodes = set(journey["route"])
    milestone_nodes = {
        milestone["scene"]: milestone
        for milestone in journey["milestones"]
        if milestone["kind"] != "start"
    }
    nodes = []
    for scene_id in sorted(world.cartridge.scenes):
        milestone = milestone_nodes.get(scene_id)
        kind = milestone["kind"] if milestone else _outcome(world, scene_id)
        color = ROUTE_COLORS.get(kind, ROUTE_COLORS["world"])
        on_route = scene_id in route_nodes
        nodes.append(
            {
                "id": str(scene_id),
                "name": str(scene_id),
                "label": str(scene_id),
                "symbolSize": 22 if milestone else (14 if on_route else 8),
                "itemStyle": {
                    "color": color if on_route or milestone else "#161b22",
                    "borderColor": color if not (on_route or milestone) else "#0d1117",
                    "borderWidth": 1,
                },
                "category": kind,
                "route": on_route,
                "milestone": milestone["index"] if milestone else None,
                "description": clean_text(world.scene(scene_id).text)[:900],
            }
        )

    route_pairs = {
        (int(edge["from"]), int(edge["to"])): edge
        for edge in journey["edges"]
        if edge.get("to") is not None
    }
    links = []
    seen: set[tuple[int, int, str]] = set()
    for scene_id in world.cartridge.scenes:
        for choice in world.choices(scene_id):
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
            if (choice.requires or {}).get("combat_won"):
                kind = "fight"
            elif (choice.requires or {}).get("spell"):
                kind = "spell"
            elif isinstance(choice.target, dict):
                kind = "roll"
            else:
                kind = "choice"
            for target in targets:
                key = (scene_id, target, kind)
                if key in seen:
                    continue
                seen.add(key)
                on_route = (scene_id, target) in route_pairs
                links.append(
                    {
                        "source": str(scene_id),
                        "target": str(target),
                        "kind": kind,
                        "provenance": "data",
                        "route": on_route,
                    }
                )
        for gate in world.gates(scene_id):
            key = (scene_id, gate.target, "gate")
            if key in seen:
                continue
            seen.add(key)
            links.append(
                {
                    "source": str(scene_id),
                    "target": str(gate.target),
                    "kind": "gate",
                    "provenance": gate.source,
                    "route": (scene_id, gate.target) in route_pairs,
                }
            )
    items: dict[str, str] = {}
    for scene_id in sorted(world.cartridge.scenes):
        for offering in world.offerings(scene_id):
            modifier = offering.get("modifier")
            name = clean_text(str(offering.get("name") or "")).strip()
            if modifier is not None and name:
                items.setdefault(str(int(modifier)), name)
    return {
        "nodes": nodes,
        "links": links,
        "colors": ROUTE_COLORS,
        "edge_styles": EDGE_STYLES,
        "items": items,
    }


def report_index() -> str:
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Black Tower — Robot Journey</title>
<link rel="stylesheet" href="styles.css" />
<script src="echarts.min.js"></script>
</head>
<body>
<header>
  <div class="title">
    <h1>Black Tower <span class="dim">— robot journey</span></h1>
    <p id="objective" class="objective"></p>
  </div>
  <div class="stats" id="stats"></div>
</header>
<main>
  <section class="chart-wrap">
    <div id="chart"></div>
    <div class="controls">
      <button id="play" class="primary">▶ Play</button>
      <input id="slider" type="range" min="0" max="1" value="0" step="1" />
      <span id="step-label" class="step-label">0 / 0</span>
      <label class="toggle"><input id="world-toggle" type="checkbox" /> whole world</label>
      <label class="toggle"><input id="labels-toggle" type="checkbox" checked /> labels</label>
    </div>
    <div id="state-panel" class="state-panel"></div>
    <div class="legend" id="legend"></div>
  </section>
  <aside class="side">
    <div id="detail" class="detail"></div>
    <ol id="milestones" class="milestones"></ol>
  </aside>
</main>
<script src="world-data.js"></script>
<script src="journey-data.js"></script>
<script src="app.js"></script>
</body>
</html>
"""


def report_styles() -> str:
    return """* { box-sizing: border-box; }
:root {
  --bg: #0d1117; --panel: #161b22; --line: #30363d; --text: #c9d1d9;
  --dim: #8b949e; --blue: #58a6ff; --green: #3fb950; --red: #f85149;
  --amber: #d29922; --purple: #bc8cff; --teal: #39c5cf;
}
html, body { margin: 0; height: 100%; background: var(--bg); color: var(--text); font: 14px/1.5 'Segoe UI', system-ui, sans-serif; }
header { display: flex; align-items: flex-start; justify-content: space-between; gap: 18px; padding: 14px 20px; border-bottom: 1px solid var(--line); background: #0b0f14; }
h1 { margin: 0; font-size: 20px; font-weight: 650; }
.dim { color: var(--dim); font-weight: 400; }
.objective { margin: 4px 0 0; color: var(--dim); font-size: 13px; }
.stats { display: flex; flex-wrap: wrap; gap: 8px; justify-content: flex-end; }
.stat { border: 1px solid var(--line); border-radius: 8px; padding: 5px 10px; background: var(--panel); }
.stat b { display: block; font-size: 16px; }
.stat span { color: var(--dim); font-size: 11px; text-transform: uppercase; letter-spacing: .04em; }
main { display: grid; grid-template-columns: minmax(0, 1fr) 380px; height: calc(100vh - 76px); }
.chart-wrap { position: relative; min-height: 0; background: radial-gradient(circle at 50% 40%, #11161d 0%, #0d1117 65%); }
#chart { width: 100%; height: 100%; }
.controls { position: absolute; left: 14px; right: 14px; bottom: 12px; display: flex; align-items: center; gap: 10px; background: rgba(13,17,23,.88); border: 1px solid var(--line); border-radius: 10px; padding: 8px 10px; backdrop-filter: blur(6px); }
.controls input[type=range] { flex: 1; accent-color: var(--blue); }
button { border: 1px solid var(--line); background: var(--panel); color: var(--text); border-radius: 7px; padding: 6px 12px; cursor: pointer; font: inherit; }
button:hover { border-color: var(--blue); }
button.primary { background: #1f6feb; border-color: #1f6feb; color: #fff; font-weight: 600; }
.step-label { color: var(--dim); font-variant-numeric: tabular-nums; min-width: 74px; text-align: right; }
.toggle { color: var(--dim); font-size: 12px; white-space: nowrap; }
.toggle input { accent-color: var(--blue); vertical-align: -2px; }
.legend { position: absolute; top: 12px; left: 14px; display: flex; flex-wrap: wrap; gap: 6px; max-width: 60%; }
.chip { font-size: 11px; padding: 2px 8px; border-radius: 10px; border: 1px solid var(--line); background: rgba(22,27,34,.9); }
.chip i { display: inline-block; width: 8px; height: 8px; border-radius: 50%; margin-right: 5px; }
.state-panel { position: absolute; left: 14px; bottom: 62px; width: 290px; background: rgba(13,17,23,.9); border: 1px solid var(--line); border-radius: 10px; padding: 10px 12px; backdrop-filter: blur(6px); }
.state-panel .row { display: flex; justify-content: space-between; gap: 10px; font-size: 12px; padding: 2px 0; }
.state-panel .row span:first-child { color: var(--dim); }
.state-panel .bar { height: 6px; background: #21262d; border-radius: 4px; overflow: hidden; margin: 3px 0 6px; }
.state-panel .bar i { display: block; height: 100%; background: linear-gradient(90deg, #f85149, #3fb950); }
.chips { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }
.chips span { font-size: 10.5px; border: 1px solid var(--line); border-radius: 8px; padding: 1px 6px; color: var(--dim); }
.candidates { display: flex; flex-wrap: wrap; gap: 4px; margin: 4px 0 10px; }
.candidates b { width: 100%; font-size: 11px; color: var(--dim); font-weight: 500; }
.candidates span { font-size: 10.5px; border: 1px solid var(--line); border-radius: 8px; padding: 1px 6px; color: var(--dim); }
.candidates .ok { color: #3fb950; border-color: rgba(63,185,80,.45); }
.candidates .no { opacity: .55; }
.side { border-left: 1px solid var(--line); background: #0b0f14; display: flex; flex-direction: column; min-height: 0; }
.detail { padding: 16px 18px 8px; border-bottom: 1px solid var(--line); overflow: auto; max-height: 46%; }
.detail h2 { margin: 0 0 4px; font-size: 17px; }
.detail .scene { color: var(--dim); font-weight: 400; font-size: 13px; }
.detail .summary { color: var(--text); margin: 8px 0; }
.detail .why { margin: 8px 0; padding-left: 20px; color: var(--dim); }
.detail .why li { margin: 4px 0; }
.detail pre { white-space: pre-wrap; word-break: break-word; background: #11161d; border: 1px solid var(--line); border-radius: 8px; padding: 10px; font: 12.5px/1.55 'Segoe UI', system-ui, sans-serif; color: #a9b4c0; max-height: 150px; overflow: auto; }
.detail .stategrid { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 12px; font-size: 12px; color: var(--dim); margin-top: 8px; }
.detail .stategrid b { color: var(--text); }
.milestones { list-style: none; margin: 0; padding: 8px 10px 24px; overflow: auto; }
.milestones li { margin: 3px 0; }
.milestones button { width: 100%; text-align: left; display: grid; grid-template-columns: 26px 1fr auto; gap: 8px; align-items: center; padding: 7px 9px; background: transparent; border-color: transparent; }
.milestones button:hover { background: #11161d; border-color: var(--line); }
.milestones button.active { background: #1f2937; border-color: var(--blue); }
.milestones .num { color: var(--dim); font-variant-numeric: tabular-nums; font-size: 12px; }
.milestones .name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.milestones .kind { font-size: 10px; text-transform: uppercase; letter-spacing: .04em; color: var(--dim); }
.milestones .kind::before { content: ''; display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-right: 5px; background: var(--kind, #8b949e); }
@media (max-width: 900px) {
  main { grid-template-columns: 1fr; grid-template-rows: 62vh auto; height: auto; }
  .side { border-left: 0; border-top: 1px solid var(--line); }
  .detail { max-height: none; }
  .state-panel { display: none; }
  header { flex-direction: column; }
}
"""


def report_script() -> str:
    return r"""(function () {
  const ROUTE = JOURNEY.route;
  const STATES = JOURNEY.route_states;
  const MILESTONES = JOURNEY.milestones;
  const EDGES = JOURNEY.edges;
  const COLORS = WORLD.colors;
  const EDGE_STYLES = WORLD.edge_styles;
  let step = 0;
  let playing = false;
  let timer = null;
  let worldMode = false;
  let showLabels = true;

  const chart = echarts.init(document.getElementById('chart'), null, { renderer: 'canvas' });
  const slider = document.getElementById('slider');
  const stepLabel = document.getElementById('step-label');
  const playButton = document.getElementById('play');
  const list = document.getElementById('milestones');
  const detail = document.getElementById('detail');
  const statePanel = document.getElementById('state-panel');
  const worldToggle = document.getElementById('world-toggle');
  const labelsToggle = document.getElementById('labels-toggle');

  slider.max = String(ROUTE.length - 1);

  function routeLinks() {
    return EDGES.filter(edge => edge.to !== null && edge.to !== undefined).map(edge => {
      const style = EDGE_STYLES[edge.kind] || EDGE_STYLES.choice;
      return {
        source: String(edge.from),
        target: String(edge.to),
        kind: edge.kind,
        route: true,
        lineStyle: { color: style.color, width: style.width, type: style.type || 'solid', opacity: 0.95, curveness: 0.06 },
        emphasis: { lineStyle: { width: (style.width || 2) + 2, opacity: 1 } },
      };
    });
  }

  function worldLinks() {
    return WORLD.links
      .filter(link => !link.route)
      .map(link => ({
        source: link.source,
        target: link.target,
        kind: link.kind,
        route: false,
        lineStyle: { color: '#30363d', width: 0.7, opacity: 0.35, curveness: 0.12 },
      }));
  }

  function nodeData() {
    const routeSet = new Set(ROUTE.map(String));
    const milestones = {};
    MILESTONES.forEach(m => { milestones[String(m.scene)] = m; });
    return WORLD.nodes.map(node => {
      const onRoute = routeSet.has(node.name);
      const milestone = milestones[node.name];
      const kind = milestone ? milestone.kind : (onRoute ? 'choice' : (node.category === 'victory' ? 'victory' : (node.category === 'game_over' ? 'game_over' : 'world')));
      const color = COLORS[kind] || COLORS.world;
      const size = milestone ? 24 : (onRoute ? 14 : 7);
      return {
        id: node.id,
        name: node.name,
        label: { show: showLabels && (onRoute || worldMode), formatter: node.name, color: onRoute ? '#e6edf3' : '#8b949e', fontSize: onRoute ? 11 : 9 },
        symbolSize: size,
        itemStyle: {
          color: onRoute || milestone ? color : '#161b22',
          borderColor: color,
          borderWidth: onRoute || milestone ? 1.5 : 1,
          shadowBlur: milestone ? 18 : 0,
          shadowColor: color,
        },
        category: kind,
        route: onRoute,
        milestone: milestone ? milestone.index : null,
        value: WORLD.nodes[Number(node.name) - 1].description ? 1 : 0,
      };
    });
  }

  function option() {
    const nodes = worldMode ? nodeData() : nodeData().filter(node => node.route);
    const links = worldMode ? routeLinks().concat(worldLinks()) : routeLinks();
    return {
      backgroundColor: 'transparent',
      tooltip: {
        backgroundColor: '#161b22', borderColor: '#30363d', textStyle: { color: '#c9d1d9' },
        formatter: params => {
          if (params.dataType === 'edge') {
            const d = params.data;
            return `<b>${d.source} → ${d.target}</b><br/>${d.kind}${d.route ? ' · route' : ''}`;
          }
          const node = params.data;
          const milestone = MILESTONES.find(m => String(m.scene) === node.name);
          const head = milestone ? `<b>${milestone.index}. ${milestone.title}</b><br/>` : `<b>Scene ${node.name}</b><br/>`;
          const desc = (WORLD.nodes[Number(node.name) - 1] || {}).description || '';
          return head + desc.slice(0, 260) + (desc.length > 260 ? '…' : '');
        },
      },
      series: [{
        type: 'graph',
        layout: 'force',
        roam: true,
        draggable: true,
        data: nodes,
        links: links,
        categories: Object.keys(COLORS).map(name => ({ name })),
        edgeSymbol: ['none', 'arrow'],
        edgeSymbolSize: 5,
        force: {
          repulsion: worldMode ? 45 : 150,
          edgeLength: worldMode ? [20, 55] : [55, 120],
          gravity: worldMode ? 0.12 : 0.06,
          layoutAnimation: !worldMode,
          friction: 0.2,
        },
        lineStyle: { opacity: 0.8 },
        emphasis: { focus: 'adjacency', lineStyle: { width: 4 } },
        selectedMode: 'single',
        select: { itemStyle: { borderColor: '#ffffff', borderWidth: 3 } },
        animationDuration: 500,
      }],
    };
  }

  function draw() {
    chart.setOption(option(), true);
  }

  function milestoneAt(stepIndex) {
    let found = MILESTONES[0];
    for (const milestone of MILESTONES) {
      if (milestone.step_index <= stepIndex) found = milestone;
    }
    return found;
  }

  function stateAt(stepIndex) {
    return STATES[Math.max(0, Math.min(STATES.length - 1, stepIndex))];
  }

  function renderState(state) {
    if (!state) return;
    const pct = Math.round(100 * state.strength / Math.max(1, state.max_strength));
    const luck = [1,2,3,4,5,6].map(n => state.luck_squares.includes(n) ? '●' : '○').join('');
    const inv = state.inventory.map(item => `${item.name} (${item.modifier >= 0 ? '+' : ''}${item.modifier})`).join(', ') || '—';
    const flags = state.flags.length ? state.flags.join(', ') : '—';
    statePanel.innerHTML = `
      <div class="row"><span>STRENGTH</span><b>${state.strength} / ${state.max_strength}</b></div>
      <div class="bar"><i style="width:${pct}%"></i></div>
      <div class="row"><span>DEXTERITY</span><b>${state.dexterity}</b></div>
      <div class="row"><span>CHARM</span><b>${state.charm}</b></div>
      <div class="row"><span>LUCK</span><b title="clear squares">${luck}</b></div>
      <div class="row"><span>gold · food · flask</span><b>${state.gold} · ${state.food} · ${state.flask_sips}</b></div>
      <div class="row"><span>spell slots left</span><b>${state.spell_slots_left} / 10</b></div>
      <div class="chips"><span>${inv}</span><span>${flags}</span></div>`;
  }

  function renderDetail(milestone) {
    if (!milestone) { detail.innerHTML = ''; return; }
    const state = milestone.state_after;
    const why = milestone.why.map(reason => `<li>${escapeHtml(reason)}</li>`).join('');
    let extra = '';
    if (milestone.index === 0) {
      const attempts = (JOURNEY.crawl && JOURNEY.crawl.attempts) || [];
      if (attempts.length) {
        const chips = attempts.map(attempt => {
          const label = attempt.items.length
            ? attempt.items.map(n => {
                const name = WORLD.items[String(n)];
                return (n > 0 ? '+' + n : String(n)) + (name ? ' ' + name : '');
              }).join(', ')
            : 'no items';
          const outcome = attempt.probability === null ? 'no plan' : (attempt.probability * 100).toFixed(1) + '%';
          return `<span class="${attempt.success ? 'ok' : 'no'}">[${label}] ${outcome}</span>`;
        }).join('');
        extra = `<div class="candidates"><b>Item sets the planner tried</b>${chips}</div>`;
      }
    }
    detail.innerHTML = `
      <h2>${milestone.index}. ${escapeHtml(milestone.title)} <span class="scene">scene ${milestone.scene}</span></h2>
      <p class="summary">${escapeHtml(milestone.summary)}</p>
      <ul class="why">${why}</ul>
      ${extra}
      <pre>${escapeHtml(milestone.detail || '')}</pre>
      <div class="stategrid">
        <div>STR <b>${state.strength}/${state.max_strength}</b></div>
        <div>DEX <b>${state.dexterity}</b> · CHARM <b>${state.charm}</b></div>
        <div>gold <b>${state.gold}</b></div>
        <div>food <b>${state.food}</b> · flask <b>${state.flask_sips}</b></div>
        <div>spells <b>${state.spells_used}/10</b></div>
        <div>cumulative <b>${(milestone.cumulative_probability * 100).toFixed(1)}%</b></div>
      </div>`;
  }

  function escapeHtml(text) {
    return String(text).replace(/[&<>"']/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
  }

  function renderList() {
    list.innerHTML = '';
    MILESTONES.forEach(milestone => {
      const li = document.createElement('li');
      const button = document.createElement('button');
      button.dataset.step = String(milestone.step_index);
      button.innerHTML = `<span class="num">${milestone.index}</span><span class="name">${escapeHtml(milestone.title)}</span><span class="kind" style="--kind:${COLORS[milestone.kind] || COLORS.choice}">${milestone.kind}</span>`;
      button.addEventListener('click', () => { stop(); setStep(Number(button.dataset.step)); });
      li.appendChild(button);
      list.appendChild(li);
    });
  }

  function setStep(next) {
    step = Math.max(0, Math.min(ROUTE.length - 1, next));
    slider.value = String(step);
    stepLabel.textContent = `${step} / ${ROUTE.length - 1} · scene ${ROUTE[step]}`;
    const milestone = milestoneAt(step);
    renderDetail(milestone);
    renderState(stateAt(step));
    document.querySelectorAll('.milestones button').forEach(button => {
      button.classList.toggle('active', Number(button.dataset.step) === milestone.step_index);
    });
    if (milestone.step_index === step) {
      const active = document.querySelector('.milestones button.active');
      if (active) active.scrollIntoView({ block: 'nearest' });
    }
    chart.dispatchAction({ type: 'downplay', seriesIndex: 0 });
    chart.dispatchAction({ type: 'highlight', seriesIndex: 0, name: String(ROUTE[step]) });
  }

  function stop() {
    playing = false;
    clearInterval(timer);
    timer = null;
    playButton.textContent = '▶ Play';
  }

  function play() {
    if (playing) { stop(); return; }
    if (step >= ROUTE.length - 1) setStep(0);
    playing = true;
    playButton.textContent = '❚❚ Pause';
    timer = setInterval(() => {
      if (step >= ROUTE.length - 1) { stop(); return; }
      setStep(step + 1);
    }, 850);
  }

  function renderStats() {
    const totals = JOURNEY.totals;
    const replay = JOURNEY.replay;
    const stats = [
      ['estimated', (totals.probability * 100).toFixed(1) + '%'],
      ...(replay ? [['empirical', (replay.rate * 100).toFixed(1) + '%']] : []),
      ['steps', totals.steps],
      ['fights', totals.fights],
      ['spells', totals.spell_casts],
      ['milestones', totals.milestones],
    ];
    document.getElementById('stats').innerHTML = stats
      .map(([label, value]) => `<div class="stat"><b>${value}</b><span>${label}</span></div>`)
      .join('');
    document.getElementById('objective').textContent = JOURNEY.objective + (replay ? ` · replayed ${replay.runs.toLocaleString()} times` : '');
  }

  function renderLegend() {
    const entries = [['choice','path'], ['leg','detour'], ['fight','fight'], ['gate','hidden path'], ['offering','pickup'], ['roll','ability test'], ['spell','spell'], ['recover','recovery'], ['flag','knowledge'], ['victory','victory']];
    document.getElementById('legend').innerHTML = entries
      .map(([kind, label]) => `<span class="chip"><i style="background:${COLORS[kind]}"></i>${label}</span>`)
      .join('');
  }

  playButton.addEventListener('click', play);
  slider.addEventListener('input', () => { stop(); setStep(Number(slider.value)); });
  worldToggle.addEventListener('change', () => { worldMode = worldToggle.checked; draw(); setStep(step); });
  labelsToggle.addEventListener('change', () => { showLabels = labelsToggle.checked; draw(); setStep(step); });
  window.addEventListener('resize', () => chart.resize());
  document.addEventListener('keydown', event => {
    if (event.key === 'ArrowRight') { stop(); setStep(step + 1); }
    if (event.key === 'ArrowLeft') { stop(); setStep(step - 1); }
    if (event.key === ' ') { event.preventDefault(); play(); }
  });
  chart.on('click', params => {
    if (params.dataType !== 'node') return;
    const milestone = MILESTONES.find(m => String(m.scene) === params.data.name);
    if (milestone) setStep(milestone.step_index);
  });

  const params = new URLSearchParams(location.search);
  if (params.has('world')) { worldMode = true; worldToggle.checked = true; }
  renderStats();
  renderLegend();
  renderList();
  draw();
  const initial = Number(params.get('step'));
  setStep(Number.isFinite(initial) && initial > 0 ? Math.min(initial, ROUTE.length - 1) : 0);
})();
"""


def _js_data(name: str, value: dict) -> str:
    payload = json.dumps(value, ensure_ascii=False).replace("</", "<\\/")
    return f"const {name} = {payload};\n"


def write_report(
    world: World,
    journey: dict,
    out_dir: Path,
    echarts_source: Path | None = None,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    source = echarts_source or ECHARTS_SOURCE
    if not source.exists():
        raise FileNotFoundError(
            f"echarts.min.js not found at {source}; regenerate visualization/graph first"
        )
    shutil.copyfile(source, out_dir / "echarts.min.js")
    (out_dir / "INDEX.html").write_text(report_index(), encoding="utf-8")
    (out_dir / "styles.css").write_text(report_styles(), encoding="utf-8")
    (out_dir / "app.js").write_text(report_script(), encoding="utf-8")
    world_data = build_world_data(world, journey)
    (out_dir / "world-data.js").write_text(_js_data("WORLD", world_data), encoding="utf-8")
    (out_dir / "journey-data.js").write_text(_js_data("JOURNEY", journey), encoding="utf-8")
    return out_dir / "INDEX.html"
