"""DET-001 Canny edge extraction on a bounded 8-bit grayscale window."""

import math


def edges(image, *, sigma, low, high, aperture=3, l2_gradient=True):
    """Return a boolean edge map using absolute gradient thresholds.

    Input is a contiguous or strided uint8 grayscale array with no NoData.
    Gaussian smoothing uses OpenCV's reflected border. Hysteresis runs over
    the complete supplied window, preserving connections across that window.
    """
    import cv2
    import numpy as np

    if not isinstance(image, np.ndarray) or image.ndim != 2 or image.dtype != np.uint8:
        raise ValueError("Canny requires a two-dimensional uint8 image")
    if not image.size:
        raise ValueError("Canny requires a nonempty image")
    if not all(
        type(x) in (int, float) and math.isfinite(x) for x in (sigma, low, high)
    ):
        raise ValueError("Canny sigma and thresholds must be finite numbers")
    if not 0 < sigma <= max(image.shape) or not 0 <= low < high:
        raise ValueError("Canny requires sigma in (0, longest image side] and 0 <= low < high")
    if type(aperture) is not int or aperture not in (3, 5, 7):
        raise ValueError("Canny aperture must be 3, 5 or 7")
    if type(l2_gradient) is not bool:
        raise ValueError("Canny gradient norm flag must be boolean")
    blurred = cv2.GaussianBlur(
        image, (0, 0), sigmaX=sigma, borderType=cv2.BORDER_REFLECT_101
    )
    return (
        cv2.Canny(blurred, low, high, apertureSize=aperture, L2gradient=l2_gradient)
        != 0
    )
