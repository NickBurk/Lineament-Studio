import math

import pytest

from lineament_core.science.nodes import geometric_nodes


def _nodes(segments, *, factor=1, angle=15, convergence=0, merge=0):
    return geometric_nodes(
        segments,
        metres_per_unit=factor,
        min_angle_deg=angle,
        convergence_m=convergence,
        merge_m=merge,
    )[0]


def test_crossing_reversed_duplicate_does_not_inflate_distinct_traces():
    horizontal = ((0, 0), (10, 0))
    vertical = ((5, -5), (5, 5))
    segments = (
        (("first", "1"), horizontal),
        (("second", "1"), tuple(reversed(horizontal))),
        (("first", "2"), vertical),
    )
    (node,) = _nodes(segments, angle=90)
    assert node.projected_point == (5, 0)
    assert node.candidates == (("first", "1"), ("first", "2"), ("second", "1"))
    assert node.trace_count == 2 and not node.junction
    assert node.minimum_angle_deg == node.maximum_angle_deg == 90
    assert node.evidence_types == ("intersection",)
    assert _nodes(reversed(segments), angle=90) == (node,)


def test_three_way_junction_and_endpoint_intersection():
    segments = (
        (("a", "1"), ((0, 0), (10, 0))),
        (("b", "1"), ((5, 0), (5, 5))),
        (("c", "1"), ((4, -1), (6, 1))),
    )
    (node,) = _nodes(segments, angle=45)
    assert node.junction and node.trace_count == 3
    assert node.projected_point == pytest.approx((5, 0))
    assert node.minimum_angle_deg == pytest.approx(45)
    assert node.maximum_angle_deg == 90


def test_near_miss_disabled_at_zero_and_not_metric_extrapolation():
    segments = (
        (("a", "1"), ((0, 0), (4, 0))),
        (("b", "1"), ((5, 1), (5, 7))),
    )
    assert _nodes(segments) == ()
    assert _nodes(segments, convergence=1) == ()
    (node,) = _nodes(segments, convergence=math.sqrt(2))
    assert node.projected_point == (4.5, 0.5)
    assert node.minimum_separation_m == pytest.approx(math.sqrt(2))
    assert node.evidence_types == ("convergence",)
    origin = (500000, 5500000)
    feet = tuple(
        (
            key,
            tuple(
                (origin[0] + x / 0.3048, origin[1] + y / 0.3048) for x, y in endpoints
            ),
        )
        for key, endpoints in segments
    )
    (converted,) = _nodes(feet, factor=0.3048, convergence=math.sqrt(2))
    assert converted.minimum_separation_m == pytest.approx(math.sqrt(2))
    assert converted.candidates == node.candidates


def test_complete_link_avoids_transitive_merging():
    segments = (
        (("a", "1"), ((0, 0), (10, 0))),
        *(((f"b{col}", "1"), ((col, -2), (col, 2))) for col in (3, 5, 7)),
    )
    first, second = _nodes(segments, merge=2.1)
    assert first.projected_point == (3, 0)
    assert first.trace_count == 3
    assert second.projected_point == (7, 0)
    assert second.trace_count == 2


def test_collinear_and_shallow_segments_do_not_emit_node():
    segments = (
        (("a", "1"), ((0, 0), (10, 0))),
        (("b", "1"), ((1, 0), (9, 0))),
        (("c", "1"), ((0, -0.02), (10, 0.02))),
    )
    assert _nodes(segments, convergence=100) == ()
    with pytest.raises(ValueError, match="unique"):
        _nodes((segments[0], segments[0]))


def test_geojson_export_preserves_original_projected_node(tmp_path, monkeypatch):
    import json

    from rasterio.crs import CRS
    from rasterio.warp import transform

    from lineament_core.science import ensemble
    from lineament_core.science.nodes import export_project_nodes
    from lineament_core.science.postprocess import Line

    crs = CRS.from_epsg(32633)
    lines = (
        Line("1", ((499900, 5500000), (500100, 5500000))),
        Line("2", ((500000, 5499900), (500000, 5500100))),
    )
    source = {"source_version_id": "test-version", "checksum": "sha256:" + "a" * 64}
    run = ensemble.Run("source-result", "canny", "1", "completed", lines)
    monkeypatch.setattr(
        ensemble,
        "read_detection_runs",
        lambda *_: (source, None, crs, [run], [{"id": run.id}], [0, 0, 100, 100], 1),
    )
    path = tmp_path / "nodes.geojson"
    export_project_nodes(
        tmp_path, "dem", path, min_angle_deg=15, convergence_m=0, merge_m=0
    )
    data = json.loads(path.read_text(encoding="utf-8"))
    (feature,) = data["features"]
    ((x, y),) = zip(
        *transform(
            "EPSG:4326",
            crs,
            [feature["geometry"]["coordinates"][0]],
            [feature["geometry"]["coordinates"][1]],
        ),
        strict=True,
    )
    assert (x, y) == pytest.approx((500000, 5500000))
    assert feature["properties"]["projected_point"] == [500000, 5500000]
    assert feature["properties"]["candidates"] == [[run.id, "1"], [run.id, "2"]]
    assert (
        data["lineament_geometric_nodes"]["geological_interpretation"] == "not-assigned"
    )
