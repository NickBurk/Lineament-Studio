"""DET-002 bounded LoG response and zero-crossing edge extraction."""

import math


def _radius(shape, sigma):
    if type(sigma) not in (int, float) or not 0.5 <= sigma <= 16:
        raise ValueError("LoG sigma must be in [0.5, 16] pixels")
    radius = math.ceil(4 * sigma)
    if min(shape) <= 2 * (radius + 2):
        raise ValueError("LoG window has no valid interior")
    return radius


def validate_options(shape, *, sigma, threshold):
    _radius(shape, sigma)
    if type(threshold) not in (int, float) or not 0 < threshold < math.inf:
        raise ValueError("LoG threshold must be finite and positive")


def method_evidence(sigma):
    return {
        "gaussian_radius_pixels": math.ceil(4 * sigma),
        "normalization": "uint8-divide-by-255",
        "response": "sigma-squared-five-point-laplacian-after-unit-gaussian",
        "crossing": "axis-neighbor-or-isolated-zero",
        "zero_tolerance": 1e-12,
        "noise_suppression": "gaussian-and-response-difference",
    }


def response(image, *, sigma):
    """Return the scale-normalized discrete Gaussian-Laplacian response."""
    import cv2
    import numpy as np

    if (
        not isinstance(image, np.ndarray)
        or image.ndim != 2
        or image.dtype != np.uint8
        or image.size > 1_000_000
        or (np.ma.isMaskedArray(image) and np.ma.getmaskarray(image).any())
    ):
        raise ValueError(
            "LoG requires a valid uint8 window of up to one million pixels"
        )
    radius = _radius(image.shape, sigma)
    kernel = cv2.getGaussianKernel(2 * radius + 1, sigma, cv2.CV_64F)
    blurred = cv2.sepFilter2D(
        np.asarray(image, dtype=np.float64) / 255,
        cv2.CV_64F,
        kernel,
        kernel,
        borderType=cv2.BORDER_REFLECT_101,
    )
    return sigma**2 * cv2.Laplacian(
        blurred, cv2.CV_64F, ksize=1, borderType=cv2.BORDER_REFLECT_101
    )


def _axis_crossings(samples, target, threshold):
    import numpy as np

    left, right = samples[:, :-1], samples[:, 1:]
    opposing = (np.sign(left) * np.sign(right) < 0) & (
        np.abs(left - right) >= threshold
    )
    first = np.abs(left) <= np.abs(right) + 1e-12
    target[:, :-1] |= opposing & first
    target[:, 1:] |= opposing & ~first

    left, middle, right = samples[:, :-2], samples[:, 1:-1], samples[:, 2:]
    target[:, 1:-1] |= (
        (middle == 0)
        & (np.sign(left) * np.sign(right) < 0)
        & (np.abs(left - right) >= threshold)
    )


def edges(image, *, sigma, threshold):
    """Return a boolean mask of reproducible LoG crossings in the valid interior."""
    import numpy as np

    if type(threshold) not in (int, float) or not 0 < threshold < math.inf:
        raise ValueError("LoG threshold must be finite and positive")
    samples = response(image, sigma=sigma)
    samples[np.abs(samples) <= 1e-12] = 0
    result = np.zeros(samples.shape, dtype=bool)
    _axis_crossings(samples, result, threshold)
    _axis_crossings(samples.T, result.T, threshold)
    border = math.ceil(4 * sigma) + 2
    result[:border] = result[-border:] = False
    result[:, :border] = result[:, -border:] = False
    return result
