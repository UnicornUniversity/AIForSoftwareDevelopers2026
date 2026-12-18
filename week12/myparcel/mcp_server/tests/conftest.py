from __future__ import annotations

import os

import pytest

try:
    import pyodbc
except ImportError:  # pragma: no cover - optional dependency in some environments
    pyodbc = None

LOCAL_CONN = (
    "Driver={ODBC Driver 18 for SQL Server};"
    "Server=localhost\\SQLEXPRESS;Database=MyParcelOps;"
    "Trusted_Connection=yes;TrustServerCertificate=yes"
)


def _works(connection: str) -> bool:
    if pyodbc is None:
        return False
    try:
        cx = pyodbc.connect(connection, timeout=3)
        cx.close()
        return True
    except Exception:  # noqa: BLE001 - probe only
        return False


@pytest.fixture(scope="session")
def sql_conn() -> str:
    if pyodbc is None:
        pytest.skip("pyodbc is not installed.")
    candidates = []
    env_conn = os.getenv("MYPARCEL_SQL_CONN", "").strip()
    if env_conn:
        candidates.append(env_conn)
    candidates.append(LOCAL_CONN)
    chosen = next((item for item in candidates if _works(item)), None)
    if chosen is None:
        pytest.skip("MyParcelOps SQL Server is not reachable; integration tests skipped.")
    previous = os.environ.get("MYPARCEL_SQL_CONN")
    os.environ["MYPARCEL_SQL_CONN"] = chosen
    try:
        yield chosen
    finally:
        if previous is None:
            os.environ.pop("MYPARCEL_SQL_CONN", None)
        else:
            os.environ["MYPARCEL_SQL_CONN"] = previous
