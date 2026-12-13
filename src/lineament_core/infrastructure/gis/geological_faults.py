"""Read a bounded RFC 7946 layer of geological fault traces."""

import json
import os
from pathlib import Path
from stat import S_ISREG

from ..data.manifest import external


CRS = "EPSG:4326"
MAX_BYTES = 16 * 1024**2
MAX_FEATURES = 20_000
MAX_VERTICES = 200_000


def _position(value):
    if (
        type(value) is not list
        or len(value) not in (2, 3)
        or any(type(number) not in (int, float) for number in value)
        or not -180 <= value[0] <= 180
        or not -90 <= value[1] <= 90
        or (len(value) == 3 and not -1e8 <= value[2] <= 1e8)
    ):
        raise ValueError("Invalid WGS84 position in geological fault trace")
    return float(value[0]), float(value[1])


def read_fault_traces(path):
    path = external(str(Path(path).absolute()))
    if path.suffix.lower() != ".geojson" or not path.is_file():
        raise ValueError("Select a local geological fault GeoJSON file")
    with path.open("rb") as stream:
        status = os.fstat(stream.fileno())
        if not S_ISREG(status.st_mode) or status.st_size > MAX_BYTES:
            raise ValueError("Geological fault GeoJSON exceeds the 16 MiB profile")
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Geological fault GeoJSON exceeds the 16 MiB profile")
    try:
        document = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise ValueError("Invalid UTF-8 geological fault GeoJSON") from error
    if (
        type(document) is not dict
        or document.get("type") != "FeatureCollection"
        or "crs" in document
        or type(document.get("features")) is not list
        or not 1 <= len(document["features"]) <= MAX_FEATURES
    ):
        raise ValueError("Expected bounded RFC 7946 geological fault features")

    segments = []
    vertex_count = 0
    for feature in document["features"]:
        if type(feature) is not dict or feature.get("type") != "Feature":
            raise ValueError("Invalid geological fault feature")
        geometry = feature.get("geometry")
        if type(geometry) is not dict:
            raise ValueError("Expected a geological fault line geometry")
        traces = geometry.get("coordinates")
        if geometry.get("type") == "LineString":
            traces = [traces]
        elif geometry.get("type") != "MultiLineString":
            raise ValueError("Geological fault features must contain lines")
        if type(traces) is not list or not traces:
            raise ValueError("Expected nonempty geological fault traces")
        for trace in traces:
            if type(trace) is not list or len(trace) < 2:
                raise ValueError("Geological fault lines require two or more positions")
            vertex_count += len(trace)
            if vertex_count > MAX_VERTICES:
                raise ValueError("Geological fault GeoJSON exceeds the vertex budget")
            points = tuple(map(_position, trace))
            for start, end in zip(points, points[1:]):
                if abs(start[0] - end[0]) > 180:
                    raise ValueError(
                        "Split geological fault traces at the antimeridian"
                    )
                if start != end:
                    segments.append((start, end))
    if not segments:
        raise ValueError("Geological fault GeoJSON has no non-degenerate traces")
    return path, tuple(segments)
