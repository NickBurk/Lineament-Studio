import json
import subprocess
import sys
from uuid import uuid4

import numpy as np
import pytest
import rasterio
from pyogrio import read_info
from pyogrio.raw import read
from rasterio.crs import CRS
from rasterio.transform import Affine

from lineament_core.infrastructure.gis.vector import read_candidate_lines
from lineament_core.wire import Cancel, decode_event, encode_command


def test_qgis_bridge_publishes_only_completed_new_native_result(tmp_path):
    source = tmp_path / "dem.tif"
    output = tmp_path / "candidate.gpkg"
    data = np.zeros((80, 64), dtype="int16")
    data[:, 32:] = 200
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=64,
        height=80,
        count=1,
        dtype="int16",
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as layer:
        layer.write(data, 1)
        layer.set_band_unit(1, "m")

    def bridge(job, payload=b""):
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "lineament_desktop",
                "--qgis-process",
                "--version",
                "1",
                "--job-id",
                str(job),
                "--mode",
                "SINGLE",
                "--dem",
                str(source),
                "--output",
                str(output),
            ],
            input=payload,
            capture_output=True,
            timeout=30,
            check=False,
        )

    cancelled_job = uuid4()
    stopped = bridge(cancelled_job, encode_command(Cancel(cancelled_job)))
    assert stopped.returncode == 3, stopped.stderr.decode(errors="replace")
    stopped_events = [
        decode_event(line) for line in stopped.stdout.splitlines(keepends=True)
    ]
    assert [item.kind.value for item in stopped_events] == [
        "started",
        "cancel_requested",
        "cancelled",
    ]
    assert not output.exists()
    job = uuid4()
    finished = bridge(job)
    assert finished.returncode == 0, finished.stderr.decode(errors="replace")
    events = [decode_event(line) for line in finished.stdout.splitlines(keepends=True)]
    assert [item.kind.value for item in events][-3:] == [
        "commit_started",
        "artifact_created",
        "completed",
    ]
    assert all(item.job_id == job for item in events)
    crs, segments = read_candidate_lines(output)
    assert CRS.from_wkt(crs).to_epsg() == 32633 and segments
    existing = output.read_bytes()
    assert bridge(uuid4()).returncode != 0
    assert output.read_bytes() == existing


def test_qgis_bridge_enforces_copy_budget_when_dem_grows(tmp_path, monkeypatch):
    from io import BytesIO

    import pytest
    from lineament_core import qgis_bridge

    source = tmp_path / "small.tif"
    source.write_bytes(b"fixture")
    output = tmp_path / "result.gpkg"
    monkeypatch.setattr(qgis_bridge, "_MAX_SOURCE_BYTES", source.stat().st_size)
    real_copy = qgis_bridge.copy_stream

    def append_then_copy(stream, target, cancelled, *, max_bytes=None):
        with source.open("ab") as writer:
            writer.write(b"more")
        real_copy(stream, target, cancelled, max_bytes=max_bytes)

    monkeypatch.setattr(qgis_bridge, "copy_stream", append_then_copy)
    with pytest.raises(ValueError, match="maximum copy size"):
        qgis_bridge._single(source, output, uuid4(), BytesIO(), BytesIO())
    assert not output.exists()


def test_qgis_bridge_rejects_network_paths_before_processing(tmp_path, monkeypatch):
    from lineament_core import qgis_bridge
    from lineament_core.lifecycle import ExitCode

    def unexpected(*args):
        raise AssertionError("Network input reached the processing launcher")

    monkeypatch.setattr(qgis_bridge, "_single", unexpected)
    common = ["--version", "1", "--job-id", str(uuid4()), "--mode", "SINGLE"]
    for raw in (r"\\server\share\terrain.tif", r"\\.\C:\terrain.tif"):
        assert (
            qgis_bridge.main(
                [*common, "--dem", raw, "--output", str(tmp_path / "out.gpkg")]
            )
            is ExitCode.FAILED
        )


@pytest.mark.parametrize(
    ("mode", "suffix"), [("HILLSHADE", ".tif"), ("ENSEMBLE", ".gpkg")]
)
def test_qgis_bridge_publishes_hillshade_and_projected_ensemble(tmp_path, mode, suffix):
    source = tmp_path / "рельеф.tif"
    output = tmp_path / f"результат{suffix}"
    data = np.zeros((128, 128), dtype="int16")
    data[:, 64:] = 200
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=128,
        height=128,
        count=1,
        dtype="int16",
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as layer:
        layer.write(data, 1)
        layer.set_band_unit(1, "m")
    command = [
        sys.executable,
        "-m",
        "lineament_desktop",
        "--qgis-process",
        "--version",
        "1",
        "--job-id",
        str(uuid4()),
        "--mode",
        mode,
        "--dem",
        str(source),
        "--output",
        str(output),
    ]
    if mode == "ENSEMBLE":
        invalid = subprocess.run(
            [*command, "--distance-m", "0"], input=b"", capture_output=True, timeout=30
        )
        assert invalid.returncode != 0 and not output.exists()
        assert b"finite and positive" in invalid.stderr
        command.extend(["--distance-m", "8"])
    result = subprocess.run(command, input=b"", capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    events = [decode_event(line) for line in result.stdout.splitlines(keepends=True)]
    assert events[-1].kind.value == "completed"
    assert any(event.kind.value == "commit_started" for event in events)
    if mode == "HILLSHADE":
        with rasterio.open(output) as layer:
            assert layer.crs.to_epsg() == 32633
            assert layer.nodata == -1 and layer.dtypes == ("float32",)
            assert layer.read(1, masked=True)[40, 16] == pytest.approx(2**-0.5)
            assert not layer.read_masks(1)[0].any()
    else:
        info = read_info(output)
        assert info["layer_name"] == "ensemble_candidates"
        assert CRS.from_string(info["crs"]).to_epsg() == 32633
        assert info["features"] > 0
        assert info["total_bounds"][0] >= 500000
        _, _, _, columns = read(
            output,
            columns=["run_count", "family_count", "scale_count", "ambiguous_count"],
        )
        assert set(columns[0]) == {24}
        assert set(columns[1]) == {1}
        assert set(columns[2]) == {3}
        assert all(columns[3] >= 0)
        metadata = json.loads(info["dataset_metadata"]["LINEAMENT_ENSEMBLE"])
        assert metadata["eligible_runs"] == 24
        assert metadata["mode"] == "standard-24"


def test_guarded_qgis_bridge_detaches_projected_mask_evidence(tmp_path):
    source = tmp_path / "смешанная.tif"
    output = tmp_path / "линии.gpkg"
    data = np.zeros((96, 64), dtype="int16")
    data[:, 32:] = 200
    data[43:53, 24:40] = -9999
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=64,
        height=96,
        count=1,
        dtype=data.dtype,
        nodata=-9999,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as layer:
        layer.write(data, 1)
    original = source.read_bytes()
    job = uuid4()
    run = subprocess.run(
        [
            sys.executable,
            "-m",
            "lineament_desktop",
            "--qgis-process",
            "--version",
            "1",
            "--job-id",
            str(job),
            "--mode",
            "GUARDED",
            "--dem",
            str(source),
            "--output",
            str(output),
        ],
        input=b"",
        capture_output=True,
        timeout=30,
        check=False,
    )
    assert run.returncode == 0, run.stderr.decode(errors="replace")
    assert [
        decode_event(line).kind.value for line in run.stdout.splitlines(keepends=True)
    ][-3:] == [
        "commit_started",
        "artifact_created",
        "completed",
    ]
    assert source.read_bytes() == original
    crs, segments = read_candidate_lines(output)
    assert CRS.from_wkt(crs).to_epsg() == 32633 and len(segments) == 2
    assert all(
        geometry[0][0] == geometry[1][0] == 500063 for geometry, _, _ in segments
    )
    metadata = json.loads(read_info(output)["dataset_metadata"]["LINEAMENT_DETECTION"])
    assert metadata["algorithm_version"] == "1.4.0"
    assert metadata["parameters"]["mask"]["valid_sample_count"] == 64 * 96 - 160
    assert metadata["project_artifact_checksum"].startswith("sha256:")
