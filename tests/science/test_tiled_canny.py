from types import SimpleNamespace

import numpy as np
import pytest
import rasterio
from affine import Affine
from rasterio.windows import Window

from lineament_core.infrastructure.execution import Cancelled, digest_file
from lineament_core.infrastructure.gis.raster import windows
from lineament_core.science.canny import _masked_gradients, masked_edges
from lineament_core.science.tiled_canny import (
    _SeamComponents,
    _connect_frontier,
    _core_gradients,
    _edge_tile,
    _global_percentiles,
    _label_tiles,
    write_tiled_canny_edges,
)


@pytest.mark.parametrize(
    "tile,percentile,aperture", [(7, False, 3), (15, True, 5), (11, True, 7)]
)
def test_tiled_projected_raster_matches_bounded_canny(
    tmp_path, tile, percentile, aperture
):
    data = np.random.default_rng(42).integers(100, 301, size=(43, 61), dtype=np.int16)
    data[:, 31:] += 160
    valid = np.ones_like(data, dtype=bool)
    valid[10:20, 10:17] = False
    valid[21:23, 28:35] = False
    valid[-1, -3:] = False
    source = tmp_path / "raster.tif"
    affine = Affine(2, 0.1, 500000, 0.2, -2, 5500000)
    with (
        rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True),
        rasterio.open(
            source,
            "w",
            driver="GTiff",
            width=61,
            height=43,
            count=1,
            dtype="int16",
            crs="EPSG:32633",
            transform=affine,
        ) as f,
    ):
        f.write(data, 1)
        f.write_mask(valid.astype("uint8") * 255)
        f.scales = (0.25,)
        f.offsets = (-20,)
    floor, ceil = data[valid].min(), data[valid].max()
    image = np.zeros_like(data, dtype=np.uint8)
    image[valid] = np.rint((data[valid] - floor) / (ceil - floor) * 255).astype(
        np.uint8
    )
    profile = dict(sigma=0.8, aperture=aperture, low=21, high=61, percentile=percentile)
    expected, thresholds, mask = masked_edges(image, valid, **profile)
    assert expected.any()
    checksum = digest_file(source, lambda: False)
    output = tmp_path / "edges.tif"
    result = write_tiled_canny_edges(
        source, output, source_checksum=checksum, tile=tile, **profile
    )
    with rasterio.open(output) as f:
        assert f.crs.to_epsg() == 32633 and f.transform == affine
        assert f.dtypes == ("uint8",) and f.nodata is None
        np.testing.assert_array_equal(f.read(1), expected)
    assert result["thresholds"] == thresholds
    assert result["usable_gradient_count"] == mask.usable_gradient_count
    assert result["valid_sample_count"] == mask.valid_sample_count
    assert (result["elevation_min"], result["elevation_max"]) == (
        floor * 0.25 - 20,
        ceil * 0.25 - 20,
    )
    assert result["source_checksum"] == checksum


def test_clipped_and_offset_cores_have_identical_gradients_and_nms():
    image = np.random.default_rng(907).integers(0, 256, (29, 34), dtype=np.uint8)
    valid = np.ones_like(image, dtype=bool)
    valid[8:11, 14:17] = False
    valid[-2:, 0:2] = False
    samples = np.ma.array(image.astype(np.float64), mask=~valid)
    sigma, radius, aperture = 1.0, 3, 5
    basis = _masked_gradients(
        np.where(valid, image, np.uint8(0)), valid, sigma, radius, aperture, True
    )
    for core in (
        Window(0, 0, 3, 5),
        Window(12, 4, 7, 11),
        Window(31, 26, 3, 3),
        Window(13, 26, 8, 3),
    ):
        cropped = _core_gradients(
            SimpleNamespace(width=34, height=29),
            core,
            lambda w: samples[w.toslices()],
            0,
            255,
            sigma,
            radius,
            aperture,
            True,
        )
        for field, whole in zip(cropped, basis, strict=True):
            oracle = whole[core.toslices()]
            if field.dtype == np.float64:
                field, oracle = field.view(np.uint64), oracle.view(np.uint64)
            np.testing.assert_array_equal(field, oracle)


def test_seam_union_seed_does_not_depend_on_merge_order():
    links = [(1, 4), (5, 6), (4, 5), (3, 7), (6, 8)]
    for order in (links, list(reversed(links)), links[2:] + links[:2]):
        seams = _SeamComponents(1024**2)
        for component in (1, 3, 4, 5, 6, 7, 8):
            seams.add(component, component == 8)
        for left, right in order:
            seams.connect(left, right)
        assert [seams.state(i) for i in (1, 3, 4, 5, 6, 7, 8)] == [
            True,
            False,
            True,
            True,
            True,
            False,
            True,
        ]


def test_exact_radix_rank_and_endpoint_rounding(tmp_path):
    a = float.fromhex("0x1.a8cd2a22dd5a0p+9")
    b = float.fromhex("0x1.59aa042bf3390p+15")
    p = float.fromhex("0x1.8ffffffffffffp+6")
    population = tmp_path / "magnitudes.bin"
    for values, percentiles in [
        (np.array([b, a]), (31.7, p)),
        (np.ones(100), (16, 76)),
        (np.zeros(0), (25, 50)),
        (np.repeat(np.arange(1.0, 1000.0), 71)[::-1], (52.5, 97.9)),
    ]:
        values.tofile(population)
        reference = (
            np.percentile(values, percentiles, method="linear")
            if values.size
            else [0.0, 0.0]
        )
        exact = _global_percentiles(population, values.size, percentiles, lambda: False)
        assert tuple(float(v).hex() for v in exact) == tuple(
            float(v).hex() for v in reference
        )
    np.array([a, b]).tofile(population)
    _, high = _global_percentiles(population, 2, (25, p), lambda: False)
    assert high.hex() == "0x1.59aa042bf338fp+15" and b > high


@pytest.mark.parametrize("tile", [1, 2, 3, 5])
@pytest.mark.parametrize("interrupt_chain", [False, True])
def test_one_seed_crosses_seams_and_four_tile_corner(tmp_path, tile, interrupt_chain):
    magnitude = np.zeros((9, 9), dtype=float)
    np.fill_diagonal(magnitude, 10.0)
    magnitude[0, 0] = 20.0
    if interrupt_chain:
        magnitude[3, 3] = 0.0
    src = SimpleNamespace(width=9, height=9)

    def gradient(core):
        row, col = core.toslices()
        subset = magnitude[row, col]
        return subset, np.ones_like(subset, dtype=bool), subset > 0

    seams = _SeamComponents(1024**2)
    _label_tiles(src, tile, gradient, 5, 15, tmp_path, seams, lambda: False)
    output = np.zeros_like(magnitude, dtype=bool)
    for index, core in enumerate(windows(src.width, src.height, tile)):
        output[core.toslices()] = _edge_tile(
            src, core, tmp_path / f"{index}.npz", seams
        )
    expected = np.arange(9) < (3 if interrupt_chain else 9)
    np.testing.assert_array_equal(output, np.diag(expected))


def test_cancellation_during_a_frontier_join():
    joined = 0

    def connect(left, right):
        nonlocal joined
        assert left and right
        joined += 1

    frontier = np.ones(512, dtype=np.int64)
    with pytest.raises(Cancelled):
        _connect_frontier(
            SimpleNamespace(connect=connect),
            frontier,
            frontier,
            0,
            lambda: joined > 32,
        )
    assert 32 < joined <= 128 * 3


def test_cancel_invalid_budget_and_untrusted_checksum_leave_no_artifact(tmp_path):
    source, output = tmp_path / "raster.tif", tmp_path / "edges.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=10,
        height=10,
        count=1,
        dtype="int16",
        crs="EPSG:32633",
        transform=Affine(1, 0, 1000, 0, -1, 1000),
    ) as f:
        f.write(np.zeros((10, 10), dtype=np.int16), 1)
    checksum = digest_file(source, lambda: False)
    options = dict(tile=3, sigma=1, low=20, high=50)
    progress = []
    with pytest.raises(Cancelled):
        write_tiled_canny_edges(
            source,
            output,
            source_checksum=checksum,
            **options,
            progress=progress.append,
            cancelled=lambda: progress == [0.25],
        )
    with pytest.raises(ValueError, match="memory budget"):
        write_tiled_canny_edges(
            source, output, source_checksum=checksum, memory_bytes=0, **options
        )
    with pytest.raises(ValueError, match="checksum"):
        write_tiled_canny_edges(source, output, source_checksum="unexpected", **options)

    def change_snapshot(fraction):
        if fraction == 0.75:
            (snapshot,) = tmp_path.glob("*/source.tif")
            with snapshot.open("ab") as stream:
                stream.write(b"synthetic mutation")

    with pytest.raises(ValueError, match="snapshot changed"):
        write_tiled_canny_edges(
            source,
            output,
            source_checksum=checksum,
            **options,
            progress=change_snapshot,
        )
    assert set(tmp_path.iterdir()) == {source}
    assert checksum == digest_file(source, lambda: False)
    result = write_tiled_canny_edges(
        source, output, source_checksum=checksum, **options
    )
    assert result["positive_gradient_count"] == 0
    with rasterio.open(output) as f:
        assert not f.read(1).any()
