"""Manual smoke check of the three Owner Agent scenarios against MyParcelOps.

Run from the project root (MYPARCEL_SQL_CONN configured in .env):

    .\\backend\\.venv\\Scripts\\python.exe -m mcp_server.smoke_check
"""

from __future__ import annotations

import json

from mcp_server import repository as repo


def main() -> int:
    print("Scenario 1: free capacity to Hamburg")
    print(
        json.dumps(
            {
                "offers": [
                    offer.model_dump(mode="json")
                    for offer in repo.available_capacity("Hamburg")
                ],
                "shipments": [
                    shipment.model_dump(mode="json")
                    for shipment in repo.upcoming_shipments("Hamburg")
                ],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    print("\nScenario 2: capacity supplier problems")
    print(
        json.dumps(
            {
                "gaps": [
                    gap.model_dump(mode="json") for gap in repo.list_capacity_gaps()
                ],
                "expiring_offers": [
                    offer.model_dump(mode="json")
                    for offer in repo.list_expiring_offers(3)
                ],
                "inactive_carriers": [
                    carrier.model_dump(mode="json")
                    for carrier in repo.list_inactive_carriers()
                ],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    print("\nScenario 3: today's decision queue")
    print(
        json.dumps(
            {
                "pipeline": [
                    lead.model_dump(mode="json")
                    for lead in repo.list_carrier_pipeline()
                ],
                "pending_actions": [
                    action.model_dump(mode="json")
                    for action in repo.list_pending_actions()
                ],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
