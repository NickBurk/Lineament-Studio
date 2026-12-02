"""Bounded deterministic geometry processing for projected line candidates."""

import math
from dataclasses import dataclass

from lineament_core.infrastructure.execution import check_cancelled

VERSION = "1.0.0"
MAX_SEGMENTS = 2000


@dataclass(frozen=True)
class Line:
    id: str
    endpoints: tuple[tuple[float, float], tuple[float, float]]


@dataclass(frozen=True)
class ProcessedLine:
    endpoints: tuple[tuple[float, float], tuple[float, float]]
    length_m: float
    contributors: tuple[str, ...]


def _point(value):
    x, y = value
    if not all(type(v) in (float, int) and math.isfinite(v) for v in (x, y)):
        raise ValueError("Segment coordinates must be finite numbers")
    return (float(x), float(y))


def _length(start, end):
    value = math.dist(start, end)
    if not math.isfinite(value) or value <= 0:
        raise ValueError("Segment must have nonzero finite length")
    return value


def _near_edges(first, second, tolerance):
    a, b = first
    c, d = second
    return (
        min(
            max(math.dist(a, c), math.dist(b, d)),
            max(math.dist(a, d), math.dist(b, c)),
        )
        <= tolerance
    )


def _merge_candidate(first, second, gap_limit, offset_limit, angle_limit):
    a, b = first
    c, d = second
    length = _length(a, b)
    other_length = _length(c, d)
    ax, ay = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    bx, by = (d[0] - c[0]) / other_length, (d[1] - c[1]) / other_length
    angular_diff = math.atan2(abs(ax * by - ay * bx), abs(ax * bx + ay * by))
    if angular_diff > angle_limit:
        return None
    x1, y1 = c[0] - a[0], c[1] - a[1]
    x2, y2 = d[0] - a[0], d[1] - a[1]
    offset = max(abs(x1 * ay - y1 * ax), abs(x2 * ay - y2 * ax))
    if not math.isfinite(offset) or offset > offset_limit:
        return None
    start, end = sorted((x1 * ax + y1 * ay, x2 * ax + y2 * ay))
    gap = max(0, start - length, -end)
    if not math.isfinite(gap) or gap > gap_limit or (start >= 0 and end <= length):
        return None
    lo, hi = min(0, start), max(length, end)
    merged = (
        _point((a[0] + lo * ax, a[1] + lo * ay)),
        _point((a[0] + hi * ax, a[1] + hi * ay)),
    )
    return gap, offset, merged


def validate_options(
    *,
    minimum_length_m,
    duplicate_tolerance_m,
    merge_gap_m,
    perpendicular_tolerance_m,
    axial_tolerance_deg,
):
    distances = (
        minimum_length_m,
        duplicate_tolerance_m,
        merge_gap_m,
        perpendicular_tolerance_m,
    )
    if (
        not all(type(v) in (float, int) and 0 <= v < math.inf for v in distances)
        or type(axial_tolerance_deg) not in (float, int)
        or not 0 <= axial_tolerance_deg < 90
    ):
        raise ValueError("Invalid projected line-processing thresholds")
    return distances


def process_lines(
    lines,
    *,
    metres_per_unit,
    minimum_length_m,
    duplicate_tolerance_m,
    merge_gap_m,
    perpendicular_tolerance_m,
    axial_tolerance_deg,
    cancelled=lambda: False,
):
    """Filter, deduplicate and merge original segments with at most one merge each."""
    distances = validate_options(
        minimum_length_m=minimum_length_m,
        duplicate_tolerance_m=duplicate_tolerance_m,
        merge_gap_m=merge_gap_m,
        perpendicular_tolerance_m=perpendicular_tolerance_m,
        axial_tolerance_deg=axial_tolerance_deg,
    )
    if type(metres_per_unit) not in (float, int) or not 0 < metres_per_unit < math.inf:
        raise ValueError("Invalid projected unit conversion")
    minimum, duplicate, gap_limit, offset_limit = (
        v / metres_per_unit for v in distances
    )
    angle_limit = math.radians(axial_tolerance_deg)
    if not all(math.isfinite(v) for v in (minimum, duplicate, gap_limit, offset_limit)):
        raise ValueError("Line thresholds exceed the projected coordinate range")

    seen = set()
    ordered = []
    for line in lines:
        check_cancelled(cancelled)
        if len(seen) == MAX_SEGMENTS:
            raise ValueError("Line processing exceeds the candidate limit")
        if type(line.id) is not str or not line.id or line.id in seen:
            raise ValueError("Segment IDs must be distinct nonempty strings")
        seen.add(line.id)
        a, b = sorted(map(_point, line.endpoints))
        length = _length(a, b)
        if length >= minimum:
            ordered.append((-length, (a, b), line.id))
    ordered.sort()

    survivors = []
    for _, endpoints, source in ordered:
        check_cancelled(cancelled)
        for representative, members in survivors:
            if _near_edges(representative, endpoints, duplicate):
                members.append(source)
                break
        else:
            survivors.append((endpoints, [source]))

    consumed = set()
    outputs = []
    for i, (endpoints, members) in enumerate(survivors):
        check_cancelled(cancelled)
        if i in consumed:
            continue
        best = None
        for j in range(i + 1, len(survivors)):
            if j in consumed:
                continue
            candidate = _merge_candidate(
                endpoints, survivors[j][0], gap_limit, offset_limit, angle_limit
            )
            if candidate is not None:
                score = (*candidate[:2], j)
                if best is None or score < best[0]:
                    best = (score, candidate[2], j)
        if best is not None:
            _, endpoints, j = best
            consumed.add(j)
            members = members + survivors[j][1]
        length_m = _length(*endpoints) * metres_per_unit
        if not math.isfinite(length_m) or length_m <= 0:
            raise ValueError("Segment length exceeds the supported metric range")
        outputs.append(ProcessedLine(endpoints, length_m, tuple(sorted(members))))
    return tuple(outputs)
