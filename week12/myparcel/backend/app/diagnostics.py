"""Read-only startup and readiness diagnostics.

The checks report booleans and counts only. They never read carrier page contents,
mailbox bodies or private-assistant documents.
"""

from __future__ import annotations

from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.config import Settings
from app.models import CapacityOffer, Carrier, Shipment


def collect(engine: Engine, settings: Settings) -> dict:
    checks: dict[str, dict] = {}

    try:
        with Session(engine) as session:
            checks["database"] = {
                "ok": True,
                "carriers": len(session.exec(select(Carrier.id)).all()),
                "offers": len(session.exec(select(CapacityOffer.id)).all()),
                "shipments": len(session.exec(select(Shipment.id)).all()),
            }
    except Exception:  # noqa: BLE001 - a broken database must not crash health
        checks["database"] = {"ok": False}

    fixtures = settings.fixtures_dir
    checks["fixtures"] = {"ok": fixtures.is_dir()}
    checks["seed_fixture"] = {"ok": (fixtures / "seed" / "seed.json").is_file()}
    checks["scout_corpus"] = {
        "ok": (fixtures / "partner-websites" / "corpus.json").is_file()
    }
    checks["mock_inbox"] = {
        "ok": (fixtures / "simulated-emails" / "inbox.json").is_file()
    }

    healthy = all(check["ok"] for check in checks.values())
    return {"ok": healthy, "status": "ok" if healthy else "degraded", "checks": checks}
