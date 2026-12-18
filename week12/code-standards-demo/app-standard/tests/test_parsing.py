"""Behaviour of the CSV parser, without touching the process boundary."""

from __future__ import annotations

from decimal import Decimal

import pytest

from expenses.parsing import HeaderError, parse_rows, read_expenses

HEADER = "date,description,category,amount\n"


def test_reads_a_valid_row(write_file) -> None:
    path = write_file(HEADER + "2024-01-05,Coffee,office,12.50\n")

    result = read_expenses(path)

    assert result.warnings == ()
    assert len(result.expenses) == 1
    expense = result.expenses[0]
    assert expense.category == "office"
    assert expense.amount == Decimal("12.50")
    assert expense.spent_on.isoformat() == "2024-01-05"


def test_quoted_field_with_comma_stays_one_field() -> None:
    result = parse_rows([HEADER, '2024-01-01,"Taxi, airport",transport,55.00\n'])

    assert result.warnings == ()
    assert result.expenses[0].description == "Taxi, airport"
    assert result.expenses[0].amount == Decimal("55.00")


def test_whitespace_is_trimmed() -> None:
    result = parse_rows([HEADER, " 2024-01-01 , Coffee , office , 12.50 \n"])

    assert result.warnings == ()
    assert result.expenses[0].category == "office"
    assert result.expenses[0].amount == Decimal("12.50")


def test_blank_lines_are_ignored() -> None:
    result = parse_rows([HEADER, "\n", "2024-01-01,Coffee,office,12.50\n", "\n"])

    assert len(result.expenses) == 1
    assert result.warnings == ()


def test_invalid_date_is_reported_not_raised() -> None:
    result = parse_rows([HEADER, "2024-13-01,Bad,office,10.00\n"])

    assert result.expenses == ()
    assert result.warnings == ("line 2: invalid date '2024-13-01'",)


def test_empty_category_is_reported() -> None:
    result = parse_rows([HEADER, "2024-01-01,No category,,10.00\n"])

    assert result.expenses == ()
    assert result.warnings == ("line 2: empty category",)


@pytest.mark.parametrize("amount", ["abc", "nan", "1e5", ""])
def test_invalid_amount_is_reported(amount: str) -> None:
    result = parse_rows([HEADER, f"2024-01-01,Bad,office,{amount}\n"])

    assert result.expenses == ()
    assert result.warnings == (f"line 2: invalid amount {amount!r}",)


def test_wrong_field_count_is_reported() -> None:
    result = parse_rows([HEADER, "2024-01-01,Too,few\n"])

    assert result.expenses == ()
    assert result.warnings == ("line 2: wrong number of fields (3)",)


def test_missing_header_raises() -> None:
    with pytest.raises(HeaderError):
        parse_rows([])


def test_wrong_header_raises() -> None:
    with pytest.raises(HeaderError):
        parse_rows(["date,name,category,amount\n"])


def test_line_numbers_point_at_the_physical_line() -> None:
    result = parse_rows(
        [HEADER, "2024-01-01,Good,office,1.00\n", "2024-01-02,Bad,office,oops\n"]
    )

    assert result.warnings == ("line 3: invalid amount 'oops'",)
