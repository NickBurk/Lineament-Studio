import math

import numpy as np
import pytest
from affine import Affine

from lineament_core.science.canny import projected_segments
from lineament_core.science.lsd import pixel_segments


def test_vertical_stripe_and_minimum_length():
    image = np.zeros((80, 80), dtype=np.uint8)
    image[:, 24:44] = 255
    detected = pixel_segments(image, min_length=40)
    assert len(detected) == 2
    assert detected == tuple(sorted(detected))
    for (a, b), expected in zip(detected, (24, 44), strict=True):
        assert a <= b
        assert max(abs(a[0] + 0.5 - expected), abs(b[0] + 0.5 - expected)) <= 1
        assert abs(a[1] - b[1]) > 65
    assert not pixel_segments(image, min_length=90)


def test_oblique_stripe_has_both_boundaries():
    rows, cols = np.indices((100, 100))
    signed_distance = cols - rows
    image = np.where((-8 <= signed_distance) & (signed_distance < 8), 255, 0).astype(
        "uint8"
    )
    detected = pixel_segments(image, min_length=60)
    assert len(detected) == 2
    distances = sorted(((a[0] - a[1]) + (b[0] - b[1])) / 2 for a, b in detected)
    np.testing.assert_allclose(distances, [-8.5, 7.5], atol=1, rtol=0)


def test_subpixel_projection_has_exact_half_pixel_shift():
    (((start, end), metres, orientation),) = projected_segments(
        (((2.25, 3.75), (4.25, 7.75)),),
        Affine(2, 1, 100, 1, -3, 200),
        horizontal_metres_per_unit=0.5,
    )
    assert start == (109.75, 190.0)
    assert end == (117.75, 180.0)
    assert metres == pytest.approx(math.hypot(8, 10) * 0.5)
    assert orientation == pytest.approx(math.degrees(math.atan2(8, -10)))


def test_constant_and_invalid_options():
    image = np.zeros((32, 32), dtype=np.uint8)
    assert not pixel_segments(image, min_length=1)
    with pytest.raises(ValueError, match="positive"):
        pixel_segments(image, min_length=float("inf"))
    with pytest.raises(ValueError, match="valid uint8"):
        pixel_segments(np.ma.array(image, mask=True), min_length=1)
