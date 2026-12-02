"""PRE-003 raw topographic position index with a projected disk footprint."""

import math
from dataclasses import dataclass, replace

from lineament_core.application import Parameter, ParameterType
from lineament_core.domain import AlgorithmRef

from .curvature import DESCRIPTOR as CURVATURE_DESCRIPTOR
from .curvature import NODATA, validate_output as validate_signed_output
from .slope import SlopeParameters

VERSION = "1.0.0"
ALGORITHM = "tpi"
METHOD = "center-minus-physical-disk-mean"
UNIT = "m"
DEFAULT_TILE = 256
DESCRIPTOR = replace(
    CURVATURE_DESCRIPTOR,
    algorithm=AlgorithmRef(ALGORITHM, VERSION),
    parameters={
        **CURVATURE_DESCRIPTOR.parameters,
        "tile": Parameter(ParameterType.INTEGER, DEFAULT_TILE),
        "radius_m": Parameter(ParameterType.NUMBER),
    },
)
MAX_OFFSETS = 4096
MAX_PAIRS = 100_000_000


@dataclass(frozen=True, kw_only=True)
class TPIParameters(SlopeParameters):
    radius_m: float

    def __post_init__(self):
        super().__post_init__()
        if type(self.radius_m) not in (int, float) or not 0 < self.radius_m < math.inf:
            raise ValueError("TPI radius must be finite and positive")
        object.__setattr__(self, "radius_m", float(self.radius_m))


def footprint(transform, horizontal_metres_per_unit, radius_m):
    """Return (row, column) disk offsets and the actual square halo."""
    import numpy as np

    if not 0 < radius_m < math.inf or not 0 < horizontal_metres_per_unit < math.inf:
        raise ValueError("Invalid TPI radius or horizontal conversion")
    with np.errstate(over="ignore", invalid="ignore"):
        affine = (
            np.array([[transform.a, transform.b], [transform.d, transform.e]])
            * horizontal_metres_per_unit
        )
    if not np.isfinite(affine).all():
        raise ValueError("TPI requires a finite horizontal affine")
    singular = np.linalg.svd(affine, compute_uv=False)
    if singular[0] == 0 or singular[1] < 1e-8 * singular[0]:
        raise ValueError("TPI horizontal affine is numerically degenerate")
    inverse = np.linalg.inv(affine)
    lengths = [radius_m * math.hypot(*row) for row in inverse]
    if any(not math.isfinite(length) or length > MAX_OFFSETS for length in lengths):
        raise ValueError("TPI footprint exceeds the bounded offset count")
    cols, rows = map(math.ceil, lengths)
    if (2 * cols + 1) * (2 * rows + 1) - 1 > MAX_OFFSETS:
        raise ValueError("TPI footprint exceeds the bounded offset count")
    offsets = tuple(
        (row, col)
        for row in range(-rows, rows + 1)
        for col in range(-cols, cols + 1)
        if (row or col)
        and math.hypot(
            affine[0, 0] * col + affine[0, 1] * row,
            affine[1, 0] * col + affine[1, 1] * row,
        )
        <= radius_m
    )
    if not offsets:
        raise ValueError("TPI radius contains no neighbouring pixel centres")
    return offsets, max(max(abs(row), abs(col)) for row, col in offsets)


def _window(data, offsets, halo, vertical_metres_per_unit, *, weights=None):
    import numpy as np

    rows, cols = data.shape
    rows -= 2 * halo
    cols -= 2 * halo
    if rows <= 0 or cols <= 0:
        raise ValueError("TPI window has no valid interior")
    if rows * cols * len(offsets) > MAX_PAIRS:
        raise ValueError("TPI work exceeds the sample/neighbor pair budget")
    samples = np.ma.asarray(data, dtype=np.float64).filled(np.nan)
    center = samples[halo : halo + rows, halo : halo + cols]
    valid = np.isfinite(center)
    mean = np.zeros(center.shape, dtype=np.float64)
    with np.errstate(over="ignore", invalid="ignore"):
        for index, (dy, dx) in enumerate(offsets):
            neighbor = samples[
                halo + dy : halo + dy + rows, halo + dx : halo + dx + cols
            ]
            valid &= np.isfinite(neighbor)
            difference = center - neighbor
            mean += (
                difference / len(offsets)
                if weights is None
                else difference * weights[index]
            )
        mean *= vertical_metres_per_unit
    if not np.isfinite(mean[valid]).all() or (mean[valid] == NODATA).any():
        raise ValueError("TPI exceeds the supported numeric range")
    return np.where(valid, mean, NODATA)


def window(data, transform, horizontal_metres_per_unit, parameters):
    offsets, halo = footprint(
        transform, horizontal_metres_per_unit, parameters.radius_m
    )
    return _window(data, offsets, halo, parameters.vertical_metres_per_unit)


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
    from .slope import _run_derivative

    def prepare(transform, horizontal):
        offsets, halo = footprint(transform, horizontal, parameters.radius_m)
        if tile * tile * len(offsets) > MAX_PAIRS:
            raise ValueError(
                "TPI work exceeds the sample/neighbor pair budget; reduce tile size"
            )
        return halo, lambda data, affine, factor, model: _window(
            data, offsets, halo, model.vertical_metres_per_unit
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
            "support": "all-valid-center-excluded",
        },
    )


def provenance(parameters, tile):
    return {
        **parameters.provenance(tile),
        "method": METHOD,
        "output_unit": UNIT,
        "mask_policy": "all-disk-valid-internal",
        "radius_m": parameters.radius_m,
    }


def validate_output(path, *, cancelled=lambda: False):
    validate_signed_output(path, unit=UNIT, cancelled=cancelled)
