import numpy as np
import pytest
from affine import Affine

from lineament_core.science.curvature import NODATA, laplacian


@pytest.mark.parametrize("sign", [-1, 1])
def test_quadratic_hessian_on_sheared_rotated_mixed_unit_grid(sign):
    rows, cols = np.indices((11, 13), dtype=float)
    transform = Affine(2, 1.5, 30, 1, -3, 12)
    x = 0.5 * (2 * cols + 1.5 * rows)
    y = 0.5 * (cols - 3 * rows)
    elevation = sign * (2 * x**2 + 3 * x * y + 5 * y**2) / 0.25
    expected = sign * 14
    actual = laplacian(elevation, transform, 0.5, 0.25)
    np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-10)
    np.testing.assert_array_equal(
        laplacian(elevation + 400, transform, 0.5, 0.25), actual
    )


def test_plane_and_full_stencil_mask():
    rows, cols = np.indices((9, 9))
    values = np.ma.array(4 + 3 * cols - rows, mask=False)
    values.mask[3, 3] = True
    actual = laplacian(values, Affine.scale(2, -3), 1, 1)
    assert np.count_nonzero(actual == NODATA) == 9
    assert np.count_nonzero(actual == 0) == 40


def test_rejects_numerically_degenerate_grid():
    with pytest.raises(ValueError, match="degenerate"):
        laplacian(np.zeros((3, 3)), Affine.scale(1, 1e-10), 1, 1)


def test_geotiff_keeps_signed_values_and_mask_across_tiles(tmp_path):
    import rasterio
    from rasterio.enums import MaskFlags

    from lineament_core.science.curvature import run
    from lineament_core.science.slope import SlopeParameters

    rows, cols = np.indices((11, 13), dtype=float)
    transform = Affine(2, 1, 500000, 1, -3, 5500000)
    x, y = 2 * cols + rows, cols - 3 * rows
    data = -(x**2 + y**2)
    data[4, 5] = -9999
    source = tmp_path / "dem.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=13,
        height=11,
        count=1,
        dtype="float64",
        transform=transform,
        crs="EPSG:32633",
        nodata=-9999,
    ) as dataset:
        dataset.write(data, 1)
        dataset.set_band_unit(1, "m")
    outputs = []
    for tile in (3, 32):
        path = tmp_path / f"curvature-{tile}.tif"
        run(source, path, SlopeParameters(1), tile=tile)
        with rasterio.open(path) as result:
            assert result.files == [str(path)]
            assert result.transform == transform
            assert result.units == ("1/m",)
            assert result.mask_flag_enums == ([MaskFlags.per_dataset],)
            assert result.nodata == NODATA
            values, mask = result.read(1), result.read_masks(1)
            np.testing.assert_array_equal(values == NODATA, mask == 0)
            assert np.count_nonzero(mask) == 9 * 11 - 9
            np.testing.assert_allclose(values[mask != 0], -4, rtol=0, atol=1e-10)
            outputs.append((values, mask))
    np.testing.assert_array_equal(outputs[0][0], outputs[1][0])
    np.testing.assert_array_equal(outputs[0][1], outputs[1][1])

    from io import BytesIO
    from uuid import UUID, uuid4

    from lineament_core.application import AlgorithmRegistry, Job
    from lineament_core.domain import ProjectRef, SourceAssetRef
    from lineament_core.infrastructure.data.project import Project
    from lineament_core.lifecycle import ExitCode, JobLifecycle, JobState
    from lineament_core.science.curvature import DESCRIPTOR
    from lineament_core.wire import encode_command
    from lineament_core.worker import serve

    project = Project.create(tmp_path / "work")
    source_id = project.add_dem(source, "copy")
    job = Job(
        uuid4(),
        ProjectRef(UUID(project.snapshot()["project_id"])),
        DESCRIPTOR.algorithm,
        {"source": SourceAssetRef(UUID(source_id))},
        {"vertical_metres_per_unit": 1, "tile": 3},
        "standard",
    )
    registry = AlgorithmRegistry()
    registry.register(DESCRIPTOR)
    assert dict(registry.validate(job)) == {
        "vertical_metres_per_unit": 1,
        "band": 1,
        "tile": 3,
    }
    project.close()
    frames = BytesIO()
    status = serve(project.root, BytesIO(encode_command(job)), frames)
    assert status is ExitCode.COMPLETED
    lifecycle = JobLifecycle(job)
    for line in frames.getvalue().splitlines(keepends=True):
        lifecycle.accept_frame(line)
    assert lifecycle.finish(status) is JobState.COMPLETED
    (artifact,) = lifecycle.result.artifacts
    assert artifact.kind == "raster"
    reopened = Project.open(project.root)
    (item,) = reopened.snapshot()["results"]
    assert item["id"] == str(artifact.id)
    assert item["provenance"]["algorithm"] == "curvature_laplacian"
    assert item["provenance"]["output"]["dtype"] == "float64"
    assert item["provenance"]["parameters"]["output_unit"] == "1/m"
    reopened.close()


def test_rejects_affine_metric_underflow():
    grid = Affine.scale(1e170, -1e170)
    with pytest.raises(ValueError, match="scaling exceeds"):
        laplacian(np.eye(3) * 1e300, grid, 1, 1)
