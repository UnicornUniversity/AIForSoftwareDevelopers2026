"""Three demo scenarios for the Owner Agent over MyParcelOps."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    key: str
    title: str
    question: str
    expected_ids: tuple[str, ...]
    expected_tools: tuple[str, ...]


SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        key="capacity-hamburg",
        title="Free capacity to Hamburg",
        question="What is the free capacity situation for the next shipments to Hamburg?",
        expected_ids=(
            "O-2005",
            "O-2006",
            "O-2007",
            "O-2008",
            "S-1009",
            "S-1010",
            "S-1011",
            "S-1012",
        ),
        expected_tools=("get_available_capacity", "get_upcoming_shipments"),
    ),
    Scenario(
        key="supplier-problems",
        title="Capacity supplier problems",
        question="Do we have any problems with our capacity suppliers right now?",
        expected_ids=("S-1007", "S-1012", "O-2012", "C-6"),
        expected_tools=(
            "list_capacity_gaps",
            "list_expiring_offers",
            "list_inactive_carriers",
        ),
    ),
    Scenario(
        key="decision-queue",
        title="Today's decision queue",
        question="Who is ready to work with us and what do I need to decide today?",
        expected_ids=("L-2", "L-3", "L-5", "O-2012", "S-1007"),
        expected_tools=("list_pending_actions", "list_carrier_pipeline"),
    ),
)
