"""Documented behaviour from SPEC.md, exercised through the real CLI."""

from __future__ import annotations

from pathlib import Path


def test_clean_file_matches_documented_output(run_app, write_csv) -> None:
    path = write_csv(
        "date,description,category,amount\n"
        "2024-01-05,Coffee,office,12.50\n"
        "2024-01-06,Train ticket,transport,40.00\n"
        "2024-01-07,Printer paper,office,7.25\n"
        "2024-02-01,Bus,transport,2.75\n"
        "2024-02-02,Refund for monitor,office,-5.00\n"
    )

    result = run_app("report", str(path))

    assert result.returncode == 0
    assert result.stdout == "office: 14.75\ntransport: 42.75\ntotal: 57.50\n"
    assert result.stderr == ""


def test_categories_are_sorted_and_aggregated(run_app, write_csv) -> None:
    path = write_csv(
        "date,description,category,amount\n"
        "2024-01-01,A,transport,10.00\n"
        "2024-01-02,B,office,1.00\n"
        "2024-01-03,C,office,2.00\n"
    )

    result = run_app("report", str(path))

    assert result.returncode == 0
    assert result.stdout == "office: 3.00\ntransport: 10.00\ntotal: 13.00\n"


def test_negative_amounts_reduce_the_total(run_app, write_csv) -> None:
    path = write_csv(
        "date,description,category,amount\n"
        "2024-01-01,Purchase,office,100.00\n"
        "2024-01-02,Refund,office,-40.50\n"
    )

    result = run_app("report", str(path))

    assert result.returncode == 0
    assert result.stdout == "office: 59.50\ntotal: 59.50\n"


def test_out_writes_the_report_to_a_file(run_app, write_csv, tmp_path: Path) -> None:
    path = write_csv("date,description,category,amount\n2024-01-01,Coffee,office,12.50\n")
    out_path = tmp_path / "report.txt"

    result = run_app("report", str(path), "--out", str(out_path))

    assert result.returncode == 0
    assert result.stdout == ""
    assert out_path.read_text(encoding="utf-8") == "office: 12.50\ntotal: 12.50\n"


def test_header_only_file_reports_zero_total(run_app, write_csv) -> None:
    path = write_csv("date,description,category,amount\n")

    result = run_app("report", str(path))

    assert result.returncode == 0
    assert result.stdout == "total: 0.00\n"


def test_blank_lines_are_ignored(run_app, write_csv) -> None:
    path = write_csv(
        "date,description,category,amount\n"
        "2024-01-01,Coffee,office,12.50\n"
        "\n"
        "2024-01-02,Paper,office,1.50\n"
    )

    result = run_app("report", str(path))

    assert result.returncode == 0
    assert result.stdout == "office: 14.00\ntotal: 14.00\n"
    assert result.stderr == ""


def test_whitespace_around_values_is_ignored(run_app, write_csv) -> None:
    path = write_csv(
        "date,description,category,amount\n"
        " 2024-01-01 , Coffee , office , 12.50 \n"
    )

    result = run_app("report", str(path))

    assert result.returncode == 0
    assert result.stdout == "office: 12.50\ntotal: 12.50\n"


def test_utf8_bom_is_accepted(run_app, tmp_path: Path) -> None:
    path = tmp_path / "bom.csv"
    path.write_text(
        "date,description,category,amount\n2024-01-01,Coffee,office,12.50\n",
        encoding="utf-8-sig",
    )

    result = run_app("report", str(path))

    assert result.returncode == 0
    assert result.stdout == "office: 12.50\ntotal: 12.50\n"


def test_quoted_field_containing_a_comma_is_one_field(run_app, write_csv) -> None:
    path = write_csv(
        "date,description,category,amount\n"
        '2024-01-01,"Taxi, airport",transport,55.00\n'
    )

    result = run_app("report", str(path))

    assert result.returncode == 0
    assert result.stdout == "transport: 55.00\ntotal: 55.00\n"
    assert result.stderr == ""
