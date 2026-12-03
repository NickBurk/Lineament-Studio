import math

import pytest

from lineament_core.science.ranking import geometric_ranks
from lineament_core.science.structure import GeometryMetrics, axial_rose, metrics


def test_polyline_deflection_and_projected_units():
    points = [(0, 0), (3, 0), (3, 0), (3, 4)]
    item = metrics(points, metres_per_unit=0.3048)
    assert item.length_m == pytest.approx(7 * 0.3048)
    assert item.straightness == pytest.approx(5 / 7)
    assert item.bearing_deg == pytest.approx(math.degrees(math.atan2(3, 4)))
    assert item.deflection_deg == 90
    assert item.deflection_deg_per_m == pytest.approx(90 / item.length_m)
    reverse = metrics(reversed(points), metres_per_unit=0.3048)
    assert reverse.bearing_deg == pytest.approx(item.bearing_deg)
    assert reverse.deflection_deg == item.deflection_deg


def test_closed_ring_turns_are_start_invariant():
    points = [(0, 0), (3, 0), (3, 4), (0, 4)]
    values = [
        metrics(points[i:] + points[:i] + [points[i]], metres_per_unit=1)
        for i in range(len(points))
    ]
    assert len(set(values)) == 1
    assert values[0].deflection_deg == 360
    assert values[0].straightness == 0 and values[0].bearing_deg is None


def _sample(length, orientation=None, straightness=1):
    return GeometryMetrics(length, orientation, straightness, 0, 0)


def test_axial_mean_uses_modulo_and_counts_undefined():
    rose = axial_rose([_sample(1, 179), _sample(20, 1), _sample(3)], bin_count=18)
    assert rose.mean_bearing_deg == pytest.approx(0, abs=1e-12)
    assert rose.concentration == pytest.approx(math.cos(math.radians(2)))
    assert rose.undefined_count == 1
    assert rose.bins[0] == (0, 10, 1, 20)
    assert rose.bins[-1] == (170, 180, 1, 1)
    assert axial_rose([_sample(1, 0), _sample(1, 90)]).mean_bearing_deg is None


def test_rank_class_boundary_and_ties_are_stable():
    input = [_sample(length) for length in (4, 1, 2, 3)]
    result = geometric_ranks(input)
    assert [rank.geometric_class for rank in result] == ["G1", "G3", "G2", "G1"]
    assert [rank.straightness_percentile for rank in result] == [0.5] * 4
    (single,) = geometric_ranks(input[:1])
    assert single.geometric_class == "G2" and single.score == 0.5
    ties = geometric_ranks([_sample(4), _sample(4), _sample(4)])
    assert len(set(ties)) == 1 and ties[0].geometric_class == "G2"
    assert geometric_ranks([]) == ()
    with pytest.raises(ValueError, match="Invalid geometry"):
        geometric_ranks([_sample(float("nan"))])


def test_near_north_bearing_stays_in_half_open_range_on_reversal():
    points = [(0, 0), (-1e-16, 1)]
    forward = metrics(points, metres_per_unit=1)
    backward = metrics(reversed(points), metres_per_unit=1)
    assert forward.bearing_deg == backward.bearing_deg == 0
    assert axial_rose([forward, backward]).bins[0][2] == 2
