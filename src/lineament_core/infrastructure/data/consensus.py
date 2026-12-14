"""Detached comparison and explicit immutable consensus publication."""

import os
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from lineament_core.domain import require_id, require_label
from lineament_core.review import GeologicalAssignment, compare_reviews

from ..execution import check_cancelled
from ..gis.vector import read_candidate_lines
from .manifest import checksum, encode, internal
from .review_snapshot import encode_review_snapshot, import_review_snapshot

MAX_REVIEWERS = 8
MAX_CANDIDATES = 2_000
MAX_OUTPUT_BYTES = 16 * 1024**2


@dataclass(frozen=True, slots=True)
class Adjudication:
    source_set: UUID | None
    reason: str

    def __post_init__(self):
        if self.source_set is not None:
            require_id(self.source_set)
        require_label(self.reason)
        if len(self.reason) > 2_000:
            raise ValueError("Consensus reason exceeds 2,000 characters")


@dataclass(frozen=True, slots=True)
class _Alternative:
    set_id: UUID
    decision_revision: int
    geometry_version: int
    status: str
    feature_type: str | None
    field_check: bool
    geometry: tuple[tuple[float, float], ...]
    geological_order: GeologicalAssignment | None = None

    def substantive(self):
        return (
            self.status,
            self.feature_type,
            self.field_check,
            min(self.geometry, self.geometry[::-1]),
        )

    def snapshot(self):
        return {
            "set_id": str(self.set_id),
            "decision_revision": self.decision_revision,
            "geometry_version": self.geometry_version,
            "status": self.status,
            "feature_type": self.feature_type,
            "field_check": self.field_check,
            "geometry": self.geometry,
        }

    def geological_evidence(self):
        order = self.geological_order
        if order is None:
            return None
        return dict(
            asdict(order),
            assigned_by=str(order.assigned_by),
            assigned_at=order.assigned_at.isoformat(),
        )


@dataclass(frozen=True, slots=True)
class ConsensusRow:
    candidate_id: int
    alternatives: tuple[_Alternative | None, ...]

    @property
    def disputed(self):
        if any(entry is None for entry in self.alternatives):
            return True
        first = self.alternatives[0].substantive()
        return any(entry.substantive() != first for entry in self.alternatives[1:])

    def _geological_status(self):
        orders = [
            entry.geological_order if entry is not None else None
            for entry in self.alternatives
        ]
        if all(order is None for order in orders):
            return "unassigned"
        if any(order is None for order in orders):
            return "unresolved"
        first = orders[0]
        if all(
            (order.scheme, order.order) == (first.scheme, first.order)
            for order in orders
        ):
            return "agreement"
        return "unresolved"

    def snapshot(self, *, geological=False):
        alternatives = []
        for entry in self.alternatives:
            item = entry.snapshot() if entry else None
            if geological and item is not None:
                item["geological_order"] = entry.geological_evidence()
            alternatives.append(item)
        row = {
            "candidate_id": self.candidate_id,
            "disputed": self.disputed,
            "alternatives": alternatives,
        }
        if geological:
            row["geological_order_status"] = self._geological_status()
        return row


def _digest(value):
    return "sha256:" + sha256(encode(value)).hexdigest()


@dataclass(frozen=True, slots=True)
class ConsensusPreview:
    project_id: UUID
    result_id: UUID
    result_checksum: str
    source_checksum: str
    projected_crs: str
    sources: tuple[tuple[UUID, UUID, int, str], ...]
    rows: tuple[ConsensusRow, ...]
    annotation_schema_version: int = 1

    def snapshot(self):
        return {
            "schema_version": self.annotation_schema_version,
            "annotation_schema_version": self.annotation_schema_version,
            "project_id": str(self.project_id),
            "result_id": str(self.result_id),
            "result_checksum": self.result_checksum,
            "source_checksum": self.source_checksum,
            "projected_crs": self.projected_crs,
            "sources": [
                {
                    "id": str(set_id),
                    "reviewer_id": str(reviewer_id),
                    "revision": revision,
                    "checksum": digest,
                }
                for set_id, reviewer_id, revision, digest in self.sources
            ],
            "rows": [
                row.snapshot(geological=self.annotation_schema_version == 2)
                for row in self.rows
            ],
        }


def preview_consensus(project, paths, *, cancelled=lambda: False):
    if not 2 <= len(paths) <= MAX_REVIEWERS:
        raise ValueError("Select two to eight independent reviewers")
    paths = tuple(Path(path) for path in paths)
    if sum(path.stat().st_size for path in paths) > 32 * 1024**2:
        raise ValueError("Selected review sources exceed the 32 MiB comparison profile")
    reviews = []
    for path in paths:
        check_cancelled(cancelled)
        reviews.append(import_review_snapshot(project, path))
    if len({item.reviewer_id for item in reviews}) != len(reviews):
        raise ValueError("Consensus requires distinct reviewer attribution")
    compared = compare_reviews(*reviews, allow_mixed_versions=True)
    if not 1 <= len(compared) <= MAX_CANDIDATES:
        raise ValueError(
            "Consensus requires a bounded nonempty set of reviewed candidates"
        )
    source = reviews[0].source
    snapshot = project.snapshot()
    result = next(
        row for row in snapshot["results"] if row["id"] == str(source.result_id)
    )
    path = internal(project.root, result["path"])
    if checksum(path) != source.result_checksum:
        raise ValueError("Candidate artifact changed before review comparison")
    crs, segments = read_candidate_lines(path)
    if crs != source.projected_crs or checksum(path) != source.result_checksum:
        raise ValueError("Candidate artifact changed during review comparison")
    versions = [
        {
            entry.revision: entry.geometry
            for entry in item.decisions
            if entry.geometry is not None
        }
        for item in reviews
    ]
    rows = []
    for candidate, alternatives in compared.items():
        check_cancelled(cancelled)
        entries = []
        for review, geometry, alternative in zip(
            reviews, versions, alternatives, strict=True
        ):
            if alternative is None:
                entries.append(None)
            else:
                points = geometry.get(
                    alternative.geometry_version, segments[candidate - 1][0]
                )
                entries.append(
                    _Alternative(
                        review.id,
                        alternative.revision,
                        alternative.geometry_version,
                        alternative.status.value,
                        alternative.feature_type,
                        alternative.needs_field_check,
                        points,
                        alternative.geological_order,
                    )
                )
        rows.append(ConsensusRow(candidate, tuple(entries)))
    preview = ConsensusPreview(
        source.project_id,
        source.result_id,
        source.result_checksum,
        source.source_checksum,
        crs,
        tuple(
            (
                item.id,
                item.reviewer_id,
                len(item.decisions),
                "sha256:" + sha256(encode_review_snapshot(item)).hexdigest(),
            )
            for item in reviews
        ),
        tuple(rows),
        max(item.format_version for item in reviews),
    )
    if len(encode(preview.snapshot())) > MAX_OUTPUT_BYTES:
        raise ValueError("Consensus preview exceeds 16 MiB")
    return preview


def confirmation_fingerprint(preview_checksum, adjudicator, choices):
    """Fingerprint the exact displayed comparison and selected alternatives."""
    require_id(adjudicator)
    return _digest(
        {
            "preview_checksum": preview_checksum,
            "adjudicator_id": str(adjudicator),
            "choices": [
                {
                    "candidate_id": fid,
                    "source_set": str(item.source_set) if item.source_set else None,
                    "reason": item.reason,
                }
                for fid, item in sorted(choices.items())
            ],
        }
    )


def confirmation_document(preview, adjudicator, choices):
    require_id(adjudicator)
    disputes = {row.candidate_id: row for row in preview.rows if row.disputed}
    if set(choices) != disputes.keys():
        raise ValueError("Every disputed candidate requires an explicit adjudication")
    recorded = []
    for candidate, row in disputes.items():
        selected = choices[candidate]
        if not isinstance(selected, Adjudication):
            raise ValueError("Invalid consensus adjudication")
        if selected.source_set is not None and not any(
            entry is not None and entry.set_id == selected.source_set
            for entry in row.alternatives
        ):
            raise ValueError("Cannot select a missing candidate decision")
        recorded.append(
            {
                "candidate_id": candidate,
                "source_set": str(selected.source_set) if selected.source_set else None,
                "reason": selected.reason,
            }
        )
    return {
        "preview_checksum": _digest(preview.snapshot()),
        "adjudicator_id": str(adjudicator),
        "choices": recorded,
    }


def confirmation_digest(preview, adjudicator, choices):
    document = confirmation_document(preview, adjudicator, choices)
    return confirmation_fingerprint(document["preview_checksum"], adjudicator, choices)


def export_consensus(
    project,
    paths,
    destination,
    *,
    adjudicator,
    choices,
    confirmed_digest,
    cancelled=lambda: False,
    on_commit_started=lambda: None,
):
    """Revalidate the selected snapshots and publish only a confirmed artifact."""
    choices = dict(choices)
    preview = preview_consensus(project, paths, cancelled=cancelled)
    confirmed = confirmation_document(preview, adjudicator, choices)
    if _digest(confirmed) != confirmed_digest:
        raise ValueError(
            "Consensus preview or selected decisions changed after confirmation"
        )
    selected = []
    for row in preview.rows:
        check_cancelled(cancelled)
        choice = choices.get(row.candidate_id)
        if choice is None:
            alternative = row.alternatives[0]
        else:
            alternative = next(
                (
                    entry
                    for entry in row.alternatives
                    if entry and entry.set_id == choice.source_set
                ),
                None,
            )
        selected.append(
            {
                "candidate_id": row.candidate_id,
                "decision": alternative.snapshot() if alternative else None,
            }
        )
    artifact = {
        "kind": "lineament-consensus-snapshot",
        "id": str(uuid4()),
        "created_at": datetime.now(UTC).isoformat(),
        "confirmation_checksum": confirmed_digest,
        "confirmation": confirmed,
        "comparison": preview.snapshot(),
        "decisions": selected,
    }
    raw = encode(artifact)
    if len(raw) > MAX_OUTPUT_BYTES:
        raise ValueError("Consensus artifact exceeds 16 MiB")
    _publish_document(raw, destination, cancelled, on_commit_started)


def export_consensus_preview(
    project,
    paths,
    destination,
    *,
    cancelled=lambda: False,
    on_commit_started=lambda: None,
):
    preview = preview_consensus(project, paths, cancelled=cancelled).snapshot()
    raw = encode({"comparison": preview, "preview_checksum": _digest(preview)})
    if len(raw) > MAX_OUTPUT_BYTES:
        raise ValueError("Consensus preview exceeds 16 MiB")
    _publish_document(raw, destination, cancelled, on_commit_started)


def _publish_document(raw, destination, cancelled, on_commit_started):
    destination = Path(destination)
    with TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "consensus.json"
        with staged.open("xb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        check_cancelled(cancelled)
        on_commit_started()
        os.link(staged, destination)
