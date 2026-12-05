import json
import subprocess
import sys
from datetime import datetime, timezone
from uuid import UUID, uuid4
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import pytest
import rasterio
from rasterio.crs import CRS
from rasterio.io import MemoryFile
from rasterio.transform import Affine

from lineament_core.application import Job
from lineament_core.domain import ProjectRef
from lineament_core.infrastructure.data.dataset_export import export_dataset
from lineament_core.infrastructure.data.exchange_jobs import TRAIN_FOREST
from lineament_core.infrastructure.data.manifest import encode
from lineament_core.infrastructure.data.ml_dataset import (
    _Label,
    _surviving_labels,
    export_trained_forest,
)
from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.data.review_snapshot import (
    export_review_snapshot,
    review_source,
)
from lineament_core.lifecycle import JobLifecycle, JobState
from lineament_core.review import ReviewDecision, ReviewSet, ReviewStatus
from lineament_core.wire import encode_command


def test_training_rejects_entirely_conflicting_geometry_in_final_mask():
    crs = CRS.from_epsg(32633)
    affine = Affine(2, 0, 500000, 0, -2, 5500000)
    label = _Label(
        {"mask_value": 1, "annotation_id": "candidate"},
        (affine @ (2.5, 1.5), affine @ (2.5, 6.5)),
    )
    for code, expected in ((0, ()), (2, ()), (255, ()), (1, ("candidate",))):
        with MemoryFile() as output:
            with output.open(
                driver="GTiff",
                width=8,
                height=8,
                count=1,
                dtype="uint8",
                nodata=255,
                crs=crs,
                transform=affine,
            ) as layer:
                layer.write(np.full((8, 8), code, dtype="uint8"), 1)
            raw = output.read()
        result = _surviving_labels(
            raw,
            transform=affine,
            crs=crs,
            size=8,
            labels=(label,),
            cancelled=lambda: False,
        )
        assert tuple(result) == expected


def test_bound_project_dataset_forest_archive_and_forged_annotation(
    tmp_path, monkeypatch
):
    affine = Affine(2, 0, 500000, 0, -2, 5500000)
    path = tmp_path / "striped-dem.tif"
    values = np.broadcast_to(((np.arange(128) // 8) % 2) * 100, (64, 128)).astype(
        "int16"
    )
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=128,
        height=64,
        count=1,
        dtype="int16",
        crs="EPSG:32633",
        transform=affine,
    ) as layer:
        layer.write(values, 1)
        layer.set_band_unit(1, "m")
    project = Project.create(tmp_path / "project")
    try:
        dem = project.add_dem(path, "copy")
        result = project.register_result(
            source_id=dem,
            job_id=str(uuid4()),
            detection={
                "window": [0, 0, 128, 64],
                "canny": {"sigma": 1, "low": 15, "high": 50},
                "hough": {
                    "rho": 1,
                    "theta": np.pi / 180,
                    "votes": 20,
                    "min_length": 40,
                    "max_gap": 1,
                },
                "percentile": True,
            },
        )
        source, count = review_source(project, UUID(result))
        assert count >= 7
        when = datetime(2026, 12, 3, 10, tzinfo=timezone.utc)
        decisions = tuple(
            ReviewDecision(
                i,
                ReviewStatus.ACCEPTED if i % 2 else ReviewStatus.REJECTED,
                i,
                i,
                when,
                geometry=(affine @ (x, 9.5), affine @ (x, 45.5 if i % 2 else 21.5)),
                geometry_reason="Synthetic identifiable field trace",
            )
            for i, x in enumerate((10.5, 16.5, 85.5, 91.5, 109.5, 118.5), 1)
        )
        decisions = (
            *decisions,
            ReviewDecision(
                7,
                ReviewStatus.ACCEPTED,
                7,
                7,
                when,
                geometry=(affine @ (15.5, 16.5), affine @ (115.5, 16.5)),
                geometry_reason="Long trace deliberately crosses split territories",
            ),
        )
        review = ReviewSet(
            uuid4(), uuid4(), "Training fixture", source, when, decisions
        )
        snapshot = tmp_path / "snapshot.json"
        dataset = tmp_path / "dataset.zip"
        destination = tmp_path / "Модели проекта"
        destination.mkdir()
        output = destination / "случайный лес.zip"
        export_review_snapshot(project, review, snapshot)
        export_dataset(
            project, snapshot, dataset, size=8, stride=8, ratios=(60, 20, 20)
        )
        job = Job(
            uuid4(),
            ProjectRef(source.project_id),
            TRAIN_FOREST.algorithm,
            {},
            {"seed": 23},
            "standard",
        )
        worker = subprocess.run(
            [
                sys.executable,
                "-m",
                "lineament_core.worker",
                str(project.root),
                "--exchange-target",
                str(output),
                "--review-snapshot",
                str(snapshot),
                "--dataset-archive",
                str(dataset),
            ],
            input=encode_command(job),
            capture_output=True,
            timeout=30,
            check=False,
        )
        assert worker.returncode == 0, worker.stderr.decode(errors="replace")
        lifecycle = JobLifecycle(job)
        for frame in worker.stdout.splitlines(keepends=True):
            lifecycle.accept_frame(frame)
        assert lifecycle.finish(worker.returncode) is JobState.COMPLETED
        assert lifecycle.result.artifacts[0].kind == "forest_model"
        with ZipFile(output) as archive:
            report = json.loads(archive.read("metadata.json"))
            assert report["seed"] == 23 and report["source_result_id"] == result
            assert set(report["metrics"]) == {"train", "validation", "test"}
            assert all(len(value) == 2 for value in report["examples"].values())
            assert "forest.yml" in archive.namelist()

        forged = tmp_path / "forged.zip"
        with ZipFile(dataset) as original, ZipFile(forged, "w") as archive:
            for name in original.namelist():
                raw = original.read(name)
                if name == "manifest.json":
                    manifest = json.loads(raw)
                    manifest["samples"][0]["annotation_ids"] = ["forged-label"]
                    raw = encode(manifest)
                archive.writestr(name, raw)
        with pytest.raises(ValueError, match="unknown expert label"):
            export_trained_forest(project, forged, snapshot, tmp_path / "blocked.zip")
        assert not (tmp_path / "blocked.zip").exists()
        crossing = tmp_path / "crossing.zip"
        overlap_id = str(review.annotation_id(7))
        with ZipFile(dataset) as original, ZipFile(crossing, "w") as archive:
            for name in original.namelist():
                raw = original.read(name)
                if name == "manifest.json":
                    manifest = json.loads(raw)
                    assert 7 in manifest["excluded_candidate_ids"]
                    manifest["annotations"][overlap_id] = {
                        "annotation_id": overlap_id,
                        "candidate_id": 7,
                        "revision": 7,
                        "geometry_version": 7,
                        "status": "accepted",
                        "feature_type": None,
                        "mask_value": 1,
                    }
                    manifest["samples"][0]["annotation_ids"].append(overlap_id)
                    raw = encode(manifest)
                archive.writestr(name, raw)
        with pytest.raises(ValueError, match="cross-territory expert label"):
            export_trained_forest(project, crossing, snapshot, tmp_path / "blocked.zip")
        compressed = tmp_path / "compressed.zip"
        with (
            ZipFile(dataset) as original,
            ZipFile(compressed, "w", ZIP_DEFLATED) as archive,
        ):
            for name in original.namelist():
                archive.writestr(name, original.read(name))
        with pytest.raises(ValueError, match="uncompressed"):
            export_trained_forest(
                project, compressed, snapshot, tmp_path / "blocked.zip"
            )

        from lineament_core.infrastructure.data import ml_dataset

        monkeypatch.setattr(ml_dataset, "_MAX_MODEL_BYTES", 1)
        with pytest.raises(ValueError, match="model profile"):
            export_trained_forest(project, dataset, snapshot, tmp_path / "blocked.zip")
        assert not (tmp_path / "blocked.zip").exists()
    finally:
        project.close()
