"""Repeatable local advisory previews over one observed DEM window."""

import math
from dataclasses import asdict

from lineament_core.infrastructure.execution import check_cancelled, notify
from lineament_core.infrastructure.gis.raster import (
    band_calibration,
    open_tiff,
    physical_samples,
    read_dem_samples,
)

from .detection import DESCRIPTOR, detect_dem_window

VERSION = "1.0.0"
_PRESETS = (
    ("sensitive", 20, 60, 12, 12),
    ("balanced", 25, 75, 20, 20),
    ("conservative", 45, 90, 28, 28),
)


def _windows(width, height):
    from rasterio.windows import Window

    w, h = min(width, 256), min(height, 256)
    if min(w, h) < 16:
        raise ValueError("Tuning preview requires at least sixteen pixels per side")
    xmax, ymax = width - w, height - h
    center = (xmax // 2, ymax // 2)
    offsets = [
        (x, y)
        for y in sorted({0, center[1], ymax})
        for x in sorted({0, center[0], xmax})
    ]
    yield Window(*center, w, h)
    for x, y in offsets:
        if (x, y) != center:
            yield Window(x, y, w, h)


def tuning_preview(source, *, band=1, cancelled=lambda: False, progress=lambda _: None):
    import numpy as np

    check_cancelled(cancelled)
    best = None
    with open_tiff(source) as dataset:
        if not dataset.crs or not dataset.crs.is_projected:
            raise ValueError("Tuning preview requires a projected DEM")
        if type(band) is not int or not 1 <= band <= dataset.count:
            raise ValueError("Tuning DEM band does not exist")
        if np.dtype(dataset.dtypes[band - 1]).kind not in "uif":
            raise ValueError("Tuning preview requires a real numeric band")
        scale, offset = band_calibration(dataset, band)
        for window in _windows(dataset.width, dataset.height):
            check_cancelled(cancelled)
            values = physical_samples(
                read_dem_samples(dataset, band, window), scale, offset
            )
            if np.ma.getmaskarray(values).any():
                continue
            low, high = map(float, np.percentile(values.data, (5, 95), method="linear"))
            span = high - low
            if math.isfinite(span) and (best is None or span > best[0]):
                best = span, window
        if best is None:
            raise ValueError("No fully observed tuning preview window found")
        span, window = best
        transform = dataset.window_transform(window)
        factor = dataset.crs.linear_units_factor[1]
        crs = dataset.crs.to_wkt()
    area = abs(transform.determinant) * factor**2 * window.width * window.height
    if not 0 < area < math.inf:
        raise ValueError("Tuning preview area exceeds the numeric range")
    coords = tuple(map(int, window.flatten()))
    notify(progress, 0.15)
    previews = []
    for index, (name, low, high, votes, length) in enumerate(_PRESETS):
        check_cancelled(cancelled)
        parameters = {
            "window": list(coords),
            "band": band,
            "percentile": True,
            "canny": {"sigma": 1, "low": low, "high": high},
            "hough": {
                "rho": 1,
                "theta": math.pi / 180,
                "votes": votes,
                "min_length": length,
                "max_gap": 2,
            },
        }
        options = {key: value for key, value in parameters.items() if key != "window"}
        result = detect_dem_window(
            source,
            window,
            **options,
            cancelled=cancelled,
            progress=lambda fraction: notify(
                progress, 0.15 + (index + fraction) * 0.25
            ),
        )
        length_m = math.fsum(item[1] for item in result.segments)
        density = length_m / (area / 1e6)
        if not math.isfinite(density):
            raise ValueError("Tuning density exceeds the numeric range")
        previews.append(
            {
                "preset": name,
                "algorithm": DESCRIPTOR.algorithm.id,
                "algorithm_version": DESCRIPTOR.algorithm.version,
                "parameters": parameters,
                "opencv": result.opencv_version,
                "thresholds": asdict(result.thresholds),
                "line_count": len(result.segments),
                "total_length_m": length_m,
                "length_m_per_km2": density,
                "projected_lines": [segment for segment, _, _ in result.segments],
            }
        )
    return {
        "version": VERSION,
        "policy": "fixed-preset-comparison",
        "source_crs": crs,
        "window": list(coords),
        "transform": tuple(transform)[:6],
        "band": band,
        "selection_range_p95_minus_p05": span,
        "projected_area_m2": area,
        "suggestions": previews,
    }
