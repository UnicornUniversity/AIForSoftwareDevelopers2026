# Black Tower

A pipeline and runtime for the *Black Tower* gamebook (655 numbered paragraphs). The Word document is parsed into a structured cartridge, the cartridge drives a browser game, and two solvers prove the book can be completed.

```
black-tower-en-fixed.docx  →  extract_scenes.py  →  scenes.json / entities.json
                                                      ├── game/          browser runtime
                                                      ├── crawler/       route planner + replay
                                                      └── crawler-real-ui/  Playwright walkthrough
```

## Layout

| Path | What it is |
| --- | --- |
| `game-rules.md` | Player-facing mechanics from the book's front matter |
| `parsing-rules.md` | How the docx is parsed into raw signals and derived fields |
| `data-schema.md` | Typed reference for every field in the cartridge |
| `game-plan.md` | Architecture of the browser runtime |
| `spec-graph.md` | Requirements for the scene-graph visualizer |
| `extract_scenes.py` | Parser (asserts the 655-scene invariants) |
| `refresh_visualization_graph.py` | Builds the ECharts scene graph |
| `tag_scene_art.py` | Heuristic backdrop tagging for the game |
| `scenes.json`, `entities.json` | The built cartridge |
| `visualization/graph/` | Generated scene-graph site |
| `game/` | Node/Express browser runtime |
| `crawler/` | Python route planner, replay, and report |
| `crawler-real-ui/` | Playwright crawler that drives the real UI |
| `art/`, `art-generator/` | Art direction lists and the image generator |

Read `game-rules.md`, then `parsing-rules.md`, then `data-schema.md` before changing the parser.

## Prerequisites

- Python 3.10 or newer
- Node.js 20 or newer

## Python setup

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## Parse the book

```powershell
python extract_scenes.py --check     # dry run: prints a summary
python extract_scenes.py             # writes scenes.json, entities.json, and the xlsx
python refresh_visualization_graph.py
```

Open `visualization/graph/INDEX.html` to browse the scene graph.

## Play the game

```powershell
cd game
npm install
npm start
```

Open <http://localhost:3000>. See `game/README.md` for the save flow, combat, and asset details.

## Solve the book

```powershell
cd crawler
python -m pytest tests -q
python crawl.py --check
python crawl.py --sweep
python crawl.py
```

The crawler writes its route, replay statistics, and ECharts report to `crawler/out/`.

To walk the same plan through the real browser UI, run the Python crawler once (it writes `crawler/out/journey.json`), then:

```powershell
cd crawler-real-ui
npm install
npm run install-browsers
npm start
```

## Generate art (optional)

The game ships with placeholder art and picks up generated assets without code changes.

```powershell
cd art-generator
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
# edit .env and set OPENAI_API_KEY
python generate.py --dry-run --limit 3
python generate.py --quality low --limit 3
```

`art-generator/README.md` covers billing, cost control, prompt overrides, and publishing assets into `game/public/assets/`.

## Source documents

- `black-tower-en-fixed.docx` — current English source.
- `black-tower-en.docx` — older translation, reference only.
- `black-tower-ru-monolith.docx` — Russian source, reference only.
- `black_tower_91.pdf` — scanned original, for cross-checking contested extractions.
