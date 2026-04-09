"""
src/adapters/base.py

RTLS Adapter interface.

Adapters convert vendor-specific position payloads
into canonical RawPosition objects.

This isolates vendor shape differences from the rest
of the ingestion pipeline.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import IO, Iterator

from src.models.types import RawPosition


class RTLSAdapter(ABC):
    """
    Abstract base class for RTLS providers.

    Each provider must implement:
        parse_positions(file_obj) -> Iterator[RawPosition]
    """

    provider_name: str

    @abstractmethod
    def parse_positions(self, file_obj: IO) -> Iterator[RawPosition]:
        """
        Parse vendor input (JSON file, stream, webhook body, etc.)
        and yield canonical RawPosition objects.

        Must NOT write to DB directly.
        """
        raise NotImplementedError


# ---------------------------------------------------------
# Adapter Factory
# ---------------------------------------------------------

def get_adapter(provider: str) -> RTLSAdapter:
    """
    Factory method for selecting adapter by provider name.
    """
    provider = provider.lower().strip()

    if provider == "navigine":
        from src.adapters.navigine import NavigineAdapter
        return NavigineAdapter()

    if provider == "webhook":
        from src.adapters.webhook import WebhookAdapter
        return WebhookAdapter()

    raise ValueError(
        f"Unknown provider '{provider}'. "
        "Supported providers: navigine, webhook"
    )