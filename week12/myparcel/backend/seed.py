"""Seed or reset the MyParcel demo database.

Usage (from backend/):
    python seed.py            # seed only when empty
    python seed.py --reset    # drop, recreate and reseed
"""

from __future__ import annotations

import argparse

from sqlmodel import Session

from app.config import Settings
from app.db import init_db, make_engine
from app.services.seed_service import reset_and_seed, seed_if_empty


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed the MyParcel demo database")
    parser.add_argument(
        "--reset", action="store_true", help="drop and recreate demo tables first"
    )
    args = parser.parse_args()

    settings = Settings.from_env()
    if not settings.is_development:
        print("Refusing to seed outside APP_ENV=development.")
        return 2

    engine = make_engine(settings.database_url)
    init_db(engine)
    with Session(engine) as session:
        result = (
            reset_and_seed(session, settings)
            if args.reset
            else seed_if_empty(session, settings)
        )
    print(f"Demo date: {settings.demo_date.isoformat()}")
    print("Counts:", result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
