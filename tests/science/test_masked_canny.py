import json
import math
from collections import deque

import cv2
import numpy as np
import pytest
import rasterio
from affine import Affine
from rasterio.windows import Window

from lineament_core.science.canny import (
    _masked_hysteresis,
    _masked_maxima,
    masked_edges,
    observed_segment,
)
from lineament_core.science.detection import detect_dem_window, export_window_geojson


def scalar_edges(image, valid, sigma, aperture, low, high, l2, percentile):
    radius = math.ceil(3 * sigma)
    guard = radius + aperture // 2
    size = 2 * radius + 1
    blurred = cv2.GaussianBlur(
        np.where(valid, image, np.uint8(0)),
        (size, size),
        sigma,
        borderType=cv2.BORDER_REFLECT_101,
    )
    x = cv2.Sobel(
        blurred,
        cv2.CV_16S,
        1,
        0,
        ksize=aperture,
        borderType=cv2.BORDER_REPLICATE,
        scale=1 / 16 if aperture == 7 else 1,
    )
    y = cv2.Sobel(
        blurred,
        cv2.CV_16S,
        0,
        1,
        ksize=aperture,
        borderType=cv2.BORDER_REPLICATE,
        scale=1 / 16 if aperture == 7 else 1,
    )
    height, width = image.shape
    magnitude = {}
    for row, col in np.ndindex(image.shape):
        if valid[
            max(row - guard, 0) : row + guard + 1, max(col - guard, 0) : col + guard + 1
        ].all():
            dx, dy = int(x[row, col]), int(y[row, col])
            magnitude[row, col] = math.hypot(dx, dy) if l2 else abs(dx) + abs(dy)

    positive = sorted(value for value in magnitude.values() if value > 0)

    def quantile(p):
        if not positive:
            return 0
        index = (len(positive) - 1) * p / 100
        lower = math.floor(index)
        return positive[lower] + (index - lower) * (
            positive[math.ceil(index)] - positive[lower]
        )

    if percentile:
        low, high = quantile(low), quantile(high)
    weak = set()
    strong = set()
    for (row, col), value in magnitude.items():
        if value <= low:
            continue
        dx, dy = int(x[row, col]), int(y[row, col])
        angle = math.degrees(math.atan2(dy, dx)) % 180
        if angle <= 22.5 or angle >= 157.5:
            dr, dc = 0, 1
        elif angle < 67.5:
            dr, dc = 1, 1
        elif angle <= 112.5:
            dr, dc = 1, 0
        else:
            dr, dc = -1, 1
        before = magnitude.get((row - dr, col - dc), math.inf)
        after = magnitude.get((row + dr, col + dc), math.inf)
        if value > before and value >= after:
            weak.add((row, col))
            if value > high:
                strong.add((row, col))

    connected = set(strong)
    queue = deque(strong)
    while queue:
        row, col = queue.popleft()
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                neighbor = row + dr, col + dc
                if neighbor in weak and neighbor not in connected:
                    connected.add(neighbor)
                    queue.append(neighbor)
    return (
        np.array(
            [[((r, c) in connected) for c in range(width)] for r in range(height)]
        ),
        (low, high, len(positive), len(magnitude)),
    )


@pytest.mark.parametrize(
    "aperture,l2,percentile", [(3, True, False), (5, False, True), (7, True, True)]
)
def test_masked_canny_matches_scalar_oracle(aperture, l2, percentile):
    rng = np.random.default_rng(42)
    image = rng.integers(0, 256, size=(31, 33), dtype=np.uint8)
    valid = np.ones(image.shape, dtype=bool)
    valid[12:16, 11:15] = False
    valid[-1, -3:] = False
    options = dict(
        sigma=0.8,
        aperture=aperture,
        low=21,
        high=61,
        l2_gradient=l2,
        percentile=percentile,
    )
    actual, thresholds, mask = masked_edges(image, valid, **options)
    expected, (low, high, positive, usable) = scalar_edges(
        image, valid, 0.8, aperture, 21, 61, l2, percentile
    )
    np.testing.assert_array_equal(actual, expected)
    assert actual.any()
    assert mask.usable_gradient_count == usable
    if percentile:
        assert thresholds.positive_gradient_count == positive
        assert thresholds.low_threshold == pytest.approx(low)
        assert thresholds.high_threshold == pytest.approx(high)
    changed = image.copy()
    changed[~valid] ^= np.uint8(255)
    alternate, alternate_thresholds, alternate_mask = masked_edges(
        changed, valid, **options
    )
    np.testing.assert_array_equal(alternate, actual)
    assert (alternate_thresholds, alternate_mask) == (thresholds, mask)


def test_nms_prefers_first_plateau_pixel_and_requires_two_observed_neighbors():
    magnitude = np.array([[10, 0, 9, 9, 9, 0, 10]], dtype=float)
    valid = np.ones_like(magnitude, dtype=bool)
    expected = [[False, False, True, False, False, False, False]]
    np.testing.assert_array_equal(
        _masked_maxima(magnitude, valid, ((valid, 0, 1),)), expected
    )
    valid[0, 1] = False
    assert not _masked_maxima(magnitude, valid, ((valid, 0, 1),)).any()


def test_diagonal_weak_chain_stays_seeded_until_bridge_is_removed():
    magnitude = np.diag([20.0, 10.0, 10.0, 10.0])
    maxima = magnitude > 0
    np.testing.assert_array_equal(_masked_hysteresis(maxima, magnitude, 5, 15), maxima)
    maxima[2, 2] = False
    np.testing.assert_array_equal(
        _masked_hysteresis(maxima, magnitude, 5, 15),
        np.diag([True, True, False, False]),
    )


def test_constant_and_no_observed_samples():
    image = np.full((19, 21), 40, dtype=np.uint8)
    valid = np.ones_like(image, dtype=bool)
    valid[5, 6] = False
    options = dict(sigma=1, low=15, high=75, percentile=True)
    actual, thresholds, mask = masked_edges(image, valid, **options)
    assert not actual.any()
    assert (
        thresholds.low_threshold,
        thresholds.high_threshold,
        thresholds.positive_gradient_count,
    ) == (0, 0, 0)
    assert mask.valid_sample_count == image.size - 1
    valid[:] = False
    with pytest.raises(ValueError, match="no observed samples"):
        masked_edges(image, valid, **options)


@pytest.mark.parametrize(
    "start,end,blocked",
    [
        ((0, 0), (3, 3), (0, 1)),
        ((0, 3), (3, 0), (3, 1)),
        ((2, 0), (2, 3), (1, 2)),
        ((0, 2), (3, 2), (2, 1)),
        ((0, 0), (3, 1), (0, 2)),
        ((0, 0), (3, 3), (2, 2)),
    ],
)
def test_segment_supercover_counts_corner_touches(start, end, blocked):
    valid = np.ones((4, 4), dtype=bool)
    assert observed_segment(start, end, valid)
    valid[blocked] = False
    assert not observed_segment(start, end, valid)
    assert not observed_segment(end, start, valid)


def test_interrupted_step_preserves_projected_lines_and_mask_evidence(
    tmp_path, monkeypatch
):
    path = tmp_path / "dem.tif"
    image = np.zeros((96, 64), dtype=np.int16)
    image[:, 32:] = 100
    image[43:53, 24:40] = -9999
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=64,
        height=96,
        count=1,
        dtype=image.dtype,
        nodata=-9999,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as dataset:
        dataset.write(image, 1)
        dataset.scales = (0.5,)
        dataset.offsets = (10,)
    options = dict(
        canny=dict(sigma=1, low=20, high=80),
        hough=dict(rho=1, theta=math.pi / 180, votes=10, min_length=16, max_gap=27),
    )
    # Force Hough to propose one segment across the gap and one observed
    # segment, so the rejection cannot pass just because Hough found no lines.
    crossing = ((31, 10), (31, 85))
    above_gap = ((31, 10), (31, 35))
    with monkeypatch.context() as patch:
        patch.setattr(
            "lineament_core.science.detection.hough_pixel_segments",
            lambda *args, **kwargs: (crossing, above_gap),
        )
        result = detect_dem_window(
            path, Window(0, 0, 64, 96), mixed_validity=True, **options
        )
    assert (result.elevation_min, result.elevation_max) == (10, 60)
    assert result.mask.valid_sample_count == image.size - 160
    assert result.segments == ((((500063, 5499979), (500063, 5499929)), 50, 0),)

    options["hough"]["max_gap"] = 1
    result = detect_dem_window(
        path, Window(0, 0, 64, 96), mixed_validity=True, **options
    )
    assert len(result.segments) == 2
    for (start, end), length, bearing in result.segments:
        assert start[0] == end[0] == 500063
        assert length >= 32 and bearing == 0
        assert min(start[1], end[1]) >= 5499914 or max(start[1], end[1]) <= 5499894
    geojson = tmp_path / "lines.geojson"
    export_window_geojson(result, geojson)
    metadata = json.loads(geojson.read_text(encoding="utf-8"))["lineament_detection"]
    assert metadata["mask"] == {
        "valid_sample_count": image.size - 160,
        "usable_gradient_count": image.size - 24 * 18,
        "gaussian_radius": 3,
        "guard_radius": 4,
        "policy": "square-guard-supercover",
    }
    assert metadata["opencv_version"] == cv2.__version__
    assert metadata["mask_runtime"]["gdal"] == rasterio.__gdal_version__
    assert metadata["mask_runtime"]["proj"] == rasterio.__proj_version__
