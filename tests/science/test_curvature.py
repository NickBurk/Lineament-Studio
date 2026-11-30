import numpy as np
import pytest
from affine import Affine

from lineament_core.science.curvature import NODATA, laplacian


@pytest.mark.parametrize("sign", [-1, 1])
def test_quadratic_hessian_on_sheared_rotated_mixed_unit_grid(sign):
    rows, cols = np.indices((11, 13), dtype=float)
    transform = Affine(2, 1.5, 30, 1, -3, 12)
    x = 0.5 * (2 * cols + 1.5 * rows)
    y = 0.5 * (cols - 3 * rows)
    elevation = sign * (2 * x**2 + 3 * x * y + 5 * y**2) / 0.25
    expected = sign * 14
    actual = laplacian(elevation, transform, 0.5, 0.25)
    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-10)
    np.testing.assert_array_equal(
        laplacian(elevation + 400, transform, 0.5, 0.25), actual
    )


def test_plane_and_full_stencil_mask():
    rows, cols = np.indices((9, 9))
    values = np.ma.array(4 + 3 * cols - rows, mask=False)
    values.mask[3, 3] = True
    actual = laplacian(values, Affine.scale(2, -3), 1, 1)
    assert np.count_nonzero(actual == NODATA) == 9
    assert np.count_nonzero(actual == 0) == 40


def test_rejects_numerically_degenerate_grid():
    with pytest.raises(ValueError, match="degenerate"):
        laplacian(np.zeros((3, 3)), Affine.scale(1, 1e-10), 1, 1)
