"""Additive local artifact jobs using the existing single-job Worker lifecycle."""

from dataclasses import replace

from lineament_core.application import AlgorithmDescriptor, Parameter, ParameterType
from lineament_core.domain import AlgorithmRef

REVIEW_EXPORT_V1 = AlgorithmDescriptor(
    AlgorithmRef("expert_review_snapshot", "1.0.0"),
    frozenset(),
    frozenset({"annotation_snapshot"}),
    {
        "result_id": Parameter(ParameterType.STRING),
        "candidate_id": Parameter(ParameterType.INTEGER),
        "status": Parameter(ParameterType.STRING),
        "title": Parameter(ParameterType.STRING, default=""),
        "reviewer_id": Parameter(ParameterType.STRING, default=""),
        "notes": Parameter(ParameterType.STRING, default=""),
        "field_check": Parameter(ParameterType.BOOLEAN, default=False),
    },
    supports_cancellation=True,
)
REVIEW_EXPORT = replace(
    REVIEW_EXPORT_V1,
    algorithm=AlgorithmRef("expert_review_snapshot", "1.1.0"),
    parameters={
        **REVIEW_EXPORT_V1.parameters,
        "geology_mode": Parameter(ParameterType.STRING, default="keep"),
        "geology_label": Parameter(ParameterType.STRING, default=""),
        "geology_scheme": Parameter(ParameterType.STRING, default=""),
        "geology_evidence": Parameter(ParameterType.STRING, default=""),
        "geology_confidence": Parameter(ParameterType.INTEGER, default=0),
        "geology_notes": Parameter(ParameterType.STRING, default=""),
    },
)
DATASET_EXPORT = AlgorithmDescriptor(
    AlgorithmRef("review_dataset_export", "1.0.0"),
    frozenset(),
    frozenset({"dataset_archive"}),
    {
        "size": Parameter(ParameterType.INTEGER, default=256),
        "stride": Parameter(ParameterType.INTEGER, default=128),
    },
    supports_progress=True,
    supports_cancellation=True,
)
EXCHANGES = {item.algorithm.id: item for item in (REVIEW_EXPORT, DATASET_EXPORT)}
