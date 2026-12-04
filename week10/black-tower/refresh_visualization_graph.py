"""Build an Apache ECharts graph visualization of Black Tower scenes."""
from __future__ import annotations

import json
import re
import shutil
import urllib.request
from pathlib import Path

import openpyxl

BASE_DIR = Path(__file__).parent
EXCEL_FILE = BASE_DIR / "black-tower-en_scenes.xlsx"
OUTPUT_DIR = BASE_DIR / "visualization" / "graph"
ECHARTS_URL = "https://cdn.jsdelivr.net/npm/echarts@5.4.3/dist/echarts.min.js"

VICTORY_PATTERNS = [
    r"mission is accomplished",
    r"barlad dert has died",
    r"princess is free",
]

GAME_OVER_PATTERNS = [
    r"your corpse",
    r"will receive your corpse",
    r"your journey is over",
    r"\byou have lost\b[.!?]",
    r"die of hunger",
    r"you are doomed",
    r"you did not accomplish",
    r"did not accomplish your mission",
    r"have failed to complete",
    r"failed to complete your mission",
    r"your life is destined to end",
    r"is destined to live a few more weeks",
    r"the last thing you will see",
    r"the last thing you hear",
    r"you are not destined ever to wake up",
    r"you are not\s+destined to defeat",
    r"will not let you start all over again",
    r"end in these chambers",
    r"perished",
    r"will never see the sun again",
    r"there is nothing left to hope for",
    r"there is no one left",
    r"will never see his",
    r"will never find out[^.]*\.\.\.",
    r"never wake up",
    r"will never learn",
    r"the work is finished\. you, however",
    r"completely different story",
    r"end of\s*\.\.\.",
    r"silliel",
    r"the\s+end\.\s*$",
    r"what they did to you",
    r"but to save yourself",
    r"trap room will fulfill",
    r"only a few minutes left to live",
    r"sucked into one of the traps",
    r"sucking swamp",
    r"sucking slime",
    r"sucking bog",
    r"will be a goblin",
    r"will be a gigantic black boulder",
    r"will burn you with fire",
    r"crazed warriors",
    r"battle-axe sinks deep",
    r"break your leg",
    r"go under, without",
    r"cuts off your head",
    r"floor gives way beneath your feet",
    r"floor give way beneath your feet",
    r"floor, together with you, describe a semicircle",
    r"the order.{0,5}to destroy the spy",
    r"corpse is torn",
    r"take away the lifeless body",
    r"your gullibility",
    r"pierces you straight through",
    r"few hours left",
    r"falls on you before",
    r"of the vile creatures",
    r"too unequal",
    r"swallow it along with the sleeping princess",
    r"crumble like\s*a house of cards",
]


def classify(text: str) -> str:
    if not text:
        return "other"
    lowered = text.lower()
    for pat in VICTORY_PATTERNS:
        if re.search(pat, lowered):
            return "victory"
    for pat in GAME_OVER_PATTERNS:
        if re.search(pat, lowered):
            return "game_over"
    return "other"


def parse_exits(value) -> list[int]:
    if value is None:
        return []
    parts = re.findall(r"\d+", str(value))
    return [int(p) for p in parts]


def load_scenes() -> list[dict]:
    wb = openpyxl.load_workbook(EXCEL_FILE, read_only=True)
    ws = wb.active
    scenes: list[dict] = []
    for row in ws.iter_rows(values_only=True, min_row=2):
        if row[0] is None:
            continue
        scene_id = int(row[0])
        text = (row[1] or "").strip()
        exits = parse_exits(row[2])
        scenes.append({"id": scene_id, "text": text, "exits": exits})
    return scenes


def fetch_echarts(target: Path) -> None:
    if target.exists():
        return
    print(f"Downloading ECharts to {target} ...")
    with urllib.request.urlopen(ECHARTS_URL) as resp, open(target, "wb") as f:
        shutil.copyfileobj(resp, f)


COLORS = {
    "victory": "#2ecc71",
    "game_over": "#000000",
    "other": "#1f6feb",
}


def build_graph_data(scenes: list[dict]) -> tuple[list[dict], list[dict]]:
    valid_ids = {s["id"] for s in scenes}
    nodes = []
    for s in scenes:
        category = classify(s["text"])
        nodes.append({
            "id": str(s["id"]),
            "name": str(s["id"]),
            "symbolSize": 18 if category == "other" else 26,
            "itemStyle": {"color": COLORS[category]},
            "category": category,
            "description": s["text"],
        })
    links = []
    for s in scenes:
        for target in s["exits"]:
            if target in valid_ids:
                links.append({"source": str(s["id"]), "target": str(target)})
    return nodes, links


HTML_TEMPLATE = """<!doctype html>
<html lang=\"en\">
<head>
<meta charset=\"utf-8\" />
<title>Black Tower - Scene Graph</title>
<link rel=\"stylesheet\" href=\"styles.css\" />
<script src=\"echarts.min.js\"></script>
</head>
<body>
<header>
  <h1>Black Tower &mdash; Scene Graph</h1>
  <div class=\"legend\">
    <span class=\"chip\" style=\"background:#1f6feb\">Scene</span>
    <span class=\"chip\" style=\"background:#2ecc71\">Victory</span>
    <span class=\"chip\" style=\"background:#000\">Game Over</span>
  </div>
</header>
<div id=\"chart\"></div>
<div id=\"modal\" class=\"modal hidden\">
  <div class=\"modal-content\">
    <button id=\"close-modal\" aria-label=\"Close\">&times;</button>
    <h2 id=\"modal-title\"></h2>
    <pre id=\"modal-text\"></pre>
  </div>
</div>
<script src=\"graph-data.js\"></script>
<script src=\"app.js\"></script>
</body>
</html>
"""

CSS = """html, body { margin: 0; padding: 0; height: 100%; background: #d3d3d3; color: #ffffff; font-family: 'Segoe UI', system-ui, sans-serif; }
header { padding: 12px 20px; display: flex; align-items: center; gap: 16px; background: #0d1117; border-bottom: 1px solid #21262d; }
header h1 { margin: 0; font-size: 18px; font-weight: 600; }
.legend { display: flex; gap: 8px; }
.chip { padding: 2px 10px; border-radius: 12px; font-size: 12px; color: #fff; border: 1px solid #30363d; }
#chart { width: 100%; height: calc(100vh - 56px); }
.modal { position: fixed; inset: 0; background: rgba(0,0,0,0.6); display: flex; align-items: center; justify-content: center; z-index: 10; }
.modal.hidden { display: none; }
.modal-content { background: #161b22; color: #fff; border: 1px solid #30363d; border-radius: 8px; max-width: 700px; width: 90%; max-height: 80vh; overflow: auto; padding: 20px; position: relative; }
.modal-content h2 { margin-top: 0; }
.modal-content pre { white-space: pre-wrap; word-break: break-word; font-family: 'Segoe UI', system-ui, sans-serif; font-size: 14px; line-height: 1.5; margin: 0; }
#close-modal { position: absolute; top: 8px; right: 12px; background: transparent; color: #fff; border: none; font-size: 24px; cursor: pointer; }
"""

APP_JS = """const chart = echarts.init(document.getElementById('chart'));

const option = {
  backgroundColor: '#d3d3d3',
  tooltip: { formatter: params => params.dataType === 'node' ? `Scene ${params.data.name}` : '' },
  series: [{
    type: 'graph',
    layout: 'force',
    roam: true,
    draggable: true,
    label: { show: true, color: '#ffffff', fontWeight: 600 },
    edgeSymbol: ['none', 'arrow'],
    edgeSymbolSize: 6,
    lineStyle: { color: '#8b949e', opacity: 0.5, width: 1, curveness: 0.1 },
    emphasis: { focus: 'adjacency', lineStyle: { width: 2, color: '#ffffff' } },
    force: { repulsion: 220, edgeLength: 80, gravity: 0.05 },
    data: GRAPH_DATA.nodes,
    links: GRAPH_DATA.links,
  }]
};

chart.setOption(option);
window.addEventListener('resize', () => chart.resize());

const modal = document.getElementById('modal');
const modalTitle = document.getElementById('modal-title');
const modalText = document.getElementById('modal-text');
document.getElementById('close-modal').addEventListener('click', () => modal.classList.add('hidden'));
modal.addEventListener('click', e => { if (e.target === modal) modal.classList.add('hidden'); });

chart.on('click', params => {
  if (params.dataType !== 'node') return;
  modalTitle.textContent = `Scene ${params.data.name}`;
  modalText.textContent = params.data.description || '(no description)';
  modal.classList.remove('hidden');
});
"""


def main() -> None:
    if not EXCEL_FILE.exists():
        raise SystemExit(f"Excel file not found: {EXCEL_FILE}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    scenes = load_scenes()
    nodes, links = build_graph_data(scenes)

    (OUTPUT_DIR / "INDEX.html").write_text(HTML_TEMPLATE, encoding="utf-8")
    (OUTPUT_DIR / "styles.css").write_text(CSS, encoding="utf-8")
    (OUTPUT_DIR / "app.js").write_text(APP_JS, encoding="utf-8")

    data_payload = "const GRAPH_DATA = " + json.dumps({"nodes": nodes, "links": links}, ensure_ascii=False) + ";\n"
    (OUTPUT_DIR / "graph-data.js").write_text(data_payload, encoding="utf-8")

    fetch_echarts(OUTPUT_DIR / "echarts.min.js")

    counts = {"victory": 0, "game_over": 0, "other": 0}
    for n in nodes:
        counts[n["category"]] += 1
    print(f"Generated {len(nodes)} nodes, {len(links)} edges -> {OUTPUT_DIR}")
    print(f"  victory: {counts['victory']}  game_over: {counts['game_over']}  other: {counts['other']}")


if __name__ == "__main__":
    main()
