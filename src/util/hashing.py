"""
src/util/hashing.py

Utilities for deterministic hashing and canonical JSON serialization.

Used for:
- Idempotency keys
- Raw payload deduplication
- Stable interval keys
"""

from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(obj: Any) -> str:
    """
    Convert object to stable JSON string.

    Ensures:
    - Sorted keys
    - No whitespace differences
    - Deterministic output for hashing
    """
    return json.dumps(
        obj,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def sha256_hex(value: str) -> str:
    """
    Return SHA256 hex digest of a string.
    """
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_payload(obj: Any) -> str:
    """
    Hash a JSON-serializable object deterministically.
    """
    return sha256_hex(canonical_json(obj))


def make_idempotency_key(*parts: Any) -> str:
    """
    Create a stable idempotency key from arbitrary values.

    Example:
        make_idempotency_key(actor_id, zone_id, enter_ts)
    """
    joined = "|".join(str(p) for p in parts)
    return sha256_hex(joined)