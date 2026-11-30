import math

import numpy as np
import pytest
from affine import Affine

from lineament_core.science.curvature import NODATA
from lineament_core.science.tpi import TPIParameters, footprint, run, window


def test_affine_disk_and_scalar_oracle():
    transform = Affine(2, 1, 0, 0, -2, 0)
    offsets, halo = footprint(transform, 1, math.sqrt(5))
    assert offsets == ((-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0))
    assert halo == 1
    assert footprint(transform, 1, 2)[0] == ((0, -1), (0, 1))
    rows, cols = np.indices((13, 13))
    samples = rows**2 + rows * cols + 3 * cols**2
    params = TPIParameters(vertical_metres_per_unit=0.5, radius_m=math.sqrt(5))
    result = window(samples, transform, 1, params)
    expected = [
        [
            0.5
            * (samples[y, x] - sum(samples[y + dy, x + dx] for dy, dx in offsets) / 6)
            for x in range(1, 12)
        ]
        for y in range(1, 12)
    ]
    np.testing.assert_allclose(result, expected, rtol=0, atol=1e-10)
    np.testing.assert_array_equal(window(samples + 200, transform, 1, params), result)
    np.testing.assert_allclose(
        window(10 + 3 * rows + 5 * cols, transform, 1, params), 0, atol=1e-10
    )


def test_full_support_and_limits():
    params = TPIParameters(vertical_metres_per_unit=1, radius_m=1)
    values = np.ma.array(np.zeros((9, 9)), mask=False)
    values[4, 4] = 2
    actual = window(values, Affine.identity(), 1, params)
    assert actual[3, 3] == 2 and actual[3, 2] == -0.5
    values.mask[4, 4] = True
    assert np.count_nonzero(window(values, Affine.identity(), 1, params) == NODATA) == 5
    with pytest.raises(ValueError, match="offset count"):
        footprint(Affine.identity(), 1, 1e9)
    with pytest.raises(ValueError, match="no neighbouring"):
        footprint(Affine.identity(), 1, 0.25)


def test_tiled_tpi_preserves_geometry_and_full_support(tmp_path):
    import rasterio
    from rasterio.enums import MaskFlags

    rows, cols = np.indices((11, 13))
    transform = Affine(2, 1, 500000, 0, -2, 5500000)
    source = tmp_path / "input.tif"
    values = rows**2 + cols**2
    values[4, 5] = -9999
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=13,
        height=11,
        count=1,
        dtype="int16",
        crs="EPSG:32633",
        transform=transform,
        nodata=-9999,
    ) as dataset:
        dataset.write(values.astype("int16"), 1)
        dataset.set_band_unit(1, "m")
    params = TPIParameters(vertical_metres_per_unit=1, radius_m=4)
    readings = []
    for tile_size in (3, 64):
        path = tmp_path / f"tpi-{tile_size}.tif"
        run(source, path, params, tile=tile_size)
        with rasterio.open(path) as dataset:
            assert dataset.transform == transform
            assert dataset.nodata == NODATA
            assert dataset.mask_flag_enums == ([MaskFlags.per_dataset],)
            assert dataset.units == ("m",)
            np.testing.assert_array_equal(
                dataset.read(1) == NODATA, dataset.read_masks(1) == 0
            )
            assert dataset.tags()["radius_m"] == "4.0"
            assert dataset.read(1)[4, 5] == NODATA
            readings.append(dataset.read(1))
    np.testing.assert_array_equal(*readings)
