import numpy as np
import pytest
from affine import Affine

from lineament_core.science.curvature import NODATA
from lineament_core.science.lrm import support, window
from lineament_core.science.tpi import TPIParameters


def test_lrm_analytical_quadratic_and_scalar_oracle():
    rows, cols = np.indices((15, 17), dtype=float)
    affine = Affine(2, 0.5, 0, 0.25, -2, 0)
    x = 2 * cols + 0.5 * rows
    y = 0.25 * cols - 2 * rows
    surface = 100 + 3 * x - 2 * y + x * x + x * y - 0.5 * y * y
    params = TPIParameters(vertical_metres_per_unit=0.5, radius_m=5)
    np.testing.assert_allclose(window(surface, affine, 1, params), 0, atol=1e-10)
    surface[7, 8] += 8
    offsets, halo, _ = support(affine, 1, params.radius_m)
    detected = window(surface, affine, 1, params)
    assert detected[7 - halo, 8 - halo] == pytest.approx(4, abs=1e-10)
    design = []
    samples = []
    for dy, dx in offsets:
        xx = 2 * dx + 0.5 * dy
        yy = 0.25 * dx - 2 * dy
        design.append([1, xx, yy, xx**2, xx * yy, yy**2])
        samples.append(surface[6 + dy, 8 + dx])
    fitted = np.linalg.lstsq(design, samples, rcond=None)[0][0]
    assert detected[6 - halo, 8 - halo] == pytest.approx(
        (surface[6, 8] - fitted) * 0.5, abs=1e-10
    )
    np.testing.assert_array_equal(detected, window(surface + 400, affine, 1, params))


def test_lrm_requires_full_support_and_full_rank():
    params = TPIParameters(vertical_metres_per_unit=1, radius_m=3)
    sample = np.ma.array(np.ones((11, 11)), mask=False)
    sample.mask[5, 5] = True
    detected = window(sample, Affine.identity(), 1, params)
    assert detected[2, 2] == NODATA
    assert detected[2, 1] == NODATA
    with pytest.raises(ValueError, match="rank deficient"):
        support(Affine.scale(1, 10), 1, 3)


def test_lrm_geotiff_tile_equivalence(tmp_path):
    import rasterio

    from lineament_core.science.lrm import run, validate_output

    rows, cols = np.indices((13, 15))
    surface = (rows**2 + cols**2).astype("float64")
    surface[6, 7] += 5
    source = tmp_path / "quadratic.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=15,
        height=13,
        count=1,
        dtype="float64",
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as dataset:
        dataset.write(surface, 1)
        dataset.set_band_unit(1, "m")
    output = []
    for tile in (3, 64):
        path = tmp_path / f"relief-{tile}.tif"
        run(
            source,
            path,
            TPIParameters(vertical_metres_per_unit=1, radius_m=5),
            tile=tile,
        )
        validate_output(path)
        with rasterio.open(path) as dataset:
            values = dataset.read(1)
            assert values[6, 7] == pytest.approx(5, abs=1e-10)
            assert values[0, 0] == NODATA
            assert dataset.tags()["fit_order"] == "2"
            output.append(values)
    np.testing.assert_array_equal(*output)
