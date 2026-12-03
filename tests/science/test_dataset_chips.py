from collections import defaultdict

import pytest

from lineament_core.science.dataset_chips import plan_chips


@pytest.mark.parametrize("transpose", (False, True))
def test_spatial_territories_never_share_source_pixels(transpose):
    width, height = (32, 90) if transpose else (90, 32)
    plan = plan_chips(width, height, size=6, stride=3, ratios=(60, 20, 20))
    coverage = defaultdict(set)
    for chip in plan:
        assert chip.column + chip.size <= width
        assert chip.row + chip.size <= height
        coverage[chip.split].update(
            (column, row)
            for column in range(chip.column, chip.column + chip.size)
            for row in range(chip.row, chip.row + chip.size)
        )
    coordinate = 1 if transpose else 0
    for earlier, later in (("train", "validation"), ("validation", "test")):
        gap = min(p[coordinate] for p in coverage[later]) - max(
            p[coordinate] for p in coverage[earlier]
        )
        assert gap > 6
        assert coverage[earlier].isdisjoint(coverage[later])


def test_defaults_and_boundaries_are_deterministic():
    plan = plan_chips(4096, 1024)
    other = plan_chips(4096, 1024)
    assert plan == other and all(chip.size == 256 for chip in plan)
    assert {chip.split for chip in plan} == {"train", "validation", "test"}
    assert {chip.column for chip in plan if chip.split == "train"} >= {0, 128}


@pytest.mark.parametrize(
    "width,height,params,match",
    (
        (True, 1024, {}, "dimensions"),
        (512, 512, {}, "cannot fit"),
        (4096, 1024, {"stride": 257}, "stride"),
        (4096, 1024, {"ratios": (75, 15, 15)}, "percentages"),
        (12000, 12000, {"size": 1, "stride": 1}, "bounded"),
    ),
)
def test_invalid_or_unbounded_plans_are_rejected(width, height, params, match):
    with pytest.raises(ValueError, match=match):
        plan_chips(width, height, **params)
