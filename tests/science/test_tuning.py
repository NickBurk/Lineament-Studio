import json
import subprocess
import sys
from uuid import UUID, uuid4

import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine

from lineament_core.application import Job
from lineament_core.domain import ProjectRef, SourceAssetRef
from lineament_core.infrastructure.data.exchange_jobs import TUNING_PREVIEW
from lineament_core.infrastructure.data.project import Project
from lineament_core.lifecycle import JobLifecycle, JobState
from lineament_core.science.tuning import tuning_preview
from lineament_core.wire import encode_command


def _dem(path, pixels, *, crs="EPSG:32633"):
    height, width = pixels.shape
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=width,
        height=height,
        count=1,
        dtype="int16",
        nodata=-9999,
        crs=crs,
        transform=Affine(2, 0.25, 500000, 0.5, -2, 5500000),
    ) as layer:
        layer.write(pixels, 1)
        layer.scales = (0.5,)
        layer.offsets = (100,)
    return path


def test_tuning_window_uses_only_valid_coverage(tmp_path):
    pixels = np.zeros((300, 400), dtype="int16")
    pixels[:, 0] = -9999
    pixels[:, 200:] = 100
    path = _dem(tmp_path / "dem.tif", pixels)
    preview = tuning_preview(path)
    assert preview["window"] == [72, 22, 256, 256]
    assert preview["selection_range_p95_minus_p05"] == 50
    assert [row["preset"] for row in preview["suggestions"]] == [
        "sensitive",
        "balanced",
        "conservative",
    ]
    assert all(
        row["parameters"]["window"] == preview["window"]
        for row in preview["suggestions"]
    )
    assert preview["suggestions"][0]["line_count"] > 0
    assert all(
        (row["line_count"] > 0) == (row["total_length_m"] > 0)
        for row in preview["suggestions"]
    )
    assert preview == tuning_preview(path)


def test_tuning_rejects_all_unobserved_or_geographic_input(tmp_path):
    array = np.full((32, 32), -9999, dtype="int16")
    with pytest.raises(ValueError, match="fully observed"):
        tuning_preview(_dem(tmp_path / "masked.tif", array))
    with pytest.raises(ValueError, match="projected"):
        tuning_preview(_dem(tmp_path / "geographic.tif", array, crs="EPSG:4326"))


def test_tuning_worker_publishes_advice_without_a_project_result(tmp_path):
    array = np.zeros((40, 64), dtype="int16")
    array[:, 30:] = 100
    root = tmp_path / "project"
    project = Project.create(root)
    try:
        source_id = project.add_dem(_dem(tmp_path / "small.tif", array), "copy")
        before = project.snapshot()
        job = Job(
            uuid4(),
            ProjectRef(UUID(before["project_id"])),
            TUNING_PREVIEW.algorithm,
            {"source": SourceAssetRef(UUID(source_id))},
            {},
            "standard",
        )
        destination = tmp_path / "preview.json"
        request = subprocess.run(
            [
                sys.executable,
                "-m",
                "lineament_core.worker",
                str(root),
                "--exchange-target",
                str(destination),
            ],
            capture_output=True,
            input=encode_command(job),
            timeout=30,
            check=False,
        )
        assert request.returncode == 0, request.stderr.decode(errors="replace")
        lifecycle = JobLifecycle(job)
        for frame in request.stdout.splitlines(keepends=True):
            lifecycle.accept_frame(frame)
        assert lifecycle.finish(request.returncode) is JobState.COMPLETED
        assert lifecycle.result.artifacts[0].kind == "tuning_preview"
        report = json.loads(destination.read_bytes())
        assert report["job_id"] == str(job.id) and report["actor_id"] == "desktop-user"
        assert report["source_checksum"] == before["assets"][0]["checksum"]
        assert report["approval"] is None
        assert project.snapshot() == before
    finally:
        project.close()
