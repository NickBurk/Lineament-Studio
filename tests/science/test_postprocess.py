import pytest

from lineament_core.science.postprocess import Line, process_lines


OPTIONS = dict(
    metres_per_unit=1,
    minimum_length_m=1,
    duplicate_tolerance_m=0.15,
    merge_gap_m=0.2,
    perpendicular_tolerance_m=0.1,
    axial_tolerance_deg=8,
)


def test_merge_dedup_and_filter_without_chain_merging():
    lines = [
        Line("a", ((0, 0), (4, 0))),
        Line("reversed", ((4, 0.05), (0, 0.05))),
        Line("b", ((4.1, 0), (6, 0))),
        Line("c", ((6.1, 0), (8, 0))),
        Line("tiny", ((10, 0), (10.5, 0))),
    ]
    result = process_lines(lines, **OPTIONS)
    assert result == process_lines(reversed(lines), **OPTIONS)
    assert {line.contributors for line in result} == {("a", "b", "reversed"), ("c",)}
    merged = next(line for line in result if len(line.contributors) > 1)
    assert merged.endpoints == ((0, 0), (6, 0))
    assert merged.length_m == 6


def test_rejects_parallel_offset_and_crossing_edges():
    lines = [
        Line("a", ((0, 0), (5, 0))),
        Line("parallel", ((5.1, 0.2), (9, 0.2))),
        Line("crossing", ((5, 0), (5, 7))),
    ]
    assert {item.contributors for item in process_lines(lines, **OPTIONS)} == {
        ("a",),
        ("parallel",),
        ("crossing",),
    }


def test_projected_thresholds_have_metric_equivalence():
    input_m = [Line("a", ((0, 0), (5, 0))), Line("b", ((5.1, 0), (9, 0)))]
    factor = 0.3048
    input_ft = [
        Line(line.id, tuple((x / factor, y / factor) for x, y in line.endpoints))
        for line in input_m
    ]
    (metric,) = process_lines(input_m, **OPTIONS)
    (imperial,) = process_lines(input_ft, **{**OPTIONS, "metres_per_unit": factor})
    assert imperial.length_m == pytest.approx(metric.length_m)
    assert imperial.contributors == metric.contributors


def test_id_and_budget_validation(monkeypatch):
    from lineament_core.science import postprocess

    line = Line("a", ((0, 0), (5, 0)))
    with pytest.raises(ValueError, match="distinct"):
        process_lines([line, line], **OPTIONS)
    monkeypatch.setattr(postprocess, "MAX_SEGMENTS", 1)
    with pytest.raises(ValueError, match="candidate limit"):
        process_lines([line, Line("b", ((5, 0), (9, 0)))], **OPTIONS)
