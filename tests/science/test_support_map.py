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
