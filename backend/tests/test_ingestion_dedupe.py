import json
import tempfile
from src.ingestion.ingest import ingest_file

def test_ingest_dedupes_by_event_or_hash(conn):
    # Two identical rows (same event_id, same payload)
    rows = [
        {
            "tag_id": "tech-101",
            "x_m": 1.0,
            "y_m": 2.0,
            "floor_id": "floor-1",
            "accuracy_m": 1.0,
            "timestamp": "2026-02-25T12:00:00Z",
            "event_id": "evt-1",
        },
        {
            "tag_id": "tech-101",
            "x_m": 1.0,
            "y_m": 2.0,
            "floor_id": "floor-1",
            "accuracy_m": 1.0,
            "timestamp": "2026-02-25T12:00:00Z",
            "event_id": "evt-1",
        },
    ]

    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(rows, f)
        path = f.name

    inserted, deduped = ingest_file(conn, provider="navigine", input_path=path, max_retries=1)

    assert inserted == 1
    assert deduped == 1

    with conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) AS c FROM positions_raw")
        c = cur.fetchone()["c"]
    assert c == 1