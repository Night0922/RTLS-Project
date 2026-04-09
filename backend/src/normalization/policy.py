"""
src/normalization/policy.py

Defines normalization configuration and quality flag semantics
for converting positions_raw -> positions.

This file contains ONLY policy definitions, not database logic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


# ---------------------------------------------------------
# Quality Flags
# ---------------------------------------------------------

QUALITY_OK = "ok"
QUALITY_SMOOTHED = "smoothed"
QUALITY_LOW_ACCURACY = "low_accuracy"
QUALITY_FLOOR_AMBIGUOUS = "floor_ambiguous"
QUALITY_UNKNOWN = "unknown"


# ---------------------------------------------------------
# Normalization Configuration
# ---------------------------------------------------------

@dataclass(frozen=True)
class NormalizationConfig:
    """
    Thresholds controlling normalization behavior.
    """

    # Drop or flag low-accuracy points
    low_accuracy_threshold_m: float = 5.0

    # Jitter smoothing:
    # If movement < jitter_dist_m within jitter_time_s,
    # treat as noise and hold last-known position.
    jitter_time_s: float = 2.0
    jitter_dist_m: float = 1.0

    # Floor jump detection:
    # If floor changes within this time window,
    # check if it reverts within revert window.
    floor_jump_time_s: float = 20.0
    floor_jump_revert_window_s: float = 30.0


# ---------------------------------------------------------
# Confidence Heuristic Mapping
# ---------------------------------------------------------

QUALITY_CONFIDENCE_MAP: Dict[str, float] = {
    QUALITY_OK: 1.0,
    QUALITY_SMOOTHED: 0.85,
    QUALITY_FLOOR_AMBIGUOUS: 0.6,
    QUALITY_LOW_ACCURACY: 0.4,
    QUALITY_UNKNOWN: 0.3,
}