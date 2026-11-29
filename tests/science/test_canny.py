"""Synthetic Canny edge fixtures for the absolute threshold profile."""

import numpy as np
import pytest

from lineament_core.science.canny import edges


def test_step_localizes_one_vertical_edge():
    image = np.zeros((48, 64), dtype=np.uint8)
    image[:, 32:] = 200
    result = edges(image, sigma=1, low=20, high=60)
    assert result.dtype == np.bool_
    assert np.all(result.sum(axis=1) == 1)
    assert set(np.where(result)[1]) <= {31, 32}


def test_constant_and_invalid_thresholds():
    image = np.full((24, 24), 140, dtype=np.uint8)
    assert not edges(image, sigma=1, low=20, high=60).any()
    with pytest.raises(ValueError, match="low < high"):
        edges(image, sigma=1, low=60, high=20)
