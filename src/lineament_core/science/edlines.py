"""DET-004 bounded EdgeDrawing/EDLines extraction."""

import math

_PROFILE = {
    "AnchorThresholdValue": 0,
    "EdgeDetectionOperator": 0,  # PREWITT
    "GradientThresholdValue": 20,
    "LineFitErrorThreshold": 1.0,
    "MaxDistanceBetweenTwoLines": 6.0,
    "MaxErrorThreshold": 1.3,
    "MinLineLength": -1,  # OpenCV derives its native minimum from the image.
    "MinPathLength": 10,
    "NFAValidation": True,
    "PFmode": False,
    "ScanInterval": 1,
    "Sigma": 1.0,
    "SumFlag": True,
}


def validate_options(*, min_length):
    if type(min_length) not in (int, float) or not 0 < min_length < math.inf:
        raise ValueError("EDLines minimum length must be finite and positive")


def method_evidence():
    return {**_PROFILE, "score": None}


def pixel_segments(image, *, min_length):
    """Return undirected native EDLines subpixel endpoints."""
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
            "EDLines requires a valid uint8 window of up to one million pixels"
        )
    validate_options(min_length=min_length)
    detector = cv2.ximgproc.createEdgeDrawing()
    parameters = detector.Params()
    for name, value in _PROFILE.items():
        setattr(parameters, name, value)
    detector.setParams(parameters)
    detector.detectEdges(np.asarray(image))
    lines = detector.detectLines()
    segments = set()
    if lines is not None:
        for x1, y1, x2, y2 in lines.reshape(-1, 4).tolist():
            if not all(map(math.isfinite, (x1, y1, x2, y2))):
                raise ValueError("EDLines returned a nonfinite endpoint")
            if math.hypot(x2 - x1, y2 - y1) >= min_length:
                segments.add(tuple(sorted(((x1, y1), (x2, y2)))))
    return tuple(sorted(segments))
