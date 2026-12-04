"""Exit codes and diagnostics at the CLI boundary."""

from __future__ import annotations

from pathlib import Path

from expenses.cli import main

HEADER = "date,description,category,amount\n"


def _write(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    return path


def test_valid_file_exits_zero(tmp_path: Path, capsys) -> None:
    path = _write(tmp_path / "ok.csv", HEADER + "2024-01-01,Coffee,office,12.50\n")

    code = main(["report", str(path)])

    assert code == 0
    assert capsys.readouterr().out == "office: 12.50\ntotal: 12.50\n"


def test_skipped_rows_exit_three(tmp_path: Path, capsys) -> None:
    path = _write(tmp_path / "bad.csv", HEADER + "2024-01-01,Bad,office,oops\n")

    code = main(["report", str(path)])

    captured = capsys.readouterr()
    assert code == 3
    assert captured.out == "total: 0.00\n"
    assert captured.err == "warning: line 2: invalid amount 'oops'\n"


def test_missing_file_exits_two(tmp_path: Path, capsys) -> None:
    code = main(["report", str(tmp_path / "missing.csv")])

    captured = capsys.readouterr()
    assert code == 2
    assert captured.out == ""
    assert captured.err.startswith("error: cannot read ")


def test_out_writes_file_instead_of_stdout(tmp_path: Path, capsys) -> None:
    path = _write(tmp_path / "ok.csv", HEADER + "2024-01-01,Coffee,office,12.50\n")
    out_path = tmp_path / "report.txt"

    code = main(["report", str(path), "--out", str(out_path)])

    assert code == 0
    assert capsys.readouterr().out == ""
    assert out_path.read_text(encoding="utf-8") == "office: 12.50\ntotal: 12.50\n"
