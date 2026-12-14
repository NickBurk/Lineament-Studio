"""Versioned user ranking profiles over measured geometry."""

import json
import os
from dataclasses import asdict, dataclass
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from lineament_core.domain import require_id, require_label

from .ranking import _midranks
from .structure import MAX_LINES

METRICS = frozenset(
    {"length_m", "straightness", "deflection_deg", "deflection_deg_per_m"}
)
_MAX_PROFILE_BYTES = 16_384


def _number(value):
    return type(value) in (float, int) and -1e15 <= value <= 1e15


@dataclass(frozen=True, slots=True)
class Criterion:
    feature: str
    direction: str
    weight: int
    normalization: str
    bounds: tuple[float, float] | None = None

    def __post_init__(self):
        if (
            type(self.feature) is not str
            or self.feature not in METRICS
            or self.direction not in ("benefit", "cost")
            or type(self.weight) is not int
            or not 1 <= self.weight <= 1_000_000
        ):
            raise ValueError("Invalid ranking feature, direction or weight")
        if self.normalization == "cohort":
            if self.bounds is not None:
                raise ValueError("Cohort normalization cannot use fixed bounds")
        elif self.normalization == "fixed":
            if (
                type(self.bounds) is not tuple
                or len(self.bounds) != 2
                or not all(_number(value) for value in self.bounds)
                or not 0 <= self.bounds[0] < self.bounds[1]
                or self.feature == "straightness"
                and self.bounds[1] > 1
            ):
                raise ValueError("Invalid fixed ranking bounds")
        else:
            raise ValueError("Unknown ranking normalization")


@dataclass(frozen=True, slots=True)
class UserRankProfile:
    id: UUID
    revision: int
    title: str
    criteria: tuple[Criterion, ...]
    thresholds: tuple[float, float]

    def __post_init__(self):
        require_id(self.id)
        require_label(self.title)
        if type(self.revision) is not int or not 1 <= self.revision <= 2**31 - 1:
            raise ValueError("Profile revision must be a positive 32-bit integer")
        if (
            type(self.criteria) is not tuple
            or not 1 <= len(self.criteria) <= len(METRICS)
            or not all(isinstance(item, Criterion) for item in self.criteria)
            or len({item.feature for item in self.criteria}) != len(self.criteria)
        ):
            raise ValueError("Select distinct ranking features")
        if (
            type(self.thresholds) is not tuple
            or len(self.thresholds) != 2
            or not all(_number(value) for value in self.thresholds)
            or not 0 < self.thresholds[0] < self.thresholds[1] < 1
        ):
            raise ValueError("Ranking thresholds must be strictly ordered inside (0,1)")


def load_profile(path: Path) -> UserRankProfile:
    def strict_object(pairs):
        values = dict(pairs)
        if len(values) != len(pairs):
            raise ValueError("Duplicate ranking profile field")
        return values

    with Path(path).open("rb") as stream:
        raw = stream.read(_MAX_PROFILE_BYTES + 1)
    if len(raw) > _MAX_PROFILE_BYTES:
        raise ValueError("Ranking profile exceeds 16 KiB")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=strict_object)
        if (
            type(data.get("schema_version")) is not int
            or data.pop("schema_version") != 1
        ):
            raise ValueError("Unknown ranking profile schema")
        data["id"] = UUID(data["id"])
        data["criteria"] = tuple(
            Criterion(
                **{
                    **row,
                    "bounds": tuple(row["bounds"])
                    if row.get("bounds") is not None
                    else None,
                }
            )
            for row in data["criteria"]
        )
        data["thresholds"] = tuple(data["thresholds"])
        return UserRankProfile(**data)
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        raise ValueError("Invalid user-defined ranking profile") from error


def profile_record(profile: UserRankProfile) -> dict:
    return {**asdict(profile), "id": str(profile.id), "schema_version": 1}


def save_profile(path: Path, profile: UserRankProfile) -> None:
    """Write a new immutable profile revision in the existing JSON format."""
    raw = json.dumps(profile_record(profile), ensure_ascii=False, allow_nan=False)
    if len(raw.encode("utf-8")) > _MAX_PROFILE_BYTES:
        raise ValueError("Ranking profile exceeds 16 KiB")
    destination = Path(path)
    with TemporaryDirectory(dir=destination.parent) as temp:
        prepared = Path(temp) / "rank.json"
        with prepared.open("x", encoding="utf-8") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.link(prepared, destination)


def apply_profile(lines, profile):
    """Return user scores and classes in the supplied candidate order."""
    rows = []
    for line in lines:
        if len(rows) == MAX_LINES:
            raise ValueError("User ranking exceeds the supported cohort size")
        rows.append(line)
    terms = []
    total = sum(item.weight for item in profile.criteria)
    for rule in profile.criteria:
        values = [getattr(row, rule.feature) for row in rows]
        if not all(_number(value) and value >= 0 for value in values):
            raise ValueError("Ranking metric requires a finite nonnegative value")
        if rule.bounds is not None:
            low, high = map(_decimal_fraction, rule.bounds)
            scores = [
                max(
                    Fraction(0),
                    min(Fraction(1), (_decimal_fraction(x) - low) / (high - low)),
                )
                for x in values
            ]
        elif len(rows) == 1:
            scores = [Fraction(1, 2)]
        else:
            scores = [
                Fraction(value, 2 * (len(rows) - 1)) for value in _midranks(values)
            ]
        if rule.direction == "cost":
            scores = [1 - score for score in scores]
        terms.append([score * rule.weight for score in scores])
    low, high = map(_decimal_fraction, profile.thresholds)
    output = [sum(item) / total for item in zip(*terms, strict=True)]
    return tuple(
        (float(score), "high" if score >= high else "middle" if score >= low else "low")
        for score in output
    )


def _decimal_fraction(value) -> Fraction:
    # Normalize and compare decimal values exactly. Convert only exported scores.
    return Fraction(str(value))
