"""Admission and bounded previews for standalone georeferenced geological maps."""

import math
from pathlib import Path

from .raster import open_tiff

_MAX_BLOCK_BYTES = 64 * 1024**2


def _profile(dataset):
    import numpy as np
    from rasterio.enums import ColorInterp

    affine = dataset.transform
    if (
        dataset.crs is None
        or not all(math.isfinite(value) for value in affine[:6])
        or not math.isfinite(affine.determinant)
        or affine.determinant == 0
    ):
        raise ValueError("A geological map requires a known CRS and nonsingular affine")
    colors = dataset.colorinterp
    if colors and colors[0] is ColorInterp.palette:
        if dataset.count != 1 or dataset.dtypes[0] not in ("uint8", "uint16"):
            raise ValueError("Unsupported geological map palette")
        mode, bands = "palette", (1,)
    elif all(
        channel in colors
        for channel in (ColorInterp.red, ColorInterp.green, ColorInterp.blue)
    ):
        bands = tuple(
            colors.index(channel) + 1
            for channel in (ColorInterp.red, ColorInterp.green, ColorInterp.blue)
        )
        if ColorInterp.alpha in colors:
            bands += (colors.index(ColorInterp.alpha) + 1,)
        if dataset.count != len(bands) or any(
            dataset.dtypes[band - 1] != "uint8" for band in bands
        ):
            raise ValueError("Geological RGB maps require byte bands")
        mode = "rgb"
    else:
        raise ValueError("Geological map requires indexed or RGB(A) GeoTIFF colors")
    chunk = sum(
        math.prod(dataset.block_shapes[band - 1])
        * np.dtype(dataset.dtypes[band - 1]).itemsize
        for band in bands
    )
    if chunk > _MAX_BLOCK_BYTES:
        raise ValueError(
            "Geological map block exceeds the 64 MiB preview admission limit"
        )
    return mode, bands


def inspect_geological_raster(path):
    """Read only format, CRS, color layout and display metadata."""
    source = Path(path).resolve(strict=True)
    with open_tiff(source) as dataset:
        mode, bands = _profile(dataset)
        if mode == "palette":
            dataset.colormap(bands[0])
        return source, {
            "crs": dataset.crs.to_wkt(),
            "nodata": dataset.nodata,
            "dtype": dataset.dtypes[0],
        }


def _render_dataset_mask(dataset, band, grid, window, dimensions):
    from xml.sax.saxutils import escape

    from rasterio.io import MemoryFile
    from rasterio.vrt import WarpedVRT

    # Read the validated GeoTIFF's internal mask as a separate raster band.
    # GDAL's RGBA warp otherwise gives the alpha band priority over this mask.
    width, height = dataset.width, dataset.height
    transform = ",".join(map(str, dataset.transform.to_gdal()))
    rectangle = f'xOff="0" yOff="0" xSize="{width}" ySize="{height}"'
    definition = f"""<VRTDataset rasterXSize="{width}" rasterYSize="{height}">
<SRS>{escape(dataset.crs.to_wkt())}</SRS><GeoTransform>{transform}</GeoTransform>
<VRTRasterBand dataType="Byte" band="1"><SimpleSource>
<SourceFilename relativeToVRT="0">{escape(dataset.name)}</SourceFilename>
<SourceBand>mask,{band}</SourceBand><SrcRect {rectangle}/><DstRect {rectangle}/>
</SimpleSource></VRTRasterBand></VRTDataset>"""
    with (
        MemoryFile(definition.encode("utf-8"), ext=".vrt") as memory,
        memory.open(driver="VRT") as mask,
        WarpedVRT(mask, **grid, nodata=0) as aligned,
    ):
        return (
            aligned.read(1, window=window, out_shape=(dimensions[1], dimensions[0]))
            != 0
        )


def render_geological_raster(path, crs, affine, grid_size, window, dimensions):
    import numpy as np
    from rasterio.enums import MaskFlags, Resampling
    from rasterio.vrt import WarpedVRT

    width, height = dimensions
    grid = {
        "crs": crs,
        "transform": affine,
        "width": grid_size[0],
        "height": grid_size[1],
        "resampling": Resampling.nearest,
    }
    with open_tiff(path) as dataset:
        mode, bands = _profile(dataset)
        palette = dataset.colormap(bands[0]) if mode == "palette" else None
        nodata = dataset.nodata
        has_alpha = len(bands) == 4
        with WarpedVRT(
            dataset,
            **grid,
            # Use a sentinel outside the supported unsigned band range
            # so the warp uses the source validity mask where applicable.
            src_nodata=-1,
            add_alpha=not has_alpha,
            **({"dtype": "int16"} if has_alpha else {}),
        ) as aligned:
            data = aligned.read(
                bands,
                window=window,
                out_shape=(len(bands), height, width),
                masked=not has_alpha,
            )
        if has_alpha:
            valid = data[3] > 0
            flags = dataset.mask_flag_enums[bands[0] - 1]
            if MaskFlags.per_dataset in flags and MaskFlags.alpha not in flags:
                valid &= _render_dataset_mask(
                    dataset, bands[0], grid, window, dimensions
                )
        else:
            valid = ~np.ma.getmaskarray(data).any(axis=0)
            data = data.data

    if mode == "palette":
        if nodata is not None:
            valid &= data[0] != nodata
        lookup = np.zeros((2 ** (data.dtype.itemsize * 8), 4), dtype="uint8")
        for index, color in palette.items():
            lookup[index] = color
        rgba = lookup[data[0]]
    else:
        if nodata is not None:
            valid &= ~np.all(data[:3] == nodata, axis=0)
        rgba = np.empty((height, width, 4), dtype="uint8")
        rgba[..., :3] = np.moveaxis(data[:3], 0, -1)
        rgba[..., 3] = data[3] if len(bands) == 4 else 255
    rgba[~valid] = 0
    return rgba
