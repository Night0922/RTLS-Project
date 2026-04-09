"""
src/adapters/webhook.py

Adapter for vendor_webhook_positions.json

Expected input fields per row:
    device_id
    x
    y
    floor_id
    accuracy_m
    ts (ISO8601)
    id
"""

from __future__ import annotations

import json
from typing import IO, Iterator

from src.adapters.base import RTLSAdapter
from src.models.types import RawPosition
from src.util.time import parse_iso8601


class WebhookAdapter(RTLSAdapter):
    provider_name = "webhook"

    def parse_positions(self, file_obj: IO) -> Iterator[RawPosition]:
        """
        Parse Webhook-style JSON array into RawPosition objects.
        """
        data = json.load(file_obj)

        if not isinstance(data, list):
            raise ValueError("Webhook input must be a JSON array")

        for row in data:
            try:
                yield RawPosition(
                    actor_id=str(row["device_id"]),
                    x=float(row["x"]),
                    y=float(row["y"]),
                    floor_id=str(row["floor_id"]),
                    accuracy_m=float(row["accuracy_m"]),
                    ts=parse_iso8601(str(row["ts"])),
                    source_provider=self.provider_name,
                    source_event_id=str(row.get("id")) if row.get("id") else None,
                    source_payload=row,
                )
            except KeyError as e:
                raise ValueError(f"Missing required Webhook field: {e}") from e