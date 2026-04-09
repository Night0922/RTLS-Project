"""
src/models/types.py

Core domain types for the RTLS pipeline:
- RawPosition: canonical raw ping emitted by adapters
- Zone: facility polygon zone definition

These types are intentionally minimal and provider-agnostic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import datetime as dt

from src.util.hashing import hash_payload
from src.util.time import iso_utc, to_utc


@dataclass(frozen=True)
class RawPosition:
    """
    Canonical raw position ping (output of adapters).

    Notes:
    - ts should be timezone-aware UTC (we normalize defensively anyway)
    - payload_hash is used for dedupe / idempotency when vendor event_id is missing
    """

    actor_id: str
    x: float
    y: float
    floor_id: str
    accuracy_m: float
    ts: dt.datetime

    source_provider: str
    source_event_id: Optional[str]
    source_payload: Dict[str, Any]

    @property
    def ts_utc(self) -> dt.datetime:
        return to_utc(self.ts)

    @property
    def ts_utc_iso(self) -> str:
        return iso_utc(self.ts)

    @property
    def payload_hash(self) -> str:
        """
        Deterministic hash for dedupe/idempotency.

        We include canonical fields + original payload to be robust
        to vendor quirks / partial field differences.
        """
        base = {
            "actor_id": self.actor_id,
            "x": float(self.x),
            "y": float(self.y),
            "floor_id": self.floor_id,
            "accuracy_m": float(self.accuracy_m),
            "ts": self.ts_utc_iso,
            "source_provider": self.source_provider,
            "source_event_id": self.source_event_id,
            "source_payload": self.source_payload,
        }
        return hash_payload(base)


@dataclass(frozen=True)
class Zone:
    """
    Zone definition on a floor.

    polygon:
      list of (x,y) points in local meters (same coordinate system as positions)
    """

    zone_id: str
    floor_id: str
    name: str
    type: str
    polygon: List[Tuple[float, float]]