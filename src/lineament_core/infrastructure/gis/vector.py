"""GeoPackage I/O for the bounded detector's projected two-point lines."""

import math
import os
import struct
import tempfile
from pathlib import Path

_MAX_FEATURES = 100_000
_LAYER = "lineament_candidates"
_FIELDS = ("length_m", "grid_bearing_deg")
_LINE = struct.Struct("<BII4d")


def write_candidate_lines(destination, crs_wkt, segments, *, dataset_metadata=None):
    """Create a standalone GeoPackage without replacing an existing file."""
    import numpy as np
    from pyogrio.raw import write
    from rasterio.crs import CRS

    crs = CRS.from_wkt(crs_wkt)
    if not crs.is_projected:
        raise ValueError("Candidate lines require a projected CRS")
    geometry, lengths, bearings = [], [], []
    for ((x1, y1), (x2, y2)), length, bearing in segments:
        if len(geometry) == _MAX_FEATURES:
            raise ValueError("Candidate feature limit exceeded")
        if (
            not all(map(math.isfinite, (x1, y1, x2, y2, length, bearing)))
            or (x1, y1) == (x2, y2)
            or length <= 0
            or not 0 <= bearing < 180
        ):
            raise ValueError("Invalid candidate line")
        geometry.append(_LINE.pack(1, 2, 2, x1, y1, x2, y2))
        lengths.append(length)
        bearings.append(bearing)

    destination = Path(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        staged = Path(folder) / "candidates.gpkg"
        write(
            staged,
            np.asarray(geometry, dtype=object),
            [
                np.asarray(lengths, dtype="float64"),
                np.asarray(bearings, dtype="float64"),
            ],
            list(_FIELDS),
            layer=_LAYER,
            driver="GPKG",
            geometry_type="LineString",
            crs=crs_wkt,
            dataset_metadata=dataset_metadata,
        )
        os.link(staged, destination)


def read_candidate_lines(source):
    """Read projected CRS and candidate segments from a detector GeoPackage."""
    from pyogrio import read_info
    from pyogrio.raw import read
    from rasterio.crs import CRS

    source = Path(source)
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = source.with_name(source.name + suffix)
        if sidecar.exists() or sidecar.is_symlink():
            raise ValueError("Candidate GeoPackage has SQLite sidecars")
    if read_info(source, layer=_LAYER)["driver"] != "GPKG":
        raise ValueError("Expected a GeoPackage candidate layer")
    meta, fids, geometry, (lengths, bearings) = read(
        source,
        layer=_LAYER,
        columns=list(_FIELDS),
        max_features=_MAX_FEATURES + 1,
        return_fids=True,
    )
    if len(geometry) > _MAX_FEATURES:
        raise ValueError("Expected a bounded GeoPackage candidate layer")
    if fids.tolist() != list(range(1, len(geometry) + 1)):
        raise ValueError("Candidate GeoPackage FIDs are not in publication order")
    crs = CRS.from_user_input(meta["crs"])
    if not crs.is_projected or meta["geometry_type"] != "LineString":
        raise ValueError("Unexpected candidate line CRS or geometry type")
    segments = []
    for wkb, length, bearing in zip(geometry, lengths, bearings, strict=True):
        if wkb is None or len(wkb) != _LINE.size or wkb[0] not in (0, 1):
            raise ValueError("Expected two-dimensional, two-point line")
        decoder = _LINE if wkb[0] == 1 else struct.Struct(">BII4d")
        _, kind, count, x1, y1, x2, y2 = decoder.unpack(wkb)
        if (
            kind != 2
            or count != 2
            or (x1, y1) == (x2, y2)
            or not all(map(math.isfinite, (x1, y1, x2, y2, length, bearing)))
            or length <= 0
            or not 0 <= bearing < 180
        ):
            raise ValueError("Invalid candidate line geometry or metrics")
        dx, dy = x2 - x1, y2 - y1
        derived_length = math.hypot(dx, dy) * crs.linear_units_factor[1]
        derived_bearing = math.degrees(math.atan2(dx, dy)) % 180
        delta = abs(bearing - derived_bearing)
        if (
            not math.isclose(length, derived_length, rel_tol=1e-8, abs_tol=1e-7)
            or min(delta, 180 - delta) > 1e-5
        ):
            raise ValueError("Candidate metrics differ from projected geometry")
        segments.append((((x1, y1), (x2, y2)), float(length), float(bearing)))
    return crs.to_wkt(), tuple(segments)
