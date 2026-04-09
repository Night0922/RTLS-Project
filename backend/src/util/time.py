"""
src/util/time.py

Time utilities for RTLS pipeline.

Handles:
- ISO8601 parsing
- UTC normalization
- Safe formatting for database storage
"""

from __future__ import annotations

import datetime as dt


UTC = dt.timezone.utc


def parse_iso8601(value: str) -> dt.datetime:
    """
    Parse ISO8601 string into timezone-aware UTC datetime.

    Accepts:
      - "2026-02-25T12:34:56Z"
      - "2026-02-25T12:34:56+00:00"
      - Naive timestamps (treated as UTC)

    Returns:
      datetime (UTC aware)
    """
    if value.endswith("Z"):
        value = value.replace("Z", "+00:00")

    parsed = dt.datetime.fromisoformat(value)

    if parsed.tzinfo is None:
        # Treat naive timestamps as UTC
        return parsed.replace(tzinfo=UTC)

    return parsed.astimezone(UTC)


def to_utc(dt_obj: dt.datetime) -> dt.datetime:
    """
    Ensure datetime is timezone-aware UTC.
    """
    if dt_obj.tzinfo is None:
        return dt_obj.replace(tzinfo=UTC)
    return dt_obj.astimezone(UTC)


def iso_utc(dt_obj: dt.datetime) -> str:
    """
    Convert datetime to ISO8601 UTC string with 'Z'.

    Example:
      2026-02-25T12:34:56Z
    """
    dt_obj = to_utc(dt_obj)
    dt_obj = dt_obj.replace(microsecond=0)
    return dt_obj.isoformat().replace("+00:00", "Z")


def now_utc() -> dt.datetime:
    """
    Current UTC timestamp (timezone-aware).
    """
    return dt.datetime.now(UTC)


def seconds_between(a: dt.datetime, b: dt.datetime) -> float:
    """
    Return absolute seconds between two datetimes.
    """
    return abs((to_utc(b) - to_utc(a)).total_seconds())