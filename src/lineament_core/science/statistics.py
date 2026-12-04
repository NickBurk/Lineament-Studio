"""Export measured geometry and its cohort rank for selected DEM detections."""

from .ensemble import read_detection_runs
from .ranking import VERSION as RANK_VERSION
from .ranking import geometric_ranks
from .structure import VERSION as STRUCTURE_VERSION
from .structure import axial_rose, metrics


def export_project_statistics(root, source_id, destination):
    import csv
    import io
    import json
    import os
    import tempfile
    import zipfile
    from dataclasses import asdict
    from pathlib import Path

    source, _, crs, runs, evidence, coverage, band = read_detection_runs(
        root, source_id
    )
    factor = crs.linear_units_factor[1]
    measured = [
        (run.id, line.id, metrics(line.endpoints, metres_per_unit=factor))
        for run in runs
        for line in run.candidates
    ]
    cohort = [value for _, _, value in measured]
    ranks = geometric_ranks(cohort)
    rose = axial_rose(cohort)
    rows = io.StringIO(newline="")
    writer = csv.writer(rows)
    writer.writerow(
        (
            "artifact_id",
            "segment_fid",
            "length_m",
            "grid_bearing_deg",
            "straightness",
            "deflection_deg",
            "deflection_deg_per_m",
            "length_percentile",
            "straightness_percentile",
            "geometric_score",
            "score_percentile",
            "geometric_class",
        )
    )
    for (run_id, segment_id, value), rank in zip(measured, ranks, strict=True):
        writer.writerow(
            (
                run_id,
                segment_id,
                value.length_m,
                value.bearing_deg,
                value.straightness,
                value.deflection_deg,
                value.deflection_deg_per_m,
                rank.length_percentile,
                rank.straightness_percentile,
                rank.score,
                rank.score_percentile,
                rank.geometric_class,
            )
        )
    report = {
        "source_asset_id": source_id,
        "source_version_id": source["source_version_id"],
        "source_checksum": source["checksum"],
        "source_crs": crs.to_wkt(),
        "coverage_source_pixels": coverage,
        "band": band,
        "runs": evidence,
        "count": len(cohort),
        "structure_version": STRUCTURE_VERSION,
        "ranking_version": RANK_VERSION,
        "cohort": "all-compatible-detection-segments",
        "rank_method": "length-straightness-exact-midranks",
        "rank_weights": {"length": 0.7, "straightness": 0.3},
        "rose": asdict(rose),
    }
    destination = Path(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "geometry.zip"
        with zipfile.ZipFile(staged, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("line-geometry.csv", rows.getvalue())
            archive.writestr(
                "statistics.json", json.dumps(report, allow_nan=False, indent=2)
            )
        os.link(staged, destination)
