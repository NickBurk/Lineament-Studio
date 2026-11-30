"""PRE-003 signed physical terrain Laplacian."""

import math

VERSION = "1.0.0"
NODATA = -float.fromhex("0x1.fffffffffffffp+1023")


def laplacian(data, transform, horizontal_metres_per_unit, vertical_metres_per_unit):
    """Return signed inverse metres on the valid interior of the input window."""
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view

    for scale in (horizontal_metres_per_unit, vertical_metres_per_unit):
        if type(scale) not in (int, float) or not 0 < scale < math.inf:
            raise ValueError("Curvature requires finite positive unit factors")
    affine = np.array(
        [[transform.a, transform.b], [transform.d, transform.e]], dtype=np.float64
    )
    with np.errstate(over="ignore", invalid="ignore"):
        affine *= horizontal_metres_per_unit
    if not np.isfinite(affine).all():
        raise ValueError("Curvature requires a finite horizontal affine")
    singular_values = np.linalg.svd(affine, compute_uv=False)
    if singular_values[0] == 0 or singular_values[1] < 1e-8 * singular_values[0]:
        raise ValueError("Curvature horizontal affine is numerically degenerate")
    inverse = np.linalg.inv(affine)
    # tr(A^-T H A^-1) = sum of H element products with A^-1 A^-T.
    with np.errstate(over="ignore", invalid="ignore"):
        metric = inverse @ inverse.T
    if (
        not np.isfinite(metric).all()
        or (metric.diagonal() < np.finfo(np.float64).tiny).any()
    ):
        raise ValueError("Curvature affine scaling exceeds float64")

    samples = np.ma.asarray(data, dtype=np.float64).filled(np.nan)
    if samples.ndim != 2 or min(samples.shape) < 3:
        raise ValueError("Curvature requires a three by three input stencil")
    cells = sliding_window_view(samples, (3, 3))
    valid = np.isfinite(cells).all(axis=(-2, -1))
    centre = cells[..., 1, 1]
    with np.errstate(over="ignore", invalid="ignore"):

        def centred(row, col):
            return (cells[..., row, col] - centre) * vertical_metres_per_unit

        cc = centred(1, 2) + centred(1, 0)
        rr = centred(2, 1) + centred(0, 1)
        cr = (centred(2, 2) - centred(0, 2) - centred(2, 0) + centred(0, 0)) / 4
        result = cc * metric[0, 0] + rr * metric[1, 1] + 2 * cr * metric[0, 1]
    if not np.isfinite(result[valid]).all() or (result[valid] == NODATA).any():
        raise ValueError("Curvature exceeds the supported numeric range")
    return np.where(valid, result, NODATA)


def run(
    source,
    output,
    parameters,
    *,
    band=1,
    tile=1024,
    memory_bytes=6 * 1024**3,
    cancelled=lambda: False,
    progress=lambda fraction: None,
):
    """Write one signed float64 GeoTIFF with the shared derivative runner."""
    from .slope import _run_derivative

    _run_derivative(
        source,
        output,
        parameters,
        band=band,
        tile=tile,
        memory_bytes=memory_bytes,
        cancelled=cancelled,
        progress=progress,
        algorithm="curvature_laplacian",
        version=VERSION,
        method="centred-affine-laplacian",
        unit="1/m",
        dtype="float64",
        nodata=NODATA,
        calculate=lambda data, affine, horizontal, model: laplacian(
            data, affine, horizontal, model.vertical_metres_per_unit
        ),
    )
