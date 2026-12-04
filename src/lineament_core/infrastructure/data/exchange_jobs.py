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
    for item in (REVIEW_EXPORT, DATASET_EXPORT, *OSM_IMPORTS, OSM_ONLINE)
}
