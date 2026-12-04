"""Additive local artifact jobs using the existing single-job Worker lifecycle."""

from lineament_core.application import AlgorithmDescriptor, Parameter, ParameterType
from lineament_core.domain import AlgorithmRef

REVIEW_EXPORT = AlgorithmDescriptor(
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
SCIENTIFIC_REPORT = AlgorithmDescriptor(
    AlgorithmRef("export_scientific_report", "1.0.0"),
    frozenset({"source"}),
    frozenset({"scientific_report"}),
    {"language": Parameter(ParameterType.STRING, default="ru")},
    supports_progress=True,
    supports_cancellation=True,
)
SCIENTIFIC_REPORT_PDF = AlgorithmDescriptor(
    AlgorithmRef("export_scientific_report_pdf", "1.0.0"),
    SCIENTIFIC_REPORT.input_names,
    SCIENTIFIC_REPORT.output_kinds,
    SCIENTIFIC_REPORT.parameters,
    supports_progress=True,
    supports_cancellation=True,
)
SCIENTIFIC_REPORTS = (SCIENTIFIC_REPORT, SCIENTIFIC_REPORT_PDF)
EXCHANGES = {
    item.algorithm.id: item
    for item in (REVIEW_EXPORT, DATASET_EXPORT, *SCIENTIFIC_REPORTS)
}
