"""
src/geo/geometry.py

Geometry utilities for RTLS:
- Point-in-polygon (ray casting)
- Distance calculations
- Bounding box optimization
"""

from __future__ import annotations

import math
from typing import List, Tuple


Point = Tuple[float, float]
Polygon = List[Point]


# ---------------------------------------------------------
# Distance
# ---------------------------------------------------------

def distance_m(a: Point, b: Point) -> float:
    """
    Euclidean distance in local meter grid.
    """
    return math.hypot(b[0] - a[0], b[1] - a[1])


# ---------------------------------------------------------
# Bounding Box
# ---------------------------------------------------------

def polygon_bbox(poly: Polygon) -> Tuple[float, float, float, float]:
    """
    Returns (min_x, min_y, max_x, max_y)
    """
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def point_in_bbox(pt: Point, bbox: Tuple[float, float, float, float]) -> bool:
    x, y = pt
    min_x, min_y, max_x, max_y = bbox
    return min_x <= x <= max_x and min_y <= y <= max_y


# ---------------------------------------------------------
# Point-in-Polygon (Ray Casting)
# ---------------------------------------------------------

def point_in_polygon(point: Point, polygon: Polygon) -> bool:
    """
    Ray casting algorithm for point-in-polygon.

    Assumes:
      - Polygon is non-self-intersecting
      - Coordinates in local meter grid
    """

    x, y = point
    inside = False

    n = len(polygon)
    if n < 3:
        return False

    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]

        # Check if edge crosses horizontal ray
        if ((y1 > y) != (y2 > y)):
            # Compute x coordinate of intersection
            x_intersect = (x2 - x1) * (y - y1) / (y2 - y1 + 1e-12) + x1
            if x < x_intersect:
                inside = not inside

    return inside


# ---------------------------------------------------------
# Zone Containment
# ---------------------------------------------------------

def point_in_zone(point: Point, polygon: Polygon) -> bool:
    """
    Optimized zone check using bounding box first.
    """
    bbox = polygon_bbox(polygon)

    if not point_in_bbox(point, bbox):
        return False

    return point_in_polygon(point, polygon)