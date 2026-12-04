"""Shared axial grid bearing convention for projected geometry."""

import math


def grid_bearing(dx, dy):
    """Return a clockwise grid-north bearing in the half-open axial range."""
    value = math.degrees(math.atan2(dx, dy)) % 180
    # A tiny negative bearing can round to 180 during the modulo operation.
    return 0.0 if value == 180.0 else value
