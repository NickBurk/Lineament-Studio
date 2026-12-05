"""Export measured geometry and its cohort rank for selected DEM detections."""

from .ensemble import read_detection_runs
from .ranking import VERSION as RANK_VERSION
from .ranking import geometric_ranks
from .structure import VERSION as STRUCTURE_VERSION
from .structure import axial_rose, metrics
from .user_ranking import apply_profile, load_profile


def export_project_statistics(root, source_id, destination, *, user_profile=None):
    import csv
    import io
    import json
    import os
    import tempfile
    import zipfile
    from dataclasses import asdict
    from hashlib import sha256
    from pathlib import Path

    from lineament_core.infrastructure.data.manifest import encode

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
    profile = load_profile(user_profile) if user_profile is not None else None
    custom = (
        apply_profile(cohort, profile) if profile is not None else [()] * len(cohort)
    )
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
            *(("user_score", "user_rank") if profile is not None else ()),
        )
    )
    for (run_id, segment_id, value), rank, extra in zip(
        measured, ranks, custom, strict=True
    ):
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
                *extra,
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
    if profile is not None:
        snapshot = {**asdict(profile), "id": str(profile.id), "schema_version": 1}
        report["user_rank_profile"] = snapshot
        report["user_rank_profile_checksum"] = (
            "sha256:" + sha256(encode(snapshot)).hexdigest()
        )
    destination = Path(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "geometry.zip"
        with zipfile.ZipFile(staged, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("line-geometry.csv", rows.getvalue())
            archive.writestr(
                "statistics.json", json.dumps(report, allow_nan=False, indent=2)
            )
        os.link(staged, destination)
