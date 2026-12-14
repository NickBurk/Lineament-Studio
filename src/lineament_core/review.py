"""Storage-neutral independent review history for an immutable candidate layer."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from math import isfinite
from re import fullmatch
from uuid import UUID, uuid5

from .domain import GeologicalOrder, require_id, require_label

MAX_REVISIONS = 50_000
MAX_VERTICES = 4_096


class ReviewStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True, slots=True)
class ReviewSource:
    project_id: UUID
    result_id: UUID
    result_checksum: str
    source_checksum: str
    projected_crs: str

    def __post_init__(self):
        require_id(self.project_id)
        require_id(self.result_id)
        require_label(self.projected_crs)
        for digest in (self.result_checksum, self.source_checksum):
            if type(digest) is not str or not fullmatch(r"sha256:[0-9a-f]{64}", digest):
                raise ValueError("Invalid source or result checksum")


class GeologicalAction(StrEnum):
    KEEP = "keep"
    ASSIGN = "assign"
    CLEAR = "clear"


@dataclass(frozen=True, slots=True)
class GeologicalAssignment:
    """A human-attributed order, independent of geometry and candidate status."""

    order: GeologicalOrder
    scheme: str
    assigned_by: UUID
    evidence_source: str
    assigned_at: datetime
    confidence: int | None = None
    notes: str = ""

    def __post_init__(self):
        require_id(self.assigned_by)
        require_label(self.scheme)
        require_label(self.evidence_source)
        if (
            not isinstance(self.order, GeologicalOrder)
            or not isinstance(self.assigned_at, datetime)
            or self.assigned_at.utcoffset() != timedelta()
            or type(self.notes) is not str
        ):
            raise ValueError("Invalid geological assignment or UTC time")
        if self.confidence is not None and (
            type(self.confidence) is not int or not 1 <= self.confidence <= 5
        ):
            raise ValueError("Geological confidence must be an integer from 1 to 5")


@dataclass(frozen=True, slots=True)
class ReviewDecision:
    candidate_id: int
    status: ReviewStatus
    revision: int
    geometry_version: int
    recorded_at: datetime
    notes: str = ""
    feature_type: str | None = None
    expert_confidence: int | None = None
    needs_field_check: bool = False
    geometry: tuple[tuple[float, float], ...] | None = None
    geometry_reason: str | None = None
    geological_action: GeologicalAction = GeologicalAction.KEEP
    geological_order: GeologicalAssignment | None = None

    def __post_init__(self):
        for value in (self.candidate_id, self.revision, self.geometry_version):
            if type(value) is not int or value < 0:
                raise ValueError("Invalid candidate or revision number")
        if not self.candidate_id or not self.revision:
            raise ValueError("Candidate and revision numbers must be positive")
        if (
            not isinstance(self.status, ReviewStatus)
            or not isinstance(self.recorded_at, datetime)
            or self.recorded_at.utcoffset() != timedelta(0)
            or type(self.notes) is not str
            or type(self.needs_field_check) is not bool
            or not isinstance(self.geological_action, GeologicalAction)
            or self.geological_order is not None
            and not isinstance(self.geological_order, GeologicalAssignment)
        ):
            raise ValueError("Invalid decision status, notes, field check or UTC time")
        if self.feature_type is not None:
            require_label(self.feature_type)
        if self.expert_confidence is not None and (
            type(self.expert_confidence) is not int
            or not 1 <= self.expert_confidence <= 5
        ):
            raise ValueError("Expert confidence must be an integer from 1 to 5")
        if self.geometry is None:
            if self.geometry_reason is not None:
                raise ValueError("Geometry reason requires edited geometry")
            return
        require_label(self.geometry_reason)
        if (
            type(self.geometry) is not tuple
            or not 2 <= len(self.geometry) <= MAX_VERTICES
            or any(
                type(point) is not tuple
                or len(point) != 2
                or any(
                    type(value) not in (int, float)
                    or abs(value) > 1e15
                    or not isfinite(value)
                    for value in point
                )
                for point in self.geometry
            )
            or any(a == b for a, b in zip(self.geometry, self.geometry[1:]))
        ):
            raise ValueError("Expected bounded finite projected line geometry")


@dataclass(frozen=True, slots=True)
class ReviewSet:
    id: UUID
    reviewer_id: UUID
    title: str
    source: ReviewSource
    created_at: datetime
    decisions: tuple[ReviewDecision, ...] = ()
    format_version: int = 1

    def __post_init__(self):
        require_id(self.id)
        require_id(self.reviewer_id)
        require_label(self.title)
        if (
            not isinstance(self.source, ReviewSource)
            or not isinstance(self.created_at, datetime)
            or self.created_at.utcoffset() != timedelta(0)
            or type(self.decisions) is not tuple
            or len(self.decisions) > MAX_REVISIONS
            or type(self.format_version) is not int
            or self.format_version not in (1, 2)
        ):
            raise ValueError("Invalid source, creation time or history")
        previous_time = self.created_at
        geometry_versions: dict[int, int] = {}
        assignments: dict[int, GeologicalAssignment] = {}
        assigned = False
        for expected, decision in enumerate(self.decisions, 1):
            if not isinstance(decision, ReviewDecision):
                raise ValueError("Expected an immutable decision")
            expected_geometry = (
                expected
                if decision.geometry is not None
                else geometry_versions.get(decision.candidate_id, 0)
            )
            if (
                decision.revision != expected
                or decision.recorded_at < previous_time
                or decision.geometry_version != expected_geometry
            ):
                raise ValueError("Decision history fails revision or geometry replay")
            geometry_versions[decision.candidate_id] = expected_geometry
            previous_time = decision.recorded_at
            action, order = decision.geological_action, decision.geological_order
            previous = assignments.get(decision.candidate_id)
            if action is GeologicalAction.KEEP:
                if order != previous:
                    raise ValueError(
                        "Ordinary revisions must preserve geological attribution"
                    )
            elif action is GeologicalAction.ASSIGN:
                if (
                    order is None
                    or order.assigned_by != self.reviewer_id
                    or order.assigned_at != decision.recorded_at
                ):
                    raise ValueError(
                        "Geological assignment must match the expert and revision time"
                    )
                assigned = True
                assignments[decision.candidate_id] = order
            else:
                if previous is None or order is not None:
                    raise ValueError(
                        "Explicit clearing requires a previous geological assignment"
                    )
                del assignments[decision.candidate_id]
        if assigned != (self.format_version == 2):
            raise ValueError("Review schema version and geological history disagree")

    def annotation_id(self, candidate_id: int) -> UUID:
        return uuid5(self.id, str(candidate_id))


def compare_reviews(
    *sets: ReviewSet, allow_mixed_versions: bool = False
) -> dict[int, tuple[ReviewDecision | None, ...]]:
    """Return each candidate's latest reviews in caller order, retaining absences."""
    if len(sets) < 2 or len({item.id for item in sets}) != len(sets):
        raise ValueError("Select distinct review sets")
    if not allow_mixed_versions and any(
        item.format_version != sets[0].format_version for item in sets
    ):
        raise ValueError("Review sets have different annotation schemas")
    if any(item.source != sets[0].source for item in sets):
        raise ValueError("Review sets refer to different candidate publications")
    latest = [
        {decision.candidate_id: decision for decision in item.decisions}
        for item in sets
    ]
    return {
        candidate: tuple(index.get(candidate) for index in latest)
        for candidate in sorted({candidate for index in latest for candidate in index})
    }
