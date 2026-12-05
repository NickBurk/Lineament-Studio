import math

import numpy as np
import pytest
from affine import Affine

from lineament_core.science.density import disk_density


def test_density_measures_clipped_length_and_count_separately():
    valid = np.ones((9, 9), dtype=bool)
    segments = (
        ((1, 4.5), (8, 4.5)),  # Four metres inside the centred disk.
        ((4.5, 4.5), (4.5, 5.5)),  # One metre.
        ((1, 6.5), (8, 6.5)),  # Tangent at the tested centre.
    )
    result = disk_density(valid, Affine.identity(), 1, segments, radius_m=2)
    assert result.length[4, 4] == pytest.approx(5 / (4 * math.pi))
    assert result.count[4, 4] == pytest.approx(2 / (4 * math.pi))
    np.testing.assert_array_equal(result.count.mask[0], np.ones(9, dtype=bool))
    assert result.length.mask[1, 4]
    assert not result.length.mask[2, 4]


def test_empty_observation_and_invalid_source_are_different():
    valid = np.ones((9, 9), dtype=bool)
    result = disk_density(valid, Affine.identity(), 1, (), radius_m=2)
    assert result.count[4, 4] == result.length[4, 4] == 0
    assert result.count.mask[0, 0]
    valid[4, 4] = False
    with pytest.raises(ValueError, match="fully valid"):
        disk_density(valid, Affine.identity(), 1, (), radius_m=2)
    with pytest.raises(ValueError, match="no wholly observed"):
        disk_density(~np.zeros_like(valid), Affine.identity(), 1, (), radius_m=8)


def test_rotated_sheared_grid_is_invariant_to_feet_conversion():
    valid = np.ones((12, 14), dtype=bool)
    transform = (
        Affine.translation(100, 200) @ Affine.rotation(30) @ Affine(2, 0.5, 0, 0, -3, 0)
    )
    feet = Affine.scale(1 / 0.3048) @ transform
    pixels = ((2.5, 6.5), (10.5, 6.5))
    metres = disk_density(
        valid, transform, 1, (tuple(transform * p for p in pixels),), radius_m=3
    )
    imperial = disk_density(
        valid, feet, 0.3048, (tuple(feet * p for p in pixels),), radius_m=3
    )
    assert metres.length[6, 6] == pytest.approx(6 / (9 * math.pi))
    np.testing.assert_array_equal(metres.length.mask, imperial.length.mask)
    np.testing.assert_allclose(
        metres.length.compressed(), imperial.length.compressed(), atol=1e-7
    )
    np.testing.assert_allclose(
        metres.count.compressed(), imperial.count.compressed(), atol=1e-7
    )


def test_cancel_before_candidate_clip():
    from lineament_core.infrastructure.execution import Cancelled

    with pytest.raises(Cancelled):
        disk_density(
            np.ones((9, 9), dtype=bool),
            Affine.identity(),
            1,
            (((1, 2), (3, 4)),),
            radius_m=2,
            cancelled=lambda: True,
        )
