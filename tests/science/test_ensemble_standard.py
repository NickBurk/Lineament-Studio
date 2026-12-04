import json

import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine

from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.execution import Cancelled
from lineament_core.science.ensemble_standard import (
    ensemble_plan,
    export_standard_ensemble,
)


def _dem(path, array):
    height, width = array.shape
    transform = Affine(2, 0.25, 500000, 0.5, -2, 5500000)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=width,
        height=height,
        count=1,
        dtype="int16",
        nodata=-9999,
        crs="EPSG:32633",
        transform=transform,
    ) as layer:
        layer.write(array, 1)
        layer.set_band_unit(1, "m")
    return transform


def test_standard_plan_minimum_and_common_nondivisible_coverage():
    assert ensemble_plan(96, 96)["searched_source_pixels"] == [4, 4, 88, 88]
    assert ensemble_plan(127, 131)["searched_source_pixels"] == [4, 4, 116, 120]
    assert ensemble_plan(1029, 900)["footprint_source_pixels"] == [0, 0, 512, 512]
    assert ensemble_plan(96, 96)["estimate"]["time_seconds"] is None
    with pytest.raises(ValueError, match="96"):
        ensemble_plan(95, 96)


def test_runs_actual_hillshade_and_detection_at_all_24_configurations(tmp_path):
    array = np.zeros((131, 127), dtype="int16")
    array[:, 60:] = 200
    dem = tmp_path / "dem.tif"
    source_affine = _dem(dem, array)
    project = Project.create(tmp_path / "project")
    try:
        source_id = project.add_dem(dem, "copy")
        before = project.snapshot()
        output = tmp_path / "auto-ensemble.geojson"
        progress = []
        export_standard_ensemble(
            project, source_id, output, distance_m=15, progress=progress.append
        )
        document = json.loads(output.read_text(encoding="utf-8"))
        evidence = document["lineament_ensemble"]
        assert evidence["searched_source_pixels"] == [4, 4, 116, 120]
        assert evidence["eligible_runs"] == 24
        assert evidence["eligible_scales"] == 3 and evidence["eligible_families"] == 1
        assert [row["scale_factor"] for row in evidence["scales"]] == [1, 2, 4]
        assert (
            len(
                {
                    row["run_id"]
                    for scale in evidence["scales"]
                    for row in scale["directions"]
                }
            )
            == 24
        )
        for row in evidence["scales"]:
            search_grid = Affine(*row["searched_transform"])
            assert search_grid @ (0, 0) == source_affine @ (4, 4)
            assert search_grid @ (0.5, 0.5) == source_affine @ (
                4 + row["scale_factor"] * 0.5,
                4 + row["scale_factor"] * 0.5,
            )
        assert document["features"]
        for item in document["features"]:
            fields = item["properties"]
            assert fields["run_count"] == 24 and fields["scale_count"] == 3
            assert fields["family_count"] == 1
            assert 0 < fields["stability"] <= 1
            assert all(
                499000 < x < 501000 for x, _ in fields["projected_representative"]
            )
        assert progress == sorted(progress) and progress[-1] == 1
        assert project.snapshot() == before
    finally:
        project.close()


def test_cancel_after_first_configuration_does_not_publish(tmp_path):
    dem = tmp_path / "dem.tif"
    _dem(dem, np.zeros((96, 96), dtype="int16"))
    project = Project.create(tmp_path / "project")
    try:
        source_id = project.add_dem(dem, "copy")
        output = tmp_path / "unpublished.geojson"
        progress = []
        with pytest.raises(Cancelled):
            export_standard_ensemble(
                project,
                source_id,
                output,
                distance_m=10,
                progress=progress.append,
                cancelled=lambda: bool(progress),
            )
        assert len(progress) == 1 and not output.exists()
    finally:
        project.close()
