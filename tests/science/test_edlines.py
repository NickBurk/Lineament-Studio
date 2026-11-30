import numpy as np
import pytest
from affine import Affine

from lineament_core.science.canny import projected_segments
from lineament_core.science.edlines import pixel_segments


def test_stripe_preserves_native_endpoint_grid_and_filters_short_lines():
    image = np.zeros((128, 128), dtype=np.uint8)
    image[:, 56:72] = 255
    result = pixel_segments(image, min_length=100)
    assert result == (((55, 1), (55, 126)), ((71, 1), (71, 126)))
    assert not pixel_segments(image, min_length=126)
    ((start, end), length, _), *_ = projected_segments(
        result,
        Affine(2, 1, 100, 1, -3, 200),
        horizontal_metres_per_unit=1,
    )
    assert start == (212.5, 251)
    assert end == (337.5, -124)
    assert length == pytest.approx(125 * np.sqrt(10))


def test_oblique_stripe():
    rows, cols = np.indices((128, 128))
    distances = cols - rows
    image = np.where((-10 <= distances) & (distances < 10), 255, 0).astype("uint8")
    result = pixel_segments(image, min_length=65)
    assert len(result) == 2
    offsets = sorted(((a[0] - a[1]) + (b[0] - b[1])) / 2 for a, b in result)
    np.testing.assert_allclose(offsets, [-10.5, 9.5], atol=1, rtol=0)


@pytest.mark.parametrize("shape", [(1, 64), (64, 1), (32, 32)])
def test_constant_narrow_and_invalid(shape):
    image = np.zeros(shape, dtype=np.uint8)
    assert not pixel_segments(image, min_length=1)
    with pytest.raises(ValueError, match="positive"):
        pixel_segments(image, min_length=0)
    with pytest.raises(ValueError, match="valid uint8"):
        pixel_segments(np.ma.array(image, mask=True), min_length=1)
