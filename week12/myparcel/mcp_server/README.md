# MyParcelOps MCP Server — read-only entity-shaped tools

This server exposes domain aggregates to the LLM (offers, shipments, carriers, gaps,
pipeline, pending actions), never raw tables and never a raw-SQL tool. Every number
is computed in SQL views (`db/sqlserver/04_views.sql`), so the model only narrates
and cites IDs.

> SYNTHETIC TRAINING DATA — NOT A REAL COMPANY. Read-only tooling: no tool can
> approve outreach, assign an offer or change a shipment status.

## Files

| File | Purpose |
| --- | --- |
| `server.py` | FastMCP server exposing 9 read-only tools plus `myparcel://schema`. |
| `repository.py` | Parameterised pyodbc queries, read-only connection. |
| `models.py` | Pydantic models for tool results. |
| `smoke_check.py` | Prints the three demo scenarios from the database. |
| `tests/` | Integration tests (skip automatically when SQL Server is unreachable). |
| `.mcp.example.json` | Drop-in config for Claude Code (adjust the paths). |

## Setup

1. Create the database first (see `db/sqlserver/README.md`) and put
   `MYPARCEL_SQL_CONN` in the gitignored `.env` at the project root:

   ```text
   MYPARCEL_SQL_CONN=Driver={ODBC Driver 18 for SQL Server};Server=localhost\SQLEXPRESS;Database=MyParcelOps;UID=myparcel_mcp_ro;PWD=MyParcelRo!Local2026;TrustServerCertificate=yes
   ```

2. Dependencies (`mcp[cli]`, `pyodbc`, `pydantic`, `python-dotenv`) are listed in
   `mcp_server/requirements.txt` and also in `backend/requirements.txt` so the
   backend virtual environment can run the server and the agent:

   ```powershell
   .\backend\.venv\Scripts\python.exe -m pip install -r mcp_server\requirements.txt
   ```

3. Smoke check the repository layer:

   ```powershell
   .\backend\.venv\Scripts\python.exe -m mcp_server.smoke_check
   ```

4. Run the MCP server (stdio transport; stdout is JSON-RPC, logs go to
   `mcp_server/myparcel-mcp.log`):

   ```powershell
   .\backend\.venv\Scripts\python.exe -m mcp_server.server
   ```

## Tools

| Tool | Returns |
| --- | --- |
| `get_available_capacity(destination, from_date?, to_date?)` | Active offers to the city with `committed_m3`, `free_m3`, rate, lead time. |
| `get_upcoming_shipments(destination, from_date?)` | Open shipments to the city with pickup date, volume, status, assignment. |
| `get_carrier(carrier_id)` | Carrier summary with `active_offers_count`. |
| `list_capacity_gaps()` | Routes where open demand exceeds free supply, with `shortfall_m3`, `shipment_ids`, `reason_code`. |
| `list_expiring_offers(days=3)` | Active offers with free capacity expiring within N days of the demo date. |
| `list_inactive_carriers()` | `INACTIVE` carriers and carriers with no active offers. |
| `list_carrier_pipeline(campaign_id?)` | Partner Scout leads ranked by score. |
| `list_pending_actions()` | `UNMATCHED_SHIPMENT`, `OUTREACH_APPROVAL`, `PARTNER_REPLY`, `OFFER_EXPIRING`. |
| `get_lead(lead_id)` | One lead with routes and conversation history. |

## Tests and lint

```powershell
.\backend\.venv\Scripts\python.exe -m pytest mcp_server\tests
.\backend\.venv\Scripts\python.exe -m ruff check mcp_server
```

Integration tests use `MYPARCEL_SQL_CONN` when set, otherwise they try a local
Windows-auth connection to `localhost\SQLEXPRESS`; if no SQL Server is available
they are skipped. The write-denial test runs only when `MYPARCEL_SQL_CONN` points
at the read-only login.
