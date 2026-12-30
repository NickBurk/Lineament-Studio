import json
import math
import sqlite3
from contextlib import closing
from copy import deepcopy
from dataclasses import replace
from io import BytesIO
from uuid import UUID, uuid4

import numpy as np
import pytest
import rasterio
from affine import Affine

from lineament_core.application import Job
from lineament_core.domain import ProjectRef, SourceAssetRef
from lineament_core.infrastructure.data.manifest import ProjectError
from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.data.provenance import validate_provenance
from lineament_core.lifecycle import ExitCode
from lineament_core.science.detection import (
    DESCRIPTOR,
    MASKED_DESCRIPTOR,
    export_project_detection,
)
from lineament_core.wire import Cancel, encode_command
from lineament_core.worker import serve


def create_fixture(tmp_path):
    source = tmp_path / "source.tif"
    image = np.zeros((96, 64), dtype=np.int16)
    image[:, 32:] = 100
    image[43:53, 24:40] = -9999
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=64,
        height=96,
        count=1,
        dtype=image.dtype,
        nodata=-9999,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as dataset:
        dataset.write(image, 1)
    root = tmp_path / "project"
    with closing(Project.create(root)) as project:
        input_id = project.add_dem(source, "copy")
        project_id = project.snapshot()["project_id"]
    options = dict(
        window=[0, 0, 64, 96],
        canny=dict(sigma=1, low=20, high=80),
        hough=dict(rho=1, theta=math.pi / 180, votes=10, min_length=16, max_gap=1),
    )
    job = Job(
        uuid4(),
        ProjectRef(UUID(project_id)),
        MASKED_DESCRIPTOR.algorithm,
        {"source": SourceAssetRef(UUID(input_id))},
        options,
        "standard",
    )
    return root, input_id, job


def run_job(root, job):
    return serve(root, BytesIO(encode_command(job)), BytesIO())


def test_guarded_job_requires_migration_and_preserves_old_vector(tmp_path):
    root, source, job = create_fixture(tmp_path)
    assert run_job(root, job) == ExitCode.FAILED
    historic_job = replace(
        job,
        id=uuid4(),
        algorithm=DESCRIPTOR.algorithm,
        parameters={**job.parameters, "window": [0, 0, 64, 40]},
    )
    assert run_job(root, historic_job) == ExitCode.COMPLETED
    with closing(Project.open(root)) as project:
        before = project.snapshot()
        assert (before["format_version"], before["schema_version"]) == ("2.0", "3")
        with pytest.raises(ProjectError, match="explicit confirmation"):
            project.migrate()
        backup = project.migrate(confirmed=True)
    (historical,) = before["results"]
    artifact = root / historical["path"]
    prior_bytes = artifact.read_bytes()
    with closing(sqlite3.connect(backup / "project.sqlite")) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (3,)

    for changes in (
        {"hough": {**job.parameters["hough"], "min_length_m": 60}},
        {"scale_factor": 2},
        {"postprocess": {}},
        {"mixed_validity": False},
    ):
        invalid = replace(job, parameters={**job.parameters, **changes})
        assert run_job(root, invalid) == ExitCode.INVALID_REQUEST
    assert run_job(root, job) == ExitCode.COMPLETED
    with closing(Project.open(root)) as project:
        after = project.snapshot()
    assert (after["format_version"], after["schema_version"]) == ("2.1", "4")
    rows = {r["job_id"]: r for r in after["results"]}
    assert (
        rows[str(historic_job.id)] == historical
        and artifact.read_bytes() == prior_bytes
    )

    result = rows[str(job.id)]
    provenance = result["provenance"]
    assert provenance["algorithm_version"] == "1.4.0"
    assert provenance["output"]["feature_count"] == 2
    assert provenance["parameters"]["mask"]["valid_sample_count"] == 64 * 96 - 160
    assert (
        provenance["parameters"]["mask"]["usable_gradient_count"] == 64 * 96 - 24 * 18
    )
    assert provenance["parameters"]["mask"]["guard_radius"] == 4
    path = tmp_path / "export.geojson"
    export_project_detection(root, result["id"], path)
    collection = json.loads(path.read_bytes())
    assert len(collection["features"]) == 2
    assert collection["lineament_detection"]["mask"] == provenance["parameters"]["mask"]
    for field, value in (
        ("valid_sample_count", True),
        ("usable_gradient_count", -1),
        ("gaussian_radius", 4),
        ("guard_radius", 100),
        ("policy", "bad"),
    ):
        forged = deepcopy(provenance)
        forged["parameters"]["mask"][field] = value
        with pytest.raises(ProjectError, match="Invalid detection mask evidence"):
            validate_provenance(
                forged, source_id=source, output_checksum=result["checksum"]
            )
    forged = deepcopy(provenance)
    forged["algorithm_version"] = "1.0.0"
    with pytest.raises(ProjectError, match="Invalid detection provenance"):
        validate_provenance(
            forged, source_id=source, output_checksum=result["checksum"]
        )


@pytest.mark.parametrize(
    "point",
    [
        "migration_intent",
        "migration_catalog_committed",
        "migration_manifest_replaced",
    ],
)
def test_guarded_transition_resumes_only_explicitly(tmp_path, point):
    root, _, _ = create_fixture(tmp_path)
    before = (root / "project.lspx").read_bytes()

    def interrupt(phase):
        if phase == point:
            raise RuntimeError(point)

    with closing(Project.open(root, checkpoint=interrupt)) as project:
        with pytest.raises(RuntimeError, match=point):
            project.migrate(confirmed=True)
    with pytest.raises(ProjectError, match="resume"):
        Project.open(root)
    if point != "migration_intent":
        with pytest.raises(ProjectError, match="version gate"):
            Project(root).abort_unstarted_migration(confirmed=True)
    backup = Project(root).migrate(confirmed=True)
    assert (backup / "project.lspx").read_bytes() == before
    assert not (root / ".migration-intent").exists()
    with closing(Project.open(root)) as project:
        assert project.snapshot()["schema_version"] == "4"


def test_guarded_publication_recovers_after_prepared_commit(tmp_path):
    root, source, job = create_fixture(tmp_path)
    with closing(Project.open(root)) as project:
        project.migrate(confirmed=True)

    def interrupt(phase):
        if phase == "prepared_committed":
            raise RuntimeError(phase)

    with closing(Project.open(root, checkpoint=interrupt)) as project:
        with pytest.raises(RuntimeError, match="prepared_committed"):
            project.register_result(
                source_id=source,
                job_id=str(job.id),
                detection={**job.parameters, "mixed_validity": True},
            )
    with closing(Project.open(root)) as project:
        (recovered,) = project.snapshot()["results"]
        assert project.snapshot()["results"] == [recovered]
    assert recovered["job_id"] == str(job.id)
    assert recovered["provenance"]["algorithm_version"] == "1.4.0"


def test_guarded_cancel_and_empty_result_do_not_mutate_historical_metadata(tmp_path):
    root, source, job = create_fixture(tmp_path)
    with closing(Project.open(root)) as project:
        project.migrate(confirmed=True)
        before = project.snapshot()
    cancelled = BytesIO(encode_command(job) + encode_command(Cancel(job.id)))
    assert serve(root, cancelled, BytesIO()) == ExitCode.CANCELLED
    with closing(Project.open(root)) as project:
        assert project.snapshot() == before
    empty = replace(
        job,
        id=uuid4(),
        parameters={
            **job.parameters,
            "percentile": True,
            "hough": {**job.parameters["hough"], "min_length": 1000},
        },
    )
    assert run_job(root, empty) == ExitCode.COMPLETED
    with closing(Project.open(root)) as project:
        (result,) = project.snapshot()["results"]
    provenance = result["provenance"]
    assert provenance["output"]["feature_count"] == 0
    assert provenance["parameters"]["thresholds"]["positive_gradient_count"] > 0
    provenance["parameters"]["thresholds"]["positive_gradient_count"] = 64 * 96
    with pytest.raises(ProjectError, match="Invalid detection threshold evidence"):
        validate_provenance(
            provenance, source_id=source, output_checksum=result["checksum"]
        )


def test_tampered_backup_cannot_cross_guarded_catalog_gate(tmp_path):
    root, _, _ = create_fixture(tmp_path)

    def interrupt(phase):
        if phase == "migration_intent":
            raise RuntimeError(phase)

    with closing(Project.open(root, checkpoint=interrupt)) as p:
        with pytest.raises(RuntimeError, match="migration_intent"):
            p.migrate(confirmed=True)
    (backup,) = (root / "cache").glob("migration-*")
    with (backup / "project.sqlite").open("ab") as stream:
        stream.write(b"altered backup")
    with pytest.raises(ProjectError, match="backup differs"):
        Project(root).migrate(confirmed=True)
    with closing(sqlite3.connect(root / "project.sqlite")) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (3,)
    Project(root).abort_unstarted_migration(confirmed=True)
    with closing(Project.open(root)) as project:
        assert project.snapshot()["schema_version"] == "3"


@pytest.mark.parametrize("state", ["clean", "prepared", "migration_intent", "sidecar"])
def test_detached_worker_never_recovers_or_changes_project_files(tmp_path, state):
    from hashlib import sha256

    from lineament_core.infrastructure.data.exchange_jobs import (
        GUARDED_DETECTION_EXPORT,
    )

    root, source, job = create_fixture(tmp_path)

    def stop(point):
        if point == state or (point == "prepared_committed" and state == "prepared"):
            raise RuntimeError(point)

    if state == "prepared":
        with closing(Project.open(root, checkpoint=stop)) as project:
            with pytest.raises(RuntimeError, match="prepared_committed"):
                project.register_result(
                    source_id=source,
                    job_id=str(uuid4()),
                    detection={**job.parameters, "window": [0, 0, 64, 40]},
                )
    elif state == "migration_intent":
        with closing(Project.open(root, checkpoint=stop)) as project:
            with pytest.raises(RuntimeError, match=state):
                project.migrate(confirmed=True)
    elif state == "sidecar":
        (root / "project.sqlite-wal").write_bytes(b"unfinished test WAL")

    def hashes():
        return {
            file.relative_to(root): sha256(file.read_bytes()).hexdigest()
            for file in root.rglob("*")
            if file.is_file()
        }

    before = hashes()
    detached = replace(job, algorithm=GUARDED_DETECTION_EXPORT.algorithm)
    destination = tmp_path / "detached.geojson"
    status = serve(
        root,
        BytesIO(encode_command(detached)),
        BytesIO(),
        exchange_target=destination,
    )
    assert hashes() == before
    if state == "clean":
        assert status is ExitCode.COMPLETED
        evidence = json.loads(destination.read_bytes())["lineament_detection"]["source"]
        assert evidence["asset_id"] == source
        assert evidence["algorithm_version"] == "1.4.0"
    else:
        assert status is ExitCode.INVALID_REQUEST
        assert not destination.exists()


def test_detached_global_exchange_has_native_geometry_and_does_not_change_project(
    tmp_path,
):
    from hashlib import sha256

    from pyogrio import read_info
    from rasterio.crs import CRS

    from lineament_core.infrastructure.data.exchange_jobs import GLOBAL_DETECTION_EXPORT
    from lineament_core.infrastructure.gis.vector import read_candidate_lines

    root, source, job = create_fixture(tmp_path)
    options = {
        "tile": 9,
        "canny": {"sigma": 1, "low": 20, "high": 80},
        "hough": {
            "angle_count": 12,
            "rho_step": 1.0,
            "min_votes": 20,
            "max_peaks": 8,
            "max_votes": 150_000,
            "max_support_work": 100_000,
            "max_segments": 64,
            "max_step_m": 7,
            "min_length_m": 20,
            "duplicate_tolerance_m": 2,
        },
    }
    request = replace(
        job, algorithm=GLOBAL_DETECTION_EXPORT.algorithm, parameters=options
    )

    def state():
        return {
            p.relative_to(root): sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*")
            if p.is_file()
        }

    before = state()
    destination = tmp_path / "whole.gpkg"
    assert (
        serve(
            root,
            BytesIO(encode_command(request)),
            BytesIO(),
            exchange_target=destination,
        )
        == ExitCode.COMPLETED
    )
    assert state() == before
    crs, segments = read_candidate_lines(destination)
    assert CRS.from_wkt(crs).to_epsg() == 32633 and len(segments) == 2
    assert all(
        geometry[0][0] == geometry[1][0] == 500063 for geometry, _, _ in segments
    )
    metadata = json.loads(
        read_info(destination)["dataset_metadata"]["LINEAMENT_GLOBAL_DETECTION"]
    )
    assert metadata["project_source"]["asset_id"] == source
    assert metadata["project_source"]["checksum"] == metadata["fingerprints"]["source"]
    cancelled = BytesIO(encode_command(request) + encode_command(Cancel(request.id)))
    cancelled_destination = tmp_path / "cancelled.gpkg"
    assert (
        serve(root, cancelled, BytesIO(), exchange_target=cancelled_destination)
        == ExitCode.CANCELLED
    )
    assert not cancelled_destination.exists() and state() == before
    bad = replace(request, parameters={**options, "hough": {"max_peaks": 70000}})
    assert (
        serve(
            root,
            BytesIO(encode_command(bad)),
            BytesIO(),
            exchange_target=tmp_path / "bad.gpkg",
        )
        == ExitCode.INVALID_REQUEST
    )
    assert not (tmp_path / "bad.gpkg").exists() and state() == before


@pytest.mark.parametrize(
    "interrupt_at",
    ["migration_intent", "migration_catalog_committed", "migration_manifest_replaced"],
)
def test_global_format_upgrade_preserves_guarded_result(tmp_path, interrupt_at):
    root, _, job = create_fixture(tmp_path)
    with closing(Project.open(root)) as project:
        project.migrate(confirmed=True)
    assert run_job(root, job) == ExitCode.COMPLETED
    with closing(Project.open(root)) as project:
        before = project.snapshot()
    historical = before["results"][0]
    artifact = root / historical["path"]
    prior_bytes = artifact.read_bytes()
    prior_manifest = (root / "project.lspx").read_bytes()

    def interrupt(phase):
        if phase == interrupt_at:
            raise RuntimeError("interrupted global upgrade")

    with closing(Project.open(root, checkpoint=interrupt)) as project:
        with pytest.raises(RuntimeError, match="interrupted global upgrade"):
            project.migrate(confirmed=True)
    with closing(Project(root)) as project:
        backup = project.migrate(confirmed=True)
        after = project.snapshot()

    assert (after["format_version"], after["schema_version"]) == ("2.2", "5")
    assert after["results"] == before["results"]
    assert artifact.read_bytes() == prior_bytes
    assert (backup / "project.lspx").read_bytes() == prior_manifest
    with closing(sqlite3.connect(backup / "project.sqlite")) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (4,)


@pytest.mark.parametrize("prepared_interruption", [False, True])
def test_cataloged_global_result_requires_explicit_upgrade_and_reopens(
    tmp_path, prepared_interruption
):
    root, _, job = create_fixture(tmp_path)
    options = dict(
        source_id=str(job.inputs["source"].id),
        job_id=str(job.id),
        band=1,
        tile=32,
        canny=dict(sigma=1, low=20, high=80),
        hough=dict(
            angle_count=36,
            rho_step=1.0,
            min_votes=20,
            max_peaks=32,
            max_votes=200_000,
            max_support_work=200_000,
            max_segments=64,
            max_step_m=7.0,
            min_length_m=20.0,
            duplicate_tolerance_m=3.0,
        ),
    )
    from lineament_core.infrastructure.data.exchange_jobs import GLOBAL_DETECTION_RESULT

    global_job = replace(
        job,
        algorithm=GLOBAL_DETECTION_RESULT.algorithm,
        parameters={key: options[key] for key in ("band", "tile", "canny", "hough")},
    )
    with closing(Project.open(root)) as project:
        project.migrate(confirmed=True)
        with pytest.raises(ProjectError, match="explicit project migration"):
            project.register_global_detection(**options)
        assert not project.snapshot()["results"]
        project.migrate(confirmed=True)
    cancelled_job = BytesIO(encode_command(global_job) + encode_command(Cancel(job.id)))
    assert serve(root, cancelled_job, BytesIO()) == ExitCode.CANCELLED
    with closing(Project.open(root)) as project:
        assert not project.snapshot()["results"]

    if prepared_interruption:

        def interrupt(phase):
            if phase == "prepared_committed":
                raise RuntimeError(phase)

        with closing(Project.open(root, checkpoint=interrupt)) as project:
            with pytest.raises(RuntimeError, match="prepared_committed"):
                project.register_global_detection(**options)
    else:
        assert run_job(root, global_job) == ExitCode.COMPLETED
    with closing(Project.open(root)) as project:
        (result,) = project.snapshot()["results"]
    assert result["job_id"] == str(job.id)
    assert result["provenance"]["algorithm_version"] == "1.5.0"
    assert result["provenance"]["output"]["feature_count"] >= 2
    from lineament_core.science.ensemble import export_project_ensemble

    comparison = tmp_path / "global.geojson"
    export_project_ensemble(root, options["source_id"], comparison, distance_m=2)
    collection = json.loads(comparison.read_bytes())
    summary = collection["lineament_ensemble"]
    assert summary["coverage_source_pixels"] == [0, 0, 64, 96]
    assert summary["band"] == 1 and summary["mode"] == "single"
    assert summary["runs"][0]["scale"] == "1"
    assert summary["runs"][0]["checksum"] == result["checksum"]
    assert (
        len(collection["features"]) == result["provenance"]["output"]["feature_count"]
    )
    if not prepared_interruption:
        record = result["provenance"]
        mutations = (
            lambda item: item["parameters"]["edge_grid"].pop("thresholds"),
            lambda item: item["parameters"].update(edge_count=-1),
            lambda item: item["dependencies"].update(opencv="invented"),
            lambda item: item["parameters"]["contributors"][0].update(identity=None),
            lambda item: item["parameters"]["contributors"][0].update(
                duplicates=[item["parameters"]["contributors"][0]["identity"]]
            ),
        )
        for alter in mutations:
            forged = deepcopy(record)
            alter(forged)
            with pytest.raises(ProjectError, match="global"):
                validate_provenance(
                    forged,
                    source_id=options["source_id"],
                    output_checksum=result["checksum"],
                )

    current = replace(job, id=uuid4())
    assert run_job(root, current) == ExitCode.COMPLETED
    combined = tmp_path / "combined.geojson"
    export_project_ensemble(root, options["source_id"], combined, distance_m=2)
    summary = json.loads(combined.read_bytes())["lineament_ensemble"]
    assert summary["mode"] == "ensemble"
    assert summary["coverage_source_pixels"] == [0, 0, 64, 96]
    assert {row["algorithm_version"] for row in summary["runs"]} == {"1.4.0", "1.5.0"}

    partial = replace(
        job, id=uuid4(), parameters={**job.parameters, "window": [0, 0, 64, 40]}
    )
    assert run_job(root, partial) == ExitCode.COMPLETED
    mismatch = tmp_path / "mismatch.geojson"
    with pytest.raises(ValueError, match="identical DEM coverage"):
        export_project_ensemble(root, options["source_id"], mismatch, distance_m=2)
    assert not mismatch.exists()
