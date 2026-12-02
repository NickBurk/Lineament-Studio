"""STR-001/002 projected geometry and circular axial summaries."""

import math
from dataclasses import dataclass

from .orientation import grid_bearing
from .postprocess import _length, _point

VERSION = "1.0.0"
MAX_VERTICES = 4096
MAX_LINES = 2000


@dataclass(frozen=True)
class GeometryMetrics:
    length_m: float
    bearing_deg: float | None
    straightness: float
    deflection_deg: float
    deflection_deg_per_m: float


@dataclass(frozen=True)
class Rose:
    bins: tuple[tuple[float, float, int, float], ...]
    mean_bearing_deg: float | None
    concentration: float
    undefined_count: int


def metrics(points, *, metres_per_unit):
    """Measure a projected polyline using grid-north chord orientation."""
    if type(metres_per_unit) not in (int, float) or not 0 < metres_per_unit < math.inf:
        raise ValueError("Geometry requires a finite positive metres-per-unit")
    vertices = []
    for index, value in enumerate(points):
        if index == MAX_VERTICES:
            raise ValueError("Geometry exceeds the supported vertex count")
        point = _point(value)
        if not vertices or point != vertices[-1]:
            vertices.append(point)
    if len(vertices) < 2:
        raise ValueError("Geometry requires at least two distinct vertices")
    legs, lengths = [], []
    for a, b in zip(vertices, vertices[1:]):
        length = _length(a, b)
        legs.append(((b[0] - a[0]) / length, (b[1] - a[1]) / length))
        lengths.append(length)
    total = math.fsum(lengths)
    length_m = total * metres_per_unit
    if not math.isfinite(length_m) or length_m <= 0:
        raise ValueError("Polyline length exceeds supported metric range")
    closed = vertices[0] == vertices[-1]
    successors = [*legs[1:], legs[0]] if closed else legs[1:]
    deflection = math.fsum(
        math.degrees(math.atan2(abs(ax * by - ay * bx), ax * bx + ay * by))
        for (ax, ay), (bx, by) in zip(legs, successors)
    )
    density = deflection / length_m
    if not math.isfinite(density):
        raise ValueError("Polyline deflection exceeds supported metric range")
    a, b = vertices[0], vertices[-1]
    angle = None if closed else grid_bearing(b[0] - a[0], b[1] - a[1])
    chord = math.dist(a, b)
    return GeometryMetrics(
        length_m, angle, min(1.0, chord / total), deflection, density
    )


def axial_rose(lines, *, bin_count=18):
    """Count half-open axial bins and compute the unweighted axial resultant."""
    if type(bin_count) is not int or not 1 <= bin_count <= 180:
        raise ValueError("Rose diagram requires between one and 180 bins")
    counts = [0] * bin_count
    lengths = [[] for _ in counts]
    sines, cosines = [], []
    undefined = 0
    for index, line in enumerate(lines):
        if index == MAX_LINES:
            raise ValueError("Rose diagram exceeds the supported line count")
        if not 0 < line.length_m < math.inf:
            raise ValueError("Invalid line metric")
        if line.bearing_deg is None:
            undefined += 1
            continue
        if not 0 <= line.bearing_deg < 180:
            raise ValueError("Invalid axial bearing")
        bucket = min(bin_count - 1, int(line.bearing_deg * bin_count / 180))
        counts[bucket] += 1
        lengths[bucket].append(line.length_m)
        doubled = math.radians(2 * line.bearing_deg)
        sines.append(math.sin(doubled))
        cosines.append(math.cos(doubled))
    if sines:
        sine, cosine = math.fsum(sines) / len(sines), math.fsum(cosines) / len(cosines)
        concentration = min(1.0, math.hypot(sine, cosine))
        mean = (
            math.degrees(math.atan2(sine, cosine)) / 2 % 180
            if concentration > 1e-12
            else None
        )
        if mean is not None and abs(mean - 180) <= 1e-12:
            mean = 0.0
    else:
        concentration, mean = 0.0, None
    return Rose(
        tuple(
            (
                180 * index / bin_count,
                180 * (index + 1) / bin_count,
                count,
                math.fsum(lengths[index]),
            )
            for index, count in enumerate(counts)
        ),
        mean,
        concentration,
        undefined,
    )
