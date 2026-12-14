"""Additive local artifact jobs using the existing single-job Worker lifecycle."""

from dataclasses import replace

from lineament_core.application import AlgorithmDescriptor, Parameter, ParameterType
from lineament_core.domain import AlgorithmRef
from lineament_core.science.classical_ensembles import EXTRA_TREES, GRADIENT_BOOST
from lineament_core.science.detection import MASKED_DESCRIPTOR
from .provenance import GLOBAL_DETECTION_VERSION

GUARDED_DETECTION_EXPORT = replace(
    MASKED_DESCRIPTOR,
    algorithm=AlgorithmRef("guarded_canny_geojson", "1.0.0"),
    output_kinds=frozenset({"detection_geojson"}),
)

GLOBAL_DETECTION_EXPORT = AlgorithmDescriptor(
    AlgorithmRef("global_canny_geopackage", "1.0.0"),
    frozenset({"source"}),
    frozenset({"global_detection_geopackage"}),
    {
        "canny": Parameter(ParameterType.OBJECT),
        "hough": Parameter(ParameterType.OBJECT),
        "band": Parameter(ParameterType.INTEGER, default=1),
        "tile": Parameter(ParameterType.INTEGER, default=512),
    },
    supports_progress=True,
    supports_cancellation=True,
    scientific_spec="03_ALGORITHMS/DETECTION_ENGINE.md",
)

GLOBAL_DETECTION_RESULT = replace(
    GLOBAL_DETECTION_EXPORT,
    algorithm=AlgorithmRef("canny_hough", GLOBAL_DETECTION_VERSION),
    output_kinds=frozenset({"vector"}),
)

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
TUNING_PREVIEW = AlgorithmDescriptor(
    AlgorithmRef("dem_tuning_preview", "1.0.0"),
    frozenset({"source"}),
    frozenset({"tuning_preview"}),
    {"band": Parameter(ParameterType.INTEGER, default=1)},
    supports_progress=True,
    supports_cancellation=True,
)
REVIEW_ADVICE = AlgorithmDescriptor(
    AlgorithmRef("review_candidate_advice", "1.0.0"),
    frozenset(),
    frozenset({"review_advice"}),
    {
        "result_id": Parameter(ParameterType.STRING),
        "distance_m": Parameter(ParameterType.NUMBER),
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
STANDARD_ENSEMBLE = AlgorithmDescriptor(
    AlgorithmRef("standard_ensemble_export", "1.0.0"),
    frozenset({"source"}),
    frozenset({"standard_ensemble"}),
    {
        "distance_m": Parameter(ParameterType.NUMBER),
        "band": Parameter(ParameterType.INTEGER, default=1),
    },
    supports_progress=True,
    supports_cancellation=True,
)
CONSENSUS_PREVIEW = AlgorithmDescriptor(
    AlgorithmRef("compare_expert_snapshots", "1.0.0"),
    frozenset(),
    frozenset({"consensus_preview"}),
    supports_cancellation=True,
)
CONSENSUS_EXPORT = AlgorithmDescriptor(
    AlgorithmRef("export_expert_consensus", "1.0.0"),
    frozenset(),
    frozenset({"consensus_snapshot"}),
    {
        "adjudicator": Parameter(ParameterType.STRING),
        "choices": Parameter(ParameterType.OBJECT),
        "confirmed_digest": Parameter(ParameterType.STRING),
    },
    supports_cancellation=True,
)
CONSENSUS = (CONSENSUS_PREVIEW, CONSENSUS_EXPORT)
OSM_CONTEXT = AlgorithmDescriptor(
    AlgorithmRef("import_osm_context", "1.0.0"),
    frozenset(),
    frozenset({"osm_context"}),
    {
        "source_label": Parameter(ParameterType.STRING),
        "acquisition_date": Parameter(ParameterType.STRING),
        "categories": Parameter(ParameterType.ARRAY),
    },
    supports_progress=True,
    supports_cancellation=True,
)
OSM_GEOPACKAGE = AlgorithmDescriptor(
    AlgorithmRef("import_osm_geopackage", "1.0.0"),
    OSM_CONTEXT.input_names,
    OSM_CONTEXT.output_kinds,
    {
        **OSM_CONTEXT.parameters,
        "source_layer": Parameter(ParameterType.STRING, default=""),
    },
    supports_progress=True,
    supports_cancellation=True,
)
OSM_PBF = AlgorithmDescriptor(
    AlgorithmRef("import_osm_pbf", "1.0.0"),
    OSM_CONTEXT.input_names,
    OSM_CONTEXT.output_kinds,
    OSM_CONTEXT.parameters,
    supports_progress=True,
    supports_cancellation=True,
)
OSM_IMPORTS = (OSM_CONTEXT, OSM_GEOPACKAGE, OSM_PBF)
OSM_ONLINE = AlgorithmDescriptor(
    AlgorithmRef("query_osm_overpass", "1.0.0"),
    OSM_CONTEXT.input_names,
    OSM_CONTEXT.output_kinds,
    {
        "bounds": Parameter(ParameterType.ARRAY),
        "categories": Parameter(ParameterType.ARRAY),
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
    GLOBAL_DETECTION_EXPORT.algorithm.id: GLOBAL_DETECTION_EXPORT,
    GUARDED_DETECTION_EXPORT.algorithm.id: GUARDED_DETECTION_EXPORT,
    REVIEW_EXPORT.algorithm.id: REVIEW_EXPORT,
    DATASET_EXPORT.algorithm.id: DATASET_EXPORT,
    **{key: descriptor for key, (descriptor, _) in CLASSICAL_MODELS.items()},
    STANDARD_ENSEMBLE.algorithm.id: STANDARD_ENSEMBLE,
    **{entry.algorithm.id: entry for entry in CONSENSUS},
    **{entry.algorithm.id: entry for entry in SCIENTIFIC_REPORTS},
    **{entry.algorithm.id: entry for entry in OSM_IMPORTS},
    OSM_ONLINE.algorithm.id: OSM_ONLINE,
    TUNING_PREVIEW.algorithm.id: TUNING_PREVIEW,
    REVIEW_ADVICE.algorithm.id: REVIEW_ADVICE,
}
