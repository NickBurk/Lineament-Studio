"""STR-004 bounded geometric intersections and convergence evidence."""

import math
from dataclasses import dataclass
from itertools import combinations

from lineament_core.infrastructure.execution import check_cancelled

from .postprocess import _length, _point

VERSION = "1.0.0"
MAX_LINES = 2_000
MAX_EVENTS = 4_000
MAX_GROUP_CHECKS = 2_000_000


@dataclass(frozen=True, slots=True)
class _Segment:
    identity: tuple[str, str]
    endpoints: tuple[tuple[float, float], tuple[float, float]]
    tangent: tuple[float, float]
    length: float

    def position(self, distance):
        x, y = self.endpoints[0]
        along = min(max(distance, 0), self.length)
        return x + along * self.tangent[0], y + along * self.tangent[1]


@dataclass(frozen=True, slots=True)
class _Pair:
    point: tuple[float, float]
    lines: tuple[_Segment, _Segment]
    separation_m: float
    angle_deg: float
    kind: str


@dataclass(frozen=True, slots=True)
class Node:
    projected_point: tuple[float, float]
    candidates: tuple[tuple[str, str], ...]
    trace_count: int
    minimum_angle_deg: float
    maximum_angle_deg: float
    minimum_separation_m: float
    maximum_separation_m: float
    evidence_types: tuple[str, ...]
    junction: bool


def _dot(first, second):
    return first[0] * second[0] + first[1] * second[1]


def _cross(first, second):
    return first[0] * second[1] - first[1] * second[0]


def _difference(first, second):
    return first[0] - second[0], first[1] - second[1]


def _midpoint(first, second):
    return ((first[0] + second[0]) / 2, (first[1] + second[1]) / 2)


def _pair(first, second, factor, min_angle, convergence, tolerance):
    cross = _cross(first.tangent, second.tangent)
    angle = math.degrees(
        math.atan2(abs(cross), abs(_dot(first.tangent, second.tangent)))
    )
    if abs(cross) == 0 or angle + 1e-12 < min_angle:
        return None
    origins = _difference(second.endpoints[0], first.endpoints[0])
    u = _cross(origins, second.tangent) / cross
    v = _cross(origins, first.tangent) / cross
    if (
        -tolerance <= u <= first.length + tolerance
        and -tolerance <= v <= second.length + tolerance
    ):
        a, b = first.position(u), second.position(v)
        if math.dist(a, b) <= 2 * tolerance:
            return _Pair(_midpoint(a, b), (first, second), 0.0, angle, "intersection")
    if convergence == 0:
        return None
    nearest = []
    for segment, other in ((first, second), (second, first)):
        for endpoint in segment.endpoints:
            delta = _difference(endpoint, other.endpoints[0])
            opposite = other.position(_dot(delta, other.tangent))
            nearest.append(
                (math.dist(endpoint, opposite), _midpoint(endpoint, opposite))
            )
    separation, point = min(nearest)
    if separation > convergence / factor + tolerance:
        return None
    return _Pair(point, (first, second), separation * factor, angle, "convergence")


def geometric_nodes(
    candidates,
    *,
    metres_per_unit,
    min_angle_deg,
    convergence_m,
    merge_m,
    cancelled=lambda: False,
):
    """Emit deterministic complete-link groups over observed pair events."""
    check_cancelled(cancelled)
    if (
        any(
            type(value) not in (int, float) or not math.isfinite(value)
            for value in (metres_per_unit, min_angle_deg, convergence_m, merge_m)
        )
        or not 1e-6 <= min_angle_deg <= 90
        or not 0 < metres_per_unit < 1e9
        or not 0 <= convergence_m <= 1e9
        or not 0 <= merge_m <= 1e9
    ):
        raise ValueError("Invalid projected node tolerances")
    segments = {}
    magnitude = 1.0
    for identity, endpoints in candidates:
        check_cancelled(cancelled)
        if len(segments) == MAX_LINES:
            raise ValueError("Node candidate budget exceeded")
        if (
            type(identity) is not tuple
            or len(identity) != 2
            or any(type(value) is not str or not value for value in identity)
            or identity in segments
        ):
            raise ValueError(
                "Node analysis requires unique result and candidate identities"
            )
        start, end = sorted(map(_point, endpoints))
        bound = max(map(abs, (*start, *end)))
        if not bound <= 1e15:
            raise ValueError("Node coordinates exceed the supported projected range")
        magnitude = max(magnitude, bound)
        length = _length(start, end)
        dx, dy = _difference(end, start)
        segments[identity] = _Segment(
            identity, (start, end), (dx / length, dy / length), length
        )
    tolerance = 16 * math.ulp(1.0) * magnitude
    if not math.isfinite(convergence_m / metres_per_unit) or not math.isfinite(
        merge_m / metres_per_unit
    ):
        raise ValueError("Node distances exceed the supported projected range")

    events = []
    for left, right in combinations(sorted(segments), 2):
        check_cancelled(cancelled)
        pair = _pair(
            segments[left],
            segments[right],
            metres_per_unit,
            min_angle_deg,
            convergence_m,
            tolerance,
        )
        if pair is not None:
            if len(events) == MAX_EVENTS:
                raise ValueError("Node pair-event budget exceeded")
            events.append(pair)
    groups: list[list[_Pair]] = []
    checks = 0
    allowed = merge_m / metres_per_unit + tolerance
    for pair in sorted(
        events,
        key=lambda item: (item.point, tuple(line.identity for line in item.lines)),
    ):
        check_cancelled(cancelled)
        for group in groups:
            checks += len(group)
            if checks > MAX_GROUP_CHECKS:
                raise ValueError("Node grouping work budget exceeded")
            if all(math.dist(pair.point, item.point) <= allowed for item in group):
                group.append(pair)
                break
        else:
            groups.append([pair])
    nodes = []
    for group in groups:
        identities = {line.identity for pair in group for line in pair.lines}
        traces = {segments[identity].endpoints for identity in identities}
        nodes.append(
            Node(
                group[0].point,
                tuple(sorted(identities)),
                len(traces),
                min(pair.angle_deg for pair in group),
                max(pair.angle_deg for pair in group),
                min(pair.separation_m for pair in group),
                max(pair.separation_m for pair in group),
                tuple(sorted({pair.kind for pair in group})),
                len(traces) >= 3,
            )
        )
    return tuple(nodes), tolerance * metres_per_unit


def export_project_nodes(
    root,
    source_id,
    destination,
    *,
    min_angle_deg,
    convergence_m,
    merge_m,
    cancelled=lambda: False,
):
    """Export projected node evidence as WGS84 GeoJSON with original coordinates."""
    import os
    from dataclasses import asdict
    from pathlib import Path
    from tempfile import TemporaryDirectory

    import rasterio
    from rasterio.warp import transform

    from lineament_core.infrastructure.data.manifest import encode

    from .ensemble import read_detection_runs

    check_cancelled(cancelled)
    source, _, crs, runs, evidence, coverage, band = read_detection_runs(
        root, source_id
    )
    nodes, roundoff = geometric_nodes(
        (
            ((run.id, line.id), line.endpoints)
            for run in runs
            for line in run.candidates
        ),
        metres_per_unit=crs.linear_units_factor[1],
        min_angle_deg=min_angle_deg,
        convergence_m=convergence_m,
        merge_m=merge_m,
        cancelled=cancelled,
    )
    features = []
    if nodes:
        xs, ys = zip(*(node.projected_point for node in nodes), strict=True)
        with rasterio.Env(PROJ_NETWORK="OFF"):
            lon, lat = transform(crs, "EPSG:4326", xs, ys)
        for index, (node, x, y) in enumerate(zip(nodes, lon, lat, strict=True), 1):
            check_cancelled(cancelled)
            if not -180 <= x <= 180 or not -90 <= y <= 90:
                raise ValueError("Node cannot be exported to WGS84")
            features.append(
                {
                    "type": "Feature",
                    "id": index,
                    "geometry": {"type": "Point", "coordinates": [x, y]},
                    "properties": {
                        **asdict(node),
                        "candidate_count": len(node.candidates),
                        "lsm": None,
                    },
                }
            )
    collection = {
        "type": "FeatureCollection",
        "features": features,
        "lineament_geometric_nodes": {
            "version": VERSION,
            "method": "finite-segment-pair-and-complete-link",
            "source_asset_id": source_id,
            "source_version_id": source["source_version_id"],
            "source_checksum": source["checksum"],
            "source_crs": crs.to_wkt(),
            "coverage_source_pixels": coverage,
            "band": band,
            "runs": evidence,
            "minimum_angle_deg": min_angle_deg,
            "convergence_m": convergence_m,
            "merge_m": merge_m,
            "roundoff_m": roundoff,
            "geological_interpretation": "not-assigned",
            "lsm_status": "unavailable",
        },
    }
    destination = Path(destination)
    with TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "nodes.geojson"
        staged.write_bytes(encode(collection))
        check_cancelled(cancelled)
        os.link(staged, destination)
