"""
src/derivation/zones.py

Derive zone enter/exit events from normalized positions (PostgreSQL).

Logic:
- For each actor, walk positions ordered by ts.
- Determine the set of zones containing the point (same floor only).
- Maintain "current zone" state (single-zone model):
    - If inside multiple zones, pick the first by deterministic ordering (zone_id).
    - If inside none, current_zone = None.
- Emit:
    - enter when zone changes from None -> Z, or Z1 -> Z2
    - exit when zone changes from Z -> None, or Z1 -> Z2 (close Z1)
- dwell_seconds computed when exit is known.

Idempotency:
- zone_events has unique constraints:
    - (actor_id, zone_id, enter_ts_utc)
    - idempotency_key
- We use INSERT ... ON CONFLICT DO NOTHING for enter
- We use UPDATE to close an open interval (exit_ts_utc IS NULL) keyed by (actor_id, zone_id, enter_ts_utc)

Note:
- This is intentionally pragmatic: one active zone per actor at a time.
  If you want multi-zone membership, store events per zone in/out state.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from psycopg import Connection

from src.geo.geometry import point_in_zone
from src.normalization.policy import QUALITY_CONFIDENCE_MAP
from src.util.hashing import make_idempotency_key
from src.util.time import now_utc


@dataclass(frozen=True)
class ZoneDef:
    zone_id: str
    floor_id: str
    polygon: List[Tuple[float, float]]


def _load_zones(conn: Connection) -> Dict[str, List[ZoneDef]]:
    """
    Load zones grouped by floor_id.
    """
    by_floor: Dict[str, List[ZoneDef]] = {}

    with conn.cursor() as cur:
        cur.execute("SELECT zone_id, floor_id, polygon_json FROM zones ORDER BY zone_id ASC")
        for r in cur.fetchall():
            poly_raw = r["polygon_json"]
            # psycopg returns JSONB as Python objects by default in many setups,
            # but to be safe we handle string too.
            if isinstance(poly_raw, str):
                poly = json.loads(poly_raw)
            else:
                poly = poly_raw

            polygon = [(float(p[0]), float(p[1])) for p in poly]
            z = ZoneDef(zone_id=str(r["zone_id"]), floor_id=str(r["floor_id"]), polygon=polygon)
            by_floor.setdefault(z.floor_id, []).append(z)

    return by_floor


def _pick_zone_for_point(zones_on_floor: List[ZoneDef], x: float, y: float) -> Optional[str]:
    """
    Return the chosen zone_id for point (x,y) on a floor.
    Deterministic: lowest zone_id if multiple contain.
    """
    pt = (x, y)
    hits = []
    for z in zones_on_floor:
        if point_in_zone(pt, z.polygon):
            hits.append(z.zone_id)
    if not hits:
        return None
    hits.sort()
    return hits[0]


def derive_zone_events(conn: Connection) -> int:
    """
    Compute zone enter/exit events from positions.
    Returns count of transitions processed (roughly).
    """
    zones_by_floor = _load_zones(conn)
    created_at = now_utc()

    # Pull all positions ordered by actor, time
    with conn.cursor() as cur:
        cur.execute(
            """
            SELECT actor_id, ts_utc, x, y, floor_id, quality_flag
            FROM positions
            ORDER BY actor_id ASC, ts_utc ASC
            """
        )
        pos_rows = cur.fetchall()

    # Group by actor
    by_actor: Dict[str, List[dict]] = {}
    for r in pos_rows:
        by_actor.setdefault(r["actor_id"], []).append(r)

    transitions = 0

    with conn.cursor() as cur:
        for actor_id, rows in by_actor.items():
            current_zone: Optional[str] = None
            current_enter_ts = None
            current_conf_sum = 0.0
            current_conf_n = 0

            for r in rows:
                floor_id = str(r["floor_id"])
                zones_on_floor = zones_by_floor.get(floor_id, [])
                next_zone = _pick_zone_for_point(zones_on_floor, float(r["x"]), float(r["y"]))

                # confidence from quality flag (simple heuristic)
                q = str(r["quality_flag"])
                conf = float(QUALITY_CONFIDENCE_MAP.get(q, 0.5))

                if next_zone == current_zone:
                    # still in same zone or still none; accumulate confidence if in zone
                    if current_zone is not None:
                        current_conf_sum += conf
                        current_conf_n += 1
                    continue

                # zone changed -> we may need to close previous
                transitions += 1
                ts = r["ts_utc"]

                if current_zone is not None and current_enter_ts is not None:
                    # Close old interval
                    avg_conf = (current_conf_sum / current_conf_n) if current_conf_n else 0.8
                    dwell_seconds = int((ts - current_enter_ts).total_seconds())

                    cur.execute(
                        """
                        UPDATE zone_events
                        SET exit_ts_utc = %s,
                            dwell_seconds = %s,
                            confidence = %s,
                            updated_at_utc = %s
                        WHERE actor_id = %s
                          AND zone_id = %s
                          AND enter_ts_utc = %s
                          AND exit_ts_utc IS NULL
                        """,
                        (
                            ts,
                            dwell_seconds,
                            avg_conf,
                            created_at,
                            actor_id,
                            current_zone,
                            current_enter_ts,
                        ),
                    )

                # Open new interval if entering a zone
                if next_zone is not None:
                    enter_ts = ts
                    idem_key = make_idempotency_key("zone", actor_id, next_zone, enter_ts)

                    cur.execute(
                        """
                        INSERT INTO zone_events (
                          actor_id, zone_id,
                          enter_ts_utc, exit_ts_utc, dwell_seconds,
                          confidence, idempotency_key,
                          created_at_utc, updated_at_utc
                        )
                        VALUES (%s, %s, %s, NULL, NULL, %s, %s, %s, %s)
                        ON CONFLICT DO NOTHING
                        """,
                        (
                            actor_id,
                            next_zone,
                            enter_ts,
                            conf,  # initial confidence; will update on close
                            idem_key,
                            created_at,
                            created_at,
                        ),
                    )

                    # reset zone state
                    current_zone = next_zone
                    current_enter_ts = enter_ts
                    current_conf_sum = conf
                    current_conf_n = 1
                else:
                    # entering "none"
                    current_zone = None
                    current_enter_ts = None
                    current_conf_sum = 0.0
                    current_conf_n = 0

            # If actor ends inside a zone, we leave it open (exit_ts_utc NULL).
            # Optional: could close using inactivity timeout.

    conn.commit()
    return transitions