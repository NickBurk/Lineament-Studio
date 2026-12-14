from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from lineament_core.domain import GeometricRank, GeologicalOrder
from lineament_core.review import GeologicalAssignment


def test_geological_assignment_requires_expert_evidence():
    assignment = GeologicalAssignment(
        GeologicalOrder("Regional 2"),
        "Field mapping",
        uuid4(),
        "Transect record 4",
        datetime(2026, 12, 3, 10, tzinfo=timezone.utc),
        4,
        "Requires independent confirmation",
    )
    assert assignment.order != GeometricRank.G2
    with pytest.raises(FrozenInstanceError):
        assignment.notes = "changed"
    for fields in (
        {"order": GeometricRank.G2},
        {"evidence_source": ""},
        {"confidence": 6},
        {"confidence": True},
        {
            "assigned_at": assignment.assigned_at.replace(
                tzinfo=timezone(timedelta(hours=3))
            )
        },
    ):
        with pytest.raises(ValueError):
            replace(assignment, **fields)
