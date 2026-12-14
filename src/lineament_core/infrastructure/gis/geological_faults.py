"""Read bounded geological fault traces in their declared CRS."""

import json
import math
import os
from pathlib import Path
from stat import S_ISREG
from tempfile import TemporaryDirectory

from rasterio.crs import CRS

from ..data.manifest import external


MAX_BYTES = 16 * 1024**2
MAX_FEATURES = 20_000
MAX_VERTICES = 200_000


def _position(value, geographic):
    if (
        type(value) is not list
        or len(value) not in (2, 3)
        or any(type(number) not in (int, float) for number in value)
    ):
        raise ValueError("Invalid position in geological fault trace")
    try:
        coordinates = tuple(map(float, value))
    except OverflowError as error:
        raise ValueError("Invalid position in geological fault trace") from error
    if not all(map(math.isfinite, coordinates)) or (
        geographic
        and (
            not -180 <= coordinates[0] <= 180
            or not -90 <= coordinates[1] <= 90
            or (len(coordinates) == 3 and not -1e8 <= coordinates[2] <= 1e8)
        )
    ):
        raise ValueError("Invalid position in geological fault trace")
    return coordinates[:2]


def _bounded_read(path):
    if not path.is_file():
        raise ValueError("Select a local geological fault file")
    with path.open("rb") as stream:
        status = os.fstat(stream.fileno())
        if not S_ISREG(status.st_mode) or status.st_size > MAX_BYTES:
            raise ValueError("Geological fault file exceeds the 16 MiB profile")
        data = stream.read(MAX_BYTES + 1)
        final = os.fstat(stream.fileno())
    if len(data) > MAX_BYTES or (
        final.st_size,
        final.st_mtime_ns,
        final.st_ctime_ns,
    ) != (status.st_size, status.st_mtime_ns, status.st_ctime_ns):
        raise ValueError(
            "Geological fault file exceeds the limit or changed during reading"
        )
    return data


def _feature_collection(data, *, geojson):
    try:
        document = json.loads(data.decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise ValueError("Invalid UTF-8 geological fault GeoJSON") from error
    if (
        type(document) is not dict
        or document.get("type") != "FeatureCollection"
        or (geojson and "crs" in document)
        or type(document.get("features")) is not list
        or not 1 <= len(document["features"]) <= MAX_FEATURES
    ):
        profile = "RFC 7946 " if geojson else ""
        raise ValueError(f"Expected bounded {profile}geological fault features")
    return document["features"]


def _geopackage(path):
    from pyogrio import list_layers, read_info
    from pyogrio.errors import DataSourceError, DataLayerError, GeometryError
    from pyogrio.raw import read, write

    sidecars = [
        path.with_name(path.name + suffix) for suffix in ("-wal", "-shm", "-journal")
    ]
    if any(p.exists() or p.is_symlink() for p in sidecars):
        raise ValueError(
            "Select a standalone geological GeoPackage without SQLite sidecars"
        )
    data = _bounded_read(path)
    if any(p.exists() or p.is_symlink() for p in sidecars):
        raise ValueError("Geological GeoPackage changed during reading")
    if data[:16] != b"SQLite format 3\x00" or data[68:72] not in {
        b"GPKG",
        b"GP10",
        b"GP11",
    }:
        raise ValueError("Expected a GeoPackage SQLite file header")
    try:
        with TemporaryDirectory(prefix="lineament-faults-") as folder:
            private = Path(folder) / "source.gpkg"
            private.write_bytes(data)
            layers = [name for name, kind in list_layers(private) if kind is not None]
            if len(layers) != 1:
                raise ValueError(
                    "Select a geological GeoPackage with one spatial layer"
                )
            (layer,) = layers
            info = read_info(private, layer=layer)
            if info["driver"] != "GPKG" or not info["crs"]:
                raise ValueError("Geological GeoPackage requires a declared CRS")
            crs = CRS.from_user_input(info["crs"])
            if not (crs.is_projected or crs == CRS.from_epsg(4326)):
                raise ValueError(
                    "Geological GeoPackage requires a projected CRS or WGS84"
                )
            if info["geometry_type"] not in {"LineString", "MultiLineString"}:
                raise ValueError("Geological GeoPackage requires a 2D line layer")
            _, _, geometry, _ = read(
                private, layer=layer, columns=[], max_features=MAX_FEATURES + 1
            )
            if (
                geometry is None
                or not 1 <= len(geometry) <= MAX_FEATURES
                or any(item is None for item in geometry)
                or sum(map(len, geometry)) > MAX_BYTES
            ):
                raise ValueError(
                    "Geological GeoPackage has empty or oversized geometry"
                )
            normalized = Path(folder) / "traces.geojson"
            write(
                normalized,
                geometry,
                [],
                [],
                driver="GeoJSON",
                geometry_type=info["geometry_type"],
                crs=crs.to_wkt(),
                layer_options={"RFC7946": "NO", "COORDINATE_PRECISION": "17"},
            )
            features = _feature_collection(_bounded_read(normalized), geojson=False)
    except (DataSourceError, DataLayerError, GeometryError) as error:
        raise ValueError("Invalid geological GeoPackage layer") from error
    return crs, features


def read_fault_traces(path):
    path = external(str(Path(path).absolute()))
    if path.suffix.lower() == ".gpkg":
        crs, features = _geopackage(path)
    elif path.suffix.lower() == ".geojson":
        crs = CRS.from_epsg(4326)
        features = _feature_collection(_bounded_read(path), geojson=True)
    else:
        raise ValueError("Select a local geological fault GeoJSON or GeoPackage")
    geographic = crs.is_geographic
    segments = []
    vertex_count = 0
    for feature in features:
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
                raise ValueError("Geological fault layer exceeds the vertex budget")
            points = tuple(_position(position, geographic) for position in trace)
            for start, end in zip(points, points[1:]):
                if geographic and abs(start[0] - end[0]) > 180:
                    raise ValueError(
                        "Split geological fault traces at the antimeridian"
                    )
                if start != end:
                    segments.append((start, end))
    if not segments:
        raise ValueError("Geological fault layer has no non-degenerate traces")
    return path, crs, tuple(segments)
