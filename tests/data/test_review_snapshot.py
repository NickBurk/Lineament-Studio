import json
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import numpy as np
import pytest
import rasterio
from affine import Affine

from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.data.review_snapshot import (
    export_review_snapshot,
    import_review_snapshot,
    review_source,
)
from lineament_core.review import (
    ReviewDecision,
    ReviewSet,
    ReviewStatus,
    compare_reviews,
)

NOW = datetime(2026, 12, 2, tzinfo=timezone.utc)


@pytest.fixture
def publication(tmp_path):
    dem = tmp_path / "dem.tif"
    values = np.zeros((64, 64), dtype="int16")
    values[:, 32:] = 100
    with rasterio.open(
        dem,
        "w",
        driver="GTiff",
        count=1,
        width=64,
        height=64,
        dtype="int16",
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as dst:
        dst.write(values, 1)
        dst.set_band_unit(1, "m")
    project = Project.create(tmp_path / "project")
    source = project.add_dem(dem, "copy")
    result = project.register_result(
        source_id=source,
        job_id=str(uuid4()),
        detection={
            "window": [0, 0, 64, 64],
            "canny": {"sigma": 1, "low": 25, "high": 75},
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
    binding, count = review_source(project, UUID(result))
    assert count > 0
    yield project, ReviewSet(uuid4(), uuid4(), "Полевое ревью", binding, NOW), count
    project.close()


def test_detached_round_trip_after_project_reopen(publication, tmp_path):
    project, initial, _ = publication
    edit = ReviewDecision(
        1,
        ReviewStatus.UNCERTAIN,
        1,
        1,
        NOW,
        geometry=((500000, 5500000), (500000, 5500020)),
        geometry_reason="Trace alignment",
    )
    accept = ReviewDecision(
        1,
        ReviewStatus.ACCEPTED,
        2,
        1,
        NOW + timedelta(seconds=1),
        notes="Сохранено",
        expert_confidence=4,
        needs_field_check=True,
    )
    snapshot = replace(initial, decisions=(edit, accept))
    path = tmp_path / "review.json"
    export_review_snapshot(project, snapshot, path)
    previous = path.read_bytes()
    with pytest.raises(FileExistsError):
        export_review_snapshot(project, initial, path)
    assert path.read_bytes() == previous
    project.close()
    with_project = Project.open(project.root)
    try:
        assert import_review_snapshot(with_project, path) == snapshot
    finally:
        with_project.close()
    peer = replace(initial, id=uuid4(), reviewer_id=uuid4())
    assert compare_reviews(snapshot, peer) == {1: (accept, None)}
    assert snapshot.annotation_id(1) != peer.annotation_id(1)
    with pytest.raises(ValueError, match="distinct"):
        compare_reviews(snapshot, initial)


def test_wrong_binding_and_unknown_fid(publication, tmp_path):
    project, initial, count = publication
    path = tmp_path / "review.json"
    unknown = ReviewDecision(count + 1, ReviewStatus.REJECTED, 1, 0, NOW)
    with pytest.raises(ValueError, match="unknown candidate"):
        export_review_snapshot(project, replace(initial, decisions=(unknown,)), path)
    bad = replace(
        initial, source=replace(initial.source, source_checksum="sha256:" + "0" * 64)
    )
    with pytest.raises(ValueError, match="different project"):
        export_review_snapshot(project, bad, path)
    export_review_snapshot(project, initial, path)
    raw = path.read_bytes()
    for changed in (
        raw + b"\n",
        raw.replace(b'"schema_version":1', b'"schema_version":true'),
        raw.replace(b'"schema_version":1', b'"schema_version":1,"schema_version":1'),
        json.dumps({**json.loads(raw), "unknown": 1}).encode(),
    ):
        path.write_bytes(changed)
        with pytest.raises(ValueError, match="Invalid detached"):
            import_review_snapshot(project, path)


def test_revision_and_geometry_replay(publication):
    _, initial, _ = publication
    first = ReviewDecision(1, ReviewStatus.ACCEPTED, 1, 0, NOW)
    for bad in (
        replace(first, revision=3),
        replace(first, revision=2, geometry_version=1),
        replace(first, revision=2, recorded_at=NOW - timedelta(seconds=1)),
    ):
        with pytest.raises(ValueError, match="replay"):
            replace(initial, decisions=(first, bad))
    with pytest.raises(ValueError, match="geometry"):
        replace(first, geometry=((0, 0), (0, 0)), geometry_reason="degenerate")


def test_import_rejects_modified_geopackage(publication, tmp_path):
    project, initial, _ = publication
    path = tmp_path / "review.json"
    export_review_snapshot(project, initial, path)
    result = project.snapshot()["results"][0]
    with (project.root / result["path"]).open("ab") as stream:
        stream.write(b"altered")
    from lineament_core.infrastructure.data.manifest import ProjectError

    with pytest.raises(ProjectError, match="missing or damaged"):
        import_review_snapshot(project, path)


def test_dataset_export_keeps_review_labels_and_spatial_split(publication, tmp_path):
    import hashlib
    from zipfile import ZipFile

    from rasterio.io import MemoryFile

    from lineament_core.infrastructure.data.dataset_export import export_dataset

    project, initial, _ = publication
    annotation = ReviewDecision(
        1,
        ReviewStatus.ACCEPTED,
        1,
        1,
        NOW,
        geometry=((500004, 5499995), (500030, 5499995)),
        geometry_reason="Trace",
    )
    review = replace(initial, decisions=(annotation,))
    review_path = tmp_path / "review.json"
    archive_path = tmp_path / "dataset.zip"
    export_review_snapshot(project, review, review_path)
    export_dataset(
        project, review_path, archive_path, size=6, stride=6, ratios=(60, 20, 20)
    )
    with ZipFile(archive_path) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        assert manifest["annotation_set_id"] == str(review.id)
        assert manifest["annotation_set_revision"] == 1
        assert manifest["annotation_snapshot_checksum"] == (
            "sha256:" + hashlib.sha256(review_path.read_bytes()).hexdigest()
        )
        assert manifest["source_checksum"] == review.source.source_checksum
        assert {sample["split"] for sample in manifest["samples"]} == {
            "train",
            "validation",
            "test",
        }
        seen = set()
        for sample in manifest["samples"]:
            pixels = {}
            for artifact in ("chip.tif", "mask.tif"):
                raw = bundle.read(f"{sample['path']}/{artifact}")
                assert (
                    sample["checksums"][artifact]
                    == "sha256:" + hashlib.sha256(raw).hexdigest()
                )
                with MemoryFile(raw) as stream, stream.open() as dataset:
                    assert dataset.crs.to_epsg() == 32633
                    assert list(dataset.transform)[:6] == sample["transform"]
                    pixels[artifact] = dataset.read(1)
            assert sample["size_m"] == [12, 12]
            codes = set(np.unique(pixels["mask.tif"]))
            seen.update(codes)
            if sample["split"] != "train":
                assert codes == {0}
            if 1 in codes:
                annotation_id = str(review.annotation_id(1))
                assert sample["annotation_ids"] == [annotation_id]
                assert manifest["annotations"] == {
                    annotation_id: {
                        "annotation_id": annotation_id,
                        "candidate_id": 1,
                        "revision": 1,
                        "geometry_version": 1,
                        "status": "accepted",
                        "feature_type": None,
                        "mask_value": 1,
                    }
                }
        assert seen == {0, 1}


def test_dataset_cancellation_leaves_no_archive(publication, tmp_path):
    from lineament_core.infrastructure.data.dataset_export import export_dataset
    from lineament_core.infrastructure.execution import Cancelled

    project, review, _ = publication
    path = tmp_path / "review.json"
    export_review_snapshot(project, review, path)
    output = tmp_path / "cancelled.zip"
    progress = []
    with pytest.raises(Cancelled):
        export_dataset(
            project,
            path,
            output,
            size=6,
            stride=6,
            ratios=(60, 20, 20),
            progress=progress.append,
            cancelled=lambda: bool(progress),
        )
    assert progress and not output.exists()


def test_dataset_mask_keeps_explicit_negative_invalid_and_conflict_separate(tmp_path):
    from lineament_core.infrastructure.data.dataset_export import _write_chip
    from lineament_core.science.dataset_chips import ChipWindow

    transform = Affine(2, 0.5, 500000, 0.25, -2, 5500000)
    path = tmp_path / "dem.tif"
    values = np.ones((8, 8), dtype="int16")
    values[2, 2] = -9999
    with (
        rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True),
        rasterio.open(
            path,
            "w",
            driver="GTiff",
            width=8,
            height=8,
            count=1,
            dtype="int16",
            crs="EPSG:32633",
            nodata=-9999,
            transform=transform,
        ) as dst,
    ):
        dst.write(values, 1)
        dst.write_mask(np.ones_like(values, dtype="uint8") * 255)
    labels = [
        (
            (0.5, 2.5, 7.5, 2.5),
            {
                "type": "LineString",
                "coordinates": [transform * p for p in ((0.5, 2.5), (7.5, 2.5))],
            },
            {"mask_value": 1},
        ),
        (
            (4.5, 2.5, 4.5, 7.5),
            {
                "type": "LineString",
                "coordinates": [transform * p for p in ((4.5, 2.5), (4.5, 7.5))],
            },
            {"mask_value": 2},
        ),
    ]
    with rasterio.open(path) as src:
        item = _write_chip(src, 1, ChipWindow("train", 0, 0, 8), labels, tmp_path)
    assert item["resolution_m"] == pytest.approx((np.hypot(2, 0.25), np.hypot(0.5, -2)))
    with rasterio.open(tmp_path / "mask.tif") as dst:
        mask = dst.read(1)
        assert tuple(
            mask[row, col] for row, col in ((2, 0), (7, 4), (2, 2), (2, 4), (0, 0))
        ) == (
            1,
            2,
            255,
            0,
            0,
        )


def test_bounded_copy_stops_a_source_which_exceeds_its_budget():
    from io import BytesIO

    from lineament_core.infrastructure.execution import copy_stream

    with BytesIO(b"abcdefgh") as source, BytesIO() as sink:
        with pytest.raises(ValueError, match="maximum copy size"):
            copy_stream(source, sink, lambda: False, max_bytes=7)
        assert not sink.getvalue()


def test_dataset_worker_acknowledges_cancel_without_publication(publication, tmp_path):
    from io import BytesIO

    from lineament_core.application import Job
    from lineament_core.domain import ProjectRef
    from lineament_core.infrastructure.data.exchange_jobs import DATASET_EXPORT
    from lineament_core.lifecycle import ExitCode, JobLifecycle, JobState
    from lineament_core.wire import Cancel, encode_command
    from lineament_core.worker import serve

    project, review, _ = publication
    snapshot = tmp_path / "source-review.json"
    output = tmp_path / "cancelled-dataset.zip"
    export_review_snapshot(project, review, snapshot)
    job = Job(
        uuid4(),
        ProjectRef(review.source.project_id),
        DATASET_EXPORT.algorithm,
        {},
        {"size": 4, "stride": 4},
        "standard",
    )
    commands = encode_command(job) + encode_command(Cancel(job.id))
    events = BytesIO()
    result = serve(
        project.root,
        BytesIO(commands),
        events,
        exchange_target=output,
        review_snapshot=snapshot,
    )
    assert result is ExitCode.CANCELLED
    assert not output.exists()
    lifecycle = JobLifecycle(job)
    for frame in events.getvalue().splitlines(keepends=True):
        lifecycle.accept_frame(frame)
    assert lifecycle.finish(result) is JobState.CANCELLED

    rejected = BytesIO()
    invalid_target = project.root / "must-not-write.zip"
    assert (
        serve(
            project.root,
            BytesIO(encode_command(job)),
            rejected,
            exchange_target=invalid_target,
            review_snapshot=snapshot,
        )
        is ExitCode.INVALID_REQUEST
    )
    assert not rejected.getvalue() and not invalid_target.exists()


def test_geological_assignment_preserves_v1_then_replays_v2_and_explicit_clear(
    publication, tmp_path
):
    from lineament_core.infrastructure.data.manifest import encode
    from lineament_core.infrastructure.data.review_snapshot import (
        encode_review_snapshot,
        record_review_snapshot,
    )

    project, initial, _ = publication
    normal = ReviewDecision(1, ReviewStatus.ACCEPTED, 1, 0, NOW)
    old = replace(initial, decisions=(normal,))
    source = old.source
    expected = encode(
        {
            "schema_version": 1,
            "id": str(old.id),
            "reviewer_id": str(old.reviewer_id),
            "title": old.title,
            "created_at": NOW.isoformat(),
            "source": {
                "project_id": str(source.project_id),
                "result_id": str(source.result_id),
                "result_checksum": source.result_checksum,
                "source_checksum": source.source_checksum,
                "projected_crs": source.projected_crs,
            },
            "decisions": [
                {
                    "candidate_id": 1,
                    "status": "accepted",
                    "revision": 1,
                    "geometry_version": 0,
                    "recorded_at": NOW.isoformat(),
                    "notes": "",
                    "feature_type": None,
                    "expert_confidence": None,
                    "needs_field_check": False,
                    "geometry": None,
                    "geometry_reason": None,
                }
            ],
        }
    )
    one, two, three, four = (tmp_path / f"version-{i}.json" for i in range(1, 5))
    export_review_snapshot(project, old, one)
    assert one.read_bytes() == expected
    assert encode_review_snapshot(import_review_snapshot(project, one)) == expected
    arguments = (project, str(source.result_id), 1, "accepted")
    record_review_snapshot(
        *arguments,
        two,
        previous=one,
        geology_mode="assign",
        geology_label="Second order",
        geology_scheme="Regional field map",
        geology_evidence="Field notebook A-27",
        geology_confidence=4,
        geology_notes="Контакт по данным полевого маршрута",
    )
    record_review_snapshot(*arguments, three, previous=two, notes="Geometry checked")
    record_review_snapshot(*arguments, four, previous=three, geology_mode="clear")
    updated = import_review_snapshot(project, three)
    assignment = updated.decisions[1].geological_order
    assert (assignment.order.label, assignment.assigned_by, assignment.confidence) == (
        "Second order",
        old.reviewer_id,
        4,
    )
    assert updated.decisions[2].geological_order == assignment
    assert (
        updated.decisions[2].geological_order.assigned_at
        == updated.decisions[1].recorded_at
    )
    cleared = import_review_snapshot(project, four)
    assert (
        cleared.format_version == 2 and cleared.decisions[-1].geological_order is None
    )
    assert cleared.decisions[-1].geological_action.value == "clear"
    assert one.read_bytes() == expected
    with pytest.raises(ValueError, match="operation version"):
        record_review_snapshot(
            *arguments, tmp_path / "legacy-reject.json", previous=two, max_format=1
        )
    with pytest.raises(ValueError, match="previous geological"):
        record_review_snapshot(
            *arguments, tmp_path / "rejected.json", previous=four, geology_mode="clear"
        )
    tampered = json.loads(three.read_bytes())
    tampered["decisions"][1]["geological_order"]["assigned_by"] = str(uuid4())
    path = tmp_path / "tampered.json"
    path.write_bytes(encode(tampered))
    with pytest.raises(ValueError, match="Invalid detached"):
        import_review_snapshot(project, path)

    assert assignment.scheme == "Regional field map"
    assert assignment.evidence_source == "Field notebook A-27"
    assert assignment.notes == "Контакт по данным полевого маршрута"
    _check_imported_orders(project, old, (one, two, three, four), tmp_path)


def _check_imported_orders(project, initial, revisions, tmp_path):
    """Import only the final history. Recover past attributes after clearing."""
    from hashlib import sha256
    from zipfile import ZipFile

    from lineament_core.infrastructure.data.artifact_catalog import (
        catalog_entries,
        register_review_history,
        select_review_revision,
    )
    from lineament_core.infrastructure.data.dataset_export import export_dataset
    from lineament_core.infrastructure.data.manifest import ProjectError
    from lineament_core.infrastructure.data.review_snapshot import (
        encode_review_snapshot,
    )

    _migrate_to_catalog(project)
    history = project.snapshot()["results"]
    set_id = str(initial.id)
    originals = [path.read_bytes() for path in revisions]
    digests = ["sha256:" + sha256(raw).hexdigest() for raw in originals]
    assert register_review_history(project, revisions[-1]) == digests[-1]
    with closing(Project.open(project.root)) as reopened:
        assert register_review_history(reopened, revisions[-1]) == digests[-1]
        with pytest.raises(ProjectError, match="does not continue"):
            register_review_history(reopened, revisions[1])
        assert len(catalog_entries(reopened, "review")) == len(revisions)
        for revision, original in enumerate(originals, 1):
            saved, digest = select_review_revision(reopened, set_id, revision)
            assert digest == digests[revision - 1]
            assert encode_review_snapshot(saved) == original

        # The second revision still has its Geological Order, absent on the head.
        dataset = tmp_path / "геология.zip"
        export_dataset(
            reopened,
            None,
            dataset,
            catalog_revision=(set_id, 2),
            ratios=(50, 25, 25),
            size=8,
            stride=8,
        )
        with ZipFile(dataset) as archive:
            metadata = json.loads(archive.read("manifest.json"))
        assert metadata["annotation_snapshot_checksum"] == digests[1]
        assert metadata["annotation_set_id"] == set_id
        assert metadata["annotation_set_revision"] == 2
        assert metadata["annotation_schema_version"] == 2
        assert metadata["reviewer_id"] == str(initial.reviewer_id)
        assert metadata["result_checksum"] == initial.source.result_checksum
        assert reopened.snapshot()["results"] == history
    assert [path.read_bytes() for path in revisions] == originals


def test_independent_consensus_requires_exact_confirmed_choices(publication, tmp_path):
    from lineament_core.infrastructure.data.consensus import (
        Adjudication,
        confirmation_digest,
        export_consensus,
        preview_consensus,
    )

    project, initial, _ = publication
    first = replace(
        initial,
        decisions=(
            ReviewDecision(1, ReviewStatus.ACCEPTED, 1, 0, NOW, feature_type="ridge"),
        ),
    )
    second = replace(
        initial,
        id=uuid4(),
        reviewer_id=uuid4(),
        decisions=(
            ReviewDecision(1, ReviewStatus.ACCEPTED, 1, 0, NOW, feature_type="scarp"),
        ),
    )
    one, two, consensus = (
        tmp_path / name for name in ("first.json", "second.json", "consensus.json")
    )
    export_review_snapshot(project, first, one)
    export_review_snapshot(project, second, two)
    paths = (one, two)
    originals = [path.read_bytes() for path in paths]
    preview = preview_consensus(project, paths)
    assert preview.rows[0].disputed
    adjudicator = uuid4()
    with pytest.raises(ValueError, match="requires an explicit"):
        confirmation_digest(preview, adjudicator, {})
    choices = {1: Adjudication(second.id, "Second trace includes independent context")}
    confirmed = confirmation_digest(preview, adjudicator, choices)
    with pytest.raises(ValueError, match="changed after confirmation"):
        export_consensus(
            project,
            paths,
            consensus,
            adjudicator=adjudicator,
            choices={1: Adjudication(first.id, "Changed decision")},
            confirmed_digest=confirmed,
        )
    assert not consensus.exists()
    export_consensus(
        project,
        paths,
        consensus,
        adjudicator=adjudicator,
        choices=choices,
        confirmed_digest=confirmed,
    )
    existing = consensus.read_bytes()
    artifact = json.loads(existing)
    assert artifact["decisions"][0]["decision"]["feature_type"] == "scarp"
    assert artifact["confirmation"]["choices"][0]["reason"] == choices[1].reason
    assert artifact["confirmation"]["adjudicator_id"] == str(adjudicator)
    assert len(artifact["comparison"]["sources"]) == 2
    with pytest.raises(FileExistsError):
        export_consensus(
            project,
            paths,
            consensus,
            adjudicator=adjudicator,
            choices=choices,
            confirmed_digest=confirmed,
        )
    assert (
        consensus.read_bytes() == existing
        and [path.read_bytes() for path in paths] == originals
    )


def test_consensus_treats_absent_as_dispute_and_rejects_duplicate_reviewers(
    publication, tmp_path
):
    from lineament_core.infrastructure.data.consensus import (
        Adjudication,
        confirmation_digest,
        export_consensus,
        preview_consensus,
    )

    project, initial, _ = publication
    first = replace(
        initial, decisions=(ReviewDecision(1, ReviewStatus.ACCEPTED, 1, 0, NOW),)
    )
    duplicate = replace(initial, id=uuid4())
    other = replace(duplicate, reviewer_id=uuid4())
    one, two, three, output = (
        tmp_path / name
        for name in (
            "first.json",
            "duplicate.json",
            "absent.json",
            "unresolved.json",
        )
    )
    export_review_snapshot(project, first, one)
    export_review_snapshot(project, duplicate, two)
    export_review_snapshot(project, other, three)
    with pytest.raises(ValueError, match="distinct reviewer"):
        preview_consensus(project, (one, two))
    preview = preview_consensus(project, (one, three))
    assert preview.rows[0].disputed and preview.rows[0].alternatives[1] is None
    reviewed_by = uuid4()
    with pytest.raises(ValueError, match="missing candidate"):
        confirmation_digest(
            preview, reviewed_by, {1: Adjudication(other.id, "No review")}
        )
    decisions = {1: Adjudication(None, "Waiting on field review")}
    digest = confirmation_digest(preview, reviewed_by, decisions)
    with pytest.raises(ValueError, match="changed after confirmation"):
        export_consensus(
            project,
            (three, one),
            output,
            adjudicator=reviewed_by,
            choices=decisions,
            confirmed_digest=digest,
        )
    export_consensus(
        project,
        (one, three),
        output,
        adjudicator=reviewed_by,
        choices=decisions,
        confirmed_digest=digest,
    )
    assert json.loads(output.read_bytes())["decisions"] == [
        {"candidate_id": 1, "decision": None}
    ]


def test_consensus_preserves_geological_attribution_without_selecting_conflict(
    publication, tmp_path
):
    from lineament_core.domain import GeologicalOrder
    from lineament_core.infrastructure.data.consensus import (
        confirmation_digest,
        export_consensus,
        preview_consensus,
    )
    from lineament_core.review import GeologicalAction, GeologicalAssignment

    project, initial, _ = publication
    paths = (tmp_path / "first.json", tmp_path / "second.json")
    for path, label in zip(paths, ("II", "III"), strict=True):
        reviewer = uuid4()
        decision = ReviewDecision(
            1,
            ReviewStatus.ACCEPTED,
            1,
            0,
            NOW,
            geological_action=GeologicalAction.ASSIGN,
            geological_order=GeologicalAssignment(
                GeologicalOrder(label), "Regional map", reviewer, f"Survey {label}", NOW
            ),
        )
        export_review_snapshot(
            project,
            replace(
                initial,
                id=uuid4(),
                reviewer_id=reviewer,
                decisions=(decision,),
                format_version=2,
            ),
            path,
        )
    originals = [path.read_bytes() for path in paths]
    preview = preview_consensus(project, paths)
    (row,) = preview.snapshot()["rows"]
    assert row["disputed"] is False
    assert row["geological_order_status"] == "unresolved"
    assert [a["geological_order"]["order"]["label"] for a in row["alternatives"]] == [
        "II",
        "III",
    ]
    destination = tmp_path / "consensus.json"
    adjudicator = uuid4()
    export_consensus(
        project,
        paths,
        destination,
        adjudicator=adjudicator,
        choices={},
        confirmed_digest=confirmation_digest(preview, adjudicator, {}),
    )
    document = json.loads(destination.read_bytes())
    assert document["comparison"]["rows"][0]["geological_order_status"] == "unresolved"
    assert "geological_order" not in document["decisions"][0]["decision"]
    assert [path.read_bytes() for path in paths] == originals


def _migrate_to_catalog(project):
    while project.snapshot()["format_version"] != "2.3":
        project.migrate(confirmed=True)


def test_catalog_preserves_exact_history_and_exports_older_revision(
    publication, tmp_path
):
    from zipfile import ZipFile

    from lineament_core.infrastructure.data.artifact_catalog import (
        catalog_entries,
        register_review_revision,
        select_review_revision,
    )
    from lineament_core.infrastructure.data.dataset_export import export_dataset

    project, initial, _ = publication
    first = replace(
        initial, decisions=(ReviewDecision(1, ReviewStatus.ACCEPTED, 1, 0, NOW),)
    )
    next_decision = ReviewDecision(1, ReviewStatus.REJECTED, 2, 0, NOW)
    second = replace(first, decisions=(*first.decisions, next_decision))
    paths = [tmp_path / name for name in ("first.json", "second.json")]
    for item, path in zip((first, second), paths, strict=True):
        export_review_snapshot(project, item, path)

    with pytest.raises(ValueError, match="Explicit migration"):
        register_review_revision(project, paths[0], previous_checksum=None)
    _migrate_to_catalog(project)
    history = project.snapshot()["results"]
    prior = register_review_revision(project, paths[0], previous_checksum=None)
    with pytest.raises(ValueError, match="Stale"):
        register_review_revision(project, paths[1], previous_checksum=None)
    divergent = replace(
        second, decisions=(replace(first.decisions[0], notes="changed"), next_decision)
    )
    wrong = tmp_path / "divergent.json"
    export_review_snapshot(project, divergent, wrong)
    with pytest.raises(ValueError, match="immutable history"):
        register_review_revision(project, wrong, previous_checksum=prior)
    from concurrent.futures import ThreadPoolExecutor

    def publish_successor():
        with closing(Project.open(project.root)) as writer:
            return register_review_revision(writer, paths[1], previous_checksum=prior)

    with ThreadPoolExecutor(2) as pool:
        published = [pool.submit(publish_successor) for _ in range(2)]
        successes = [
            future.result() for future in published if future.exception() is None
        ]
        failures = [
            future.exception() for future in published if future.exception() is not None
        ]
    (newest,) = successes
    (failure,) = failures
    assert isinstance(failure, BlockingIOError) or "Stale" in str(failure)
    with pytest.raises(ValueError, match="Stale"):
        register_review_revision(project, paths[1], previous_checksum=prior)

    with closing(Project.open(project.root)) as reopened:
        assert reopened.snapshot()["results"] == history
        assert select_review_revision(reopened, str(first.id), 1) == (first, prior)
        assert select_review_revision(reopened, str(first.id), 2) == (second, newest)
        assert len(catalog_entries(reopened, "review")) == 2
        dataset = tmp_path / "historical.zip"
        export_dataset(
            reopened,
            None,
            dataset,
            catalog_revision=(str(first.id), 1),
            ratios=(50, 25, 25),
            size=8,
            stride=8,
        )
        with ZipFile(dataset) as archive:
            metadata = json.loads(archive.read("manifest.json"))
        assert metadata["annotation_snapshot_checksum"] == prior
        assert metadata["annotation_set_revision"] == 1
        (reopened.root / f"annotations/{first.id}-1.json").write_bytes(b"tampered")
        with pytest.raises(ValueError, match="damaged"):
            select_review_revision(reopened, str(first.id), 1)


@pytest.mark.parametrize(
    "cut",
    ["migration_intent", "migration_catalog_committed", "migration_manifest_replaced"],
)
def test_ccr007_migration_resumes_with_verified_backup(publication, cut):
    project, _, _ = publication
    while project.snapshot()["format_version"] != "2.2":
        project.migrate(confirmed=True)
    before = project.snapshot()

    def interrupt(phase):
        if cut == phase:
            raise RuntimeError("interrupted")

    project.checkpoint = interrupt
    with pytest.raises(RuntimeError, match="interrupted"):
        project.migrate(confirmed=True)
    with pytest.raises(ValueError, match="Explicit migration resume"):
        Project.open(project.root)
    with closing(Project(project.root)) as resumed:
        backup = resumed.migrate(confirmed=True)
        assert (backup / "project.sqlite").is_file()
        assert resumed.snapshot()["format_version"] == "2.3"
        assert resumed.snapshot()["results"] == before["results"]


@pytest.mark.parametrize(
    "cut",
    [
        "before_prepared_commit",
        "prepared_committed",
        "artifact_promoted",
        "catalog_transaction",
    ],
)
def test_ccr007_revision_recovers_exactly_once(publication, tmp_path, cut):
    from lineament_core.infrastructure.data.artifact_catalog import (
        catalog_entries,
        register_review_revision,
    )

    project, initial, _ = publication
    _migrate_to_catalog(project)
    path = tmp_path / "initial.json"
    export_review_snapshot(project, initial, path)

    def interrupt(phase):
        if cut == phase:
            raise RuntimeError("interrupted")

    project.checkpoint = interrupt
    with pytest.raises(RuntimeError, match="interrupted"):
        register_review_revision(project, path, previous_checksum=None)
    with closing(Project.open(project.root)) as reopened:
        rows = catalog_entries(reopened, "review")
        if cut == "before_prepared_commit":
            assert not rows
            assert not (project.root / f"annotations/{initial.id}-0.json").exists()
        else:
            assert len(rows) == 1
            assert rows[0][:2] == (str(initial.id), 0)
