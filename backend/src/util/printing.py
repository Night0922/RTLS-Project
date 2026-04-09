"""
src/util/printing.py

Utility functions for debugging and inspecting database tables.
Works with PostgreSQL (psycopg, dict_row enabled).
"""

from __future__ import annotations

from psycopg import Connection


def show_table(conn: Connection, table: str, limit: int = 20) -> None:
    """
    Print rows from a table in a readable format.

    Example:
        show_table(conn, "positions_raw", 10)
    """

    with conn.cursor() as cur:
        cur.execute(f"SELECT * FROM {table} LIMIT %s", (limit,))
        rows = cur.fetchall()

    if not rows:
        print("(no rows)")
        return

    # Get column names
    columns = rows[0].keys()

    # Print header
    header = " | ".join(columns)
    print(header)
    print("-" * len(header))

    # Print rows
    for row in rows:
        print(" | ".join(str(row[col]) for col in columns))