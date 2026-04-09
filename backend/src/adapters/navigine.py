"""
src/adapters/navigine.py

Adapter for vendor_navigine_positions.json

Expected input fields per row:
    tag_id
    x_m
    y_m
    floor_id
    accuracy_m
    timestamp (ISO8601)
    event_id
"""

from __future__ import annotations

import json
from typing import IO, Iterator

from src.adapters.base import RTLSAdapter
from src.models.types import RawPosition
from src.util.time import parse_iso8601


class NavigineAdapter(RTLSAdapter):
    provider_name = "navigine"

    def parse_positions(self, file_obj: IO) -> Iterator[RawPosition]:
        """
        Parse Navigine-style JSON array into RawPosition objects.
        """

        data = json.load(file_obj)

        if not isinstance(data, list):
            raise ValueError("Navigine input must be a JSON array")

        if len(data):
            for row in data:
                try:
                    yield RawPosition(
                        actor_id=str(row["tag_id"]),
                        x=float(row["x_m"]),
                        y=float(row["y_m"]),
                        floor_id=str(row["floor_id"]),
                        accuracy_m=float(row["accuracy_m"]),
                        ts=parse_iso8601(str(row["timestamp"])),
                        source_provider=self.provider_name,
                        source_event_id=str(row.get("event_id")) if row.get("event_id") else None,
                        source_payload=row,
                    )
                except KeyError as e:
                    raise ValueError(f"Missing required Navigine field: {e}") from e