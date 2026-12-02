"""MSC-001 calibrated full-block aggregation on the source projected grid."""

import math
import os
import tempfile
from pathlib import Path

from lineament_core.infrastructure.execution import check_cancelled, notify
from lineament_core.infrastructure.gis.raster import (
    band_calibration,
    open_tiff,
    physical_samples,
    read_dem_samples,
    windows,
)

from .curvature import NODATA

VERSION = "1.0.0"


def scale_grid(width, height, transform, factor):
    from affine import Affine

    if type(factor) is not int or not 1 <= factor <= 16:
        raise ValueError("Scale factor must be an integer from 1 to 16")
    return dict(
        factor=factor,
        method="calibrated-block-mean",
        support="all-valid",
        width=width // factor,
        height=height // factor,
        trailing_columns=width % factor,
        trailing_rows=height % factor,
        transform=list((transform @ Affine.scale(factor))[:6]),
    )


def aggregate_dem(
    source,
    output,
    *,
    factor,
    region=None,
    band=1,
    tile=128,
    memory_bytes=256 * 1024**2,
    cancelled=lambda: False,
    progress=lambda fraction: None,
):
    """Write a calibrated, self-contained Float64 GeoTIFF for one scale."""
    import numpy as np
    import rasterio
    from affine import Affine
    from rasterio.windows import Window

    if type(factor) is not int or not 1 <= factor <= 16:
        raise ValueError("Scale factor must be an integer from 1 to 16")
    if type(tile) is not int or tile < 1:
        raise ValueError("Scale tile size must be a positive integer")
    destination = Path(output)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    check_cancelled(cancelled)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "scale.tif"
        with open_tiff(source) as dataset:
            if type(band) is not int or not 1 <= band <= dataset.count:
                raise ValueError("Selected DEM band does not exist")
            if not dataset.crs or not dataset.crs.is_projected:
                raise ValueError("Scale aggregation requires a projected CRS")
            if np.dtype(dataset.dtypes[band - 1]).kind not in "uif":
                raise ValueError("Scale aggregation requires a real numeric DEM band")
            width, height = dataset.width // factor, dataset.height // factor
            if min(width, height) < 1:
                raise ValueError("Scale factor leaves no complete source block")
            affine = dataset.transform @ Affine.scale(factor)
            column, row = 0, 0
            if region is not None:
                values = (region.col_off, region.row_off, region.width, region.height)
                if any(
                    not math.isfinite(value) or int(value) != value for value in values
                ):
                    raise ValueError("Scale region must use integral grid coordinates")
                column, row, cols, rows = map(int, values)
                if (
                    min(column, row) < 0
                    or min(cols, rows) < 1
                    or column + cols > width
                    or row + rows > height
                ):
                    raise ValueError("Scale region extends outside the complete grid")
                width, height = cols, rows
                affine = affine @ Affine.translation(column, row)
            if not all(map(math.isfinite, affine[:6])) or not (
                math.isfinite(affine.determinant) and affine.determinant != 0
            ):
                raise ValueError(
                    "Scale aggregation requires an invertible finite affine"
                )
            source_pixels = min(width, tile) * min(height, tile) * factor**2
            block_pixels = math.prod(dataset.block_shapes[band - 1])
            if 96 * source_pixels + 16 * block_pixels > memory_bytes:
                raise MemoryError("Scale aggregation working set exceeds budget")
            source_scale, source_offset = band_calibration(dataset, band)
            count = math.ceil(width / tile) * math.ceil(height / tile)
            with (
                rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True),
                rasterio.open(
                    staged,
                    "w",
                    driver="GTiff",
                    width=width,
                    height=height,
                    count=1,
                    dtype="float64",
                    crs=dataset.crs,
                    transform=affine,
                    nodata=NODATA,
                    tiled=True,
                    blockxsize=256,
                    blockysize=256,
                    compress="deflate",
                    BIGTIFF="IF_SAFER",
                ) as output_band,
            ):
                unit = dataset.units[band - 1]
                if unit:
                    output_band.set_band_unit(1, unit)
                output_band.update_tags(
                    algorithm="dem_block_mean",
                    algorithm_version=VERSION,
                    factor=factor,
                    method="calibrated-block-mean",
                    support="all-valid",
                    source_band=band,
                    source_width=dataset.width,
                    source_height=dataset.height,
                    source_band_scale=source_scale,
                    source_band_offset=source_offset,
                    trailing_columns=dataset.width % factor,
                    trailing_rows=dataset.height % factor,
                )
                for index, window in enumerate(windows(width, height, tile), 1):
                    check_cancelled(cancelled)
                    source_window = Window(
                        (window.col_off + column) * factor,
                        (window.row_off + row) * factor,
                        window.width * factor,
                        window.height * factor,
                    )
                    calibrated = physical_samples(
                        read_dem_samples(dataset, band, source_window),
                        source_scale,
                        source_offset,
                    )
                    shape = int(window.height), factor, int(window.width), factor
                    valid = ~np.ma.getmaskarray(calibrated).reshape(shape).any(
                        axis=(1, 3)
                    )
                    with np.errstate(over="ignore", invalid="ignore"):
                        values = (calibrated.data.reshape(shape) / factor**2).sum(
                            axis=(1, 3)
                        )
                    if (
                        not np.isfinite(values[valid]).all()
                        or (values[valid] == NODATA).any()
                    ):
                        raise ValueError(
                            "Scale aggregate exceeds the supported numeric range"
                        )
                    output_band.write(np.where(valid, values, NODATA), 1, window=window)
                    output_band.write_mask(valid, window=window)
                    if index < count:
                        notify(progress, index / count)
            check_cancelled(cancelled)
        os.link(staged, destination)
    notify(progress, 1.0)
