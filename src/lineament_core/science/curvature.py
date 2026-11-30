"""PRE-003 signed physical terrain Laplacian."""

import math
from dataclasses import replace

from lineament_core.application import Parameter, ParameterType
from lineament_core.domain import AlgorithmRef

from .slope import DESCRIPTOR as SLOPE_DESCRIPTOR

VERSION = "1.0.0"
ALGORITHM = "curvature_laplacian"
METHOD = "centred-affine-laplacian"
UNIT = "1/m"
DESCRIPTOR = replace(
    SLOPE_DESCRIPTOR,
    algorithm=AlgorithmRef(ALGORITHM, VERSION),
    input_names=frozenset({"source"}),
    parameters={
        "vertical_metres_per_unit": Parameter(ParameterType.NUMBER),
        "vertical_unit": Parameter(ParameterType.STRING, optional=True),
        "tile": Parameter(ParameterType.INTEGER, 1024),
        "band": Parameter(ParameterType.INTEGER, 1),
    },
    scientific_spec="03_ALGORITHMS/DEM_PROCESSING.md",
)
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
        algorithm=ALGORITHM,
        version=VERSION,
        method=METHOD,
        unit=UNIT,
        dtype="float64",
        nodata=NODATA,
        calculate=lambda data, affine, horizontal, model: laplacian(
            data, affine, horizontal, model.vertical_metres_per_unit
        ),
    )


def provenance(parameters, tile):
    return {**parameters.provenance(tile), "method": METHOD, "output_unit": UNIT}


def validate_output(path, *, unit=UNIT, cancelled=lambda: False):
    import numpy as np
    from rasterio.enums import MaskFlags

    from lineament_core.infrastructure.execution import check_cancelled
    from lineament_core.infrastructure.gis.raster import open_tiff, windows

    with open_tiff(path) as dataset:
        if (
            dataset.dtypes != ("float64",)
            or dataset.units != (unit,)
            or dataset.nodata != NODATA
            or dataset.mask_flag_enums != ([MaskFlags.per_dataset],)
        ):
            raise ValueError(
                "Signed derivative requires float64 and an internal validity mask"
            )
        for window in windows(dataset.width, dataset.height, 1024):
            check_cancelled(cancelled)
            values = dataset.read(1, window=window)
            valid = dataset.read_masks(1, window=window) != 0
            if (
                not np.array_equal(values == NODATA, ~valid)
                or not np.isfinite(values[valid]).all()
            ):
                raise ValueError("Invalid signed derivative sample or mask")
