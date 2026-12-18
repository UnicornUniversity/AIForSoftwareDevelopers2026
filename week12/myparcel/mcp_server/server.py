"""MyParcelOps MCP server — read-only entity-shaped tools over SQL Server.

The LLM sees domain aggregates (available capacity, upcoming shipments,
carriers, capacity gaps, partner pipeline, pending actions), never raw tables
and never a raw-SQL tool. All numbers are computed by SQL views.

Run from the project root:
    .\\backend\\.venv\\Scripts\\python.exe -m mcp_server.server

Stdout is reserved for MCP JSON-RPC; logging goes to myparcel-mcp.log.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

if __package__ in (None, ""):  # allow `python mcp_server/server.py`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mcp.server.fastmcp import FastMCP  # noqa: E402

from mcp_server import repository as repo  # noqa: E402

LOG_PATH = Path(__file__).with_name("myparcel-mcp.log")
logging.basicConfig(
    filename=str(LOG_PATH),
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("myparcel-mcp")

mcp = FastMCP("myparcel-ops")


def _db_error(tool: str, exc: Exception) -> str:
    log.exception("%s failed", tool)
    return f"{tool} could not read MyParcelOps: {type(exc).__name__}"


@mcp.tool()
def get_available_capacity(
    destination: str,
    from_date: str | None = None,
    to_date: str | None = None,
) -> list[dict]:
    """Active capacity offers heading to a destination within a date window.

    Returns OfferCapacity objects with precomputed capacity_m3, committed_m3,
    free_m3, rate_eur_per_m3, lead_time_days, carrier and availability window,
    sorted by rate then lead time. Dates are ISO YYYY-MM-DD; from_date defaults
    to the demo date (2026-11-20) and to_date to 14 days later.

    Args:
        destination: Destination city, e.g. 'Hamburg'.
        from_date: Optional window start (ISO date).
        to_date: Optional window end (ISO date).
    """
    log.info("get_available_capacity(%s, %s, %s)", destination, from_date, to_date)
    try:
        offers = repo.available_capacity(destination, from_date, to_date)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - sanitized message to the model
        raise RuntimeError(_db_error("get_available_capacity", exc)) from exc
    return [offer.model_dump(mode="json") for offer in offers]


@mcp.tool()
def get_upcoming_shipments(
    destination: str,
    from_date: str | None = None,
) -> list[dict]:
    """Open shipments (REQUESTED/MATCHED/ASSIGNED/IN_TRANSIT) heading to a city.

    Returns UpcomingShipment objects with pickup_date, volume_m3, status and the
    assigned offer/carrier when one exists. from_date defaults to the demo date.

    Args:
        destination: Destination city, e.g. 'Hamburg'.
        from_date: Optional earliest pickup date (ISO YYYY-MM-DD).
    """
    log.info("get_upcoming_shipments(%s, %s)", destination, from_date)
    try:
        shipments = repo.upcoming_shipments(destination, from_date)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(_db_error("get_upcoming_shipments", exc)) from exc
    return [shipment.model_dump(mode="json") for shipment in shipments]


@mcp.tool()
def get_carrier(carrier_id: str) -> dict:
    """Fetch one carrier with its active offer count.

    Args:
        carrier_id: Carrier id such as 'C-1'.
    """
    log.info("get_carrier(%s)", carrier_id)
    try:
        carrier = repo.get_carrier(carrier_id)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(_db_error("get_carrier", exc)) from exc
    if carrier is None:
        return {"error": f"unknown carrier: {carrier_id}"}
    return carrier.model_dump(mode="json")


@mcp.tool()
def list_capacity_gaps() -> list[dict]:
    """Routes where open shipment demand exceeds free active capacity.

    Returns CapacityGap objects with origin, destination, demand_m3,
    free_supply_m3, shortfall_m3, affected shipment IDs and reason_code
    (NO_ACTIVE_OFFER or INSUFFICIENT_CAPACITY). Empty list means no gaps.
    """
    log.info("list_capacity_gaps()")
    try:
        gaps = repo.list_capacity_gaps()
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(_db_error("list_capacity_gaps", exc)) from exc
    return [gap.model_dump(mode="json") for gap in gaps]


@mcp.tool()
def list_expiring_offers(days: int = 3) -> list[dict]:
    """Active offers with free capacity that expire within the next N days.

    Days are counted from the fixed demo date, not the wall clock. Returns
    ExpiringOffer objects including days_remaining and free_m3.

    Args:
        days: Look-ahead window in days, clamped to 0..90. Default 3.
    """
    log.info("list_expiring_offers(%s)", days)
    try:
        offers = repo.list_expiring_offers(days)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(_db_error("list_expiring_offers", exc)) from exc
    return [offer.model_dump(mode="json") for offer in offers]


@mcp.tool()
def list_inactive_carriers() -> list[dict]:
    """Carriers that are INACTIVE or have no ACTIVE capacity offers.

    Returns CarrierSummary objects with status, active_offers_count and reason
    (INACTIVE_CARRIER or NO_ACTIVE_OFFERS).
    """
    log.info("list_inactive_carriers()")
    try:
        carriers = repo.list_inactive_carriers()
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(_db_error("list_inactive_carriers", exc)) from exc
    return [carrier.model_dump(mode="json") for carrier in carriers]


@mcp.tool()
def list_carrier_pipeline(campaign_id: str | None = None) -> list[dict]:
    """Partner Scout leads ranked by score, optionally filtered by campaign.

    Returns PipelineLead objects with status, last_reply_intent, next_action,
    score and commercial terms.

    Args:
        campaign_id: Optional campaign filter, e.g. 'CMP-1'.
    """
    log.info("list_carrier_pipeline(%s)", campaign_id)
    try:
        leads = repo.list_carrier_pipeline(campaign_id)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(_db_error("list_carrier_pipeline", exc)) from exc
    return [lead.model_dump(mode="json") for lead in leads]


@mcp.tool()
def list_pending_actions() -> list[dict]:
    """Everything that needs the owner's attention, computed deterministically.

    Returns PendingAction objects: UNMATCHED_SHIPMENT (no compatible offer with
    enough free capacity), OUTREACH_APPROVAL (lead awaiting approval),
    PARTNER_REPLY (INTERESTED or COUNTEROFFER reply needing a decision) and
    OFFER_EXPIRING (expires within 3 days of the demo date).
    """
    log.info("list_pending_actions()")
    try:
        actions = repo.list_pending_actions()
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(_db_error("list_pending_actions", exc)) from exc
    return [action.model_dump(mode="json") for action in actions]


@mcp.tool()
def get_lead(lead_id: str) -> dict:
    """Fetch one Partner Scout lead with its routes and conversation history.

    Args:
        lead_id: Lead id such as 'L-2'.
    """
    log.info("get_lead(%s)", lead_id)
    try:
        lead = repo.get_lead(lead_id)
    except ValueError as exc:
        raise ValueError(str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(_db_error("get_lead", exc)) from exc
    if lead is None:
        return {"error": f"unknown lead: {lead_id}"}
    return lead.model_dump(mode="json")


@mcp.resource("myparcel://schema")
def schema() -> str:
    """MyParcelOps entity map for the Owner Agent."""
    return """MyParcelOps — read-only operational snapshot (synthetic data).

Demo date: 2026-11-20 (fixed; use it instead of the current date).

Entities and tools:
- OfferCapacity: get_available_capacity(destination, from_date?, to_date?)
  Active offers heading to the city, with free_m3 already computed. Sorted by rate.
- UpcomingShipment: get_upcoming_shipments(destination, from_date?)
  Open shipments to the city with pickup_date, volume_m3, status and assignment.
- Carrier: get_carrier(carrier_id); list_inactive_carriers()
  Carriers with INACTIVE status or no ACTIVE offers.
- CapacityGap: list_capacity_gaps()
  Routes where open demand exceeds free supply; includes shortfall_m3,
  shipment_ids and reason_code (NO_ACTIVE_OFFER / INSUFFICIENT_CAPACITY).
- ExpiringOffer: list_expiring_offers(days=3)
  Offers with free capacity expiring within N days of the demo date.
- PipelineLead: list_carrier_pipeline(campaign_id?); get_lead(lead_id)
  Partner Scout pipeline with reply intents and conversations.
- PendingAction: list_pending_actions()
  UNMATCHED_SHIPMENT, OUTREACH_APPROVAL, PARTNER_REPLY, OFFER_EXPIRING.

Rules for the assistant:
- Use ONLY tool results for numbers and IDs. Never calculate new totals yourself.
- Cite entity IDs (S-…, O-…, C-…, L-…) in answers.
- This server is read-only; it cannot approve outreach, assign offers or change status.
- If a tool returns an empty list, say so plainly instead of inventing data.
"""


if __name__ == "__main__":
    log.info("myparcel MCP server starting (pid=%s)", os.getpid())
    try:
        mcp.run()
    except Exception:
        log.exception("server crashed")
        sys.exit(1)
