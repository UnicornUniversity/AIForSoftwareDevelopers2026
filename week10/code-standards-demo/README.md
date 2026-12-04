# Code Standards Demo

Two implementations of the same CLI, generated from the same spec by the same
model. The only difference is whether
[`python-code-quality-best-practices.md`](python-code-quality-best-practices.md)
was in context. `contract/` decides what "same behaviour" means, and
`bench/score.py` turns the comparison into numbers.

The point is not that clean code looks nicer. It is that standards are **input
to the model**, and they change what the next person (or model) can safely do
with the result.

## Layout

```text
SPEC.md                  the fixed contract, written before either app
data/                    one clean and one messy CSV
app-naive/               generated with no standard in context
app-standard/            generated with the standard in context
contract/                black-box tests that run against either app
bench/score.py           runs everything, writes bench/report.md
bench/report.md          the committed scorecard
bench/requirements.txt   optional static-analysis tools
```

## Quick start

Requires Python 3.10+ and `pytest`. Static analysis is optional:

```powershell
python -m pip install -r bench/requirements.txt
```

```powershell
# the comparison
python bench/score.py

# the same contract suite, two verdicts
python -m pytest contract
python -m pytest contract --target=naive

# the standard app's own unit tests
cd app-standard
python -m pytest
```

`bench/score.py` writes `bench/report.md` and prints the same report. To keep
the committed scorecard untouched, write the copy elsewhere:

```powershell
python bench/score.py --out "$env:TEMP\scorecard.md"
```

## The experiment design

```text
same SPEC.md ──┬── prompt alone ─────────────► app-naive/
               └── prompt + standard ────────► app-standard/
```

Neither app got hints about *what* to do differently — no "use Decimal", no
"handle errors". The standard contains general guidance only, so any
difference in the output is attributable to the standard.

The two apps are committed as fixed reference outputs: keep them stable so the
comparison and the scorecard stay reproducible.

## Metrics, explained

The scorecard mixes four kinds of signal. They do not carry equal weight, and
this section says so on purpose.

### 1. Static signals — cheap, weak

Tools read the source without running it: `ruff` counts style and lint
violations, `mypy` counts type errors, and the script counts files, code lines,
functions, and the longest function with `ast`.

These are free and instant, and they are **proxies**. A file with zero lint
violations can still total a column of money wrong. Treat them as context, not
as the verdict. In particular, fewer lines is not automatically better — here
the standard app is roughly three times longer, and that is the *price* of
validation, types, docstrings, and separated modules.

If `ruff` or `mypy` is missing, the scorecard shows `not installed` for that
row. Install `bench/requirements.txt` to fill it in.

### 2. Behavioural signal — the headline

`contract/` runs both apps as child processes on identical inputs and compares
stdout, stderr, and exit code against `SPEC.md`. Nothing is mocked, nothing is
inspected internally, and no test knows which app it is testing.

This is the only number that says whether the programs are correct. It is
deterministic and it does not depend on anyone's taste. **This is the row to
read first.**

### 3. Change safety — the real cost, measured manually

Apply the same follow-up request to both apps and record: files opened, files
edited, diff size, tests added, tests still green, and any unrequested
behaviour change. A useful request is adding `--month YYYY-MM` to `report`;
`SPEC.md` deliberately leaves it out.

This is not automated because it needs a model in the loop, and a script that
pretended to measure it would be inventing data. This is where the standard
pays for itself: the naive app has no seam to put a new filter in, so the
change either grows one function further or forces an unplanned refactor.

### 4. Orientation — can you find the code at all?

Ask a human or a model: "which file would you change to add `--month`?" Count
wrong answers. For the standard app the answer is `parsing.py` plus `cli.py`;
for the naive app the honest answer is "the only file, somewhere in `main`".
A model that cannot locate the behaviour will guess, and guesses in a 60-line
module tend to touch unrelated behaviour.

### What each signal proves

| Signal | Proves | Does **not** prove |
| --- | --- | --- |
| Static | The code is free of a known class of structural mistakes | That it produces correct output |
| Behavioural | The app matches the documented contract on these inputs | That it matches on *all* inputs |
| Change safety | How expensive the next change is, for this model, today | That another model or a human has the same experience |
| Orientation | Behaviour is findable without reading everything | That the finder will change it correctly |

One run is not a benchmark. The honest claim is narrow: with the standard, the
same model produced an app that **is locatable, testable, and cheaper to
change**.

## Current scorecard

```text
| Signal                      | Naive    | Standard |
| Python files                | 1        | 6        |
| Code lines (app, no tests)  | 60       | 212      |
| Functions                   | 4        | 13       |
| Longest function (lines)    | 16       | 28       |
| Own tests passing           | none     | 24       |
| Contract tests passing      | 7/23     | 23/23    |
| Ruff violations             | (tool)   | (tool)   |
| Mypy errors                 | (tool)   | (tool)   |
```

Run `python bench/score.py` for the current version. The naive app passes
seven tests: the happy path, sorting, aggregation, negatives, whitespace, BOM,
and `--out`. It is not broken — it is *right until the input is real*.

## Clean vs messy input

On `data/expenses-clean.csv` both apps print the same thing, exit 0:

```text
office: 14.75
transport: 42.75
total: 57.50
```

On `data/expenses-messy.csv` they diverge:

```text
# naive — exit 0, no warnings
"lodging": 210.00
meals: 30.07
total: 240.07

# standard — exit 3
warning: line 5: invalid amount 'abc'
lodging: 210.00
meals: 30.08
transport: 55.00
total: 295.08
```

Four different failures in one run: a quoted field with a comma disappeared
(no `transport` line), the category kept its quotes, `2.675` rounded down
(`meals: 30.07` vs `30.08`), and a bad row vanished with a successful exit
code. None of this shows up in the clean run, and none of it shows up in a lint
report.

## Mapping failures to the standard

Every observed failure traces to a numbered section. This is the point of the
exercise — the doc stops being a rulebook and becomes a checklist.

| Observed problem | Standard |
| --- | --- |
| Hand-rolled `split(',')` instead of the stdlib `csv` module | §2 correctness, §13 dependencies |
| `float` money and `%.2f` rounding | §6 types, §16 units and boundaries |
| `except Exception: pass` swallowing bad rows | §7 error handling |
| Wrong/missing rows exit 0 with no diagnostic | §7, §16 predictable results |
| Missing file raises a traceback | §7 actionable errors |
| Header never validated | §16 API and compatibility |
| No total line for an empty file (`if total:`) | §5 guard clauses, §12 boundary tests |
| Usage errors exit 0 | §16 predictable results |
| No tests at all | §12 testing |
| One 60-line module, no seams | §5 functions, §13 project structure |

## Honest limits

- The two apps were produced by an LLM, so this is a demonstration, not a
  controlled study. n = 1 per condition.
- The contract suite is good, not exhaustive. It encodes `SPEC.md`, and
  `SPEC.md` is our choice.
- The change-safety exercise depends on the model, the session, and the prompt;
  record the conditions or do not quote the result.
- The standard can be followed badly. A short, tested, single-module program
  that follows the standard is *better* than a four-package architecture with
  no tests — the doc says so itself, in §1 and §13.
