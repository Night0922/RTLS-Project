from src.util.time import parse_iso8601, iso_utc
from src.util.hashing import canonical_json, hash_payload, make_idempotency_key

def test_parse_iso8601_z():
    d = parse_iso8601("2026-02-25T12:34:56Z")
    assert iso_utc(d) == "2026-02-25T12:34:56Z"

def test_parse_iso8601_offset():
    d = parse_iso8601("2026-02-25T04:34:56-08:00")
    assert iso_utc(d) == "2026-02-25T12:34:56Z"

def test_canonical_json_stable_key_order():
    a = {"b": 2, "a": 1}
    b = {"a": 1, "b": 2}
    assert canonical_json(a) == canonical_json(b)
    assert hash_payload(a) == hash_payload(b)

def test_idempotency_key_stable():
    k1 = make_idempotency_key("zone", "tech-101", "Z1", "2026-02-25T12:00:00Z")
    k2 = make_idempotency_key("zone", "tech-101", "Z1", "2026-02-25T12:00:00Z")
    assert k1 == k2