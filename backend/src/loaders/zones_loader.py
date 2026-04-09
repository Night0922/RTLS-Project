"""
src/loaders/zones_loader.py

Loads zones.json into the zones table (PostgreSQL).

Input format (zones.json):
[
  {
    "zone_id": "...",
    "floor_id": "...",
    "name": "...",
    "type": "...",
    "polygon": [[x,y], [x,y], ...]
  },
  ...
]

Stores polygon_json as JSONB array of [x,y] points.
Idempotent: INSERT ... ON CONFLICT (zone_id) DO UPDATE.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Tuple

from psycopg import Connection

from src.util.hashing import canonical_json


def load_zones(conn: Connection, zones_path: str) -> int:
    with open(zones_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list):
        raise ValueError("zones.json must be a JSON array")

    count = 0

    with conn.cursor() as cur:
        for z in data:
            zone_id = str(z["zone_id"])
            floor_id = str(z["floor_id"])
            name = str(z["name"])
            ztype = str(z["type"])

            polygon = z.get("polygon")
            if not isinstance(polygon, list) or len(polygon) < 3:
                raise ValueError(f"Zone {zone_id} polygon must be an array with 3+ points")

            # Normalize to list of [float, float]
            polygon_norm: List[List[float]] = []
            for pt in polygon:
                if not isinstance(pt, list) or len(pt) != 2:
                    raise ValueError(f"Zone {zone_id} polygon point invalid: {pt}")
                polygon_norm.append([float(pt[0]), float(pt[1])])

            poly_json = canonical_json(polygon_norm)

            cur.execute(
                """
                INSERT INTO zones (zone_id, floor_id, name, type, polygon_json)
                VALUES (%s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (zone_id) DO UPDATE
                  SET floor_id = EXCLUDED.floor_id,
                      name = EXCLUDED.name,
                      type = EXCLUDED.type,
                      polygon_json = EXCLUDED.polygon_json
                """,
                (zone_id, floor_id, name, ztype, poly_json),
            )
            count += 1

    conn.commit()
    return count