import json
import tempfile

from src.loaders.zones_loader import load_zones
from src.derivation.zones import derive_zone_events

def test_zone_enter_exit(conn):
    # 1) Load zones (one square zone on floor-1)
    zones = [
        {
            "zone_id": "zone-a",
            "floor_id": "floor-1",
            "name": "Test Zone",
            "type": "work",
            "polygon": [[0,0],[10,0],[10,10],[0,10]],
        }
    ]
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(zones, f)
        zones_path = f.name

    load_zones(conn, zones_path)

    # 2) Insert normalized positions directly (bypass normalization for this test)
    with conn.cursor() as cur:
        cur.execute(
            """
            INSERT INTO positions (actor_id, ts_utc, x, y, floor_id, accuracy_m, quality_flag, raw_payload_hash)
            VALUES
              ('tech-101', '2026-02-25T12:00:00Z', 5, 5, 'floor-1', 1.0, 'ok', 'h1'),
              ('tech-101', '2026-02-25T12:00:10Z', 50, 50, 'floor-1', 1.0, 'ok', 'h2')
            """
        )
    conn.commit()

    transitions = derive_zone_events(conn)
    assert transitions >= 1

    with conn.cursor() as cur:
        cur.execute("SELECT actor_id, zone_id, enter_ts_utc, exit_ts_utc, dwell_seconds FROM zone_events")
        events = cur.fetchall()

    assert len(events) == 1
    e = events[0]
    assert e["actor_id"] == "tech-101"
    assert e["zone_id"] == "zone-a"
    assert e["exit_ts_utc"] is not None
    assert e["dwell_seconds"] == 10