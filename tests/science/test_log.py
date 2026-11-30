"""Analytic and scalar checks for the bounded LoG profile."""

import math

import numpy as np
import pytest

from lineament_core.science.log import _axis_crossings, edges, response


@pytest.mark.parametrize("transpose", [False, True])
def test_step_localization_and_polarity(transpose):
    image = np.zeros((49, 49), dtype=np.uint8)
    image[:, 25:] = 255
    if transpose:
        image = image.T.copy()
    detected = edges(image, sigma=1.2, threshold=0.02)
    np.testing.assert_array_equal(
        detected, edges(255 - image, sigma=1.2, threshold=0.02)
    )
    rows, cols = np.where(detected.T if transpose else detected)
    assert len(rows) == 35
    assert set(cols) <= {24, 25}
    stricter = edges(image, sigma=1.2, threshold=0.1)
    assert not (stricter & ~detected).any()


def test_impulse_response_matches_independent_scalar_stencil():
    image = np.zeros((31, 31), dtype=np.uint8)
    image[15, 15] = 255
    sigma = 1.3
    radius = math.ceil(4 * sigma)
    weights = [math.exp(-0.5 * (i / sigma) ** 2) for i in range(-radius, radius + 1)]
    weights = [value / sum(weights) for value in weights]

    def smoothed(row, col):
        return sum(
            wx * wy * int(image[row + dy, col + dx]) / 255
            for dy, wy in enumerate(weights, -radius)
            for dx, wx in enumerate(weights, -radius)
        )

    indexed = range(10, 21)
    expected = np.array(
        [
            [
                sigma**2
                * (
                    sum(
                        smoothed(row + dy, col + dx)
                        for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0))
                    )
                    - 4 * smoothed(row, col)
                )
                for col in indexed
            ]
            for row in indexed
        ]
    )
    actual = response(image, sigma=sigma)[10:21, 10:21]
    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-12)
    np.testing.assert_allclose(actual, actual[::-1, ::-1], rtol=0, atol=1e-12)
    rows, cols = np.where(edges(image, sigma=sigma, threshold=0.001))
    assert rows.size and np.all((rows - 15) ** 2 + (cols - 15) ** 2 <= 9)


def test_isolated_zero_and_plateau():
    values = np.array([[0.4, 0, -0.3, -0.2, 0, 0, 0.5]])
    result = np.zeros(values.shape, dtype=bool)
    _axis_crossings(values, result, 0.1)
    np.testing.assert_array_equal(
        result, [[False, True, False, False, False, False, False]]
    )


def test_constant_small_perturbation_and_invalid_input():
    image = np.full((31, 31), 125, dtype=np.uint8)
    assert not edges(image, sigma=1, threshold=0.01).any()
    image[::2, ::2] += 1
    assert not edges(image, sigma=1, threshold=0.01).any()
    with pytest.raises(ValueError, match="interior"):
        response(image[:8], sigma=1)
    with pytest.raises(ValueError, match="sigma"):
        response(image, sigma=float("nan"))
    with pytest.raises(ValueError, match="threshold"):
        edges(image, sigma=1, threshold=0)
    with pytest.raises(ValueError, match="valid uint8"):
        response(np.ma.array(image, mask=True), sigma=1)
    with pytest.raises(ValueError, match="one million"):
        response(np.zeros((1001, 1000), dtype=np.uint8), sigma=1)
