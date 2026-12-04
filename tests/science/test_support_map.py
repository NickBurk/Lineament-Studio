import math

import numpy as np
import pytest
from affine import Affine

from lineament_core.science.support_map import Component, combine, line_component


def test_weights_range_mask_and_disagreement():
    affine = Affine.scale(2, -2)
    a = Component(np.array([[0, 1.0], [1.0, 0.5]]), affine, "EPSG:32633")
    b = Component(
        np.ma.array([[0.5, 1.0], [0, 0.25]], mask=[[False, True], [False, False]]),
        affine,
        "EPSG:32633",
    )
    result = combine({"I": a, "D": b}, {"I": 3, "D": 1, "M": 20})
    assert result.weights == {"I": 0.75, "D": 0.25}
    np.testing.assert_array_equal(result.score.mask, [[False, True], [False, False]])
    np.testing.assert_allclose(result.score.compressed(), [12.5, 75.0, 43.75])
    np.testing.assert_array_equal(result.disagreement.compressed(), [50, 100, 25])
    single = combine({"I": a, "D": b}, {"I": 1, "D": 0})
    np.testing.assert_array_equal(single.score, a.samples * 100)
    assert not single.disagreement.any()


@pytest.mark.parametrize(
    "weights", [{"I": 1, "M": -1}, {"I": 1, "unknown": 0}, {"I": 1, "M": float("inf")}]
)
def test_configured_invalid_weights_rejected_even_for_absent_groups(weights):
    with pytest.raises(ValueError):
        combine(
            {"I": Component(np.ones((2, 2)), Affine.identity(), "EPSG:32633")}, weights
        )


def test_checks_alignment_and_known_sample_range():
    a = Component(np.ones((2, 2)), Affine.identity(), "EPSG:32633")
    with pytest.raises(ValueError, match="share shape"):
        combine({"I": a, "S": Component(a.samples, Affine.translation(1, 0), a.crs)})
    with pytest.raises(ValueError, match="samples"):
        combine({"I": Component(a.samples + 1, a.transform, a.crs)})


def test_line_groups_pool_maximum_before_mean_on_rotated_affine():
    valid = np.ones((5, 5), dtype=bool)
    valid[0, 0] = False
    affine = Affine(0, -2, 100, 2, 0, 200)
    line = ((97, 201), (97, 209))
    groups = [("one", [line]), ("one", [line]), ("empty", [])]
    result = line_component(valid, affine, 0.5, groups, sigma_m=1, cutoff_m=1.5)
    assert result.mask[0, 0]
    assert result[1, 2] == 0.5
    assert result[2, 2] == pytest.approx(math.exp(-0.5) / 2)
    assert result[4, 2] == 0
    assert line_component(valid, affine, 1, [], sigma_m=1, cutoff_m=2) is None


def test_morphometric_noise_floor_on_rotated_float32_foot_plane():
    from lineament_core.science.support_evidence import morphometric_support

    affine = (
        Affine.translation(500000, 5500000) @ Affine.rotation(17) @ Affine.scale(2, -3)
    )
    y, x = np.indices((24, 21), dtype=np.float64)
    dx, dy = affine.a * x + affine.b * y, affine.d * x + affine.e * y
    horizontal = 0.3048
    scale = 0.13
    vertical = 0.3048
    raw = np.ma.asarray(
        (1200 + horizontal * (0.25 * dx + 0.125 * dy) / (scale * vertical)).astype(
            "float32"
        )
    )
    mapped, evidence = morphometric_support(raw, scale, affine, horizontal, vertical)
    expected_sine = math.sin(math.atan(math.hypot(0.25, 0.125)))
    np.testing.assert_allclose(mapped, expected_sine / 2, atol=1e-6, rtol=0)
    assert 0 < evidence["raw_p95_per_m"] < evidence["error_bound_per_m"]
    assert evidence["zero_effective_p95"]


def test_morphometric_support_retains_quadratic_curvature():
    from lineament_core.science.support_evidence import morphometric_support

    y, x = np.indices((10, 12))
    samples = np.ma.asarray(x**2 + y**2)
    result, metadata = morphometric_support(samples, 1, Affine.scale(1, -1), 1, 1)
    assert metadata["raw_p95_per_m"] == 4
    assert metadata["effective_p95_per_m"] == pytest.approx(4, abs=1e-10)
    uy, ux = y[1:-1, 1:-1], x[1:-1, 1:-1]
    truth = 0.5 + 0.5 * np.sin(np.arctan(np.hypot(2 * ux, 2 * uy)))
    np.testing.assert_allclose(result, truth, atol=1e-6, rtol=0)


def test_directional_render_to_projected_segments_preserves_interior_shift():
    from lineament_core.science.support_evidence import directional_groups

    transform = Affine(2, 0.25, 500000, 0.5, -2, 5500000)
    values = np.ma.zeros((64, 64), dtype=np.float64)
    values[:, 32:] = 100
    evidence = {}
    groups = tuple(directional_groups(values, transform, 1, 1, evidence, lambda: False))
    assert tuple(name for name, _ in groups) == (
        "0",
        "45",
        "90",
        "135",
        "180",
        "225",
        "270",
        "315",
    )
    actual_points = [
        point for _, items in groups for segment in items for point in segment
    ]
    assert actual_points
    from lineament_core.science.canny import hough_pixel_segments, percentile_edges
    from lineament_core.science.hillshade import Illumination, shade

    grey = np.rint(
        shade(values, transform, 1, Illumination(90, 1, 1, 45)).astype(float) * 255
    ).astype("uint8")
    edges, _ = percentile_edges(grey, sigma=1, low=25, high=75)
    native = hough_pixel_segments(
        edges, rho=1, theta=math.pi / 180, votes=20, min_length=20, max_gap=2
    )
    assert native
    expected = tuple(
        (transform * (a + 1.5, b + 1.5), transform * (c + 1.5, d + 1.5))
        for (a, b), (c, d) in native
    )
    np.testing.assert_allclose(dict(groups)["90"], expected, atol=1e-8, rtol=0)
    for point in actual_points:
        col, row = (~transform) @ point
        assert col == pytest.approx(math.floor(col) + 0.5, abs=1e-8)
        assert row == pytest.approx(math.floor(row) + 0.5, abs=1e-8)
        assert 29 <= col <= 35 and 1 <= row < 63
    assert [row["count"] for row in evidence["directions"]] == [
        len(items) for _, items in groups
    ]
    zero_groups = tuple(
        directional_groups(values * 0, transform, 1, 1, {}, lambda: False)
    )
    assert len(zero_groups) == 8 and all(not items for _, items in zero_groups)
