import json
from uuid import uuid4

import pytest

from lineament_core.science.structure import GeometryMetrics
from lineament_core.science.user_ranking import (
    Criterion,
    UserRankProfile,
    apply_profile,
    load_profile,
)


def _metrics(length, straightness=1):
    return GeometryMetrics(length, 0, straightness, 0, 0)


def test_fixed_user_ranking_is_independent_of_cohort_and_classifies_boundaries():
    profile = UserRankProfile(
        uuid4(),
        1,
        "Independent physical bounds",
        (Criterion("length_m", "benefit", 1, "fixed", (0, 40)),),
        (0.25, 0.75),
    )
    lines = [_metrics(4), _metrics(10), _metrics(30), _metrics(100)]
    assert apply_profile(lines, profile) == (
        (0.1, "low"),
        (0.25, "middle"),
        (0.75, "high"),
        (1, "high"),
    )
    assert apply_profile(lines[2:3], profile) == ((0.75, "high"),)
    assert apply_profile([], profile) == ()


def test_cohort_ties_and_cost_directions_with_explicit_weights():
    profile = UserRankProfile(
        uuid4(),
        2,
        "Weights and cost",
        (
            Criterion("length_m", "benefit", 3, "cohort"),
            Criterion("straightness", "cost", 1, "fixed", (0, 1)),
        ),
        (0.25, 0.75),
    )
    lines = [_metrics(20, 1), _metrics(20, 0), _metrics(40, 0)]
    assert apply_profile(lines, profile) == (
        (0.1875, "low"),
        (0.4375, "middle"),
        (1, "high"),
    )
    assert apply_profile(lines[:1], profile) == ((0.375, "middle"),)
    with pytest.raises(ValueError, match="finite"):
        apply_profile([_metrics(float("nan"))], profile)


def test_profile_loader_is_versioned_and_rejects_duplicate_fields(tmp_path):
    path = tmp_path / "ranking.json"
    identifier = uuid4()
    data = {
        "schema_version": 1,
        "id": str(identifier),
        "revision": 1,
        "title": "Field site",
        "thresholds": [0.2, 0.8],
        "criteria": [
            {
                "feature": "length_m",
                "direction": "benefit",
                "weight": 4,
                "normalization": "fixed",
                "bounds": [10, 100],
            }
        ],
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    profile = load_profile(path)
    assert profile.id == identifier and profile.criteria[0].bounds == (10, 100)
    for payload in (
        json.dumps({**data, "schema_version": True}),
        json.dumps({**data, "revision": -1}),
        json.dumps({**data, "thresholds": [0.5, 0.5]}),
        json.dumps({**data, "criteria": data["criteria"] * 2}),
        json.dumps(data).replace('"revision": 1', '"revision": 1, "revision": 1'),
    ):
        path.write_text(payload, encoding="utf-8")
        with pytest.raises(ValueError, match="Invalid user-defined"):
            load_profile(path)


def test_profile_loader_bounds_input_size(tmp_path):
    path = tmp_path / "oversized.json"
    path.write_bytes(b" " * 16385)
    with pytest.raises(ValueError, match="16 KiB"):
        load_profile(path)


def test_nonbinary_exact_high_threshold_and_utf8_only(tmp_path):
    profile = UserRankProfile(
        uuid4(),
        1,
        "Decimal threshold",
        (Criterion("length_m", "benefit", 3, "fixed", (0, 10)),),
        (0.3, 0.7),
    )
    assert apply_profile([_metrics(7)], profile) == ((0.7, "high"),)
    assert apply_profile([_metrics(6.999999999999999)], profile)[0][1] == "middle"
    path = tmp_path / "utf16.json"
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "id": str(profile.id),
                "title": profile.title,
                "revision": 1,
                "criteria": [
                    {
                        "feature": "length_m",
                        "direction": "benefit",
                        "weight": 3,
                        "normalization": "fixed",
                        "bounds": [0, 10],
                    }
                ],
                "thresholds": [0.3, 0.7],
            }
        ),
        encoding="utf-16",
    )
    with pytest.raises(ValueError, match="Invalid user-defined"):
        load_profile(path)
