"""
src/normalization/normalize.py

Normalize positions_raw -> positions (PostgreSQL).

Implements:
- Low accuracy flagging (accuracy > threshold)
- Jitter smoothing (ignore tiny moves in short time; hold last position)
- Floor jump detection (implausible floor change that reverts quickly)

Idempotency:
- Inserts into positions with ON CONFLICT DO NOTHING on (actor_id, ts_utc, raw_payload_hash)

Assumptions:
- We do NOT drop low-accuracy points; we flag them. (Easier to audit.)
- When a floor jump is detected as ambiguous, we hold the previous floor_id.
"""

from __future__ import annotations

import datetime as dt
import math
from typing import Any, Dict, List, Tuple

from psycopg import Connection

from src.normalization.policy import (
    NormalizationConfig,
    QUALITY_OK,
    QUALITY_SMOOTHED,
    QUALITY_LOW_ACCURACY,
    QUALITY_FLOOR_AMBIGUOUS,
)
from src.util.time import now_utc


def _dist(x1: float, y1: float, x2: float, y2: float) -> float:
    return math.hypot(x2 - x1, y2 - y1)


def normalize_positions(conn: Connection, cfg: NormalizationConfig) -> int:
    """
    Reads all positions_raw, normalizes per actor, writes to positions.
    Returns number of raw rows processed.
    """

    # Pull raw positions sorted by actor_id then time.
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT actor_id, ts_utc, x, y, floor_id, accuracy_m, source_payload_hash
            FROM positions_raw
            ORDER BY actor_id ASC, ts_utc ASC
            """
        )
        rows = cur.fetchall()

    # Group by actor in memory (fine for take-home dataset).
    by_actor: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        by_actor.setdefault(r["actor_id"], []).append(
            {
                "actor_id": r["actor_id"],
                "ts": r["ts_utc"],  # already timestamptz from PG
                "x": float(r["x"]),
                "y": float(r["y"]),
                "floor_id": str(r["floor_id"]),
                "accuracy_m": float(r["accuracy_m"]),
                "raw_hash": str(r["source_payload_hash"]),
            }
        )

    processed = 0
    created_at = now_utc()

    with conn.cursor() as cur:
        for actor_id, pts in by_actor.items():
            if not pts:
                continue

            processed += len(pts)

            # Detect ambiguous floor changes (revert quickly).
            # ambiguous[i] = True if point i switches floors from i-1 within floor_jump_time_s
            # and we see a revert to previous floor within revert_window.
            ambiguous = set()

            for i in range(1, len(pts)):
                prev_floor = pts[i - 1]["floor_id"]
                curr_floor = pts[i]["floor_id"]
                if curr_floor == prev_floor:
                    continue

                dt_s = (pts[i]["ts"] - pts[i - 1]["ts"]).total_seconds()
                if dt_s > cfg.floor_jump_time_s:
                    continue

                # Look ahead for revert
                limit = pts[i]["ts"] + dt.timedelta(seconds=cfg.floor_jump_revert_window_s)
                reverted = False
                for j in range(i + 1, len(pts)):
                    if pts[j]["ts"] > limit:
                        break
                    if pts[j]["floor_id"] == prev_floor:
                        reverted = True
                        break

                if reverted:
                    ambiguous.add(i)

            last: Dict[str, Any] | None = None

            for i, p in enumerate(pts):
                quality = QUALITY_OK

                x = p["x"]
                y = p["y"]
                floor_id = p["floor_id"]

                # 1) Low accuracy flag
                if p["accuracy_m"] > cfg.low_accuracy_threshold_m:
                    quality = QUALITY_LOW_ACCURACY

                # 2) Jitter smoothing
                if last is not None:
                    dt_s = (p["ts"] - last["ts"]).total_seconds()
                    d_m = _dist(last["x"], last["y"], x, y)

                    if dt_s <= cfg.jitter_time_s and d_m <= cfg.jitter_dist_m:
                        x, y = last["x"], last["y"]
                        if quality == QUALITY_OK:
                            quality = QUALITY_SMOOTHED

                # 3) Floor jump detection (ambiguous)
                if last is not None and i in ambiguous:
                    floor_id = last["floor_id"]
                    if quality == QUALITY_OK:
                        quality = QUALITY_FLOOR_AMBIGUOUS

                # Insert normalized position idempotently
                cur.execute(
                    """
                    INSERT INTO positions (
                      actor_id, ts_utc, x, y, floor_id, accuracy_m,
                      quality_flag, raw_payload_hash, created_at_utc
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (actor_id, ts_utc, raw_payload_hash) DO NOTHING
                    """,
                    (
                        actor_id,
                        p["ts"],
                        float(x),
                        float(y),
                        str(floor_id),
                        float(p["accuracy_m"]),
                        quality,
                        p["raw_hash"],
                        created_at,
                    ),
                )

                # Track last accepted position (policy choice: include low accuracy)
                last = {"ts": p["ts"], "x": x, "y": y, "floor_id": floor_id}

    conn.commit()
    return processed