"""
src/db.py (PostgreSQL)

PostgreSQL connection + schema initialization for the RTLS take-home.

Dependencies:
  pip install psycopg[binary]

Environment variables (optional):
  DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD

"""


from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

import psycopg
from psycopg import Connection
from psycopg.rows import dict_row
from dotenv import load_dotenv

load_dotenv()

def db_connect() -> Connection:
    """
    Create a PostgreSQL connection using env vars with sensible defaults.
    Returns rows as dicts (dict_row) to make code cleaner.
    """
    return psycopg.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME", "rtls_db"),
        user=os.getenv("DB_USER", "rtls_user"),
        password=os.getenv("DB_PASSWORD", "rtls_pass"),
        row_factory=dict_row,
    )


def db_init(conn: Connection, schema_path: Optional[str] = None) -> None:
    """
    Initialize DB schema from src/schema.sql (idempotent).

    Note: psycopg uses autocommit=False by default; we commit on success.
    """
    if schema_path is None:
        # src/schema.sql next to this file
        schema_path = str(Path(__file__).with_name("schema.sql"))

    schema_sql = Path(schema_path).read_text(encoding="utf-8")

    with conn.cursor() as cur:
        cur.execute(schema_sql)
    conn.commit()