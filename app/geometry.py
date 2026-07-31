"""Envelope geometry derived from floor area and storey count.

The plan shape is unknown, so a square footprint is assumed — it is the
compact case and understates wall area for elongated buildings. Anything
more precise needs an actual plan.
"""

from __future__ import annotations

import math

CEILING_HEIGHT_M = 3.0
# Share of the facade taken by glazing. Typical for residential construction;
# a real project takes it from the elevations.
GLAZING_RATIO = 0.18


def envelope_areas(area_m2: float, floors: int) -> dict:
    if area_m2 <= 0:
        raise ValueError("Floor area must be positive")
    if floors < 1:
        raise ValueError("Building must have at least one storey")

    footprint = area_m2 / floors
    side = math.sqrt(footprint)
    perimeter = 4 * side

    gross_wall = perimeter * floors * CEILING_HEIGHT_M
    window = gross_wall * GLAZING_RATIO
    wall = gross_wall - window

    return {
        "footprint_m2": round(footprint, 1),
        "wall_m2": round(wall, 1),
        "window_m2": round(window, 1),
        "roof_m2": round(footprint, 1),
        "floor_m2": round(footprint, 1),
        "volume_m3": round(area_m2 * CEILING_HEIGHT_M, 1),
    }
