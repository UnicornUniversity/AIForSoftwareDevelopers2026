"""Read-only repository over the MyParcelOps SQL Server snapshot.

Rules of the house:
- Parameterised queries only (``?`` placeholders).
- Read-only connection on top of the read-only SQL login.
- All numeric aggregates are computed in SQL views; Python only maps rows to
  Pydantic models.
- Never write to the database.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pyodbc

from .models import (
    CapacityGap,
    CarrierSummary,
    ExpiringOffer,
    LeadConversation,
    LeadDetail,
    OfferCapacity,
    PendingAction,
    PipelineLead,
    RouteOption,
    UpcomingShipment,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]

try:  # python-dotenv is an optional convenience dependency.
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:  # pragma: no cover
    pass

DEFAULT_WINDOW_DAYS = 14


def connection_string() -> str:
    value = os.getenv("MYPARCEL_SQL_CONN", "").strip()
    if not value:
        raise RuntimeError(
            "MYPARCEL_SQL_CONN is not set. Copy the connection string from "
            "db/sqlserver/README.md into the gitignored .env file."
        )
    return value


@contextmanager
def connect() -> Iterator[Any]:
    connection = pyodbc.connect(connection_string(), readonly=True, timeout=10)
    try:
        yield connection
    finally:
        connection.close()


def _parse_date(value: str | date | None, name: str) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO date (YYYY-MM-DD).") from exc


def _read_demo_date(cx: Any) -> date:
    row = cx.execute(
        "SELECT CAST(value AS DATE) FROM ops.settings WHERE [key] = N'demo_date'"
    ).fetchone()
    if row is None or row[0] is None:
        raise RuntimeError("ops.settings.demo_date is missing.")
    return row[0]


def demo_date() -> date:
    with connect() as cx:
        return _read_demo_date(cx)


def available_capacity(
    destination: str,
    from_date: str | date | None = None,
    to_date: str | date | None = None,
) -> list[OfferCapacity]:
    if not destination or not destination.strip():
        raise ValueError("destination must not be empty.")
    start = _parse_date(from_date, "from_date")
    end = _parse_date(to_date, "to_date")
    with connect() as cx:
        resolved_start = start or _read_demo_date(cx)
        resolved_end = end or (resolved_start + timedelta(days=DEFAULT_WINDOW_DAYS))
        if resolved_end < resolved_start:
            raise ValueError("to_date must not be before from_date.")
        rows = cx.execute(
            """
            SELECT offer_id, carrier_id, carrier_name, carrier_status, origin, destination,
                   available_from, available_to, capacity_m3, rate_eur_per_m3,
                   lead_time_days, groupage, offer_status, committed_m3, free_m3
            FROM ops.v_offer_free_capacity
            WHERE carrier_status = 'ACTIVE'
              AND free_m3 > 0
              AND UPPER(LTRIM(RTRIM(destination))) = UPPER(LTRIM(RTRIM(?)))
              AND available_from <= ?
              AND available_to >= ?
            ORDER BY CASE WHEN rate_eur_per_m3 IS NULL THEN 1 ELSE 0 END,
                     rate_eur_per_m3 ASC, lead_time_days ASC, offer_id ASC
            """,
            destination.strip(),
            resolved_end,
            resolved_start,
        ).fetchall()
    return [
        OfferCapacity(
            offer_id=row.offer_id,
            carrier_id=row.carrier_id,
            carrier_name=row.carrier_name,
            carrier_status=row.carrier_status,
            origin=row.origin,
            destination=row.destination,
            available_from=row.available_from,
            available_to=row.available_to,
            capacity_m3=float(row.capacity_m3),
            committed_m3=float(row.committed_m3),
            free_m3=float(row.free_m3),
            rate_eur_per_m3=(
                None if row.rate_eur_per_m3 is None else float(row.rate_eur_per_m3)
            ),
            lead_time_days=int(row.lead_time_days),
            groupage=bool(row.groupage),
            offer_status=row.offer_status,
        )
        for row in rows
    ]


def upcoming_shipments(
    destination: str,
    from_date: str | date | None = None,
) -> list[UpcomingShipment]:
    if not destination or not destination.strip():
        raise ValueError("destination must not be empty.")
    start = _parse_date(from_date, "from_date")
    with connect() as cx:
        resolved_start = start or _read_demo_date(cx)
        rows = cx.execute(
            """
            SELECT s.id AS shipment_id, s.reference, s.origin, s.destination,
                   s.pickup_date, s.volume_m3, s.status,
                   a.offer_id AS assigned_offer_id,
                   o.carrier_id AS assigned_carrier_id,
                   c.name AS assigned_carrier_name
            FROM ops.shipments s
            LEFT JOIN ops.assignments a
                ON a.shipment_id = s.id AND a.status = 'ACTIVE'
            LEFT JOIN ops.capacity_offers o ON o.id = a.offer_id
            LEFT JOIN ops.carriers c ON c.id = o.carrier_id
            WHERE UPPER(LTRIM(RTRIM(s.destination))) = UPPER(LTRIM(RTRIM(?)))
              AND s.pickup_date >= ?
              AND s.status IN ('REQUESTED', 'MATCHED', 'ASSIGNED', 'IN_TRANSIT')
            ORDER BY s.pickup_date ASC, s.id ASC
            """,
            destination.strip(),
            resolved_start,
        ).fetchall()
    return [
        UpcomingShipment(
            shipment_id=row.shipment_id,
            reference=row.reference,
            origin=row.origin,
            destination=row.destination,
            pickup_date=row.pickup_date,
            volume_m3=float(row.volume_m3),
            status=row.status,
            assigned_offer_id=row.assigned_offer_id,
            assigned_carrier_id=row.assigned_carrier_id,
            assigned_carrier_name=row.assigned_carrier_name,
        )
        for row in rows
    ]


def _carrier_from_row(row: Any, reason: str | None = None) -> CarrierSummary:
    return CarrierSummary(
        carrier_id=row.carrier_id,
        name=row.name,
        city=row.city,
        country=row.country,
        contact_email=row.contact_email,
        status=row.status,
        active_offers_count=int(row.active_offers_count),
        reason=reason,
    )


def get_carrier(carrier_id: str) -> CarrierSummary | None:
    if not carrier_id or not carrier_id.strip():
        raise ValueError("carrier_id must not be empty.")
    with connect() as cx:
        row = cx.execute(
            """
            SELECT c.id AS carrier_id, c.name, c.city, c.country, c.contact_email,
                   c.status,
                   (SELECT COUNT(*) FROM ops.capacity_offers o
                    WHERE o.carrier_id = c.id AND o.status = 'ACTIVE') AS active_offers_count
            FROM ops.carriers c
            WHERE UPPER(c.id) = UPPER(?)
            """,
            carrier_id.strip(),
        ).fetchone()
    if row is None:
        return None
    return _carrier_from_row(row)


def list_inactive_carriers() -> list[CarrierSummary]:
    with connect() as cx:
        rows = cx.execute(
            """
            SELECT c.id AS carrier_id, c.name, c.city, c.country, c.contact_email,
                   c.status,
                   (SELECT COUNT(*) FROM ops.capacity_offers o
                    WHERE o.carrier_id = c.id AND o.status = 'ACTIVE') AS active_offers_count
            FROM ops.carriers c
            WHERE c.status <> 'ACTIVE'
               OR NOT EXISTS (
                   SELECT 1 FROM ops.capacity_offers o
                   WHERE o.carrier_id = c.id AND o.status = 'ACTIVE'
               )
            ORDER BY c.id ASC
            """
        ).fetchall()
    result: list[CarrierSummary] = []
    for row in rows:
        reason = (
            "INACTIVE_CARRIER" if row.status != "ACTIVE" else "NO_ACTIVE_OFFERS"
        )
        result.append(_carrier_from_row(row, reason=reason))
    return result


def list_capacity_gaps() -> list[CapacityGap]:
    with connect() as cx:
        rows = cx.execute(
            """
            SELECT origin, destination, demand_m3, free_supply_m3, shortfall_m3,
                   open_shipments, shipment_ids, reason_code
            FROM ops.v_capacity_gaps
            ORDER BY shortfall_m3 DESC, origin ASC, destination ASC
            """
        ).fetchall()
    gaps: list[CapacityGap] = []
    for row in rows:
        ids = [
            part.strip()
            for part in str(row.shipment_ids or "").split(",")
            if part.strip()
        ]
        gaps.append(
            CapacityGap(
                origin=row.origin,
                destination=row.destination,
                demand_m3=float(row.demand_m3),
                free_supply_m3=float(row.free_supply_m3),
                shortfall_m3=float(row.shortfall_m3),
                open_shipments=int(row.open_shipments),
                shipment_ids=ids,
                reason_code=row.reason_code,
            )
        )
    return gaps


def list_expiring_offers(days: int = 3) -> list[ExpiringOffer]:
    window = max(0, min(int(days), 90))
    with connect() as cx:
        rows = cx.execute(
            """
            WITH st AS (
                SELECT CAST(value AS DATE) AS demo_date
                FROM ops.settings
                WHERE [key] = N'demo_date'
            )
            SELECT v.offer_id, v.carrier_id, v.carrier_name, v.origin, v.destination,
                   v.available_to,
                   DATEDIFF(day, st.demo_date, v.available_to) AS days_remaining,
                   v.capacity_m3, v.committed_m3, v.free_m3, v.rate_eur_per_m3,
                   v.lead_time_days
            FROM ops.v_offer_free_capacity v
            CROSS JOIN st
            WHERE v.carrier_status = 'ACTIVE'
              AND v.free_m3 > 0
              AND v.available_to >= st.demo_date
              AND v.available_to <= DATEADD(day, ?, st.demo_date)
            ORDER BY v.available_to ASC, v.offer_id ASC
            """,
            window,
        ).fetchall()
    return [
        ExpiringOffer(
            offer_id=row.offer_id,
            carrier_id=row.carrier_id,
            carrier_name=row.carrier_name,
            origin=row.origin,
            destination=row.destination,
            available_to=row.available_to,
            days_remaining=int(row.days_remaining),
            capacity_m3=float(row.capacity_m3),
            committed_m3=float(row.committed_m3),
            free_m3=float(row.free_m3),
            rate_eur_per_m3=(
                None if row.rate_eur_per_m3 is None else float(row.rate_eur_per_m3)
            ),
            lead_time_days=int(row.lead_time_days),
        )
        for row in rows
    ]


def list_carrier_pipeline(campaign_id: str | None = None) -> list[PipelineLead]:
    campaign_filter = campaign_id.strip() if campaign_id and campaign_id.strip() else None
    with connect() as cx:
        rows = cx.execute(
            """
            SELECT id AS lead_id, campaign_id, carrier_name, city, status, score,
                   last_reply_intent, next_action, rate_eur_per_m3, capacity_m3,
                   created_at
            FROM ops.partner_leads
            WHERE (? IS NULL OR UPPER(campaign_id) = UPPER(?))
            ORDER BY score DESC, id ASC
            """,
            campaign_filter,
            campaign_filter,
        ).fetchall()
    return [
        PipelineLead(
            lead_id=row.lead_id,
            campaign_id=row.campaign_id,
            carrier_name=row.carrier_name,
            city=row.city,
            status=row.status,
            score=float(row.score),
            last_reply_intent=row.last_reply_intent,
            next_action=row.next_action,
            rate_eur_per_m3=(
                None if row.rate_eur_per_m3 is None else float(row.rate_eur_per_m3)
            ),
            capacity_m3=None if row.capacity_m3 is None else float(row.capacity_m3),
            created_at=row.created_at,
        )
        for row in rows
    ]


def list_pending_actions() -> list[PendingAction]:
    with connect() as cx:
        rows = cx.execute(
            """
            SELECT action_type, entity_id, title, reason_code, detail, due_date
            FROM ops.v_pending_actions
            ORDER BY
                CASE action_type
                    WHEN 'UNMATCHED_SHIPMENT' THEN 1
                    WHEN 'OUTREACH_APPROVAL' THEN 2
                    WHEN 'PARTNER_REPLY' THEN 3
                    ELSE 4
                END,
                due_date ASC,
                entity_id ASC
            """
        ).fetchall()
    return [
        PendingAction(
            action_type=row.action_type,
            entity_id=row.entity_id,
            title=row.title,
            reason_code=row.reason_code,
            detail=row.detail,
            due_date=row.due_date,
        )
        for row in rows
    ]


def get_lead(lead_id: str) -> LeadDetail | None:
    if not lead_id or not lead_id.strip():
        raise ValueError("lead_id must not be empty.")
    with connect() as cx:
        row = cx.execute(
            """
            SELECT id AS lead_id, campaign_id, carrier_name, domain, city,
                   contact_email, routes_json, groupage, capacity_m3,
                   lead_time_days, rate_eur_per_m3, score, status, next_action,
                   last_reply_intent, last_contacted_at, created_at
            FROM ops.partner_leads
            WHERE UPPER(id) = UPPER(?)
            """,
            lead_id.strip(),
        ).fetchone()
        if row is None:
            return None
        conversations = cx.execute(
            """
            SELECT id AS conversation_id, direction, subject, body,
                   classification, simulated, created_at
            FROM ops.partner_conversations
            WHERE lead_id = ?
            ORDER BY created_at ASC, id ASC
            """,
            row.lead_id,
        ).fetchall()

    try:
        raw_routes = json.loads(row.routes_json or "[]")
    except json.JSONDecodeError:
        raw_routes = []
    routes = [
        RouteOption(
            origin=str(item.get("origin", "")),
            destination=str(item.get("destination", "")),
        )
        for item in raw_routes
        if isinstance(item, dict)
    ]
    return LeadDetail(
        lead_id=row.lead_id,
        campaign_id=row.campaign_id,
        carrier_name=row.carrier_name,
        domain=row.domain,
        city=row.city,
        contact_email=row.contact_email,
        routes=routes,
        groupage=bool(row.groupage),
        capacity_m3=None if row.capacity_m3 is None else float(row.capacity_m3),
        lead_time_days=None if row.lead_time_days is None else int(row.lead_time_days),
        rate_eur_per_m3=(
            None if row.rate_eur_per_m3 is None else float(row.rate_eur_per_m3)
        ),
        score=float(row.score),
        status=row.status,
        next_action=row.next_action,
        last_reply_intent=row.last_reply_intent,
        last_contacted_at=row.last_contacted_at,
        created_at=row.created_at,
        conversations=[
            LeadConversation(
                conversation_id=item.conversation_id,
                direction=item.direction,
                subject=item.subject,
                body=item.body,
                classification=item.classification,
                simulated=bool(item.simulated),
                created_at=item.created_at,
            )
            for item in conversations
        ],
    )
