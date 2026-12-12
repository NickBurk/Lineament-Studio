"""Bounded offline OpenStreetMap imports and WGS84 context overlays."""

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
from ..execution import check_cancelled, copy_stream, digest_file, notify
from .osm_pbf import validate_osm_pbf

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


def _copy_native(path, private, format_name, cancelled, *, sidecars=()):
    if not S_ISREG(path.stat().st_mode):
        raise ValueError(f"OSM context requires a regular {format_name} file")
    with path.open("rb") as source, private.open("xb") as target:
        original = os.fstat(source.fileno())
        if not S_ISREG(original.st_mode) or original.st_size > MAX_INPUT_BYTES:
            raise ValueError(f"OSM {format_name} exceeds the 16 MiB profile")
        if any(item.exists() or item.is_symlink() for item in sidecars):
            raise ValueError(
                "Close/checkpoint the OSM GeoPackage and select a standalone copy without SQLite sidecars"
            )
        if format_name == "GeoPackage":
            header = source.read(72)
            if header[:16] != b"SQLite format 3\x00" or header[68:72] not in {
                b"GPKG",
                b"GP10",
                b"GP11",
            }:
                raise ValueError("Expected a GeoPackage SQLite file header")
        else:
            length = int.from_bytes(source.read(4), "big")
            if not 11 <= length < 64 * 1024 or not source.read(length).startswith(
                b"\x0a\x09OSMHeader"
            ):
                raise ValueError("Expected a canonical OpenStreetMap PBF header")
        source.seek(0)
        copy_stream(source, target, cancelled, max_bytes=MAX_INPUT_BYTES)
        final = os.fstat(source.fileno())
        if (final.st_size, final.st_mtime_ns, final.st_ctime_ns) != (
            original.st_size,
            original.st_mtime_ns,
            original.st_ctime_ns,
        ) or any(item.exists() or item.is_symlink() for item in sidecars):
            raise ValueError(f"OSM {format_name} changed during copying")
    return digest_file(private, cancelled)


def _convert_native_layer(private, layer, info, converted, cancelled, limit, **options):
    from pyogrio.raw import read, write

    columns = [field for field in _TAGS.values() if field in info["fields"]]
    check_cancelled(cancelled)
    meta, _, geometry, fields = read(
        private, layer=layer, columns=columns, max_features=limit + 1, **options
    )
    if geometry is None or len(geometry) > limit:
        raise ValueError("OSM input exceeds the feature limit or has no spatial layer")
    if sum(len(item) for item in geometry if item is not None) > MAX_INPUT_BYTES:
        raise ValueError("OSM input exceeds the geometry size limit")
    check_cancelled(cancelled)
    if not len(geometry):
        return []
    write(
        converted,
        geometry,
        fields,
        meta["fields"],
        driver="GeoJSON",
        geometry_type=meta["geometry_type"],
        crs=meta["crs"],
        layer_options={"RFC7946": "YES", "COORDINATE_PRECISION": "9"},
    )
    check_cancelled(cancelled)
    document, _ = _snapshot(converted)
    return document["features"]


def _geopackage_snapshot(path, layer, cancelled):
    from pyogrio import (
        get_gdal_config_option,
        list_layers,
        read_info,
        set_gdal_config_options,
    )
    from rasterio.crs import CRS

    path = Path(path)
    with TemporaryDirectory() as temp:
        private = Path(temp) / "source.gpkg"
        sidecars = [
            path.with_name(path.name + suffix)
            for suffix in ("-wal", "-shm", "-journal")
        ]
        digest = _copy_native(path, private, "GeoPackage", cancelled, sidecars=sidecars)
        candidates = [
            str(name) for name, kind in list_layers(private) if kind is not None
        ]
        if not layer and len(candidates) == 1:
            layer = candidates[0]
        if (
            layer not in candidates
            or len(layer) > 200
            or any(ord(char) < 32 for char in layer)
        ):
            raise ValueError("Choose an existing OSM GeoPackage spatial layer by name")
        info = read_info(private, layer=layer)
        if info["driver"] != "GPKG" or not info["crs"]:
            raise ValueError("OSM GeoPackage layer requires a declared CRS")
        crs = CRS.from_user_input(info["crs"])
        if not (crs.is_projected or crs.is_geographic):
            raise ValueError(
                "OSM GeoPackage layer requires a geographic or projected CRS"
            )
        previous_network = get_gdal_config_option("PROJ_NETWORK")
        set_gdal_config_options({"PROJ_NETWORK": "OFF"})
        try:
            features = _convert_native_layer(
                private,
                layer,
                info,
                Path(temp) / "normalized.geojson",
                cancelled,
                MAX_FEATURES,
            )
        finally:
            set_gdal_config_options({"PROJ_NETWORK": previous_network})
        return {"features": features}, digest, layer


_PBF_LAYERS = ("lines", "multilinestrings", "multipolygons")


def _pbf_snapshot(path, cancelled):
    from pyogrio import get_gdal_config_option, read_info, set_gdal_config_options

    with TemporaryDirectory() as temp:
        folder = Path(temp)
        private = folder / "source.osm.pbf"
        digest = _copy_native(Path(path), private, "PBF", cancelled)
        validate_osm_pbf(private, cancelled)
        config = folder / "osmconf.ini"
        config.write_text(
            "[general]\nclosed_ways_are_polygons=building\n"
            + "".join(
                f"[{layer}]\nattributes={','.join(_TAGS.values())}\nother_tags=no\n"
                for layer in _PBF_LAYERS
            ),
            encoding="ascii",
        )
        options = {
            "CONFIG_FILE": str(config),
            "USE_CUSTOM_INDEXING": "NO",
            "MAX_TMPFILE_SIZE": "8",
        }
        settings = {"PROJ_NETWORK": "OFF", "CPL_TMPDIR": str(folder)}
        previous = {key: get_gdal_config_option(key) for key in settings}
        set_gdal_config_options(settings)
        try:
            features = []
            for layer in _PBF_LAYERS:
                check_cancelled(cancelled)
                info = read_info(private, layer=layer, **options)
                if info["driver"] != "OSM" or info["crs"] != "EPSG:4326":
                    raise ValueError("Expected OpenStreetMap PBF data in WGS84")
                features.extend(
                    _convert_native_layer(
                        private,
                        layer,
                        info,
                        folder / f"{layer}.geojson",
                        cancelled,
                        MAX_FEATURES - len(features),
                        **options,
                    )
                )
        finally:
            set_gdal_config_options(previous)
        return {"features": features}, digest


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


def _validate_categories(categories):
    if (
        type(categories) not in (tuple, list)
        or not categories
        or any(type(item) is not str or item not in _TAGS for item in categories)
        or len(set(categories)) != len(categories)
    ):
        raise ValueError("Select distinct OSM context categories")


def export_osm_context(
    source_path,
    destination,
    *,
    source_label,
    acquisition_date,
    categories,
    source_layer=None,
    pbf=False,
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
    _validate_categories(categories)
    check_cancelled(cancelled)
    kind = Path(source_path).suffix.casefold()
    if kind == ".pbf" and pbf is True and source_layer is None:
        source, digest = _pbf_snapshot(source_path, cancelled)
        format_evidence = {
            "source_format": "OSM PBF",
            "source_layer": ",".join(_PBF_LAYERS),
        }
    elif kind == ".gpkg" and not pbf and type(source_layer) is str:
        source, digest, layer = _geopackage_snapshot(
            source_path, source_layer, cancelled
        )
        format_evidence = {"source_format": "GeoPackage", "source_layer": layer}
    elif kind in {".geojson", ".json"} and not pbf and source_layer is None:
        source, raw = _snapshot(source_path)
        digest = "sha256:" + sha256(raw).hexdigest()
        format_evidence = {}
    else:
        raise ValueError("Choose GeoJSON, OpenStreetMap PBF or a layer in a GeoPackage")
    _publish_context(
        source["features"],
        destination,
        source_label=source_label,
        digest=digest,
        acquisition_date=acquisition_date,
        categories=categories,
        version=2 if format_evidence else 1,
        format_evidence=format_evidence,
        cancelled=cancelled,
        progress=progress,
        on_commit_started=on_commit_started,
    )


def plan_online_osm(bounds, categories):
    from .osm_online import overpass_query

    _validate_categories(categories)
    return overpass_query(bounds, tuple(_TAGS[category] for category in categories))


def export_online_osm_context(
    destination,
    *,
    bounds,
    categories,
    cancelled=lambda: False,
    progress=lambda _: None,
    on_commit_started=lambda: None,
):
    from .osm_online import ENDPOINT, read_overpass

    _validate_categories(categories)
    features, digest, evidence = read_overpass(
        bounds, tuple(_TAGS[category] for category in categories), cancelled
    )
    _publish_context(
        features,
        destination,
        source_label=ENDPOINT,
        digest=digest,
        acquisition_date=datetime.now(UTC).date().isoformat(),
        categories=categories,
        version=3,
        format_evidence=evidence,
        cancelled=cancelled,
        progress=progress,
        on_commit_started=on_commit_started,
    )


def _publish_context(
    features,
    destination,
    *,
    source_label,
    digest,
    acquisition_date,
    categories,
    version,
    format_evidence,
    cancelled,
    progress,
    on_commit_started,
):
    output = []
    count = 0
    skipped_points = 0
    for index, feature in enumerate(features):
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
        notify(progress, 0.9 * (index + 1) / len(features))
    result = {
        "type": "FeatureCollection",
        "features": output,
        "lineament_osm": {
            "schema_version": version,
            **format_evidence,
            "source": source_label,
            "source_checksum": digest,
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
        version = metadata["schema_version"]
        if version == 2:
            expected.update({"source_format", "source_layer"})
            layer = metadata["source_layer"]
            if (
                metadata["source_format"] not in ("GeoPackage", "OSM PBF")
                or type(layer) is not str
                or not layer
                or len(layer) > 200
                or any(ord(char) < 32 for char in layer)
                or (
                    metadata["source_format"] == "OSM PBF"
                    and layer != ",".join(_PBF_LAYERS)
                )
            ):
                raise ValueError("Invalid OSM native source layer")
        if version == 3:
            from .osm_online import ENDPOINT, snapshot_time

            expected.update(
                {
                    "source_format",
                    "request_bounds_wgs84",
                    "request_query",
                    "snapshot_timestamp",
                }
            )
            bounds, query = plan_online_osm(
                metadata["request_bounds_wgs84"], metadata["categories"]
            )
            snapshot_time(metadata["snapshot_timestamp"])
            if (
                metadata["source"] != ENDPOINT
                or metadata["source_format"] != "Overpass"
                or list(bounds) != metadata["request_bounds_wgs84"]
                or query != metadata["request_query"]
            ):
                raise ValueError("Invalid Overpass query provenance")
        if (
            encode(document) != raw
            or type(metadata) is not dict
            or metadata.keys() != expected
            or type(metadata["schema_version"]) is not int
            or version not in (1, 2, 3)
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
