"""PRE-003 physical Horn slope in degrees."""

import math
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from lineament_core.application import AlgorithmDescriptor, Parameter, ParameterType
from lineament_core.domain import AlgorithmRef
from lineament_core.infrastructure.execution import Cancelled, notify
from lineament_core.infrastructure.gis.raster import (
    band_calibration,
    open_tiff,
    physical_samples,
    read_dem_samples,
    windows,
)

VERSION = "1.0.0"
UNITS = {
    "m": 1.0,
    "metre": 1.0,
    "meter": 1.0,
    "ft": 0.3048,
    "foot": 0.3048,
    "us survey foot": 1200 / 3937,
}


@dataclass(frozen=True)
class SlopeParameters:
    vertical_metres_per_unit: float
    vertical_unit: str | None = None

    def __post_init__(self):
        factor = self.vertical_metres_per_unit
        if type(factor) not in (int, float) or not math.isfinite(factor) or factor <= 0:
            raise ValueError("Vertical conversion must be finite and positive")
        object.__setattr__(self, "vertical_metres_per_unit", float(factor))
        if self.vertical_unit is not None:
            self.resolve_unit(self.vertical_unit)

    def resolve_unit(self, source_unit):
        def factor(unit):
            if not isinstance(unit, str) or unit.strip().lower() not in UNITS:
                raise ValueError("Unknown or missing vertical unit")
            return UNITS[unit.strip().lower()]

        resolved = source_unit or self.vertical_unit
        value = factor(resolved)
        if self.vertical_unit is not None and factor(self.vertical_unit) != value:
            raise ValueError("Explicit vertical unit conflicts with source")
        if not math.isclose(value, self.vertical_metres_per_unit, rel_tol=1e-12):
            raise ValueError("Vertical unit conflicts with conversion")
        return resolved

    def provenance(self, tile):
        return dict(
            method="horn",
            vertical_metres_per_unit=self.vertical_metres_per_unit,
            output_unit="degree",
            mask_policy="all-nine-valid-internal",
            tile_size=tile,
        )


DESCRIPTOR = AlgorithmDescriptor(
    algorithm=AlgorithmRef("slope", VERSION),
    input_names=frozenset({"dem"}),
    output_kinds=frozenset({"raster"}),
    parameters={
        "vertical_metres_per_unit": Parameter(ParameterType.NUMBER),
        "vertical_unit": Parameter(ParameterType.STRING, ""),
        "tile": Parameter(ParameterType.INTEGER, 1024),
    },
    supports_progress=True,
    supports_cancellation=True,
    scientific_spec="docs/science/SLOPE_IMPLEMENTATION_CONTRACT.md",
)


def slope_degrees(data, transform, horizontal_metres_per_unit, parameters):
    """Horn derivatives in raster axes converted with the physical affine inverse transpose."""
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view

    cells = sliding_window_view(
        np.asarray(data.filled(np.nan), dtype="float64"), (3, 3)
    )
    valid = np.isfinite(cells).all(axis=(-2, -1))
    scale = parameters.vertical_metres_per_unit / horizontal_metres_per_unit
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        p = ((cells[..., :, 2] - cells[..., :, 0]) @ np.array([1.0, 2.0, 1.0])) * (
            scale / 8
        )
        q = ((cells[..., 2, :] - cells[..., 0, :]) @ np.array([1.0, 2.0, 1.0])) * (
            scale / 8
        )
        dx = (transform.e * p - transform.d * q) / transform.determinant
        dy = (-transform.b * p + transform.a * q) / transform.determinant
        result = np.degrees(np.arctan(np.hypot(dx, dy)))
    if any(not np.isfinite(value[valid]).all() for value in (dx, dy, result)):
        raise ValueError("Terrain gradient exceeds numerical range")
    return np.where(valid, result, -1).astype("float32")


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
    """Write a new float32 GeoTIFF and report progress in [0, 1]."""
    _run_derivative(
        source,
        output,
        parameters,
        band=band,
        tile=tile,
        memory_bytes=memory_bytes,
        cancelled=cancelled,
        progress=progress,
        algorithm="slope",
        version=VERSION,
        method="horn",
        unit="degree",
        dtype="float32",
        nodata=-1.0,
        calculate=slope_degrees,
    )


def _run_derivative(
    source,
    output,
    parameters,
    *,
    band,
    tile,
    memory_bytes,
    cancelled,
    progress,
    algorithm,
    version,
    method,
    unit,
    dtype,
    nodata,
    calculate,
    prepare=None,
    algorithm_tags=None,
):
    import numpy as np
    import rasterio
    from rasterio.windows import Window

    output = Path(output)
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if type(tile) is not int or tile < 1:
        raise ValueError("Tile size must be a positive integer")
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        staged = Path(temp) / "derivative.tif"
        with open_tiff(source) as src:
            if type(band) is not int or not 1 <= band <= src.count:
                raise ValueError("Selected band does not exist")
            if np.dtype(src.dtypes[band - 1]).kind not in "uif":
                raise ValueError("DEM requires a real numeric band")
            if not src.crs or not src.crs.is_projected:
                raise ValueError("Slope requires a known projected CRS")
            resolved_unit = parameters.resolve_unit(src.units[band - 1])
            band_scale, band_offset = band_calibration(src, band)
            _, factor = src.crs.linear_units_factor
            if (
                not math.isfinite(factor)
                or factor <= 0
                or not all(map(math.isfinite, src.transform[:6]))
                or not math.isfinite(src.transform.determinant)
                or src.transform.determinant == 0
            ):
                raise ValueError("Invalid horizontal scale or transform")
            halo_pixels = 1
            if prepare is not None:
                halo_pixels, calculate = prepare(src.transform, factor)
            if (
                256 * (tile + 2 * halo_pixels) ** 2
                + 16 * math.prod(src.block_shapes[band - 1])
            ) > memory_bytes:
                raise MemoryError("Slope working-set estimate exceeds budget")
            kwargs = dict(
                driver="GTiff",
                width=src.width,
                height=src.height,
                count=1,
                dtype=dtype,
                nodata=nodata,
                crs=src.crs,
                transform=src.transform,
                tiled=True,
                blockxsize=256,
                blockysize=256,
                compress="deflate",
                BIGTIFF="IF_SAFER",
            )
            count = math.ceil(src.height / tile) * math.ceil(src.width / tile)
            with (
                rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True),
                rasterio.open(staged, "w", **kwargs) as dst,
            ):
                dst.set_band_unit(1, unit)
                dst.update_tags(
                    algorithm=algorithm,
                    algorithm_version=version,
                    method=method,
                    tile_size=tile,
                    vertical_unit=resolved_unit,
                    vertical_metres_per_unit=parameters.vertical_metres_per_unit,
                    source_band_scale=band_scale,
                    source_band_offset=band_offset,
                    horizontal_metres_per_unit=factor,
                    **(algorithm_tags or {}),
                )
                for index, window in enumerate(windows(src.width, src.height, tile), 1):
                    if cancelled():
                        raise Cancelled()
                    halo = Window(
                        window.col_off - halo_pixels,
                        window.row_off - halo_pixels,
                        window.width + 2 * halo_pixels,
                        window.height + 2 * halo_pixels,
                    )
                    # Clip the read, then pad outside the actual raster with NaN.
                    clipped = halo.intersection(Window(0, 0, src.width, src.height))
                    arr = np.ma.masked_all(
                        (int(halo.height), int(halo.width)), dtype="float64"
                    )
                    x, y = (
                        int(clipped.col_off - halo.col_off),
                        int(clipped.row_off - halo.row_off),
                    )
                    arr[y : y + int(clipped.height), x : x + int(clipped.width)] = (
                        physical_samples(
                            read_dem_samples(src, band, clipped),
                            band_scale,
                            0.0,
                        )
                    )
                    values = calculate(arr, src.transform, factor, parameters)
                    dst.write(values, 1, window=window)
                    dst.write_mask(
                        (values != nodata).astype("uint8") * 255, window=window
                    )
                    if index < count:
                        notify(progress, index / count)
            if cancelled():
                raise Cancelled()
        # Publish only after the source handle closes and the sidecar check succeeds.
        os.link(staged, output)
    notify(progress, 1.0)


def validate_output(path, *, cancelled=lambda: False):
    """Verify the persisted internal mask and finite degree values in bounded windows."""
    import numpy as np
    from rasterio.enums import MaskFlags

    with open_tiff(path) as dataset:
        if dataset.mask_flag_enums[0] != [MaskFlags.per_dataset]:
            raise ValueError("Slope requires an internal validity mask")
        for window in windows(dataset.width, dataset.height, 1024):
            if cancelled():
                raise Cancelled()
            values = dataset.read(1, window=window)
            valid = dataset.read_masks(1, window=window) != 0
            if (
                not np.isfinite(values[valid]).all()
                or (values[valid] < 0).any()
                or (values[valid] > 90).any()
                or (values[~valid] != -1).any()
            ):
                raise ValueError("Invalid slope samples or mask")
