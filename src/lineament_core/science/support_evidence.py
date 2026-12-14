"""Directional and morphometric evidence for bounded four-component LSM."""

import math
from dataclasses import asdict

from lineament_core.infrastructure.execution import check_cancelled
from lineament_core.infrastructure.gis.raster import physical_samples

from . import curvature, slope
from .canny import hough_pixel_segments, percentile_edges, projected_segments
from .hillshade import DEFAULT_AZIMUTHS, Illumination, shade

_CANNY = {"sigma": 1, "low": 25, "high": 75}
_HOUGH = {"rho": 1, "theta": math.pi / 180, "votes": 20, "min_length": 20, "max_gap": 2}


def directional_groups(
    samples,
    transform,
    metres,
    vertical,
    evidence,
    cancelled,
    *,
    extra_inset=0,
):
    """Use the same rendering and detector for every eligible direction."""
    import cv2
    import numpy as np
    from affine import Affine

    if type(extra_inset) is not int or extra_inset < 0:
        raise ValueError("Directional inset must be a nonnegative integer")
    interior = transform @ Affine.translation(1 + extra_inset, 1 + extra_inset)
    evidence.update(
        method="horn-lambertian-canny-hough",
        altitude=45,
        z_factor=1,
        intensity_range=[0, 1],
        fixed_intensity_conversion="round-even-times-255",
        canny=_CANNY.copy(),
        hough=_HOUGH.copy(),
        opencv=cv2.__version__,
        directions=[],
    )
    for azimuth in DEFAULT_AZIMUTHS:
        check_cancelled(cancelled)
        pixels = shade(
            samples, transform, metres, Illumination(azimuth, vertical, 1, 45)
        )
        if (pixels < 0).any():
            raise ValueError("Directional LSM requires a fully valid stencil interior")
        if extra_inset:
            pixels = pixels[extra_inset:-extra_inset, extra_inset:-extra_inset]
        edges, thresholds = percentile_edges(
            np.rint(pixels.astype(np.float64) * 255).astype("uint8"), **_CANNY
        )
        check_cancelled(cancelled)
        candidates = tuple(
            line
            for line, _, _ in projected_segments(
                hough_pixel_segments(edges, **_HOUGH),
                interior,
                horizontal_metres_per_unit=metres,
            )
        )
        evidence["directions"].append(
            {
                "azimuth": azimuth,
                "count": len(candidates),
                "thresholds": asdict(thresholds),
            }
        )
        yield str(azimuth), candidates


def morphometric_support(raw, scale, transform, metres, vertical):
    """Return one normalized interior array and its physical/numeric evidence."""
    import numpy as np

    samples = physical_samples(raw, scale, 0)
    if np.ma.getmaskarray(samples).any():
        raise ValueError("Morphometric LSM requires a fully valid source window")
    inclination = slope.slope_degrees(
        samples, transform, metres, slope.SlopeParameters(vertical)
    )
    laplacian = np.abs(curvature.laplacian(samples, transform, metres, vertical))
    # Infinity-norm bound for source quantization and Float64 calibrated arithmetic.
    maximum = float(np.max(np.abs(raw.data.astype(np.float64))))
    source_dtype = raw.dtype
    precision = np.finfo(source_dtype) if source_dtype.kind == "f" else None
    source_error = max(precision.eps * maximum, precision.tiny) if precision else 0
    calibrated_error = (
        source_error * scale + 4 * np.finfo(np.float64).eps * max(1, maximum * scale)
    ) * vertical
    horizontal = (
        np.array([[transform.a, transform.b], [transform.d, transform.e]]) * metres
    )
    inverse = np.linalg.inv(horizontal)
    with np.errstate(over="ignore", invalid="ignore"):
        metric = inverse @ inverse.T
        bound = calibrated_error * (
            4 * (metric[0, 0] + metric[1, 1]) + 2 * abs(metric[0, 1])
        )
    if not math.isfinite(bound):
        raise ValueError("Morphometric LSM precision bound exceeds the numeric range")
    effective = np.maximum(0, laplacian - bound)
    denominator = float(np.percentile(effective, 95, method="linear"))
    normalized = np.zeros_like(effective)
    if denominator > 0:
        # Saturate before dividing to avoid overflow on a small denominator.
        normalized = np.minimum(effective, denominator) / denominator
    support = (np.sin(np.deg2rad(inclination.astype(np.float64))) + normalized) / 2
    return support, {
        "slope": "sin-physical-horn-degrees",
        "laplacian": "absolute-physical-affine-laplacian",
        "source_dtype": source_dtype.name,
        "error_bound_per_m": float(bound),
        "raw_p95_per_m": float(np.percentile(laplacian, 95, method="linear")),
        "effective_p95_per_m": denominator,
        "zero_effective_p95": denominator == 0,
        "weights": {"slope": 0.5, "laplacian": 0.5},
    }
