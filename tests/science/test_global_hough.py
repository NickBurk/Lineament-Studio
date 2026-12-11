import math

import numpy as np
import pytest
from affine import Affine

from lineament_core.infrastructure.execution import Cancelled
from lineament_core.science.global_hough import (
    GlobalLine,
    Peak,
    _SupportBudget,
    accumulate_votes,
    angle_table,
    assemble_lines,
    deduplicate_lines,
    find_peaks,
    vote_bins,
)


def chunks_for(edge, tile, reverse=False):
    height, width = edge.shape
    blocks = [(y, x) for y in range(0, height, tile) for x in range(0, width, tile)]
    for y, x in reversed(blocks) if reverse else blocks:
        rows, cols = edge[y : y + tile, x : x + tile].nonzero()
        yield cols + x, rows + y


def test_canonical_angle_axes_and_half_bin_ulp():
    normals, fingerprint = angle_table(180)
    assert normals[0] == (1, 0) and normals[90] == (0, 1)
    assert normals[60][0] == 0.5 and normals[120][0] == -0.5
    assert normals[1] == (-normals[-1][0], normals[-1][1])
    assert len(fingerprint) == 71 and angle_table(180)[1] == fingerprint
    x = np.array([-3, -1, 1, 3])
    y = np.zeros_like(x)
    for step, expected in (
        (np.nextafter(2.0, 0.0).item(), [-2, -1, 1, 2]),
        (2.0, [-2, 0, 0, 2]),
        (np.nextafter(2.0, 3.0).item(), [-1, 0, 0, 1]),
    ):
        np.testing.assert_array_equal(vote_bins(x, y, 1, 0, step), expected)


def test_streamed_vote_and_wrap_match_scalar_oracle():
    edge = np.zeros((29, 34), dtype=bool)
    edge[2:25, 16] = True
    edge[13, 4:32] = True
    normals, _ = angle_table(18)
    votes, radius, count = accumulate_votes(
        edge.shape,
        chunks_for(edge, 4, True),
        normals,
        1.0,
        memory_bytes=1024**2,
        max_votes=10_000,
    )
    reference = np.zeros_like(votes)
    for y, x in zip(*edge.nonzero(), strict=True):
        for theta, (cosine, sine) in enumerate(normals):
            dx, dy = int(x) - 16, int(y) - 14
            reference[theta, round(dx * cosine + dy * sine) + radius] += 1
    np.testing.assert_array_equal(votes, reference)
    assert count == int(edge.sum()) and int(votes.sum()) == count * len(normals)
    peaks = find_peaks(votes, radius, min_votes=20, max_peaks=10)
    assert peaks[:2] == (Peak(9, -1, 28), Peak(0, 0, 23))

    wrapped = np.zeros((4, 9), dtype=np.uint64)
    wrapped[0, 6] = 9
    wrapped[-1, 2] = 9
    assert find_peaks(wrapped, 4, min_votes=5, max_peaks=2) == (Peak(0, 2, 9),)
    wrapped[-1, 2] = 10
    assert find_peaks(wrapped, 4, min_votes=5, max_peaks=2) == (Peak(3, -2, 10),)


def test_long_masked_segments_keep_native_affine_geometry_and_repeat_across_chunks():
    edge = np.zeros((31, 49), dtype=bool)
    edge[13, 1:46] = True
    edge[13, 22:26] = False
    valid = np.ones_like(edge)
    valid[12:15, 22:26] = False
    normals, _ = angle_table(12)
    projection = Affine(3, 0.2, 501000, 4, -2, 5540000)
    output = None
    for tile in (4, 11, 99):

        def chunks():
            yield from chunks_for(edge, tile, reverse=tile == 11)

        result = assemble_lines(
            edge.shape,
            chunks,
            normals,
            (Peak(6, -2, 41),),
            lambda c, r: valid[r, c],
            projection,
            rho_step=1.0,
            metres_per_unit=0.3048,
            max_step_m=8,
            min_length_m=10,
            duplicate_tolerance_m=0.03,
            edge_count=int(edge.sum()),
            max_support_work=200_000,
            max_segments=32,
            memory_bytes=1024**2,
        )
        if output is None:
            output = result
        assert output == result
        by_extent = sorted(result, key=lambda line: line.pixels)
        assert [line.pixels for line in by_extent] == [
            ((1, 13), (21, 13)),
            ((26, 13), (45, 13)),
        ]
        for line in result:
            expected = (line.pixels[1][0] - line.pixels[0][0]) * 5 * 0.3048
            assert line.length_m == pytest.approx(expected)
            assert line.grid_bearing_deg == pytest.approx(
                math.degrees(math.atan2(3, 4))
            )
            assert line.geometry == tuple(
                projection @ (x + 0.5, y + 0.5) for x, y in line.pixels
            )


def test_dedup_is_greedy_and_nontransitive():
    lines = []
    for row in (0, 1, 2):
        peak = Peak(9, row, 12)
        endpoints = ((0, row), (10, row))
        lines.append(GlobalLine(peak, endpoints, endpoints, 10, 90, 12))
    result = deduplicate_lines(reversed(lines), 1, budget=_SupportBudget(100))
    assert [line.pixels for line in result] == [lines[0].pixels, lines[2].pixels]
    assert result[0].duplicate_ids == (lines[1].identity,)
    assert result[1].duplicate_ids == ()


def test_vote_budget_and_cancellation_stop_before_result():
    normals, _ = angle_table(12)
    edge = np.ones((12, 16), dtype=bool)
    for memory, work, detail in ((16, 10_000, "memory"), (1024**2, 12, "vote-work")):
        with pytest.raises(ValueError, match=detail):
            accumulate_votes(
                edge.shape,
                chunks_for(edge, 8),
                normals,
                1.0,
                memory_bytes=memory,
                max_votes=work,
            )
    with pytest.raises(Cancelled):
        accumulate_votes(
            edge.shape,
            chunks_for(edge, 8),
            normals,
            1.0,
            memory_bytes=1024**2,
            max_votes=100_000,
            cancelled=lambda: True,
        )


def test_full_dem_to_native_geopackage_is_invariant_to_tile_size(tmp_path):
    import json

    import rasterio
    from pyogrio import read_info
    from rasterio.crs import CRS

    from lineament_core.infrastructure.execution import digest_file
    from lineament_core.infrastructure.gis.vector import read_candidate_lines
    from lineament_core.science.global_hough import write_global_lineaments

    source = tmp_path / "смешанная.tif"
    image = np.zeros((160, 128), dtype=np.int16)
    image[:, 64:] = 100
    image[74:86, 54:74] = -9999
    affine = Affine(2, 0.1, 500000, 0.2, -2, 5500000)
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=128,
        height=160,
        count=1,
        dtype=image.dtype,
        crs="EPSG:32633",
        nodata=-9999,
        transform=affine,
    ) as layer:
        layer.write(image, 1)
    checksum = digest_file(source, lambda: False)
    options = dict(
        source_checksum=checksum,
        canny=dict(sigma=1, low=20, high=80),
        hough=dict(
            angle_count=36,
            rho_step=1.0,
            min_votes=42,
            max_peaks=32,
            max_votes=200_000,
            max_support_work=200_000,
            max_segments=64,
            max_step_m=7.0,
            min_length_m=20.0,
            duplicate_tolerance_m=3.0,
        ),
    )
    reference = None
    for tile in (32, 63, 512):
        output = tmp_path / f"линии-{tile}.gpkg"
        progress = []
        committed = []
        evidence = write_global_lineaments(
            source,
            output,
            tile=tile,
            **options,
            progress=progress.append,
            on_commit_started=lambda: committed.append(tuple(progress)),
        )
        assert committed == [(0.125, 0.25, 0.375, 0.5, 0.75)]
        assert progress[-1] == 1
        crs, segments = read_candidate_lines(output)
        assert CRS.from_wkt(crs).to_epsg() == 32633 and len(segments) == 2
        if reference is None:
            reference = segments
        assert segments == reference
        assert {round(length, 5) for _, length, _ in segments} == {
            round((74 - 4 - 1) * math.hypot(0.1, -2), 5),
        }
        assert evidence["feature_count"] == 2
        assert evidence["fingerprints"]["source"] == checksum
        assert evidence["edge_grid"]["valid_sample_count"] == 160 * 128 - 240
        metadata = json.loads(
            read_info(output)["dataset_metadata"]["LINEAMENT_GLOBAL_DETECTION"]
        )
        assert metadata["feature_count"] == 2 and len(metadata["contributors"]) == 2
    output = tmp_path / "cancelled.gpkg"
    progress.clear()
    with pytest.raises(Cancelled):
        write_global_lineaments(
            source,
            output,
            tile=32,
            **options,
            progress=progress.append,
            cancelled=lambda: progress and progress[-1] >= 0.75,
        )
    assert not output.exists()
    assert digest_file(source, lambda: False) == checksum


@pytest.mark.parametrize(
    "column_step,row_step,angle", [(0, 1, 0), (1, 0, 4), (1, 1, 6), (1, -1, 2)]
)
def test_global_support_recovers_four_directions_across_multiple_seams(
    column_step, row_step, angle
):
    edge = np.zeros((75, 83), dtype=bool)
    pixels = tuple((41 + i * column_step, 37 + i * row_step) for i in range(-20, 21))
    for col, row in pixels:
        edge[row, col] = True
    normals, _ = angle_table(8)

    def chunks():
        yield from chunks_for(edge, 9, reverse=True)

    (line,) = assemble_lines(
        edge.shape,
        chunks,
        normals,
        (Peak(angle, 0, 41),),
        lambda x, y: True,
        Affine(1, 0, 1000, 0, -1, 1000),
        rho_step=1.0,
        metres_per_unit=1.0,
        max_step_m=1.5,
        min_length_m=10,
        duplicate_tolerance_m=1,
        edge_count=41,
        max_support_work=1000,
        max_segments=8,
        memory_bytes=1024**2,
    )
    assert line.pixels == tuple(sorted((pixels[0], pixels[-1])))
    assert line.length_m == pytest.approx(40 * math.hypot(column_step, row_step))
    assert line.support_count == 41


def test_global_vote_rejects_an_edge_in_an_unobserved_grid_cell(tmp_path):
    import rasterio

    from lineament_core.science.global_hough import _line_result_from_grids

    edge, mask = tmp_path / "edge.tif", tmp_path / "mask.tif"
    profile = dict(
        driver="GTiff",
        width=9,
        height=9,
        count=1,
        dtype="uint8",
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    )
    values = np.zeros((9, 9), dtype=np.uint8)
    values[3, 5] = 1
    with rasterio.open(edge, "w", **profile) as ds:
        ds.write(values, 1)
    with rasterio.open(mask, "w", **profile) as ds:
        ds.write(1 - values, 1)
    with pytest.raises(ValueError, match="Invalid binary edge or observed grid"):
        _line_result_from_grids(
            edge,
            mask,
            tile=3,
            angle_count=8,
            rho_step=1.0,
            min_votes=1,
            max_peaks=16,
            max_votes=200,
            max_support_work=100,
            max_segments=64,
            max_step_m=3,
            min_length_m=4,
            duplicate_tolerance_m=1,
            memory_bytes=1024**2,
            cancelled=lambda: False,
            progress=lambda value: None,
        )


def test_support_budget_charges_chords_and_global_duplicate_comparisons():
    edge = np.zeros((23, 25), dtype=bool)
    edge[11, 2:23] = True
    normals, _ = angle_table(8)

    def chunks():
        yield from chunks_for(edge, 5)

    with pytest.raises(ValueError, match="support-work"):
        assemble_lines(
            edge.shape,
            chunks,
            normals,
            (Peak(4, 0, 21),),
            lambda x, y: True,
            Affine(1, 0, 1000, 0, -1, 1000),
            rho_step=1.0,
            metres_per_unit=1.0,
            max_step_m=1.5,
            min_length_m=10,
            duplicate_tolerance_m=1,
            edge_count=21,
            max_support_work=22,
            max_segments=8,
            memory_bytes=1024**2,
        )
    candidates = [
        GlobalLine(Peak(4, i, 21), ((0, i), (20, i)), ((0, i), (20, i)), 20.0, 90.0, 21)
        for i in range(4)
    ]
    with pytest.raises(ValueError, match="support-work"):
        deduplicate_lines(candidates, 0, budget=_SupportBudget(2))
