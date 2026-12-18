# MyParcelOps — local SQL Server database

Synthetic operational snapshot for the Owner Agent MCP server. This database is
separate from the backend SQLite file: it is created from standalone SQL scripts
and is **not synchronised** with the backend (D-036).

> SYNTHETIC TRAINING DATA — NOT A REAL COMPANY. All carriers, routes, rates and
> leads are fictional. `myparcel_mcp_ro` is a local demo read-only login, not a
> production credential.

## Prerequisites

- MS SQL Server (Express is enough) with a local instance, e.g. `localhost\SQLEXPRESS`.
- `sqlcmd` and **ODBC Driver 18 for SQL Server** (used by `pyodbc`).
- Run PowerShell as a user that can create databases/logins (Windows auth `-E`).

## Run the scripts (PowerShell, from the project root)

```powershell
sqlcmd -S "localhost\SQLEXPRESS" -E -C -i db\sqlserver\01_create_database.sql
sqlcmd -S "localhost\SQLEXPRESS" -E -C -i db\sqlserver\02_schema.sql
sqlcmd -S "localhost\SQLEXPRESS" -E -C -i db\sqlserver\03_seed.sql
sqlcmd -S "localhost\SQLEXPRESS" -E -C -i db\sqlserver\04_views.sql
sqlcmd -S "localhost\SQLEXPRESS" -E -C -i db\sqlserver\05_readonly_login.sql
```

Adjust `-S` to your instance name. Every script after `01` is re-runnable
(`02` recreates the schema, `03` deletes and re-inserts the seed, `04` uses
`CREATE OR ALTER VIEW`, `05` is idempotent).

## What is inside

| Object | Purpose |
| --- | --- |
| `ops.settings` | `demo_date = 2026-11-20` (no runtime clock). |
| `ops.carriers` | 6 fictional carriers, one `INACTIVE` (`C-6`). |
| `ops.capacity_offers` | 12 offers including Hamburg lanes and one offer expiring on 2026-11-22. |
| `ops.shipments` | 12 shipments (existing seed plus Hamburg requests). |
| `ops.assignments` | Active assignment `S-1011 -> O-2005` consumes 40 of 100 m³. |
| `ops.campaigns`, `ops.partner_leads`, `ops.partner_conversations` | Partner Scout pipeline for the decision queue. |
| `ops.v_offer_free_capacity` | Active offers with `committed_m3`, `free_m3`, carrier status. |
| `ops.v_capacity_gaps` | Routes where open demand exceeds free supply, with `shortfall_m3` and shipment IDs. |
| `ops.v_pending_actions` | Unmatched requested shipments, outreach awaiting approval, actionable replies, offers expiring within 3 days. |

## Read-only login

`05_readonly_login.sql` creates server login / database user `myparcel_mcp_ro` with
`GRANT SELECT ON SCHEMA::ops` only. Connection string (put it in the gitignored
`.env` at the project root, see `.env.example`):

```text
MYPARCEL_SQL_CONN=Driver={ODBC Driver 18 for SQL Server};Server=localhost\SQLEXPRESS;Database=MyParcelOps;UID=myparcel_mcp_ro;PWD=MyParcelRo!Local2026;TrustServerCertificate=yes
```

Verify the login cannot write:

```powershell
sqlcmd -S "localhost\SQLEXPRESS" -U myparcel_mcp_ro -P "MyParcelRo!Local2026" -C -d MyParcelOps -Q "DELETE FROM ops.settings"
# expected: permission denied error
```

## Reset the snapshot

Re-run `03_seed.sql` to restore deterministic data; re-run `02`–`05` for a full rebuild.
