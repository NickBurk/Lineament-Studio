"""LSM bounded component aggregation and physical distance support."""

import math
from dataclasses import dataclass

from lineament_core.infrastructure.execution import check_cancelled

from .postprocess import _length, _point

VERSION = "1.0.0"
FULL_VERSION = "1.1.0"
COMPONENTS = ("I", "D", "S", "M")
MAX_PIXELS = 1_000_000
MAX_GROUPS = 256
MAX_SEGMENTS = 2000
MAX_PAIR_PIXELS = 100_000_000


@dataclass(frozen=True)
class Component:
    samples: object
    transform: object
    crs: object


@dataclass(frozen=True)
class Support:
    score: object
    disagreement: object
    weights: dict


def combine(components, weights=None):
    """Combine exact common-grid normalized components with explicit NoData."""
    import numpy as np
    from rasterio.crs import CRS

    configured = dict.fromkeys(COMPONENTS, 0.25) if weights is None else dict(weights)
    if set(components) - set(COMPONENTS) or set(configured) - set(COMPONENTS):
        raise ValueError("Unknown LSM component")
    if any(
        type(value) not in (float, int) or not 0 <= value < math.inf
        for value in configured.values()
    ):
        raise ValueError("LSM weights must be finite and nonnegative")
    active = {
        name: configured.get(name, 0)
        for name in COMPONENTS
        if name in components and configured.get(name, 0) > 0
    }
    if not active:
        raise ValueError("LSM needs at least one enabled component")
    divisor = max(active.values())
    relative = {name: weight / divisor for name, weight in active.items()}
    total = sum(relative.values())
    normalized = {name: value / total for name, value in relative.items()}

    first = components[next(iter(active))]
    samples = np.ma.asarray(first.samples)
    shape = samples.shape
    if len(shape) != 2 or not 1 <= samples.size <= MAX_PIXELS:
        raise ValueError("LSM grid exceeds the supported window profile")
    crs = CRS.from_user_input(first.crs)
    valid = np.ones(shape, dtype=bool)
    low = np.ones(shape, dtype=np.float64)
    high = np.zeros(shape, dtype=np.float64)
    score = np.zeros(shape, dtype=np.float64)
    for name, weight in normalized.items():
        component = components[name]
        samples = np.ma.asarray(component.samples, dtype=np.float64)
        if (
            samples.shape != shape
            or component.transform != first.transform
            or CRS.from_user_input(component.crs) != crs
        ):
            raise ValueError("LSM components must share shape, affine and CRS")
        known = ~np.ma.getmaskarray(samples) & np.isfinite(samples.data)
        if np.any(known & ((samples.data < 0) | (samples.data > 1))):
            raise ValueError("Known LSM component samples must be in [0,1]")
        valid &= known
        values = np.where(known, samples.data, 0)
        low = np.minimum(low, values)
        high = np.maximum(high, values)
        score += weight * values
    return Support(
        np.ma.array(np.clip(score * 100, 0, 100).astype("float32"), mask=~valid),
        np.ma.array(((high - low) * 100).astype("float32"), mask=~valid),
        normalized,
    )


def line_component(
    valid,
    transform,
    metres_per_unit,
    groups,
    *,
    sigma_m,
    cutoff_m,
    cancelled=lambda: False,
):
    """Pool each eligible group's strongest finite-segment support, then average."""
    import numpy as np

    if (
        valid.ndim != 2
        or valid.dtype != np.bool_
        or not 1 <= valid.size <= MAX_PIXELS
        or any(
            type(value) not in (float, int) or not 0 < value < math.inf
            for value in (metres_per_unit, sigma_m, cutoff_m)
        )
        or not all(map(math.isfinite, transform[:6]))
        or not math.isfinite(transform.determinant)
        or transform.determinant == 0
    ):
        raise ValueError("Invalid LSM line grid or physical distance parameters")
    sigma, cutoff = sigma_m / metres_per_unit, cutoff_m / metres_per_unit
    inverse = ~transform
    pad_x = cutoff * math.hypot(inverse.a, inverse.b)
    pad_y = cutoff * math.hypot(inverse.d, inverse.e)
    if (
        not all(map(math.isfinite, (sigma, cutoff, pad_x, pad_y)))
        or min(sigma, cutoff) <= 0
    ):
        raise ValueError("LSM distances exceed the supported coordinate range")
    gathered = {}
    count = 0
    for label, segments in groups:
        check_cancelled(cancelled)
        if type(label) is not str or not label:
            raise ValueError("LSM groups require explicit labels")
        if label not in gathered:
            if len(gathered) == MAX_GROUPS:
                raise ValueError("LSM group count exceeds the supported profile")
            gathered[label] = []
        for line in segments:
            if count == MAX_SEGMENTS:
                raise ValueError("LSM line count exceeds the supported profile")
            start, end = map(_point, line)
            length = _length(start, end)
            gathered[label].append((start, end, length))
            count += 1
    if not gathered:
        return None

    score = np.zeros(valid.shape, dtype=np.float64)
    height, width = valid.shape
    work = 0
    for key in sorted(gathered):
        check_cancelled(cancelled)
        strongest = np.zeros(valid.shape, dtype=np.float64)
        for start, end, length in gathered[key]:
            check_cancelled(cancelled)
            a, b = inverse @ start, inverse @ end
            if not all(map(math.isfinite, (*a, *b))):
                raise ValueError("LSM line cannot be projected onto the grid")
            left = max(0, math.floor(min(a[0], b[0]) - pad_x))
            top = max(0, math.floor(min(a[1], b[1]) - pad_y))
            right = min(width, math.ceil(max(a[0], b[0]) + pad_x))
            bottom = min(height, math.ceil(max(a[1], b[1]) + pad_y))
            if right <= left or bottom <= top:
                continue
            work += (right - left) * (bottom - top)
            if work > MAX_PAIR_PIXELS:
                raise ValueError("LSM line/grid sample budget exceeded")
            cols = np.arange(left, right, dtype=np.float64)[None, :] + 0.5
            rows = np.arange(top, bottom, dtype=np.float64)[:, None] + 0.5
            rx = transform.a * cols + transform.b * rows + (transform.c - start[0])
            ry = transform.d * cols + transform.e * rows + (transform.f - start[1])
            ux, uy = (end[0] - start[0]) / length, (end[1] - start[1]) / length
            projection = np.clip(rx * ux + ry * uy, 0, length)
            distance = np.hypot(rx - projection * ux, ry - projection * uy)
            if not np.isfinite(distance).all():
                raise ValueError(
                    "LSM line distance exceeds the supported numeric range"
                )
            with np.errstate(over="ignore"):
                evidence = np.where(
                    distance <= cutoff, np.exp(-0.5 * (distance / sigma) ** 2), 0
                )
            target = strongest[top:bottom, left:right]
            np.maximum(target, evidence, out=target)
        score += strongest / len(gathered)
    return np.ma.array(np.clip(score, 0, 1), mask=~valid)


def export_project_support(
    root,
    source_id,
    destination,
    *,
    sigma_m,
    cutoff_m,
    full=False,
    cancelled=lambda: False,
):
    """Export a support archive for one comparable set of completed detections."""
    import json
    import os
    import tempfile
    import zipfile
    from pathlib import Path

    import numpy as np
    import rasterio
    from affine import Affine
    from rasterio.windows import Window

    from lineament_core.infrastructure.data.manifest import checksum
    from lineament_core.infrastructure.gis.raster import (
        band_calibration,
        open_tiff,
        physical_samples,
        read_dem_samples,
    )

    from .ensemble import read_detection_runs
    from .slope import UNITS, SlopeParameters
    from .support_evidence import directional_groups, morphometric_support

    source, source_path, crs, runs, evidence, coverage, band = read_detection_runs(
        root, source_id
    )
    if full and (
        len({item.family for item in runs}) < 2
        or len({item.scale for item in runs}) < 2
    ):
        raise ValueError(
            "Full LSM requires at least two detector families and two scales"
        )
    col, row, width, height = coverage
    check_cancelled(cancelled)
    if width * height > MAX_PIXELS:
        raise ValueError(
            "Support map exceeds the bounded one-million-pixel source window"
        )
    if checksum(source_path) != source["checksum"]:
        raise ValueError("Support map source checksum changed")
    with open_tiff(source_path) as dataset:
        if dataset.crs != crs:
            raise ValueError("Support map source CRS changed")
        samples = read_dem_samples(dataset, band, Window(*coverage))
        transform = dataset.transform @ Affine.translation(col, row)
        valid = ~np.ma.getmaskarray(samples) & np.isfinite(samples.data)
        if full:
            if min(width, height) < 3 or not valid.all():
                raise ValueError(
                    "Full LSM requires a fully valid three-by-three DEM window"
                )
            scale, offset = band_calibration(dataset, band)
            unit = dataset.units[band - 1]
            vertical = UNITS.get(unit.strip().lower()) if unit else None
            if vertical is None:
                raise ValueError("Full LSM requires a supported source vertical unit")
            SlopeParameters(vertical).resolve_unit(unit)
    if checksum(source_path) != source["checksum"]:
        raise ValueError("Support map source checksum changed during read")
    factor = crs.linear_units_factor[1]
    result_components = {}
    derived = {}
    version = FULL_VERSION if full else VERSION
    for label, attribute in (("D", "family"), ("S", "scale")):
        groups = (
            (getattr(item, attribute), (line.endpoints for line in item.candidates))
            for item in runs
        )
        result_components[label] = Component(
            line_component(
                valid,
                transform,
                factor,
                groups,
                sigma_m=sigma_m,
                cutoff_m=cutoff_m,
                cancelled=cancelled,
            ),
            transform,
            crs,
        )
    if full:
        derived["source_calibration"] = {
            "scale": scale,
            "offset_excluded_from_derivatives": offset,
            "vertical_unit": unit,
            "vertical_metres_per_unit": vertical,
            "horizontal_metres_per_unit": factor,
        }
        interior = valid.copy()
        interior[[0, -1], :] = False
        interior[:, [0, -1]] = False
        directions = derived["I"] = {}
        direction = line_component(
            interior,
            transform,
            factor,
            directional_groups(
                physical_samples(samples, scale, 0),
                transform,
                factor,
                vertical,
                directions,
                cancelled,
            ),
            sigma_m=sigma_m,
            cutoff_m=cutoff_m,
            cancelled=cancelled,
        )
        check_cancelled(cancelled)
        morphometric, derived["M"] = morphometric_support(
            samples, scale, transform, factor, vertical
        )
        terrain = np.ma.masked_all(interior.shape, dtype=np.float64)
        terrain[1:-1, 1:-1] = morphometric
        result_components["I"] = Component(direction, transform, crs)
        result_components["M"] = Component(terrain, transform, crs)
    result = combine(result_components)
    layers = {
        "LSM_DEM.tif": result.score,
        "LSM_DISAGREEMENT.tif": result.disagreement,
        **{
            f"LSM_{label}.tif": item.samples * 100
            for label, item in result_components.items()
        },
    }

    destination = Path(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        folder = Path(temp)
        for filename, values in layers.items():
            check_cancelled(cancelled)
            path = folder / filename
            with (
                rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True),
                rasterio.open(
                    path,
                    "w",
                    driver="GTiff",
                    width=width,
                    height=height,
                    count=1,
                    dtype="float32",
                    crs=crs,
                    transform=transform,
                    nodata=-1,
                    tiled=True,
                    blockxsize=256,
                    blockysize=256,
                    compress="deflate",
                ) as output,
            ):
                output.write(values.astype("float32").filled(-1), 1)
                output.write_mask(~np.ma.getmaskarray(values))
                output.update_tags(
                    profile="bounded-line-support", profile_version=version
                )
        valid_scores = result.score.compressed()
        metadata = {
            "version": version,
            "profile": "bounded-line-support",
            "source_asset_id": source_id,
            "source_version_id": source["source_version_id"],
            "source_checksum": source["checksum"],
            "coverage_source_pixels": coverage,
            "band": band,
            "sigma_m": sigma_m,
            "cutoff_m": cutoff_m,
            "weights": result.weights,
            "disabled_components": [
                label for label in COMPONENTS if label not in result_components
            ],
            "runs": evidence,
            "statistics": {
                "count": int(valid_scores.size),
                "minimum": float(valid_scores.min()) if valid_scores.size else None,
                "maximum": float(valid_scores.max()) if valid_scores.size else None,
                "mean": float(valid_scores.mean(dtype="float64"))
                if valid_scores.size
                else None,
            },
        }
        if full:
            metadata["component_provenance"] = derived
        staged = folder / "support.zip"
        with zipfile.ZipFile(staged, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name in layers:
                archive.write(folder / name, name)
            archive.writestr(
                "metadata.json", json.dumps(metadata, allow_nan=False, indent=2)
            )
        check_cancelled(cancelled)
        os.link(staged, destination)
