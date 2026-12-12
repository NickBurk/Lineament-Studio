"""DET-001 Canny edge extraction on a bounded 8-bit grayscale window."""

import math
from dataclasses import dataclass

from .orientation import grid_bearing


@dataclass(frozen=True)
class PercentileEvidence:
    low_percentile: float
    high_percentile: float
    low_threshold: float
    high_threshold: float
    positive_gradient_count: int


def edges(image, *, sigma, low, high, aperture=3, l2_gradient=True):
    result, _ = _detect(image, sigma, low, high, aperture, l2_gradient, False)
    return result


def percentile_edges(image, *, sigma, low, high, aperture=3, l2_gradient=True):
    """Return edges and thresholds derived from positive gradient magnitudes."""
    return _detect(image, sigma, low, high, aperture, l2_gradient, True)


def _detect(image, sigma, low, high, aperture, l2_gradient, percentile):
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
    validate_canny(
        image.shape,
        sigma=sigma,
        low=low,
        high=high,
        aperture=aperture,
        l2_gradient=l2_gradient,
        percentile=percentile,
    )
    blurred = cv2.GaussianBlur(
        image, (0, 0), sigmaX=sigma, borderType=cv2.BORDER_REFLECT_101
    )
    if percentile:
        scale = 1 / 16 if aperture == 7 else 1
        dx, dy = (
            cv2.Sobel(
                blurred,
                cv2.CV_16S,
                x,
                y,
                ksize=aperture,
                scale=scale,
                borderType=cv2.BORDER_REPLICATE,
            )
            for x, y in ((1, 0), (0, 1))
        )
        x, y = dx.astype(np.float64), dy.astype(np.float64)
        magnitude = np.hypot(x, y) if l2_gradient else np.abs(x) + np.abs(y)
        positive = magnitude[magnitude > 0]
        thresholds = (
            np.percentile(positive, (low, high), method="linear")
            if positive.size
            else (0, 0)
        )
        a, b = map(float, thresholds)
        result = cv2.Canny(dx, dy, a, b, L2gradient=l2_gradient) != 0
        return result, PercentileEvidence(low, high, a, b, int(positive.size))
    return (
        cv2.Canny(blurred, low, high, apertureSize=aperture, L2gradient=l2_gradient)
        != 0
    ), None


MASK_POLICY = "square-guard-supercover"


@dataclass(frozen=True)
class MaskEvidence:
    valid_sample_count: int
    usable_gradient_count: int
    gaussian_radius: int
    guard_radius: int
    policy: str = MASK_POLICY


def masked_edges(
    image, valid, *, sigma, low, high, aperture=3, l2_gradient=True, percentile=False
):
    """Canny with an explicit observed-sample mask and bounded filter support."""
    import numpy as np

    if image.ndim != 2 or image.dtype != np.uint8 or not image.size:
        raise ValueError("Canny requires a nonempty two-dimensional uint8 image")
    if valid.dtype != np.bool_ or valid.shape != image.shape:
        raise ValueError("Canny requires a matching boolean validity mask")
    if not valid.any():
        raise ValueError("Detection window has no observed samples")
    validate_canny(
        image.shape,
        sigma=sigma,
        low=low,
        high=high,
        aperture=aperture,
        l2_gradient=l2_gradient,
        percentile=percentile,
    )
    radius = math.ceil(3 * sigma)
    guard = radius + aperture // 2
    magnitude, usable, maxima = _masked_gradients(
        image,
        valid,
        sigma,
        radius,
        aperture,
        l2_gradient,
    )
    thresholds = None
    if percentile:
        positive = magnitude[usable & (magnitude > 0)]
        a, b = (
            np.percentile(positive, (low, high), method="linear")
            if positive.size
            else (0, 0)
        )
        thresholds = PercentileEvidence(
            low, high, float(a), float(b), int(positive.size)
        )
        low, high = a, b

    return (
        _masked_hysteresis(maxima, magnitude, low, high),
        thresholds,
        MaskEvidence(int(valid.sum()), int(usable.sum()), radius, guard),
    )


def _masked_gradients(image, valid, sigma, radius, aperture, l2_gradient):
    import cv2
    import numpy as np

    radius = math.ceil(3 * sigma)
    guard = radius + aperture // 2
    diameter = 2 * radius + 1
    blurred = cv2.GaussianBlur(
        np.where(valid, image, np.uint8(0)),
        (diameter, diameter),
        sigmaX=sigma,
        borderType=cv2.BORDER_REFLECT_101,
    )
    dx, dy = (
        cv2.Sobel(
            blurred,
            cv2.CV_16S,
            x,
            y,
            ksize=aperture,
            scale=1 / 16 if aperture == 7 else 1,
            borderType=cv2.BORDER_REPLICATE,
        ).astype(np.float64)
        for x, y in ((1, 0), (0, 1))
    )
    kernel_size = 2 * guard + 1
    usable = cv2.erode(
        valid.astype(np.uint8),
        cv2.getStructuringElement(cv2.MORPH_RECT, (kernel_size, kernel_size)),
        borderType=cv2.BORDER_CONSTANT,
        borderValue=1,
    ).astype(bool)
    abs_x, abs_y = np.abs(dx), np.abs(dy)
    magnitude = np.hypot(dx, dy) if l2_gradient else abs_x + abs_y
    tangent = math.tan(math.pi / 8)
    horizontal = abs_y <= tangent * abs_x
    vertical = ~horizontal & (abs_x <= tangent * abs_y)
    diagonal = ~(horizontal | vertical)
    down = (dx < 0) == (dy < 0)
    maxima = _masked_maxima(
        magnitude,
        usable,
        (
            (horizontal, 0, 1),
            (vertical, 1, 0),
            (diagonal & down, 1, 1),
            (diagonal & ~down, -1, 1),
        ),
    )
    return magnitude, usable, maxima


def _masked_hysteresis(maxima, magnitude, low, high):
    import cv2
    import numpy as np

    count, labels = cv2.connectedComponents(
        (maxima & (magnitude > low)).astype(np.uint8),
        connectivity=8,
    )
    seeded = np.zeros(count, dtype=bool)
    seeded[labels[maxima & (magnitude > high)]] = True
    return seeded[labels]


def _masked_maxima(magnitude, usable, axes):
    import numpy as np

    height, width = magnitude.shape
    padded = np.pad(np.where(usable, magnitude, np.nan), 1, constant_values=np.nan)
    maxima = np.zeros_like(usable)
    for axis, row, col in axes:
        before = padded[1 - row : 1 - row + height, 1 - col : 1 - col + width]
        after = padded[1 + row : 1 + row + height, 1 + col : 1 + col + width]
        maxima |= axis & (magnitude > before) & (magnitude >= after)
    return maxima & usable & (magnitude > 0)


def segment_cells(start, end):
    """Yield the closed supercover in traversal order with canonical corner ties."""
    col, row = start
    delta_col, delta_row = end[0] - col, end[1] - row
    width, height = abs(delta_col), abs(delta_row)
    step_col, step_row = (1 if delta_col > 0 else -1), (1 if delta_row > 0 else -1)
    crossed_cols = crossed_rows = 0
    yield col, row
    while crossed_cols < width or crossed_rows < height:
        across_col = (2 * crossed_cols + 1) * height
        across_row = (2 * crossed_rows + 1) * width
        if across_col == across_row:
            cells = (
                (col + step_col, row),
                (col, row + step_row),
                (col + step_col, row + step_row),
            )
            yield from sorted(cells, key=lambda cell: (cell[1], cell[0]))
            col += step_col
            row += step_row
            crossed_cols += 1
            crossed_rows += 1
        elif across_col < across_row:
            col += step_col
            crossed_cols += 1
            yield col, row
        else:
            row += step_row
            crossed_rows += 1
            yield col, row


def observed_segment(start, end, valid):
    """Check all cells touched by a segment joining two observed pixel centers."""
    return all(valid[row, col] for col, row in segment_cells(start, end))


def hough_pixel_segments(edge_map, *, rho, theta, votes, min_length, max_gap):
    """Extract unique undirected (column, row) endpoint pairs from a boolean map."""
    import cv2
    import numpy as np

    if (
        not isinstance(edge_map, np.ndarray)
        or edge_map.ndim != 2
        or edge_map.dtype != np.bool_
        or not edge_map.size
    ):
        raise ValueError("Hough requires a nonempty two-dimensional boolean edge map")
    validate_hough(
        edge_map.shape,
        rho=rho,
        theta=theta,
        votes=votes,
        min_length=min_length,
        max_gap=max_gap,
    )
    lines = cv2.HoughLinesP(
        edge_map.astype(np.uint8),
        rho,
        theta,
        votes,
        minLineLength=min_length,
        maxLineGap=max_gap,
    )
    segments = set()
    if lines is not None:
        for x1, y1, x2, y2 in lines.reshape(-1, 4).tolist():
            start, end = sorted(((x1, y1), (x2, y2)))
            if start != end:
                segments.add((start, end))
    return tuple(sorted(segments))


def projected_segments(
    segments, transform, *, horizontal_metres_per_unit, min_length_m=None
):
    """Map pixel centers to projected coordinates with axial grid bearing."""
    if not math.isfinite(horizontal_metres_per_unit) or horizontal_metres_per_unit <= 0:
        raise ValueError(
            "Projected segments require positive horizontal metres per unit"
        )
    if not all(map(math.isfinite, transform[:6])) or not (
        math.isfinite(transform.determinant) and transform.determinant != 0
    ):
        raise ValueError("Projected segments require an invertible finite affine")
    for start, end in segments:
        x1, y1 = transform @ (start[0] + 0.5, start[1] + 0.5)
        x2, y2 = transform @ (end[0] + 0.5, end[1] + 0.5)
        dx = transform.a * (end[0] - start[0]) + transform.b * (end[1] - start[1])
        dy = transform.d * (end[0] - start[0]) + transform.e * (end[1] - start[1])
        length = math.hypot(dx, dy) * horizontal_metres_per_unit
        if not math.isfinite(length) or length <= 0:
            raise ValueError("Projected segment length must be finite and positive")
        if min_length_m is not None and length < min_length_m:
            continue
        yield (
            ((x1, y1), (x2, y2)),
            length,
            grid_bearing(dx, dy),
        )


def validate_canny(
    shape, *, sigma, low, high, percentile, aperture=3, l2_gradient=True
):
    if not all(
        type(x) in (int, float) and math.isfinite(x) for x in (sigma, low, high)
    ):
        raise ValueError("Canny sigma and thresholds must be finite numbers")
    if not 0 < sigma <= min(max(shape), 64) or not 0 <= low < high:
        raise ValueError(
            "Canny requires sigma in (0, min(64, longest image side)] and 0 <= low < high"
        )
    if type(aperture) is not int or aperture not in (3, 5, 7):
        raise ValueError("Canny aperture must be 3, 5 or 7")
    if type(l2_gradient) is not bool:
        raise ValueError("Canny gradient norm flag must be boolean")
    if percentile and high > 100:
        raise ValueError("Canny percentiles must be in [0, 100]")


def validate_hough(shape, *, rho, theta, votes, min_length, max_gap):
    if not all(
        type(value) in (int, float) and math.isfinite(value)
        for value in (rho, theta, min_length, max_gap)
    ):
        raise ValueError("Hough parameters must be finite numbers")
    if not (rho > 0 and 0 < theta <= math.pi and min_length > 0 and max_gap >= 0):
        raise ValueError("Invalid Hough resolution, length or gap")
    if type(votes) is not int or not 1 <= votes <= 2**31 - 1:
        raise ValueError("Hough votes must be a positive 32-bit integer")
    if max(min_length, max_gap) > 2**31 - 1:
        raise ValueError("Hough length and gap exceed the integer range")
    angle_bins = math.pi / theta
    distance_bins = (2 * sum(shape) + 1) / rho
    if (
        not math.isfinite(angle_bins)
        or not math.isfinite(distance_bins)
        or (angle_bins + 1) * (distance_bins + 1) > 4_000_000
    ):
        raise ValueError("Hough accumulator exceeds the window profile budget")
