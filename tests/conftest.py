import os
import pytest
import psycopg

from src.db import db_connect, db_init

TRUNCATE_SQL = """
TRUNCATE TABLE
  asset_visits,
  assets,
  zone_events,
  zones,
  positions,
  positions_raw
RESTART IDENTITY;
"""

def _can_connect() -> bool:
    try:
        conn = db_connect()
        conn.close()
        return True
    except Exception:
        return False


@pytest.fixture(scope="session")
def pg_available():
    if not _can_connect():
        pytest.skip("Postgres not available. Set DB_* env vars and ensure postgres is running.")
    return True


@pytest.fixture()
def conn(pg_available):
    conn = db_connect()
    db_init(conn)  # make sure schema exists
    yield conn
    conn.close()


@pytest.fixture(autouse=True)
def clean_db(conn):
    # Clean tables for each test
    with conn.cursor() as cur:
        cur.execute(TRUNCATE_SQL)
    conn.commit()
    yield