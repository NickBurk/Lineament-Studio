import json
import subprocess
import sys
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import pytest
from rasterio.crs import CRS
from rasterio.io import MemoryFile
from rasterio.transform import Affine

from lineament_core.application import Job
from lineament_core.domain import ProjectRef
from lineament_core.infrastructure.data.exchange_jobs import TRAIN_FOREST
from lineament_core.infrastructure.data.manifest import encode
from lineament_core.infrastructure.data.ml_dataset import (
    _Label,
    _surviving_labels,
    export_trained_forest,
)
from lineament_core.infrastructure.data.model_archive import validate_model_archive
from lineament_core.lifecycle import JobLifecycle, JobState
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
    tmp_path, monkeypatch, training_project
):
    project, source, result, review, snapshot, dataset = training_project
    destination = tmp_path / "Модели проекта"
    destination.mkdir()
    output = destination / "случайный лес.zip"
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
        model = archive.read("forest.yml")
    assert validate_model_archive(output) == report

    incorrect = tmp_path / "incorrect-model.zip"
    with ZipFile(incorrect, "x", ZIP_DEFLATED) as archive:
        archive.writestr("metadata.json", encode(report))
        archive.writestr("forest.yml", model + b"\nchanged")
    with pytest.raises(ValueError, match="Model checksum differs"):
        validate_model_archive(incorrect)

    unsafe = tmp_path / "unsafe-model.zip"
    with ZipFile(unsafe, "x", ZIP_DEFLATED) as archive:
        archive.writestr("metadata.json", encode(report))
        archive.writestr("../forest.yml", model)
    with pytest.raises(ValueError, match="members differ"):
        validate_model_archive(unsafe)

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
        export_trained_forest(project, compressed, snapshot, tmp_path / "blocked.zip")

    from lineament_core.infrastructure.data import ml_dataset

    monkeypatch.setattr(ml_dataset, "_MAX_MODEL_BYTES", 1)
    with pytest.raises(ValueError, match="model profile"):
        export_trained_forest(project, dataset, snapshot, tmp_path / "blocked.zip")
    assert not (tmp_path / "blocked.zip").exists()


def test_ccr007_model_registry_binds_history_and_recovers(training_project, tmp_path):
    from contextlib import closing
    from dataclasses import replace

    from lineament_core.infrastructure.data.artifact_catalog import (
        catalog_entries,
        model_provenance,
        register_model,
        register_review_revision,
    )
    from lineament_core.infrastructure.data.project import Project
    from lineament_core.infrastructure.data.review_snapshot import (
        export_review_snapshot,
    )

    project, _, result, review, snapshot, dataset = training_project
    archive = tmp_path / "trained.zip"
    export_trained_forest(project, dataset, snapshot, archive)
    while project.snapshot()["format_version"] != "2.3":
        project.migrate(confirmed=True)
    with pytest.raises(ValueError, match="cataloged training inputs"):
        register_model(project, archive, dataset)
    previous = None
    for revision in range(1, len(review.decisions) + 1):
        document = tmp_path / f"review-{revision}.json"
        export_review_snapshot(
            project, replace(review, decisions=review.decisions[:revision]), document
        )
        previous = register_review_revision(
            project, document, previous_checksum=previous
        )
    wrong = tmp_path / "unrelated.zip"
    wrong.write_bytes(b"not the dataset")
    with pytest.raises(ValueError, match="differs from the model provenance"):
        register_model(project, archive, wrong)

    from hashlib import sha256
    from lineament_core.infrastructure.data.manifest import encode

    invented = tmp_path / "fake-dataset.zip"
    with ZipFile(invented, "w") as package:
        package.writestr("manifest.json", b"{}")
    forged = tmp_path / "forged-model.zip"
    with ZipFile(archive) as original, ZipFile(forged, "w") as package:
        metadata = json.loads(original.read("metadata.json"))
        metadata["dataset_checksum"] = (
            "sha256:" + sha256(invented.read_bytes()).hexdigest()
        )
        package.writestr("metadata.json", encode(metadata))
        package.writestr("forest.yml", original.read("forest.yml"))
    with pytest.raises(ValueError, match="dataset archive|manifest"):
        register_model(project, forged, invented)

    def cut(phase):
        if phase == "prepared_committed":
            raise RuntimeError("interrupted")

    project.checkpoint = cut
    with pytest.raises(RuntimeError, match="interrupted"):
        register_model(project, archive, dataset)
    with closing(Project.open(project.root)) as reopened:
        ((model_id, revision, result_id, _),) = catalog_entries(reopened, "model")
        assert revision == 1 and result_id == result
        data = model_provenance(reopened, model_id)
        assert data["annotation_snapshot_checksum"] == previous
        assert data["annotation_set_revision"] == len(review.decisions)
        assert data["method"] == "opencv-random-forest"
        published = reopened.root / f"experiments/{model_id}.zip"
        assert published.read_bytes() == archive.read_bytes()
        published.write_bytes(b"tampered")
        with pytest.raises(ValueError, match="missing or damaged"):
            model_provenance(reopened, model_id)
