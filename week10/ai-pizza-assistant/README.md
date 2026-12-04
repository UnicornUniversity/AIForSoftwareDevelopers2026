# AI Pizza Assistant

An ontology-driven pizza recommendation app. The semantic decisions are made
by the **real Stanford Pizza Ontology**, an OWL
reasoner, and SPARQL. A language model (DeepSeek) appears in exactly two
places: turning a customer's sentence into validated ontology identifiers, and
explaining the facts the pipeline retrieved. It never decides what matches.

It is built to make one idea visible: an LLM is a fine interface to formal
knowledge and a poor substitute for it.

## What it demonstrates

- The unmodified Stanford Pizza Ontology (`ontology/pizza.owl`, SHA-256
  verified) plus a small, separately documented extension and catalog.
- HermiT classification: complete recipes become `VegetarianPizza`,
  pepperoni and ham recipes become `NonVegetarianPizza` / `MeatyPizza`, and
  nothing is asserted by hand.
- SPARQL over the RDF graph, with property paths (`rdfs:subClassOf*`) so
  "no meat" excludes ham and pepperoni through the hierarchy.
- The open-world assumption, surfaced as three explicit states:
  **confirmed match**, **possible match / insufficient information**, and
  **rejected**.
- A seven-section Knowledge Inspector that shows every intermediate object:
  input, LLM JSON, ontology mapping, reasoning, the exact query, the rows, and
  the final answer.
- An editable SPARQL playground in Inspector section 5, preloaded with the
  turn's generated query and eight named teaching queries. The same presets
  run from the terminal through `scripts/sparql_tour.py`.
- Six one-click demo presets and an honest LLM-only vs ontology-augmented
  comparison.

## Requirements

- Python 3.11 or newer.
- A DeepSeek API key for live natural-language answers. Without one, the app
  runs in **offline demo mode** and replays recorded LLM answers from
  `tests/fixtures/llm/demos.json`. The semantic results are identical; only
  the wording is recorded.
- Java 8+ and `owlready2` only if you want to re-run HermiT yourself. The
  committed artifacts in `data/` let the app and the tests run without Java.

## Install and run

PowerShell:

```powershell
cd ai-pizza-assistant
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env      # then edit .env and set DEEPSEEK_API_KEY
.\.venv\Scripts\streamlit.exe run app.py
```

POSIX:

```bash
cd ai-pizza-assistant
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env             # then edit .env and set DEEPSEEK_API_KEY
.venv/bin/streamlit run app.py
```

Streamlit prints a local URL (normally `http://localhost:8501`). Open it, pick
one of the six demo buttons, or type your own request.

The key is read from `DEEPSEEK_API_KEY` (or a gitignored `.env`). Never put a
key in a source file, a document, or committed configuration. `.env.example`
contains placeholders only.

Optional settings, all with defaults:

| Variable | Default | Meaning |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | empty | Enables live interpretation and explanation |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | OpenAI-compatible endpoint |
| `DEEPSEEK_MODEL` | `deepseek-chat` | Model name |
| `LLM_TIMEOUT` | `60` | Seconds per request |
| `LLM_MAX_TOKENS` | `900` | Response cap |
| `LLM_TEMPERATURE` | `0.1` | Kept low; the output is structured JSON |

Offline mode is a toggle in the sidebar. It is on by default when no key is
configured and works even on a machine with no network.

## The ontology file

`ontology/pizza.owl` is the Stanford Pizza Ontology, downloaded unchanged from
<https://protege.stanford.edu/ontologies/pizza/pizza.owl>. The app verifies:

```text
bytes:   163,301
sha256:  f1af596252f2e2a9f2df85bc64a9384dcf88a558084c25add5ffedca163ba45a
triples: 1,944
```

Verify or re-download it with:

```powershell
.\.venv\Scripts\python.exe scripts\download_ontology.py --check
.\.venv\Scripts\python.exe scripts\download_ontology.py
```

The download script refuses to install a file whose checksum does not match.
If the network is unavailable and you already have a byte-identical verified
copy of `pizza.owl`, place it in `ontology/` — do not substitute another
ontology. Provenance and licensing are in `ontology/SOURCES.md`.

## Rebuilding the reasoner artifacts

The app and tests read `data/reasoning_report.json` and
`data/inferred_triples.ttl`. They are committed on purpose so the app and
tests need neither Java nor `owlready2`. Regenerate them after changing the
extension or the catalog:

```powershell
.\.venv\Scripts\python.exe scripts\build_inferences.py
.\.venv\Scripts\python.exe scripts\build_inferences.py --check
```

`--check` re-runs HermiT and compares the result with the committed report
without writing anything. It exits non-zero when the committed facts are stale.
If Java or `owlready2` is missing, the script says so and writes nothing; it
never fabricates a reasoner result.

## Tests

Everything is deterministic and offline — no DeepSeek call, no network, no
model download, no Java required:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -t .
```

The suite covers ontology integrity (checksum, triple count, extension
discipline), term mapping, reasoning artifacts, SPARQL generation and
guardrails, the teaching presets, the three-state evaluation, the LLM
contract (fixtures, invented identifiers, explanation grounding), and the six
demos end to end.

## SPARQL playground and terminal tour

Open the Knowledge Inspector after any demo. Section 5 contains the exact
query the pipeline ran, in an editable box. Choose one of the named teaching
queries from the dropdown to load it, then press **Run query**. The guardrail
is the same one the application uses: writes, `SERVICE`, and malformed SPARQL
are refused.

The identical presets run without Streamlit or an API key:

```powershell
.\.venv\Scripts\python.exe scripts\sparql_tour.py --list
.\.venv\Scripts\python.exe scripts\sparql_tour.py --all
.\.venv\Scripts\python.exe scripts\sparql_tour.py --query meat-toppings
```

POSIX: replace the interpreter path with `.venv/bin/python`. The tour prints
the query, the expected result, and the actual rows.

## Project layout

```text
app.py                      Streamlit UI and the Knowledge Inspector
ontology/pizza.owl          original Stanford ontology, unchanged
ontology/pizza_extension.owl documented additions only
ontology/SOURCES.md         provenance, checksum, licence
data/pizza_catalog.ttl      12 recipes with per-recipe topping individuals
data/reasoning_report.json  HermiT output (committed)
data/inferred_triples.ttl   inferred triples (committed)
src/pipeline.py             interpret -> map -> query -> evaluate -> explain
src/ontology/               loading, term resolution, disjointness proofs
src/reasoning/              HermiT runner and report handling
src/sparql/                 query builder, guardrails, teaching presets
src/recommendation/         three-state evaluator and trace rows
src/llm/                    DeepSeek client, interpreter, grounded explainer
scripts/                    ontology download, inference build, SPARQL tour
tests/                      offline unittest suite and LLM fixtures
docs/                       architecture, mapping, technical notes
```

## Documentation

- `docs/ARCHITECTURE.md` — responsibilities, data flow, failure modes.
- `docs/ONTOLOGY_MAPPING.md` — every class, property, and extension in use.
- `docs/TECHNICAL_NOTES.md` — the formal machinery as implemented, including
  `owlready2` and Windows quirks.
- `sparql-queries/README.md` — nine standalone queries for Protégé's SPARQL
  tab, with expected results and troubleshooting.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| "API key: not configured" | Set `DEEPSEEK_API_KEY` in `.env` or enable offline mode |
| "Could not load the knowledge base" | A missing or malformed file; run `scripts/download_ontology.py --check` |
| "checksum mismatch" | `pizza.owl` was edited; restore the verified copy |
| Reasoner status unavailable | Java or `owlready2` missing. The app runs on the committed artifacts |
| `--check` reports stale inferences | The extension or catalog changed; re-run `build_inferences.py` |

## Licence and attribution

The Stanford Pizza Ontology is CC BY 3.0. It is redistributed here unchanged,
with attribution recorded in `ontology/SOURCES.md`. All other code and content
in this project is original work.
