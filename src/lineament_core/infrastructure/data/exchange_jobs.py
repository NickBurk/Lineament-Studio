"""Additive local artifact jobs using the existing single-job Worker lifecycle."""

from lineament_core.application import AlgorithmDescriptor, Parameter, ParameterType
from lineament_core.domain import AlgorithmRef
from lineament_core.science.classical_ensembles import EXTRA_TREES, GRADIENT_BOOST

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
TRAIN_FOREST = AlgorithmDescriptor(
    AlgorithmRef("train_review_forest", "1.0.0"),
    frozenset(),
    frozenset({"forest_model"}),
    {"seed": Parameter(ParameterType.INTEGER, default=1)},
    supports_progress=True,
    supports_cancellation=True,
)
CLASSICAL_MODELS = {
    TRAIN_FOREST.algorithm.id: (TRAIN_FOREST, None),
    **{
        algorithm_id: (
            AlgorithmDescriptor(
                AlgorithmRef(algorithm_id, "1.0.0"),
                frozenset(),
                frozenset({"classical_model"}),
                {"seed": Parameter(ParameterType.INTEGER, default=1)},
                supports_progress=True,
                supports_cancellation=True,
            ),
            method,
        )
        for algorithm_id, method in (
            ("train_review_extra_trees", EXTRA_TREES),
            ("train_review_gradient_boost", GRADIENT_BOOST),
        )
    },
}
EXCHANGES = {
    REVIEW_EXPORT.algorithm.id: REVIEW_EXPORT,
    DATASET_EXPORT.algorithm.id: DATASET_EXPORT,
    **{key: descriptor for key, (descriptor, _) in CLASSICAL_MODELS.items()},
}
