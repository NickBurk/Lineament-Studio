"""Detached review snapshot exchange bound to a verified project publication."""

import json
import os
from dataclasses import asdict, fields, replace
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from lineament_core.review import ReviewDecision, ReviewSet, ReviewSource, ReviewStatus

from ..execution import check_cancelled
from ..gis.vector import read_candidate_lines
from .manifest import checksum, encode, internal
from .project import Project
from .provenance import is_vector_result

MAX_SNAPSHOT_BYTES = 16 * 1024 * 1024


def review_source(project: Project, result_id: UUID) -> tuple[ReviewSource, int]:
    """Resolve the binding and FID count from a verified candidate publication."""
    snapshot = project.snapshot()
    result = next(
        (row for row in snapshot["results"] if row["id"] == str(result_id)), None
    )
    if result is None or not is_vector_result(result["provenance"]):
        raise ValueError("Selected result is not a published candidate layer")
    record = result["provenance"]
    path = internal(project.root, result["path"])
    crs, segments = read_candidate_lines(path)
    if checksum(path) != result["checksum"]:
        raise ValueError("Result checksum differs from the review binding")
    return ReviewSource(
        UUID(snapshot["project_id"]),
        result_id,
        result["checksum"],
        record["source_checksum"],
        crs,
    ), len(segments)


def _verify_binding(project: Project, review: ReviewSet) -> None:
    binding, count = review_source(project, review.source.result_id)
    if binding != review.source:
        raise ValueError("Snapshot refers to a different project, result or CRS")
    if any(item.candidate_id > count for item in review.decisions):
        raise ValueError("Review references an unknown candidate FID")


def encode_review_snapshot(review: ReviewSet) -> bytes:
    """Serialize a validated review history to canonical v1 JSON."""
    data = asdict(review)
    data.update(
        schema_version=1,
        id=str(review.id),
        reviewer_id=str(review.reviewer_id),
        created_at=review.created_at.isoformat(),
    )
    data["source"]["project_id"] = str(review.source.project_id)
    data["source"]["result_id"] = str(review.source.result_id)
    for row in data["decisions"]:
        row["recorded_at"] = row["recorded_at"].isoformat()
    raw = encode(data)
    if len(raw) > MAX_SNAPSHOT_BYTES:
        raise ValueError("Review snapshot exceeds 16 MiB")
    return raw


def _decode(raw: bytes) -> ReviewSet:
    def decision(row):
        if type(row) is not dict or row.keys() != {
            field.name for field in fields(ReviewDecision)
        }:
            raise ValueError("Unexpected decision fields")
        row["status"] = ReviewStatus(row["status"])
        row["recorded_at"] = datetime.fromisoformat(row["recorded_at"])
        if row["geometry"] is not None:
            row["geometry"] = tuple(tuple(point) for point in row["geometry"])
        return ReviewDecision(**row)

    try:
        # Exact byte comparison also rejects duplicate keys, alternate spacing
        # and Unicode encodings before this document is used.
        data = json.loads(raw)
        if (
            type(data) is not dict
            or type(data.get("schema_version")) is not int
            or data.pop("schema_version") != 1
        ):
            raise ValueError("Unknown review snapshot version")
        source = data["source"]
        source["project_id"] = UUID(source["project_id"])
        source["result_id"] = UUID(source["result_id"])
        data["source"] = ReviewSource(**source)
        data["id"] = UUID(data["id"])
        data["reviewer_id"] = UUID(data["reviewer_id"])
        data["created_at"] = datetime.fromisoformat(data["created_at"])
        if type(data["decisions"]) is not list:
            raise ValueError("Expected a decision history")
        data["decisions"] = tuple(decision(row) for row in data["decisions"])
        review = ReviewSet(**data)
        if encode_review_snapshot(review) != raw:
            raise ValueError("Review snapshot is not canonical")
        return review
    except (TypeError, KeyError, ValueError, AttributeError, RecursionError) as error:
        raise ValueError("Invalid detached review snapshot") from error


def import_review_snapshot(project: Project, source: Path) -> ReviewSet:
    with Path(source).open("rb") as stream:
        raw = stream.read(MAX_SNAPSHOT_BYTES + 1)
    if len(raw) > MAX_SNAPSHOT_BYTES:
        raise ValueError("Review snapshot exceeds 16 MiB")
    review = _decode(raw)
    _verify_binding(project, review)
    return review


def export_review_snapshot(
    project: Project,
    review: ReviewSet,
    destination: Path,
    *,
    on_commit_started=lambda: None,
) -> None:
    _verify_binding(project, review)
    raw = encode_review_snapshot(review)
    destination = Path(destination)
    with TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "review.json"
        with staged.open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        on_commit_started()
        os.link(staged, destination)


def record_review_snapshot(
    project,
    result_id,
    candidate_id,
    status,
    destination,
    *,
    previous=None,
    title="",
    reviewer_id="",
    notes="",
    field_check=False,
    cancelled=lambda: False,
    on_commit_started=lambda: None,
):
    """Append one attributed decision, writing a fresh detached revision."""
    check_cancelled(cancelled)
    now = datetime.now(UTC)
    if previous is None:
        source, _ = review_source(project, UUID(result_id))
        review = ReviewSet(
            uuid4(),
            UUID(reviewer_id) if reviewer_id else uuid4(),
            title,
            source,
            now,
        )
    else:
        if title or reviewer_id:
            raise ValueError("Existing review attribution cannot be changed")
        review = import_review_snapshot(project, previous)
        if str(review.source.result_id) != result_id:
            raise ValueError("Select the candidate layer bound to this review snapshot")
    geometry_version = next(
        (
            item.geometry_version
            for item in reversed(review.decisions)
            if item.candidate_id == candidate_id
        ),
        0,
    )
    decision = ReviewDecision(
        candidate_id,
        ReviewStatus(status),
        len(review.decisions) + 1,
        geometry_version,
        now,
        notes=notes,
        needs_field_check=field_check,
    )

    def before_publication():
        check_cancelled(cancelled)
        on_commit_started()

    export_review_snapshot(
        project,
        replace(review, decisions=(*review.decisions, decision)),
        destination,
        on_commit_started=before_publication,
    )
