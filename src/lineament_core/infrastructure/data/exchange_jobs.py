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
EXCHANGES = {
    item.algorithm.id: item
    for item in (
        REVIEW_EXPORT,
        DATASET_EXPORT,
        STANDARD_ENSEMBLE,
        *OSM_IMPORTS,
        OSM_ONLINE,
        *CONSENSUS,
    )
}
