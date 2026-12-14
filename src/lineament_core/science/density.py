"""STR-003 uniform physical disk densities in a bounded observed footprint."""

import math
from dataclasses import dataclass

from lineament_core.infrastructure.execution import check_cancelled

from .postprocess import _length, _point

VERSION = "1.0.0"
MAX_PIXELS = 1_000_000
MAX_LINES = 2_000
MAX_PAIR_PIXELS = 100_000_000


@dataclass(frozen=True, slots=True)
class Density:
    length: object
    count: object


def disk_density(
    valid, transform, metres_per_unit, segments, *, radius_m, cancelled=lambda: False
):
    """Clip finite segments to each observed physical disk."""
    import numpy as np

    check_cancelled(cancelled)

    if (
        valid.ndim != 2
        or valid.dtype != np.bool_
        or not 1 <= valid.size <= MAX_PIXELS
        or not valid.all()
        or not all(
            type(value) in (int, float) and 0 < value < math.inf
            for value in (metres_per_unit, radius_m)
        )
        or not all(map(math.isfinite, transform[:6]))
        or not math.isfinite(transform.determinant)
        or transform.determinant == 0
    ):
        raise ValueError(
            "Density requires a bounded, fully valid projected grid and positive radius"
        )
    distance = radius_m / metres_per_unit
    area = math.pi * radius_m * radius_m
    inverse = ~transform
    pad_x = distance * math.hypot(inverse.a, inverse.b)
    pad_y = distance * math.hypot(inverse.d, inverse.e)
    if not all(0 < value < math.inf for value in (distance, area, pad_x, pad_y)):
        raise ValueError("Density radius exceeds the supported physical range")
    height, width = valid.shape
    ys = np.arange(height)[:, None] + 0.5
    xs = np.arange(width)[None, :] + 0.5
    known = (
        (xs >= pad_x) & (xs <= width - pad_x) & (ys >= pad_y) & (ys <= height - pad_y)
    )
    if not known.any():
        raise ValueError("Density radius leaves no wholly observed disk")
    lengths = np.zeros(valid.shape, dtype=np.float64)
    counts = np.zeros(valid.shape, dtype=np.uint32)
    work = 0
    for index, segment in enumerate(segments):
        check_cancelled(cancelled)
        if index == MAX_LINES:
            raise ValueError("Density candidate budget exceeded")
        start, end = map(_point, segment)
        line_length = _length(start, end)
        # Classify representational tangencies consistently after unit conversion.
        world_bound = max(
            abs(transform.c) + abs(transform.a) * width + abs(transform.b) * height,
            abs(transform.f) + abs(transform.d) * width + abs(transform.e) * height,
            *map(abs, (*start, *end)),
            distance,
        )
        tolerance = 16 * np.finfo(np.float64).eps * world_bound
        if not math.isfinite(tolerance) or tolerance >= distance:
            raise ValueError("Density radius is below coordinate precision")
        a, b = inverse @ start, inverse @ end
        if not all(map(math.isfinite, (*a, *b))):
            raise ValueError("Density candidate cannot be aligned to the grid")
        x0 = max(0, math.floor(min(a[0], b[0]) - pad_x))
        x1 = min(width, math.ceil(max(a[0], b[0]) + pad_x))
        y0 = max(0, math.floor(min(a[1], b[1]) - pad_y))
        y1 = min(height, math.ceil(max(a[1], b[1]) + pad_y))
        if x1 <= x0 or y1 <= y0:
            continue
        work += (x1 - x0) * (y1 - y0)
        if work > MAX_PAIR_PIXELS:
            raise ValueError("Density line/grid work budget exceeded")
        col, row = xs[:, x0:x1], ys[y0:y1]
        local_x = transform.a * col + transform.b * row + (transform.c - start[0])
        local_y = transform.d * col + transform.e * row + (transform.f - start[1])
        ux, uy = (end[0] - start[0]) / line_length, (end[1] - start[1]) / line_length
        along = local_x * ux + local_y * uy
        perpendicular = np.abs(local_x * uy - local_y * ux)
        with np.errstate(over="ignore", invalid="ignore"):
            half_chord = np.sqrt(
                np.maximum(0, distance - perpendicular) * (distance + perpendicular)
            )
            overlap = np.minimum(line_length, along + half_chord) - np.maximum(
                0, along - half_chord
            )
        if not np.isfinite(overlap).all():
            raise ValueError("Density segment clipping exceeds the numeric range")
        active = (
            (perpendicular < distance - tolerance)
            & (overlap > tolerance)
            & known[y0:y1, x0:x1]
        )
        lengths[y0:y1, x0:x1] += np.where(active, overlap * metres_per_unit, 0)
        counts[y0:y1, x0:x1] += active
    with np.errstate(over="ignore", invalid="ignore"):
        length_density = (lengths / area).astype("float32")
        count_density = (counts / area).astype("float32")
    if (
        not np.isfinite(length_density[known]).all()
        or not np.isfinite(count_density[known]).all()
    ):
        raise ValueError("Density exceeds the output range")
    return Density(
        np.ma.array(length_density, mask=~known),
        np.ma.array(count_density, mask=~known),
    )


def export_project_density(
    root, source_id, destination, *, radius_m, cancelled=lambda: False
):
    """Export two physical density measures for one comparable project cohort."""
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from zipfile import ZIP_DEFLATED, ZipFile
    import os

    import numpy as np
    import rasterio
    from rasterio.windows import Window

    from lineament_core.infrastructure.data.manifest import encode
    from lineament_core.infrastructure.execution import digest_file
    from lineament_core.infrastructure.gis.raster import open_tiff, read_dem_samples

    from .ensemble import read_detection_runs

    check_cancelled(cancelled)
    source, path, crs, runs, evidence, coverage, band = read_detection_runs(
        root, source_id
    )
    _, _, width, height = coverage
    if (
        width * height > MAX_PIXELS
        or digest_file(path, cancelled) != source["checksum"]
    ):
        raise ValueError("Density source changed or exceeds the supported window")
    with open_tiff(path) as dataset:
        if dataset.crs != crs:
            raise ValueError("Density source CRS changed")
        window = Window(*coverage)
        samples = read_dem_samples(dataset, band, window)
        transform = dataset.window_transform(window)
        valid = ~np.ma.getmaskarray(samples) & np.isfinite(samples.data)
    if digest_file(path, cancelled) != source["checksum"]:
        raise ValueError("Density source checksum changed during read")
    metres = crs.linear_units_factor[1]
    result = disk_density(
        valid,
        transform,
        metres,
        (line.endpoints for run in runs for line in run.candidates),
        radius_m=radius_m,
        cancelled=cancelled,
    )
    products = {
        "length-density.tif": (result.length, "m/m2"),
        "count-density.tif": (result.count, "1/m2"),
    }
    metadata = {
        "version": VERSION,
        "method": "uniform-physical-disk",
        "radius_m": radius_m,
        "crs": crs.to_wkt(),
        "transform": tuple(transform)[:6],
        "resolution_m": [
            math.hypot(transform.a, transform.d) * metres,
            math.hypot(transform.b, transform.e) * metres,
        ],
        "coverage_source_pixels": coverage,
        "source_asset_id": source_id,
        "source_version_id": source["source_version_id"],
        "source_checksum": source["checksum"],
        "band": band,
        "runs": evidence,
        "counting_unit": "candidate-segment",
        "duplicates": "retained",
        "unobserved_disk": "masked",
        "roundoff": "16-float64-epsilon-times-maximum-coordinate-magnitude",
        "products": {name: unit for name, (_, unit) in products.items()},
    }
    destination = Path(destination)
    with TemporaryDirectory(dir=destination.parent) as temp:
        staging = Path(temp)
        archive_file = staging / "density.zip"
        with ZipFile(archive_file, "x", ZIP_DEFLATED) as archive:
            for name, (values, unit) in products.items():
                check_cancelled(cancelled)
                product = staging / name
                with (
                    rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True),
                    rasterio.open(
                        product,
                        "w",
                        driver="GTiff",
                        width=width,
                        height=height,
                        count=1,
                        dtype="float32",
                        crs=crs,
                        transform=transform,
                        nodata=-1,
                        compress="deflate",
                    ) as dst,
                ):
                    dst.write(values.filled(-1), 1)
                    dst.write_mask(~np.ma.getmaskarray(values))
                    dst.set_band_unit(1, unit)
                archive.write(product, name)
            archive.writestr("metadata.json", encode(metadata))
        check_cancelled(cancelled)
        os.link(archive_file, destination)
