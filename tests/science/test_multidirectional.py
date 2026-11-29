import math

import numpy as np
import pytest
from affine import Affine

from lineament_core.science.hillshade import (
    Illumination,
    MultidirectionalIllumination,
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
