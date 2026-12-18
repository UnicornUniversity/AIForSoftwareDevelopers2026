from __future__ import annotations

from pathlib import Path

import pytest
from partner_scout.schemas import CampaignCriteria, CampaignSpec, TargetRoute

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURES = PROJECT_ROOT / "fixtures"


@pytest.fixture()
def fixtures_root() -> Path:
    return FIXTURES


@pytest.fixture()
def corpus_dir(fixtures_root: Path) -> Path:
    return fixtures_root / "partner-websites"


@pytest.fixture()
def inbox_path(fixtures_root: Path) -> Path:
    return fixtures_root / "simulated-emails" / "inbox.json"


@pytest.fixture()
def sent_dir(tmp_path: Path) -> Path:
    return tmp_path / "mock-sent"


@pytest.fixture()
def campaign_spec() -> CampaignSpec:
    return CampaignSpec(
        target_routes=[
            TargetRoute(origin="Rotterdam", destination="Prague"),
            TargetRoute(origin="Amsterdam", destination="Brno"),
            TargetRoute(origin="Utrecht", destination="Prague"),
        ],
        criteria=CampaignCriteria(
            groupage_required=True, min_capacity_m3=40, max_lead_time_days=5
        ),
    )
