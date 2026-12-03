"""Bounded offline OpenStreetMap context overlays in WGS84 GeoJSON."""

import json
import math
import os
import re
from datetime import UTC, date, datetime
from hashlib import sha256
from pathlib import Path
from stat import S_ISREG
from tempfile import TemporaryDirectory

from ..data.manifest import encode
from ..execution import check_cancelled, notify

MAX_INPUT_BYTES = 16 * 1024**2
MAX_FEATURES = 25_000
MAX_SEGMENTS = 100_000
_TAGS = {
    "roads": "highway",
    "railways": "railway",
    "waterways": "waterway",
    "power": "power",
    "buildings": "building",
}
CATEGORIES = tuple(_TAGS)
ATTRIBUTION = "© OpenStreetMap contributors"
LICENSE = "ODbL-1.0"


def _snapshot(path):
    path = Path(path)
    if not S_ISREG(path.stat().st_mode):
        raise ValueError("OSM context requires a regular GeoJSON file")
    with path.open("rb") as stream:
        info = os.fstat(stream.fileno())
        if not S_ISREG(info.st_mode) or info.st_size > MAX_INPUT_BYTES:
            raise ValueError("OSM GeoJSON exceeds the 16 MiB profile")
        data = stream.read(MAX_INPUT_BYTES + 1)
    if len(data) > MAX_INPUT_BYTES:
        raise ValueError("OSM GeoJSON exceeds the 16 MiB profile")
    try:
        raw = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise ValueError("Invalid UTF-8 OSM GeoJSON") from error
    if (
        type(raw) is not dict
        or raw.get("type") != "FeatureCollection"
        or raw.get("crs") is not None
        or type(raw.get("features")) is not list
        or len(raw["features"]) > MAX_FEATURES
    ):
        raise ValueError("Expected bounded RFC 7946 OSM FeatureCollection")
    return raw, data


def _point(point):
    if (
        type(point) is not list
        or len(point) not in (2, 3)
        or any(
            type(n) not in (float, int) or abs(n) > 1e15 or not math.isfinite(n)
            for n in point
        )
        or not -180 <= point[0] <= 180
        or not -90 <= point[1] <= 90
    ):
        raise ValueError("OSM geometry requires valid longitude and latitude")
    return tuple(point[:2])


def _trace(points, *, ring):
    if type(points) is not list or len(points) < (4 if ring else 2):
        raise ValueError("Invalid OSM line or polygon ring")
    vertices = tuple(map(_point, points))
    if ring and vertices[0] != vertices[-1]:
        raise ValueError("OSM polygon ring is not closed")
    if len(set(vertices)) < (3 if ring else 2):
        raise ValueError("OSM line or polygon ring is degenerate")
    if any(abs(a[0] - b[0]) > 180 for a, b in zip(vertices, vertices[1:])):
        raise ValueError("Split OSM antimeridian crossings before import")
    return vertices


def _multiple(values, converter):
    if not isinstance(values, list) or not values:
        raise ValueError("OSM geometry collection is empty")
    return tuple(converter(item) for item in values)


def _geometry(geometry):
    if type(geometry) is not dict:
        raise ValueError("Invalid OSM geometry")
    kind, coordinates = geometry.get("type"), geometry.get("coordinates")

    def polygon(value):
        return _multiple(value, lambda points: _trace(points, ring=True))

    if kind == "LineString":
        output = _trace(coordinates, ring=False)
        traces = (output,)
    elif kind == "MultiLineString":
        output = _multiple(coordinates, lambda points: _trace(points, ring=False))
        traces = output
    elif kind == "Polygon":
        output = polygon(coordinates)
        traces = output
    elif kind == "MultiPolygon":
        output = _multiple(coordinates, polygon)
        traces = tuple(trace for item in output for trace in item)
    else:
        raise ValueError("Selected OSM features must be line or polygon geometries")
    return {"type": kind, "coordinates": output}, traces


def export_osm_context(
    source_path,
    destination,
    *,
    source_label,
    acquisition_date,
    categories,
    cancelled=lambda: False,
    progress=lambda _: None,
    on_commit_started=lambda: None,
):
    if (
        type(source_label) is not str
        or not source_label.strip()
        or len(source_label) > 400
    ):
        raise ValueError("Provide the original OSM dataset source")
    acquired = date.fromisoformat(acquisition_date)
    if acquisition_date != acquired.isoformat() or acquired > date.today():
        raise ValueError("OSM acquisition date must be an observed ISO date")
    if (
        type(categories) not in (tuple, list)
        or not categories
        or any(type(item) is not str or item not in _TAGS for item in categories)
        or len(set(categories)) != len(categories)
    ):
        raise ValueError("Select distinct OSM context categories")
    check_cancelled(cancelled)
    source, raw = _snapshot(source_path)
    output = []
    count = 0
    skipped_points = 0
    for index, feature in enumerate(source["features"]):
        check_cancelled(cancelled)
        if type(feature) is not dict or feature.get("type") != "Feature":
            raise ValueError("Invalid OSM feature")
        properties = feature.get("properties")
        if properties is None:
            continue
        if type(properties) is not dict:
            raise ValueError("Invalid OSM properties")
        selected = {
            category: properties[_TAGS[category]]
            for category in categories
            if type(properties.get(_TAGS[category])) is str
            and properties[_TAGS[category]].strip().lower() not in ("", "no", "false")
        }
        if not selected:
            continue
        if any(len(value) > 200 for value in selected.values()):
            raise ValueError("OSM tag exceeds the supported field size")
        original = feature.get("geometry")
        if type(original) is dict and original.get("type") in ("Point", "MultiPoint"):
            skipped_points += 1
            continue
        geometry, traces = _geometry(original)
        count += sum(len(vertices) - 1 for vertices in traces)
        if count > MAX_SEGMENTS:
            raise ValueError("OSM context exceeds the segment limit")
        record = {"type": "Feature", "properties": selected, "geometry": geometry}
        identity = feature.get("id")
        if type(identity) in (str, int) and len(str(identity)) <= 200:
            record["id"] = identity
        output.append(record)
        notify(progress, 0.9 * (index + 1) / len(source["features"]))
    result = {
        "type": "FeatureCollection",
        "features": output,
        "lineament_osm": {
            "schema_version": 1,
            "source": source_label,
            "source_checksum": "sha256:" + sha256(raw).hexdigest(),
            "acquired_on": acquisition_date,
            "imported_at": datetime.now(UTC).isoformat(),
            "categories": categories,
            "attribution": ATTRIBUTION,
            "license": LICENSE,
            "feature_count": len(output),
            "segment_count": count,
            "skipped_point_features": skipped_points,
        },
    }
    encoded = encode(result)
    if len(encoded) > MAX_INPUT_BYTES:
        raise ValueError("Normalized OSM context exceeds the 16 MiB profile")
    destination = Path(destination)
    with TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "context.geojson"
        staged.write_bytes(encoded)
        check_cancelled(cancelled)
        on_commit_started()
        os.link(staged, destination)
        notify(progress, 1)


def read_osm_lines(path):
    """Read the outline line segments of a bounded normalized context artifact."""
    document, raw = _snapshot(path)
    metadata = document.get("lineament_osm")
    expected = {
        "schema_version",
        "source",
        "source_checksum",
        "acquired_on",
        "imported_at",
        "categories",
        "attribution",
        "license",
        "feature_count",
        "segment_count",
        "skipped_point_features",
    }
    try:
        if (
            encode(document) != raw
            or type(metadata) is not dict
            or metadata.keys() != expected
            or type(metadata["schema_version"]) is not int
            or metadata["schema_version"] != 1
            or metadata["attribution"] != ATTRIBUTION
            or metadata["license"] != LICENSE
            or type(metadata["source"]) is not str
            or not metadata["source"].strip()
            or len(metadata["source"]) > 400
            or not re.fullmatch(r"sha256:[0-9a-f]{64}", metadata["source_checksum"])
        ):
            raise ValueError("Invalid metadata fields")
        acquired = date.fromisoformat(metadata["acquired_on"])
        imported = datetime.fromisoformat(metadata["imported_at"])
        if metadata[
            "acquired_on"
        ] != acquired.isoformat() or imported.utcoffset() != UTC.utcoffset(None):
            raise ValueError("Invalid context provenance dates")
        counts = (
            metadata["feature_count"],
            metadata["segment_count"],
            metadata["skipped_point_features"],
        )
        if any(type(value) is not int or value < 0 for value in counts) or counts[
            0
        ] != len(document["features"]):
            raise ValueError("Invalid context counts")
        categories = metadata["categories"]
        if (
            type(categories) is not list
            or not categories
            or any(type(item) is not str or item not in _TAGS for item in categories)
            or len(set(categories)) != len(categories)
        ):
            raise ValueError("Invalid context category provenance")
    except (ValueError, KeyError, TypeError, RecursionError) as error:
        raise ValueError(
            "Expected complete normalized OSM context provenance"
        ) from error
    segments = []
    for feature in document["features"]:
        if type(feature) is not dict or feature.get("type") != "Feature":
            raise ValueError("Invalid normalized OSM feature")
        tags = feature.get("properties")
        if (
            type(tags) is not dict
            or not tags
            or tags.keys() - set(categories)
            or any(
                type(value) is not str
                or len(value) > 200
                or value.strip().lower() in ("", "no", "false")
                for value in tags.values()
            )
        ):
            raise ValueError(
                "Normalized OSM tags disagree with their category provenance"
            )
        _, traces = _geometry(feature.get("geometry"))
        for trace in traces:
            segments.extend(zip(trace, trace[1:]))
        if len(segments) > MAX_SEGMENTS:
            raise ValueError("OSM overlay exceeds the segment limit")
    if metadata["segment_count"] != len(segments):
        raise ValueError("OSM overlay segment count disagrees with provenance")
    return tuple(segments)
