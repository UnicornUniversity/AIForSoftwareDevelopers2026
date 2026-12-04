# Code-standards demo — scorecard

Produced by `python bench/score.py`. Re-run after editing either app.

| Signal | Naive | Standard |
| --- | ---: | ---: |
| Python files | 1 | 6 |
| Code lines (app, no tests) | 60 | 212 |
| Functions | 4 | 13 |
| Longest function (lines) | 16 | 28 |
| Own tests passing | none | 24 |
| **Contract tests passing** | **7/23** | **23/23** |
| Ruff violations | not installed | not installed |
| Mypy errors | not installed | not installed |

The contract row is the only one that measures behaviour. The rest are
context: fewer lines is not automatically better, and a clean lint run
does not mean the program is correct.

## Documented behaviours the naive app fails

- `test_header_only_file_reports_zero_total`
- `test_quoted_field_containing_a_comma_is_one_field`
- `test_missing_file_is_a_clean_error`
- `test_wrong_header_is_rejected`
- `test_invalid_date_is_skipped_with_a_warning`
- `test_empty_category_is_skipped_with_a_warning`
- `test_invalid_amount_is_skipped_with_a_warning[abc]`
- `test_invalid_amount_is_skipped_with_a_warning[nan]`
- `test_invalid_amount_is_skipped_with_a_warning[1e5]`
- `test_wrong_field_count_is_skipped_with_a_warning`
- `test_valid_rows_survive_alongside_bad_ones`
- `test_no_arguments_is_a_usage_error`
- `test_unknown_command_is_a_usage_error`
- `test_three_decimal_amounts_round_half_up[2.675-2.68]`
- `test_three_decimal_amounts_round_half_up[1.005-1.01]`
- `test_three_decimal_amounts_round_half_up[0.125-0.13]`

## Not measured here

- **Change safety** — the same follow-up feature request applied to both
  apps, judged by diff size, tests still green, and whether existing
  behaviour shifted. That needs a model in the loop; run it in a fresh
  session and record what the model opens, edits, and breaks.
- **Orientation** — how quickly a reader finds the code responsible for a
  behaviour. Ask "which file would you change to add `--month`?" and count
  wrong answers.

Neither is a number this script can produce honestly.
