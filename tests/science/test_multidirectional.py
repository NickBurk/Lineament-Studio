import math

import numpy as np
import pytest
import rasterio
from rasterio.enums import MaskFlags
from affine import Affine

from lineament_core.science.hillshade import (
    Illumination,
    MultidirectionalIllumination,
    run,
    shade,
)


def test_weighted_scalar_oracle_on_rotated_mixed_unit_plane():
    transform = Affine(2, 1, 0, 1, -3, 0)
    rows, cols = np.indices((7, 8))
    x = transform.a * cols + transform.b * rows
    y = transform.d * cols + transform.e * rows
    data = np.ma.array(2 * x - y + 200, mask=False)
    light = MultidirectionalIllumination(0.5, (0, 90, 270), (1, 3, 2))
    result = shade(data, transform, 2, light)
    gx, gy = 0.5, -0.25
    normal = math.sqrt(1 + gx**2 + gy**2)
    altitude = math.radians(45)
    expected = 0.0
    for angle, weight in zip(light.azimuths, light.weights, strict=True):
        azimuth = math.radians(angle)
        dot = (
            math.sin(altitude)
            - gx * math.cos(altitude) * math.sin(azimuth)
            - gy * math.cos(altitude) * math.cos(azimuth)
        ) / normal
        expected += weight * max(0, dot) / 6
    np.testing.assert_allclose(result, expected, rtol=0, atol=1e-6)
    np.testing.assert_array_equal(result, shade(data + 100, transform, 2, light))
    data.mask[2, 2] = True
    assert np.count_nonzero(shade(data, transform, 2, light) == -1) == 9


def test_flat_and_single_direction():
    transform = Affine.scale(2, -2)
    data = np.ma.array(np.full((5, 5), 10.0))
    np.testing.assert_allclose(
        shade(data, transform, 1, MultidirectionalIllumination(1)),
        math.sin(math.radians(45)),
        atol=1e-6,
        rtol=0,
    )
    data += np.arange(5) * 12
    np.testing.assert_array_equal(
        shade(data, transform, 1, MultidirectionalIllumination(1, (90,))),
        shade(data, transform, 1, Illumination(90, 1, 1)),
    )


@pytest.mark.parametrize(
    ("azimuths", "weights"),
    [((0, 0), None), ((360,), None), ((0,), (0,)), ((0,), (float("inf"),))],
)
def test_invalid_direction_parameters(azimuths, weights):
    with pytest.raises(ValueError):
        MultidirectionalIllumination(1, azimuths, weights)


def test_tiled_output_and_internal_mask_survive_reopen(tmp_path):
    source = tmp_path / "source.tif"
    transform = Affine(2, 1, 500000, 1, -3, 5500000)
    rows, cols = np.indices((11, 13))
    data = (7 * cols - 5 * rows).astype("float32")
    data[5, 4] = -9999
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=13,
        height=11,
        count=1,
        dtype="float32",
        crs="EPSG:32633",
        transform=transform,
        nodata=-9999,
    ) as dataset:
        dataset.write(data, 1)
    outputs = []
    for tile in (3, 16):
        path = tmp_path / f"tile-{tile}.tif"
        run(source, path, MultidirectionalIllumination(1, (90, 270), (1, 3)), tile=tile)
        with rasterio.open(path) as dataset:
            assert dataset.files == [str(path)]
            assert dataset.mask_flag_enums[0] == [MaskFlags.per_dataset]
            assert dataset.transform == transform
            assert dataset.crs.to_epsg() == 32633
            assert dataset.dtypes == ("float32",)
            assert dataset.nodata == -1
            assert dataset.tags()["algorithm"] == "multidirectional_hillshade"
            values, mask = dataset.read(1), dataset.read_masks(1)
            np.testing.assert_array_equal(values == -1, mask == 0)
            assert np.count_nonzero(mask) == 9 * 11 - 9
            outputs.append((values, mask))
    np.testing.assert_array_equal(outputs[0], outputs[1])
