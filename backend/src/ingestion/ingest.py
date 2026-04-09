"""
src/ingestion/ingest.py

Batch ingestion into positions_raw.

Responsibilities:
- Use adapter to parse vendor payload into RawPosition
- Insert into positions_raw
- Dedupe via unique constraints:
    (source_provider, source_event_id) when event_id exists
    source_payload_hash always
- Basic retry on transient DB errors
- Out-of-order is accepted (downstream sorts by ts)

This file assumes PostgreSQL + psycopg (db_connect returns a psycopg Connection).
"""

from __future__ import annotations

import json
import time
from typing import Tuple

import psycopg
from psycopg import Connection

from src.adapters import get_adapter
from src.util.hashing import canonical_json


def ingest_file(
    conn: Connection,
    provider: str,
    input_path: str,
    max_retries: int = 3,
) -> Tuple[int, int]:
    """
    Ingest a vendor JSON file into positions_raw.

    Returns:
        (inserted_count, deduped_count)
    """
    adapter = get_adapter(provider)

    inserted = 0
    deduped = 0

    # Use a single cursor/transaction for the batch
    with conn.cursor() as cur, open(input_path, "r", encoding="utf-8") as f:
        for pos in adapter.parse_positions(f):
            payload_json_text = canonical_json(pos.source_payload)

            # We rely on unique constraints for dedupe.
            # Postgres can't have two ON CONFLICT targets in one insert, so we:
            #  1) Try ON CONFLICT on (provider,event_id) if event_id exists
            #  2) Else ON CONFLICT on payload_hash
            #
            # Note: both constraints exist, so either path is safe. If a row conflicts
            # on the "other" unique index, it will still raise a unique violation.
            # We catch and count it as dedupe.

            attempt = 0
            while True:
                try:
                    if pos.source_event_id:
                        cur.execute(
                            """
                            INSERT INTO positions_raw (
                              actor_id, ts_utc, x, y, floor_id, accuracy_m,
                              source_provider, source_event_id,
                              source_payload_json, source_payload_hash
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                            ON CONFLICT (source_provider, source_event_id) DO NOTHING
                            """,
                            (
                                pos.actor_id,
                                pos.ts_utc,
                                pos.x,
                                pos.y,
                                pos.floor_id,
                                pos.accuracy_m,
                                pos.source_provider,
                                pos.source_event_id,
                                payload_json_text,
                                pos.payload_hash,
                            ),
                        )
                        if cur.rowcount == 1:
                            inserted += 1
                        else:
                            deduped += 1
                    else:
                        cur.execute(
                            """
                            INSERT INTO positions_raw (
                              actor_id, ts_utc, x, y, floor_id, accuracy_m,
                              source_provider, source_event_id,
                              source_payload_json, source_payload_hash
                            )
                            VALUES (%s, %s, %s, %s, %s, %s, %s, NULL, %s::jsonb, %s)
                            ON CONFLICT (source_payload_hash) DO NOTHING
                            """,
                            (
                                pos.actor_id,
                                pos.ts_utc,
                                pos.x,
                                pos.y,
                                pos.floor_id,
                                pos.accuracy_m,
                                pos.source_provider,
                                payload_json_text,
                                pos.payload_hash,
                            ),
                        )
                        if cur.rowcount == 1:
                            inserted += 1
                        else:
                            deduped += 1

                    break  # success
                except psycopg.errors.UniqueViolation:
                    # Conflicted on the other unique constraint (e.g., payload hash)
                    conn.rollback()
                    deduped += 1
                    break
                except psycopg.OperationalError:
                    # Transient DB issue
                    conn.rollback()
                    attempt += 1
                    if attempt >= max_retries:
                        raise
                    time.sleep(0.2 * (2 ** (attempt - 1)))

    conn.commit()
    return inserted, deduped