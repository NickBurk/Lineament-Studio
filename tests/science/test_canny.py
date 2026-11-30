"""Synthetic Canny edge fixtures for the absolute threshold profile."""

import math

import numpy as np
import pytest
from affine import Affine

from lineament_core.science.canny import (
    edges,
    hough_pixel_segments,
    percentile_edges,
    projected_segments,
)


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


def test_percentile_step_records_gradient_population_and_thresholds():
    image = np.zeros((48, 64), dtype=np.uint8)
    image[:, 32:] = 200
    result, evidence = percentile_edges(image, sigma=1, low=25, high=75)
    assert np.all(result.sum(axis=1) == 1)
    assert evidence.positive_gradient_count > 48
    assert 0 < evidence.low_threshold < evidence.high_threshold


def test_percentile_constant_has_no_positive_gradients():
    result, evidence = percentile_edges(
        np.full((24, 24), 140, dtype=np.uint8), sigma=1, low=25, high=75
    )
    assert not result.any()
    assert evidence.positive_gradient_count == 0
    assert evidence.low_threshold == evidence.high_threshold == 0


def test_canny_to_hough_vertical_segment():
    image = np.zeros((48, 64), dtype=np.uint8)
    image[:, 32:] = 200
    segments = hough_pixel_segments(
        edges(image, sigma=1, low=20, high=60),
        rho=1,
        theta=math.pi / 180,
        votes=20,
        min_length=40,
        max_gap=1,
    )
    assert len(segments) == 1
    (x1, y1), (x2, y2) = segments[0]
    assert x1 == x2 and x1 in (31, 32)
    assert y2 - y1 >= 40


def test_project_segment_uses_pixel_centers_and_affine_axes():
    transform = Affine(2, 1, 100, 1, -3, 200)
    ((geometry, length, bearing),) = projected_segments(
        (((2, 3), (2, 7)),), transform, horizontal_metres_per_unit=0.3048
    )
    assert geometry == ((108.5, 192.0), (112.5, 180.0))
    assert length == pytest.approx(math.hypot(4, 12) * 0.3048)
    assert bearing == pytest.approx(180 - math.degrees(math.atan(1 / 3)))


def test_hough_rejects_oversized_accumulator():
    with pytest.raises(ValueError, match="accumulator"):
        hough_pixel_segments(
            np.zeros((32, 32), dtype=bool),
            rho=1e-12,
            theta=1e-12,
            votes=5,
            min_length=10,
            max_gap=1,
        )


def test_hough_metre_filter_uses_affine_and_includes_equal_length():
    from rasterio.crs import CRS

    feet_to_metres = CRS.from_epsg(2263).linear_units_factor[1]
    transform = Affine(0, 3, 100, 4, 0, 200)
    candidates = (((0, 0), (2, 0)), ((0, 0), (0, 2)))
    accepted = list(
        projected_segments(
            candidates,
            transform,
            horizontal_metres_per_unit=feet_to_metres,
            min_length_m=8 * feet_to_metres,
        )
    )
    assert accepted == [(((101.5, 202.0), (101.5, 210.0)), 8 * feet_to_metres, 0)]
