"""Error handling, diagnostics, and exit codes from SPEC.md."""

from __future__ import annotations

import pytest

HEADER = "date,description,category,amount\n"


def test_missing_file_is_a_clean_error(run_app, tmp_path) -> None:
    missing = tmp_path / "does-not-exist.csv"

    result = run_app("report", str(missing))

    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr.startswith(f"error: cannot read {missing}")


def test_wrong_header_is_rejected(run_app, write_csv) -> None:
    path = write_csv("date,name,category,amount\n2024-01-01,A,office,10.00\n")

    result = run_app("report", str(path))

    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == "error: expected header 'date,description,category,amount'\n"


def test_invalid_date_is_skipped_with_a_warning(run_app, write_csv) -> None:
    path = write_csv(HEADER + "2024-13-01,Bad date,office,10.00\n")

    result = run_app("report", str(path))

    assert result.returncode == 3
    assert result.stdout == "total: 0.00\n"
    assert result.stderr == "warning: line 2: invalid date '2024-13-01'\n"


def test_empty_category_is_skipped_with_a_warning(run_app, write_csv) -> None:
    path = write_csv(HEADER + "2024-01-01,No category,,10.00\n")

    result = run_app("report", str(path))

    assert result.returncode == 3
    assert result.stdout == "total: 0.00\n"
    assert result.stderr == "warning: line 2: empty category\n"


@pytest.mark.parametrize("amount", ["abc", "nan", "1e5"])
def test_invalid_amount_is_skipped_with_a_warning(run_app, write_csv, amount: str) -> None:
    path = write_csv(HEADER + f"2024-01-01,Bad amount,office,{amount}\n")

    result = run_app("report", str(path))

    assert result.returncode == 3
    assert result.stdout == "total: 0.00\n"
    assert result.stderr == f"warning: line 2: invalid amount {amount!r}\n"


def test_wrong_field_count_is_skipped_with_a_warning(run_app, write_csv) -> None:
    path = write_csv(HEADER + "2024-01-01,Too,few\n")

    result = run_app("report", str(path))

    assert result.returncode == 3
    assert result.stdout == "total: 0.00\n"
    assert result.stderr == "warning: line 2: wrong number of fields (3)\n"


def test_valid_rows_survive_alongside_bad_ones(run_app, write_csv) -> None:
    path = write_csv(
        HEADER
        + "2024-01-01,Good,office,10.00\n"
        + "2024-01-02,Bad,office,oops\n"
        + "2024-01-03,Good,transport,5.00\n"
    )

    result = run_app("report", str(path))

    assert result.returncode == 3
    assert result.stdout == "office: 10.00\ntransport: 5.00\ntotal: 15.00\n"
    assert result.stderr == "warning: line 3: invalid amount 'oops'\n"


def test_no_arguments_is_a_usage_error(run_app) -> None:
    result = run_app()

    assert result.returncode == 2
    assert result.stdout == ""


def test_unknown_command_is_a_usage_error(run_app, write_csv) -> None:
    path = write_csv(HEADER + "2024-01-01,Coffee,office,12.50\n")

    result = run_app("summarise", str(path))

    assert result.returncode == 2
    assert result.stdout == ""
