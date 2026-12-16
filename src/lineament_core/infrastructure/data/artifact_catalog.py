"""Immutable expert and model artifacts using the project's publication journal."""

from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from ..execution import digest_file
from .manifest import (
    CATALOG_SCHEMA,
    ProjectError,
    checksum,
    encode,
    external,
    identity,
    internal,
)
from .model_archive import validate_model_archive
from .review_snapshot import (
    _result_binding,
    encode_review_snapshot,
    read_review_snapshot,
)

DDL = """
CREATE TABLE catalog_artifacts(
    kind TEXT NOT NULL CHECK(kind IN ('review', 'model')),
    artifact_id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision >= 0),
    result_id TEXT NOT NULL REFERENCES results(id),
    publication_id TEXT NOT NULL UNIQUE REFERENCES receipts(publication_id),
    path TEXT NOT NULL UNIQUE,
    checksum TEXT NOT NULL,
    metadata TEXT NOT NULL,
    PRIMARY KEY(kind, artifact_id, revision)
)
"""


def _require_schema(state):
    if state["schema_version"] != CATALOG_SCHEMA:
        raise ProjectError("Explicit migration to project format 2.3 is required")


def _source(path):
    path = external(str(Path(path).absolute()))
    if not path.is_file():
        raise ProjectError("Select an available local catalog artifact")
    return path


def _uri(kind, artifact_id, revision):
    identity(artifact_id)
    if kind == "review" and type(revision) is int and revision >= 0:
        return f"annotations/{artifact_id}-{revision}.json"
    if kind == "model" and revision == 1:
        return f"experiments/{artifact_id}.zip"
    raise ProjectError("Unsupported catalog artifact identity or revision")


def _selected(db, kind, artifact_id, revision=None):
    if revision is None:
        return db.execute(
            "SELECT revision,path,checksum,result_id FROM catalog_artifacts "
            "WHERE kind=? AND artifact_id=? ORDER BY revision DESC LIMIT 1",
            (kind, artifact_id),
        ).fetchone()
    return db.execute(
        "SELECT revision,path,checksum,result_id FROM catalog_artifacts "
        "WHERE kind=? AND artifact_id=? AND revision=?",
        (kind, artifact_id, revision),
    ).fetchone()


def _checked_path(project, row, kind, artifact_id):
    revision, uri, digest, _ = row
    if _uri(kind, artifact_id, revision) != uri:
        raise ProjectError("Unexpected catalog artifact path")
    path = internal(project.root, uri)
    if not path.is_file() or checksum(path) != digest:
        raise ProjectError("Catalog artifact is missing or damaged")
    return path


def _review_digest(review):
    return "sha256:" + sha256(encode_review_snapshot(review)).hexdigest()


def _checked_review(project, row, artifact_id):
    review = read_review_snapshot(_checked_path(project, row, "review", artifact_id))
    if _review_digest(review) != row[2]:
        raise ProjectError("Catalog review changed while reading")
    return review


def _binding(project, db, state, result_id):
    result = next(iter(project._read_results(db, state, result_id=result_id)), None)
    return _result_binding(project.root, state["project_id"], result, UUID(result_id))


def _review_record(project, db, state, review, previous_checksum):
    result_id = str(review.source.result_id)
    binding, count = _binding(project, db, state, result_id)
    if review.source != binding or any(
        d.candidate_id > count for d in review.decisions
    ):
        raise ProjectError("Review differs from the published candidate binding")
    artifact_id = str(review.id)
    revision = len(review.decisions)
    row = _selected(db, "review", artifact_id)
    if row is None:
        if previous_checksum is not None or revision not in (0, 1):
            raise ProjectError(
                "Publish the first review revision before its successors"
            )
    else:
        prior_revision, _, prior_digest, _ = row
        if previous_checksum != prior_digest or revision != prior_revision + 1:
            raise ProjectError("Stale or nonsequential review revision")
        prior = _checked_review(project, row, artifact_id)
        if (
            review.reviewer_id != prior.reviewer_id
            or review.source != prior.source
            or review.created_at != prior.created_at
            or review.title != prior.title
            or review.decisions[:-1] != prior.decisions
        ):
            raise ProjectError("Review revision changes immutable history or identity")
    return {
        "kind": "review",
        "id": artifact_id,
        "revision": revision,
        "result_id": result_id,
        "metadata": {
            "reviewer_id": str(review.reviewer_id),
            "candidate_checksum": binding.result_checksum,
            "source_checksum": binding.source_checksum,
            "schema_version": review.format_version,
            "previous_checksum": previous_checksum,
        },
    }


def _model_record(project, db, state, report, artifact_id):
    result_id = report["source_result_id"]
    binding, _ = _binding(project, db, state, result_id)
    row = _selected(
        db, "review", report["annotation_set_id"], report["annotation_set_revision"]
    )
    if (
        binding.result_checksum != report["candidate_checksum"]
        or binding.source_checksum != report["source_checksum"]
        or row is None
        or row[2:] != (report["annotation_snapshot_checksum"], result_id)
        or type(report.get("seed")) is not int
        or not -(2**31) <= report["seed"] < 2**31
        or type(report.get("metrics")) is not dict
        or report["metrics"].keys() != {"train", "validation", "test"}
    ):
        raise ProjectError("Model archive differs from cataloged training inputs")
    _checked_path(project, row, "review", report["annotation_set_id"])
    if _selected(db, "model", artifact_id) is not None:
        raise ProjectError("Model registry identity is already published")
    return {
        "kind": "model",
        "id": artifact_id,
        "revision": 1,
        "result_id": result_id,
        "metadata": report,
    }


def validate_intent(project, db, state, record, candidate, uri, digest):
    """Check the staged bytes and immutable bindings before journal replay."""
    _require_schema(state)
    kind, artifact_id, revision = (record[k] for k in ("kind", "id", "revision"))
    if uri != _uri(kind, artifact_id, revision) or checksum(candidate) != digest:
        raise ProjectError("Catalog publication path or checksum differs from intent")
    if kind == "review":
        expected = _review_record(
            project,
            db,
            state,
            read_review_snapshot(candidate),
            record["metadata"]["previous_checksum"],
        )
    else:
        expected = _model_record(
            project, db, state, validate_model_archive(candidate), artifact_id
        )
    if encode(expected) != encode(record):
        raise ProjectError("Catalog artifact metadata differs from intent")


def insert(db, operation, record, uri, digest):
    db.execute(
        "INSERT INTO catalog_artifacts VALUES(?,?,?,?,?,?,?,?)",
        (
            record["kind"],
            record["id"],
            record["revision"],
            record["result_id"],
            operation,
            uri,
            digest,
            encode(record["metadata"]).decode(),
        ),
    )


def _publish(project, db, before, state, source, digest, record, cancelled):
    uri = _uri(record["kind"], record["id"], record["revision"])
    project._publish(
        db,
        before,
        state,
        source=source,
        uri=uri,
        expected=digest,
        catalog_artifact=record,
        cancelled=cancelled,
        validator=lambda staged: validate_intent(
            project, db, state, record, staged, uri, digest
        ),
    )
    return digest


def register_review_revision(
    project, source, *, previous_checksum, cancelled=lambda: False
):
    """Compare-and-publish the next exact revision of a detached review."""
    source = _source(source)
    review = read_review_snapshot(source)
    digest = _review_digest(review)
    with project._access() as (db, before, state):
        _require_schema(state)
        record = _review_record(project, db, state, review, previous_checksum)
        return _publish(project, db, before, state, source, digest, record, cancelled)


def register_review_history(project, source, *, cancelled=lambda: False):
    """Admit each exact revision of an existing detached history in order."""
    from ...review import GeologicalAction

    review = read_review_snapshot(_source(source))
    artifact_id = str(review.id)
    with project._access() as (db, _, state):
        _require_schema(state)
        row = _selected(db, "review", artifact_id)
        previous = _checked_review(project, row, artifact_id) if row else None

    def prefix(revision):
        decisions = review.decisions[:revision]
        version = (
            2
            if any(d.geological_action is GeologicalAction.ASSIGN for d in decisions)
            else 1
        )
        return replace(review, decisions=decisions, format_version=version)

    last = len(review.decisions)
    if previous is not None and (
        len(previous.decisions) > last or prefix(len(previous.decisions)) != previous
    ):
        raise ProjectError(
            "Detached review does not continue the current catalog history"
        )
    digest = row[2] if row else None
    first = len(previous.decisions) + 1 if previous is not None else min(1, last)
    with TemporaryDirectory(prefix="lineament-review-catalog-") as directory:
        path = Path(directory) / "revision.json"
        for revision in range(first, last + 1):
            path.write_bytes(encode_review_snapshot(prefix(revision)))
            digest = register_review_revision(
                project, path, previous_checksum=digest, cancelled=cancelled
            )
    return digest


def select_review_revision(project, artifact_id, revision):
    """Resolve and verify an exact historical review for dataset export."""
    identity(artifact_id)
    if type(revision) is not int or revision < 0:
        raise ProjectError("Select an explicit review revision")
    with project._access() as (db, _, state):
        _require_schema(state)
        row = _selected(db, "review", artifact_id, revision)
        if row is None:
            raise ProjectError("Unknown catalog review revision")
        review = read_review_snapshot(
            _checked_path(project, row, "review", artifact_id)
        )
        binding, count = _binding(project, db, state, row[3])
        if (
            review.source != binding
            or str(review.id) != artifact_id
            or len(review.decisions) != revision
            or any(d.candidate_id > count for d in review.decisions)
        ):
            raise ProjectError("Catalog review revision differs from its record")
        return review, row[2]


def register_model(project, source, dataset, *, cancelled=lambda: False):
    """Register a validated archive without deserializing its model payload."""
    from .ml_dataset import validate_registered_dataset

    source, dataset = _source(source), _source(dataset)
    report = validate_model_archive(source, cancelled=cancelled)
    try:
        review, review_checksum = select_review_revision(
            project, report["annotation_set_id"], report["annotation_set_revision"]
        )
    except ProjectError as error:
        raise ProjectError(
            "Model archive requires cataloged training inputs"
        ) from error
    if review_checksum != report["annotation_snapshot_checksum"]:
        raise ProjectError("Model archive differs from cataloged training inputs")
    validate_registered_dataset(
        project, dataset, review, review_checksum, report["dataset_checksum"], cancelled
    )
    digest = digest_file(source, cancelled)
    artifact_id = str(uuid4())
    with project._access() as (db, before, state):
        _require_schema(state)
        record = _model_record(project, db, state, report, artifact_id)
        _publish(project, db, before, state, source, digest, record, cancelled)
    return artifact_id


def catalog_entries(project, kind):
    """List immutable revision/model identifiers after reopening a project."""
    if kind not in {"review", "model"}:
        raise ProjectError("Unknown catalog artifact kind")
    with project._access() as (db, _, state):
        _require_schema(state)
        return tuple(
            db.execute(
                "SELECT artifact_id,revision,result_id,checksum FROM catalog_artifacts "
                "WHERE kind=? ORDER BY artifact_id,revision",
                (kind,),
            )
        )


def model_provenance(project, artifact_id):
    """Read verified model metadata without loading executable model state."""
    identity(artifact_id)
    with project._access() as (db, _, state):
        _require_schema(state)
        row = _selected(db, "model", artifact_id, 1)
        if row is None:
            raise ProjectError("Unknown catalog model")
        report = validate_model_archive(
            _checked_path(project, row, "model", artifact_id)
        )
        (metadata,) = db.execute(
            "SELECT metadata FROM catalog_artifacts WHERE kind='model' AND artifact_id=? AND revision=1",
            (artifact_id,),
        ).fetchone()
        if encode(report).decode() != metadata:
            raise ProjectError(
                "Model archive provenance differs from its catalog record"
            )
        return report
