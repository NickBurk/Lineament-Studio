"""Exercise the installed Worker against a real project and GeoTIFF."""

from io import BytesIO
import subprocess
import sys
import time
from threading import Event, Thread
from uuid import UUID, uuid4

import numpy as np
import pytest
import rasterio
from rasterio.transform import Affine

from lineament_core.application import Job
from lineament_core.domain import AlgorithmRef, ProjectRef, SourceAssetRef
from lineament_core.infrastructure.data.project import Project
from lineament_core.lifecycle import ExitCode, JobLifecycle, JobState
from lineament_core.science.hillshade import VERSION
from lineament_core.science.slope import VERSION as SLOPE_VERSION
from lineament_core.wire import encode_command
from lineament_core.wire import Cancel, EventKind, decode_event, decode_version_offer
from lineament_core.worker import serve
from lineament_core import worker
from lineament_core.infrastructure.execution import Cancelled


def test_worker_subprocess_slope_publishes_and_reopens(tmp_path):
    source = tmp_path / "plane.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=9,
        height=9,
        count=1,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
        dtype="float32",
    ) as dataset:
        dataset.write(np.tile(np.arange(9, dtype="float32"), (9, 1)), 1)
        dataset.set_band_unit(1, "m")
    root = tmp_path / "Проект"
    project = Project.create(root)
    source_id = project.add_dem(source, "reference")
    project_id = project.snapshot()["project_id"]
    project.close()
    job = Job(
        uuid4(),
        ProjectRef(UUID(project_id)),
        AlgorithmRef("slope", SLOPE_VERSION),
        {"source": SourceAssetRef(UUID(source_id))},
        {"vertical_metres_per_unit": 1, "tile": 3},
        "standard",
    )
    process = subprocess.Popen(
        [sys.executable, "-m", "lineament_core.worker", str(root)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    try:
        process.stdin.write(encode_command(job))
        process.stdin.flush()
        # Deliberately keep stdin open: the Worker must terminate without
        # relying on a client EOF after its terminal event.
        returncode = process.wait(timeout=30)
        output = process.stdout.read()
        errors = process.stderr.read()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
        process.stdin.close()
        process.stdout.close()
        process.stderr.close()
    assert returncode == ExitCode.COMPLETED, errors.decode()
    lifecycle = JobLifecycle(job)
    for frame in output.splitlines(keepends=True):
        lifecycle.accept_frame(frame)
    assert lifecycle.finish(ExitCode(returncode)) is JobState.COMPLETED
    assert lifecycle.result.algorithm == job.algorithm
    events = [decode_event(frame) for frame in output.splitlines(keepends=True)]
    assert any(event.kind is EventKind.PROGRESS for event in events)
    assert events[-1].kind is EventKind.COMPLETED
    reopened = Project.open(root)
    result = reopened.snapshot()["results"][0]
    assert result["job_id"] == str(job.id)
    assert result["provenance"]["algorithm"] == "slope"
    assert result["provenance"]["parameters"]["tile_size"] == 3
    with rasterio.open(root / result["path"]) as raster:
        assert raster.dtypes == ("float32",)
        assert raster.nodata == -1
        assert raster.read(1, masked=True).count() > 0
    reopened.close()


def test_worker_subprocess_slope_cancels_without_result(tmp_path):
    source = tmp_path / "dem.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=9,
        height=9,
        count=1,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
        dtype="float32",
    ) as dataset:
        dataset.write(np.ones((9, 9), dtype="float32"), 1)
        dataset.set_band_unit(1, "m")
    root = tmp_path / "project"
    project = Project.create(root)
    source_id = project.add_dem(source, "reference")
    project_id = project.snapshot()["project_id"]
    project.close()
    job = Job(
        uuid4(),
        ProjectRef(UUID(project_id)),
        AlgorithmRef("slope", SLOPE_VERSION),
        {"source": SourceAssetRef(UUID(source_id))},
        {"vertical_metres_per_unit": 1},
        "standard",
    )
    run = subprocess.run(
        [sys.executable, "-m", "lineament_core.worker", str(root)],
        input=encode_command(job) + encode_command(Cancel(job.id)),
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert run.returncode == ExitCode.CANCELLED, run.stderr.decode()
    lifecycle = JobLifecycle(job)
    for frame in run.stdout.splitlines(keepends=True):
        lifecycle.accept_frame(frame)
    assert lifecycle.finish(ExitCode(run.returncode)) is JobState.CANCELLED
    reopened = Project.open(root)
    assert reopened.snapshot()["results"] == []
    reopened.close()


def test_worker_rejects_invalid_slope_requests_before_output(tmp_path):
    project = Project.create(tmp_path / "project")
    project_id = UUID(project.snapshot()["project_id"])
    project.close()
    for version, parameters in (
        ("0.9.0", {"vertical_metres_per_unit": 1}),
        (SLOPE_VERSION, {"vertical_metres_per_unit": 0}),
        (SLOPE_VERSION, {"vertical_metres_per_unit": 1, "azimuth": 315}),
        (SLOPE_VERSION, {"vertical_metres_per_unit": 1, "tile": True}),
    ):
        job = Job(
            uuid4(),
            ProjectRef(project_id),
            AlgorithmRef("slope", version),
            {"source": SourceAssetRef(uuid4())},
            parameters,
            "standard",
        )
        run = subprocess.run(
            [sys.executable, "-m", "lineament_core.worker", str(tmp_path / "project")],
            input=encode_command(job),
            capture_output=True,
            check=False,
            timeout=10,
        )
        assert run.returncode == ExitCode.INVALID_REQUEST
        assert run.stdout == b""


@pytest.mark.parametrize("mode", ["single", "explicit", "default"])
def test_worker_publishes_and_reopens_real_shading(tmp_path, mode):
    multidirectional = mode != "single"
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
        AlgorithmRef("multidirectional_hillshade", "1.0.0")
        if multidirectional
        else AlgorithmRef("hillshade", VERSION),
        {"source": SourceAssetRef(UUID(source_id))},
        {
            **(
                {"azimuths": [0, 90], "weights": [1, 3]}
                if mode == "explicit"
                else {"azimuth": 315}
                if mode == "single"
                else {}
            ),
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
    if multidirectional:
        assert results[0]["provenance"]["parameters"]["weights"] == (
            [1, 3] if mode == "explicit" else [1.0] * 8
        )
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


def test_invalid_control_aborts_before_publication(tmp_path, monkeypatch):
    project = Project.create(tmp_path / "Проект")
    project_id = UUID(project.snapshot()["project_id"])
    project.close()
    source_id = uuid4()
    job = Job(
        uuid4(),
        ProjectRef(project_id),
        AlgorithmRef("hillshade", VERSION),
        {"source": SourceAssetRef(source_id)},
        {"azimuth": 315, "altitude": 45, "z_factor": 1, "vertical_metres_per_unit": 1},
        "standard",
    )
    monkeypatch.setattr(
        Project,
        "snapshot",
        lambda self: {
            "project_id": str(project_id),
            "assets": [{"asset_id": str(source_id)}],
        },
    )
    published = []

    def wait_for_control(self, **kwargs):
        for _ in range(200):
            if kwargs["cancelled"]():
                raise Cancelled()
            time.sleep(0.005)
        published.append(True)
        return str(uuid4())

    monkeypatch.setattr(Project, "register_result", wait_for_control)
    for control in (encode_command(Cancel(uuid4())), b"{broken}\n"):
        output = BytesIO()
        status = serve(
            tmp_path / "Проект", BytesIO(encode_command(job) + control), output
        )
        assert status is ExitCode.INVALID_REQUEST
        assert not published
        assert b'"type":"completed"' not in output.getvalue()


def test_late_invalid_control_preserves_completed_result(tmp_path, monkeypatch):
    project = Project.create(tmp_path / "Проект")
    project_id = UUID(project.snapshot()["project_id"])
    project.close()
    source_id = uuid4()
    job = Job(
        uuid4(),
        ProjectRef(project_id),
        AlgorithmRef("hillshade", VERSION),
        {"source": SourceAssetRef(source_id)},
        {"azimuth": 315, "altitude": 45, "z_factor": 1, "vertical_metres_per_unit": 1},
        "standard",
    )
    monkeypatch.setattr(
        Project,
        "snapshot",
        lambda self: {
            "project_id": str(project_id),
            "assets": [{"asset_id": str(source_id)}],
        },
    )
    ready = Event()

    class LateControl:
        def __init__(self):
            self.first = True

        def readline(self, size):
            if self.first:
                self.first = False
                return encode_command(job)
            assert ready.wait(2)
            return b"{broken}\n"

    threads = []

    def tracked_thread(*args, **kwargs):
        thread = Thread(*args, **kwargs)
        threads.append(thread)
        return thread

    def publish_after_boundary(self, **kwargs):
        kwargs["on_commit_started"]()
        ready.set()
        threads[0].join(2)
        assert not threads[0].is_alive()
        return str(uuid4())

    monkeypatch.setattr(worker, "Thread", tracked_thread)
    monkeypatch.setattr(Project, "register_result", publish_after_boundary)
    output = BytesIO()
    status = serve(tmp_path / "Проект", LateControl(), output)
    assert status is ExitCode.COMPLETED
    lifecycle = JobLifecycle(job)
    for frame in output.getvalue().splitlines(keepends=True):
        lifecycle.accept_frame(frame)
    assert lifecycle.finish(status) is JobState.COMPLETED
