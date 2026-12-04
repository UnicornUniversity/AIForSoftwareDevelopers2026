#!/usr/bin/env python3
"""Compare the two expense-report apps on measurable signals.

Runs the same contract suite against both, counts each app's own tests,
collects static-analysis results where the tools are installed, and writes
``bench/report.md``.

Nothing here is a benchmark of the model. It measures the *artefacts*.
"""

from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APPS = {
    "naive": ROOT / "app-naive",
    "standard": ROOT / "app-standard",
}

_NOT_INSTALLED = "not installed"
_PASSED_RE = re.compile(r"(\d+) passed")
_FAILED_RE = re.compile(r"(\d+) failed")
_MYPY_RE = re.compile(r"Found (\d+) error")
_RUFF_LINE_RE = re.compile(r":\d+:\d+:")


@dataclass
class AppMetrics:
    name: str
    files: int
    code_lines: int
    functions: int
    longest_function: int
    own_tests: str
    contract_passed: int
    contract_total: int
    ruff: str
    mypy: str
    failed_tests: list[str]


def _run(command: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=300,
    )


def _python_files(app: Path) -> list[Path]:
    return sorted(
        path
        for path in app.rglob("*.py")
        if "tests" not in path.parts and "__pycache__" not in path.parts
    )


def _count_matches(pattern: re.Pattern[str], text: str) -> int:
    match = pattern.search(text)
    return int(match.group(1)) if match else 0


def _static_metrics(app: Path) -> tuple[int, int, int, int]:
    files = _python_files(app)
    code_lines = 0
    functions = 0
    longest = 0
    for path in files:
        source = path.read_text(encoding="utf-8")
        code_lines += sum(1 for line in source.splitlines() if line.strip())
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
                functions += 1
                if node.end_lineno is not None:
                    longest = max(longest, node.end_lineno - node.lineno + 1)
    return len(files), code_lines, functions, longest


def _contract(name: str) -> tuple[int, int, list[str]]:
    result = _run(
        [
            sys.executable,
            "-m",
            "pytest",
            "contract",
            "-q",
            "--tb=no",
            "-rf",
            "-p",
            "no:cacheprovider",
            f"--target={name}",
        ],
        ROOT,
    )
    output = result.stdout + result.stderr
    passed = _count_matches(_PASSED_RE, output)
    failed = _count_matches(_FAILED_RE, output)
    failed_tests = [
        line.removeprefix("FAILED ").split(" - ")[0].split("::")[-1]
        for line in output.splitlines()
        if line.startswith("FAILED ")
    ]
    return passed, passed + failed, failed_tests


def _own_tests(app: Path) -> str:
    if not (app / "tests").is_dir():
        return "none"
    result = _run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        app,
    )
    output = result.stdout + result.stderr
    if result.returncode == 0:
        return str(_count_matches(_PASSED_RE, output))
    if result.returncode == 5:
        return "none"
    return f"{_count_matches(_FAILED_RE, output)} failing"


def _ruff(app: Path) -> str:
    result = _run(
        [sys.executable, "-m", "ruff", "check", ".", "--output-format=concise"],
        app,
    )
    output = result.stdout + result.stderr
    if "No module named" in output:
        return _NOT_INSTALLED
    violations = [line for line in output.splitlines() if _RUFF_LINE_RE.search(line)]
    return str(len(violations))


def _mypy(app: Path) -> str:
    result = _run(
        [sys.executable, "-m", "mypy", ".", "--ignore-missing-imports"],
        app,
    )
    output = result.stdout + result.stderr
    if "No module named" in output:
        return _NOT_INSTALLED
    if "Success: no issues found" in output:
        return "0"
    return str(_count_matches(_MYPY_RE, output))


def collect(name: str) -> AppMetrics:
    app = APPS[name]
    files, code_lines, functions, longest = _static_metrics(app)
    passed, total, failed_tests = _contract(name)
    return AppMetrics(
        name=name,
        files=files,
        code_lines=code_lines,
        functions=functions,
        longest_function=longest,
        own_tests=_own_tests(app),
        contract_passed=passed,
        contract_total=total,
        ruff=_ruff(app),
        mypy=_mypy(app),
        failed_tests=failed_tests,
    )


def render(naive: AppMetrics, standard: AppMetrics) -> str:
    def row(label: str, left: object, right: object) -> str:
        return f"| {label} | {left} | {right} |"

    lines = [
        "# Code-standards demo — scorecard",
        "",
        "Produced by `python bench/score.py`. Re-run after editing either app.",
        "",
        "| Signal | Naive | Standard |",
        "| --- | ---: | ---: |",
        row("Python files", naive.files, standard.files),
        row("Code lines (app, no tests)", naive.code_lines, standard.code_lines),
        row("Functions", naive.functions, standard.functions),
        row("Longest function (lines)", naive.longest_function, standard.longest_function),
        row("Own tests passing", naive.own_tests, standard.own_tests),
        row(
            "**Contract tests passing**",
            f"**{naive.contract_passed}/{naive.contract_total}**",
            f"**{standard.contract_passed}/{standard.contract_total}**",
        ),
        row("Ruff violations", naive.ruff, standard.ruff),
        row("Mypy errors", naive.mypy, standard.mypy),
        "",
        "The contract row is the only one that measures behaviour. The rest are",
        "context: fewer lines is not automatically better, and a clean lint run",
        "does not mean the program is correct.",
        "",
    ]

    if naive.failed_tests:
        lines += [
            "## Documented behaviours the naive app fails",
            "",
        ]
        lines += [f"- `{test}`" for test in naive.failed_tests]
        lines += [""]

    lines += [
        "## Not measured here",
        "",
        "- **Change safety** — the same follow-up feature request applied to both",
        "  apps, judged by diff size, tests still green, and whether existing",
        "  behaviour shifted. That needs a model in the loop; run it in a fresh",
        "  session and record what the model opens, edits, and breaks.",
        "- **Orientation** — how quickly a reader finds the code responsible for a",
        "  behaviour. Ask \"which file would you change to add `--month`?\" and count",
        "  wrong answers.",
        "",
        "Neither is a number this script can produce honestly.",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    # The report contains em dashes; do not let a cp1252 console mangle them.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "bench" / "report.md",
        help="Where to write the markdown report.",
    )
    args = parser.parse_args()

    naive = collect("naive")
    standard = collect("standard")
    report = render(naive, standard)
    args.out.write_text(report, encoding="utf-8")
    sys.stdout.write(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
