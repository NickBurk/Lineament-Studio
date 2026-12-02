import math

import pytest

from lineament_core.science.ensemble import Run, match_runs
from lineament_core.science.postprocess import Line


def _line(label, origin=(0, 0), length=10, angle=0):
    x, y = origin
    angle = math.radians(angle)
    return Line(
        label, (origin, (x + length * math.cos(angle), y + length * math.sin(angle)))
    )


def test_distinct_eligible_denominators_and_axial_reversal():
    runs = [
        Run("a", "Canny", "1x", "completed", (_line("a", length=12),)),
        Run("b", "Canny", "2x", "completed", (_line("b", origin=(9, 0.2), angle=180),)),
        Run("c", "LoG", "1x", "completed"),
        Run("d", "LSD", "4x", "failed", (_line("stale"),)),
        Run("e", "EDLines", "4x", "cancelled"),
        Run("f", "EDLines", "4x", "inapplicable"),
    ]
    (result,) = match_runs(runs, metres_per_unit=1, distance_m=1)
    assert result.members == (("a", "a"), ("b", "b"))
    assert result.stability == 2 / 3
    assert result.detector_agreement == 1 / 2
    assert result.scale_persistence == 1
    assert not match_runs(runs[3:], metres_per_unit=1, distance_m=1)


def test_opposite_angles_cannot_exceed_cluster_spread():
    runs = [
        Run("a", "Canny", "1x", "completed", (_line("a", length=20),)),
        Run("b", "Canny", "2x", "completed", (_line("b", length=10, angle=13),)),
        Run("c", "LoG", "1x", "completed", (_line("c", length=9, angle=-13),)),
    ]
    output = match_runs(runs, metres_per_unit=1, distance_m=4)
    assert len(output) == 2
    assert output[0].members == (("a", "a"), ("b", "b"))
    assert output == match_runs(reversed(runs), metres_per_unit=1, distance_m=4)


def test_representative_prevents_transitive_distance_matches():
    runs = [
        Run(str(i), "Canny", "1x", "completed", (_line(str(i), origin=(0, y)),))
        for i, y in enumerate((0, 0.8, 1.6))
    ]
    first, second = match_runs(runs, metres_per_unit=1, distance_m=1)
    assert first.members == (("0", "0"), ("1", "1"))
    assert second.members == (("2", "2"),)


def test_ambiguous_match_and_same_run_duplicates():
    runs = [
        Run(
            "a",
            "Canny",
            "1x",
            "completed",
            (_line("p", length=20), _line("q", origin=(0, 2), length=18)),
        ),
        Run("b", "LSD", "1x", "completed", (_line("r", origin=(0, 1), length=13),)),
    ]
    first, second = match_runs(runs, metres_per_unit=1, distance_m=1.1)
    assert first.ambiguous_count == 1
    assert first.members == (("a", "p"), ("b", "r"))
    assert second.members == (("a", "q"),)
    assert second.stability == 0.5


def test_rejects_bad_threshold_and_insufficient_overlap():
    runs = [
        Run("a", "Canny", "1x", "completed", (_line("p", length=12),)),
        Run("b", "Canny", "2x", "completed", (_line("q", origin=(10, 0)),)),
    ]
    assert len(match_runs(runs, metres_per_unit=0.3048, distance_m=1)) == 2
    with pytest.raises(ValueError, match="thresholds"):
        match_runs(runs, metres_per_unit=0, distance_m=1)


def test_perpendicular_distance_uses_metres_on_feet_grid():
    runs = [
        Run("a", "Canny", "1x", "completed", (_line("a", length=12),)),
        Run("b", "LSD", "1x", "completed", (_line("b", origin=(0, 3)),)),
    ]
    assert len(match_runs(runs, metres_per_unit=0.3048, distance_m=0.9)) == 2
    assert len(match_runs(runs, metres_per_unit=0.3048, distance_m=1)) == 1
