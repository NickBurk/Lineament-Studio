"""Exercise the installed Worker against a real project and GeoTIFF."""

from io import BytesIO
import subprocess
import sys
from uuid import UUID, uuid4

import numpy as np
import rasterio
from rasterio.transform import Affine

from lineament_core.application import Job
from lineament_core.domain import AlgorithmRef, ProjectRef, SourceAssetRef
from lineament_core.infrastructure.data.project import Project
from lineament_core.lifecycle import ExitCode, JobLifecycle, JobState
from lineament_core.science.hillshade import VERSION
from lineament_core.wire import encode_command
from lineament_core.wire import decode_version_offer
from lineament_core.worker import serve


def test_worker_publishes_and_reopens_real_hillshade(tmp_path):
    source = tmp_path / "Высота.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=7,
        height=7,
        count=1,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
        dtype="int16",
    ) as dataset:
        dataset.write(np.arange(49, dtype="int16").reshape(7, 7), 1)
        dataset.set_band_unit(1, "m")
    project = Project.create(tmp_path / "Проект")
    source_id = project.add_dem(source, "reference")
    project_id = project.snapshot()["project_id"]
    project.close()
    job = Job(
        uuid4(),
        ProjectRef(UUID(project_id)),
        AlgorithmRef("hillshade", VERSION),
        {"source": SourceAssetRef(UUID(source_id))},
        {
            "azimuth": 315,
            "altitude": 45,
            "z_factor": 1,
            "vertical_metres_per_unit": 1,
            "tile": 3,
        },
        "standard",
    )
    output = BytesIO()
    status = serve(tmp_path / "Проект", BytesIO(encode_command(job)), output)
    assert status is ExitCode.COMPLETED
    lifecycle = JobLifecycle(job)
    for frame in output.getvalue().splitlines(keepends=True):
        lifecycle.accept_frame(frame)
    assert lifecycle.finish(status) is JobState.COMPLETED
    assert lifecycle.result is not None
    assert len(lifecycle.result.artifacts) == 1
    reopened = Project.open(tmp_path / "Проект")
    results = reopened.snapshot()["results"]
    assert len(results) == 1
    assert results[0]["id"] == str(lifecycle.result.artifacts[0].id)
    assert results[0]["job_id"] == str(job.id)
    reopened.close()


def test_worker_rejects_unbound_project_before_emitting(tmp_path):
    project = Project.create(tmp_path / "Проект")
    project.close()
    job = Job(
        uuid4(),
        ProjectRef(uuid4()),
        AlgorithmRef("hillshade", VERSION),
        {"source": SourceAssetRef(uuid4())},
        {"azimuth": 315, "altitude": 45, "z_factor": 1, "vertical_metres_per_unit": 1},
        "standard",
    )
    output = BytesIO()
    assert (
        serve(tmp_path / "Проект", BytesIO(encode_command(job)), output)
        is ExitCode.INVALID_REQUEST
    )
    assert output.getvalue() == b""


def test_worker_probe_and_malformed_request():
    probe = subprocess.run(
        [sys.executable, "-m", "lineament_core.worker", "--probe"],
        capture_output=True,
        check=True,
    )
    assert decode_version_offer(probe.stdout) == ("1.0",)
    invalid = subprocess.run(
        [sys.executable, "-m", "lineament_core.worker", "."],
        input=b"invalid\n",
        capture_output=True,
        check=False,
    )
    assert invalid.returncode == ExitCode.INVALID_REQUEST
    assert invalid.stdout == b""
