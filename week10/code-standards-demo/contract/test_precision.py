"""Money precision: the difference between ``float`` and ``Decimal``.

These cases are deliberately tiny. They are the ones a happy-path demo
never shows you, and the ones that make a finance report wrong.
"""

from __future__ import annotations

import pytest

HEADER = "date,description,category,amount\n"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2.675", "2.68"),
        ("1.005", "1.01"),
        ("0.125", "0.13"),
    ],
)
def test_three_decimal_amounts_round_half_up(run_app, write_csv, raw: str, expected: str) -> None:
    path = write_csv(HEADER + f"2024-01-01,Rounding case,office,{raw}\n")

    result = run_app("report", str(path))

    assert result.returncode == 0
    assert result.stdout == f"office: {expected}\ntotal: {expected}\n"
