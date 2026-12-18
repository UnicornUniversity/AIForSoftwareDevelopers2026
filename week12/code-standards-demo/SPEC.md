# Spec — Expense Report CLI

This is the fixed contract. Both `app-naive/` and `app-standard/` claim to
implement it, and `contract/` tests it. Everything here was written
**before** either app, and neither app is allowed to negotiate it.

## Command

```text
python expense.py report <csv-path> [--out <path>]
```

`report` is the only command. `<csv-path>` is required. `--out` writes the
report to a file instead of standard output.

## Input

UTF-8 CSV with the header `date,description,category,amount` (names are
case-insensitive). A UTF-8 BOM at the start of the file is allowed.

| Column | Rule |
| --- | --- |
| `date` | ISO calendar date, `YYYY-MM-DD` |
| `description` | Free text; may be empty |
| `category` | Non-empty after trimming |
| `amount` | Decimal number, optional `+`/`-` sign, optional fraction of any length |

Fields may be quoted. A quoted field may contain commas, which is why the
file is real CSV and not something you can split on `,`.

Leading and trailing whitespace around a field value is ignored. Blank
lines are ignored.

Rows may be in any order, may repeat a category, and may have negative
amounts (refunds).

## Output

For each category, one line, sorted ascending by category name:

```text
<category>: <amount>
```

Then one final line:

```text
total: <amount>
```

Amounts are fixed to two decimal places, no thousands separator, using
`ROUND_HALF_UP` (so `2.675` → `2.68`). The report always ends with a
newline. With `--out`, the same content goes to the file and nothing is
written to standard output.

Example for a valid file:

```text
office: 14.75
transport: 42.75
total: 57.50
```

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Report produced, every data row was valid |
| `2` | Usage, I/O, or header error — no report produced |
| `3` | Report produced, but at least one data row was skipped |

## Diagnostics

Skipped rows go to standard error, one line each, in file order:

```text
warning: line <n>: <reason>
```

`<n>` is the physical 1-based line number in the file, so the header is
line 1. Allowed reasons, exactly:

| Cause | Reason text |
| --- | --- |
| Wrong column count | `wrong number of fields (<count>)` |
| Unparseable date | `invalid date '<raw>'` |
| Empty category | `empty category` |
| Unparseable amount | `invalid amount '<raw>'` |

Fatal errors also go to standard error and never print a traceback:

```text
error: cannot read <path>: <reason>
error: expected header 'date,description,category,amount'
```

## Out of scope

Currency conversion, date filtering, and any output format other than the
one above. `--currency` and `--month` do **not** exist yet — they are the
follow-up feature requests used in the change-safety phase of the demo.
