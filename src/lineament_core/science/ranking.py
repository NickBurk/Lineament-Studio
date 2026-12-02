"""RANK-001 geometric cohorts with exact tie handling."""

import math
from dataclasses import dataclass

from .structure import MAX_LINES

VERSION = "1.0.0"


@dataclass(frozen=True)
class GeometricRank:
    length_percentile: float
    straightness_percentile: float
    score: float
    score_percentile: float
    geometric_class: str


def _midranks(values):
    order = sorted(range(len(values)), key=values.__getitem__)
    nums = [0] * len(order)
    start = 0
    while start < len(order):
        stop = start + 1
        while stop < len(order) and values[order[stop]] == values[order[start]]:
            stop += 1
        for offset in range(start, stop):
            nums[order[offset]] = start + stop - 1
        start = stop
    return nums


def geometric_ranks(lines):
    lengths, straights = [], []
    for line in lines:
        if len(lengths) == MAX_LINES:
            raise ValueError("Geometric ranking exceeds the supported cohort size")
        if not 0 < line.length_m < math.inf or not 0 <= line.straightness <= 1:
            raise ValueError("Invalid geometry metrics for ranking")
        lengths.append(line.length_m)
        straights.append(line.straightness)
    size = len(lengths)
    if size == 0:
        return ()
    if size == 1:
        return (GeometricRank(0.5, 0.5, 0.5, 0.5, "G2"),)
    denom = 2 * (size - 1)
    length = _midranks(lengths)
    straight = _midranks(straights)
    score = [7 * a + 3 * b for a, b in zip(length, straight, strict=True)]
    return tuple(
        GeometricRank(
            a / denom,
            b / denom,
            raw / (10 * denom),
            rank / denom,
            "G1" if 3 * rank >= 2 * denom else "G2" if 3 * rank >= denom else "G3",
        )
        for a, b, raw, rank in zip(
            length, straight, score, _midranks(score), strict=True
        )
    )
