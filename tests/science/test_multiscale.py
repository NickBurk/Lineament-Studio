import numpy as np
import pytest
import rasterio
from affine import Affine
from rasterio.enums import MaskFlags

from lineament_core.infrastructure.execution import Cancelled
from lineament_core.science.curvature import NODATA
from lineament_core.science.multiscale import aggregate_dem


@pytest.fixture
def dem(tmp_path):
    transform = Affine(2, 1, 500000, 1, -3, 5500000)
    values = np.arange(11 * 13, dtype="int16").reshape(11, 13)
    values[3, 3] = -9999
    path = tmp_path / "dem.tif"
    with rasterio.open(
        path,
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
        dataset.write(values, 1)
        dataset.scales = (0.25,)
        dataset.offsets = (50,)
        dataset.set_band_unit(1, "m")
    return path, values, transform


@pytest.mark.parametrize("factor", [1, 2, 4])
def test_scales_match_independent_block_oracle(dem, tmp_path, factor):
    source, raw, transform = dem
    reference = []
    for row in range(raw.shape[0] // factor):
        values = []
        for col in range(raw.shape[1] // factor):
            block = raw[
                row * factor : (row + 1) * factor, col * factor : (col + 1) * factor
            ]
            values.append(
                NODATA
                if -9999 in block
                else sum(float(value) * 0.25 + 50 for value in block.flat) / block.size
            )
        reference.append(values)
    observed = []
    for tile in (2, 16):
        path = tmp_path / f"scale-{tile}.tif"
        aggregate_dem(source, path, factor=factor, tile=tile)
        with rasterio.open(path) as output:
            assert output.transform == transform @ Affine.scale(factor)
            assert output.crs.to_epsg() == 32633
            assert output.dtypes == ("float64",)
            assert output.scales == (1,) and output.offsets == (0,)
            assert output.units == ("m",)
            assert output.mask_flag_enums == ([MaskFlags.per_dataset],)
            assert output.files == [str(path)]
            assert output.tags()["trailing_rows"] == str(raw.shape[0] % factor)
            assert output.tags()["trailing_columns"] == str(raw.shape[1] % factor)
            values = output.read(1)
            np.testing.assert_array_equal(values == NODATA, output.read_masks(1) == 0)
            np.testing.assert_array_equal(values, reference)
            observed.append(values)
    np.testing.assert_array_equal(*observed)


def test_scale_cancel_and_incomplete_grid_leave_no_output(dem, tmp_path):
    source, _, _ = dem
    path = tmp_path / "scale.tif"
    progress = []
    with pytest.raises(Cancelled):
        aggregate_dem(
            source,
            path,
            factor=2,
            tile=2,
            progress=progress.append,
            cancelled=lambda: bool(progress),
        )
    assert 0 < progress[0] < 1 and not path.exists()
    with pytest.raises(ValueError, match="complete source block"):
        aggregate_dem(source, path, factor=16)
    assert not path.exists()


def test_selected_region_keeps_global_block_alignment(dem, tmp_path):
    from rasterio.windows import Window

    source, raw, transform = dem
    path = tmp_path / "region.tif"
    aggregate_dem(source, path, factor=2, region=Window(2, 1, 3, 2), tile=1)
    with rasterio.open(path) as output:
        assert output.transform == transform @ Affine.scale(2) @ Affine.translation(
            2, 1
        )
        assert (output.width, output.height) == (3, 2)
        assert output.read(1)[0, 0] == np.mean(raw[2:4, 4:6] * 0.25 + 50)


def test_maximum_factor_works_at_default_tile_budget(tmp_path):
    source = tmp_path / "large-grid.tif"
    transform = Affine(2, 0, 500000, 0, -2, 5500000)
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=2048,
        height=2048,
        count=1,
        dtype="uint8",
        crs="EPSG:32633",
        transform=transform,
        tiled=True,
    ) as dataset:
        dataset.write(np.full((2048, 2048), 20, dtype="uint8"), 1)
    output = tmp_path / "scale16.tif"
    aggregate_dem(source, output, factor=16)
    with rasterio.open(output) as dataset:
        assert (dataset.height, dataset.width) == (128, 128)
        assert dataset.transform == transform @ Affine.scale(16)
        np.testing.assert_array_equal(dataset.read(1), np.full((128, 128), 20))
