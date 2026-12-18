"""MyParcel backend package."""

from __future__ import annotations

import sys
from pathlib import Path

__version__ = "0.1.0"

# ``partner_scout`` is a sibling package in the project root so its rules can be tested
# without starting FastAPI. The backend runs from ``backend/``, so add the root once.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
