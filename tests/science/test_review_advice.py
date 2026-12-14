from affine import Affine

from lineament_core.science.ensemble import Run
from lineament_core.science.postprocess import Line
from lineament_core.science.review_advice import build_review_advice


def test_advice_prioritizes_pending_without_changing_review_decisions():
    candidates = (
        Line("1", ((2, 4), (8, 4))),
        Line("2", ((8, 4), (2, 4))),
        Line("3", ((0.5, 2), (0.5, 4))),
        Line("4", ((-2, 3), (0, 3))),
        Line("5", ((4, 8), (6, 8))),
    )
    selected = Run("selected", "canny", "1", "completed", candidates)
    peer = Run(
        "z-peer", "log", "1", "completed", (Line("42", candidates[0].endpoints),)
    )
    reviews = {1: "accepted", 2: "pending", 5: "uncertain"}
    arguments = dict(
        affine=Affine.identity(),
        coverage=(0, 0, 12, 12),
        metres_per_unit=1,
        distance_m=0,
    )
    rows, order = build_review_advice(
        (peer, selected), "selected", reviews, **arguments
    )
    assert reviews == {1: "accepted", 2: "pending", 5: "uncertain"}
    assert order == [4, 2, 3]
    assert rows[1]["status"] == "pending" and rows[2]["status"] is None
    assert rows[0]["flags"] == ["duplicate_geometry", "ambiguous_cluster"]
    assert rows[1]["flags"] == ["duplicate_geometry"]
    assert rows[2]["flags"] == ["window_edge"]
    assert rows[3]["flags"] == ["outside_coverage", "window_edge"]
    assert rows[0]["stability"] == rows[0]["family_agreement"] == 1
    assert rows[1]["stability"] == rows[1]["family_agreement"] == 0.5


def test_unavailable_stability_and_agreement_are_independent():
    line = Line("1", ((2, 4), (8, 4)))
    main = Run("selected", "canny", "1", "completed", (line,))
    other = Run("comparison", "canny", "2", "completed", (line,))
    options = dict(
        affine=Affine.identity(),
        coverage=(0, 0, 12, 12),
        metres_per_unit=1,
        distance_m=0,
    )
    (row,), order = build_review_advice((main,), "selected", {}, **options)
    assert row["stability"] is None and row["family_agreement"] is None
    assert order == [1]
    (row,), _ = build_review_advice((main, other), "selected", {}, **options)
    assert row["stability"] == 1 and row["family_agreement"] is None
