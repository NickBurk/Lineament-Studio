"""DET-003 bounded grayscale Line Segment Detector."""

import math

# Keep the scientific profile explicit rather than depending on backend defaults.
SCALE = 0.8
SIGMA_SCALE = 0.6
QUANT = 2.0
ANGLE_TOLERANCE = 22.5
LOG_EPSILON = 0.0
DENSITY = 0.7
BINS = 1024


def validate_options(*, min_length):
    if type(min_length) not in (int, float) or not 0 < min_length < math.inf:
        raise ValueError("LSD minimum length must be finite and positive")


def method_evidence():
    return dict(
        refinement="standard",
        scale=SCALE,
        sigma_scale=SIGMA_SCALE,
        quant=QUANT,
        ang_th=ANGLE_TOLERANCE,
        log_eps=LOG_EPSILON,
        density_th=DENSITY,
        n_bins=BINS,
        score=None,
    )


def pixel_segments(image, *, min_length):
    """Return sorted undirected subpixel lines in the pixel-center grid."""
    import cv2
    import numpy as np

    if (
        not isinstance(image, np.ndarray)
        or image.ndim != 2
        or image.dtype != np.uint8
        or not 1 <= image.size <= 1_000_000
        or (np.ma.isMaskedArray(image) and np.ma.getmaskarray(image).any())
    ):
        raise ValueError(
            "LSD requires a valid uint8 window of up to one million pixels"
        )
    validate_options(min_length=min_length)
    detector = cv2.createLineSegmentDetector(
        cv2.LSD_REFINE_STD,
        SCALE,
        SIGMA_SCALE,
        QUANT,
        ANGLE_TOLERANCE,
        LOG_EPSILON,
        DENSITY,
        BINS,
    )
    lines, _, _, _ = detector.detect(np.asarray(image))
    segments = set()
    if lines is not None:
        for x1, y1, x2, y2 in lines.reshape(-1, 4).tolist():
            if not all(map(math.isfinite, (x1, y1, x2, y2))):
                raise ValueError("LSD returned a nonfinite endpoint")
            if math.hypot(x2 - x1, y2 - y1) >= min_length:
                segments.add(tuple(sorted(((x1, y1), (x2, y2)))))
    return tuple(sorted(segments))
