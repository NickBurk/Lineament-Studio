"""PRE-003 signed residual over a local quadratic terrain background."""

from dataclasses import replace

from lineament_core.domain import AlgorithmRef

from .curvature import NODATA, validate_output as validate_signed_output
from .slope import _run_derivative
from .tpi import (
    DEFAULT_TILE,
    DESCRIPTOR as TPI_DESCRIPTOR,
    MAX_PAIRS,
    _window,
    footprint,
)

ALGORITHM = "local_relief"
VERSION = "1.0.0"
METHOD = "local-quadratic-intercept"
UNIT = "m"
RANK_RATIO = 1e-8
DESCRIPTOR = replace(TPI_DESCRIPTOR, algorithm=AlgorithmRef(ALGORITHM, VERSION))


def provenance(parameters, tile):
    return {
        **parameters.provenance(tile),
        "method": METHOD,
        "output_unit": UNIT,
        "mask_policy": "all-disk-valid-internal",
        "radius_m": parameters.radius_m,
        "fit_order": 2,
        "rank_ratio": RANK_RATIO,
    }


def validate_output(path, *, cancelled=lambda: False):
    validate_signed_output(path, unit=UNIT, cancelled=cancelled)


def support(transform, factor, radius_m):
    """Return the verified physical disk and constant-intercept weights."""
    import numpy as np

    offsets, halo = footprint(transform, factor, radius_m)
    if len(offsets) < 6:
        raise ValueError("LRM quadratic fit requires at least six neighbours")
    rows, cols = np.asarray(offsets, dtype="float64").T
    with np.errstate(over="ignore", invalid="ignore"):
        x = (transform.a * factor / radius_m) * cols + (
            transform.b * factor / radius_m
        ) * rows
        y = (transform.d * factor / radius_m) * cols + (
            transform.e * factor / radius_m
        ) * rows
        design = np.column_stack((np.ones_like(x), x, y, x * x, x * y, y * y))
    if not np.isfinite(design).all():
        raise ValueError("LRM physical support exceeds numeric range")
    u, singular, vh = np.linalg.svd(design, full_matrices=False)
    if singular[-1] < RANK_RATIO * singular[0]:
        raise ValueError("LRM quadratic support is rank deficient or ill-conditioned")
    weights = (vh[:, 0] / singular) @ u.T
    if not np.isfinite(weights).all():
        raise ValueError("Invalid LRM intercept weights")
    return offsets, halo, weights


def window(data, transform, factor, parameters):
    offsets, halo, weights = support(transform, factor, parameters.radius_m)
    return _window(
        data, offsets, halo, parameters.vertical_metres_per_unit, weights=weights
    )


def run(
    source,
    output,
    parameters,
    *,
    band=1,
    tile=DEFAULT_TILE,
    memory_bytes=256 * 1024**2,
    cancelled=lambda: False,
    progress=lambda fraction: None,
):
    def prepare(transform, factor):
        offsets, halo, weights = support(transform, factor, parameters.radius_m)
        if tile * tile * len(offsets) > MAX_PAIRS:
            raise ValueError(
                "LRM work exceeds the sample/neighbor pair budget; reduce tile size"
            )
        return halo, lambda data, affine, horizontal, model: _window(
            data, offsets, halo, model.vertical_metres_per_unit, weights=weights
        )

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
        calculate=None,
        prepare=prepare,
        algorithm_tags={
            "radius_m": parameters.radius_m,
            "fit_order": 2,
            "rank_ratio": RANK_RATIO,
        },
    )
