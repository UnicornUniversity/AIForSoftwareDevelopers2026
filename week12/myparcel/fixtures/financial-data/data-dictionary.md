# Financial Fixture Data Dictionary

> **SYNTHETIC TRAINING DATA — NOT A REAL COMPANY.** No real bank details or personal data.

## Files

| File | Format | Contents |
| --- | --- | --- |
| `ledger.csv` | CSV, UTF-8, comma-separated | Purchasing/revenue ledger for September–October 2026 |
| `invoices.csv` | CSV, UTF-8, comma-separated | Carrier invoices and payment status |
| `payment-notices/PN-001-*.md` | Markdown | Fuel-surcharge clarification notice |
| `payment-notices/PN-002-*.md` | Markdown | Overdue-invoice reminder |

## `ledger.csv` columns

| Column | Type | Meaning |
| --- | --- | --- |
| `entry_id` | string | Stable ledger row identifier (`L-nnnn`) |
| `date` | ISO date | Booking date |
| `type` | enum | `REVENUE` or `EXPENSE` |
| `counterparty` | string | Synthetic customer or carrier |
| `description` | string | Free-text description |
| `amount_eur` | decimal | Amount in euro (always positive) |
| `currency` | string | Always `EUR` in this fixture |
| `reference` | string | Shipment or carrier invoice reference |

## `invoices.csv` columns

| Column | Type | Meaning |
| --- | --- | --- |
| `invoice_id` | string | Carrier invoice identifier |
| `carrier` | string | Synthetic carrier name |
| `invoice_date` | ISO date | Invoice date |
| `due_date` | ISO date | Due date under the applicable contract |
| `amount_eur` | decimal | Invoice total in euro |
| `status` | enum | `PAID` or `OPEN` |
| `note` | string | Short explanation |

## Computation rules for the assistant

1. Every total must be computed from the rows in code with exact decimal arithmetic.
   The language model may explain a result but must never invent or estimate a total.
2. Revenue total = sum of `amount_eur` where `type = REVENUE`.
3. Expense total = sum of `amount_eur` where `type = EXPENSE`.
4. Net = revenue total − expense total.
5. Invoice totals are separate from ledger totals. A difference between them is a finding,
   not an error to smooth over.
6. The assistant must cite the file name and the row identifier (or invoice ID) for every
   figure it reports.

## Known fixture inconsistencies (intentional)

- Ledger expense rows total **€10,640**, while paid invoices total **€10,760**. The €120
  difference on INV-2026-006 is explained by PN-001: a fuel surcharge that was paid but
  not booked as a separate ledger line.
- INV-2026-007 (€900, OPEN) is not present in `ledger.csv` because it is still unpaid;
  all invoices including it total €11,660.
- Payment terms differ by contract: Van Dijk 30 days, Maas & Waal 45 days, Noordzee 30
  days, while the internal policy default is 30 days.
- Maas & Waal's rate (€45/m³) exceeds the internal policy cap of €43/m³; no written
  exception is present in the fixtures.
