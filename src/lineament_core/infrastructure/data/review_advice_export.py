"""Publish a checksummed advisory without editing project or expert decisions."""

import os
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from lineament_core.science.ensemble import VERSION as ENSEMBLE_VERSION
from lineament_core.science.ensemble import read_detection_runs
from lineament_core.science.review_advice import build_review_advice

from ..execution import check_cancelled, digest_file, notify
from .manifest import encode
from .review_snapshot import encode_review_snapshot, import_review_snapshot

MAX_ADVICE_BYTES = 8 * 1024**2


def export_review_advice(
    project,
    result_id,
    review_path,
    destination,
    *,
    distance_m,
    actor_id,
    job_id,
    cancelled=lambda: False,
    progress=lambda _: None,
    on_commit_started=lambda: None,
):
    from affine import Affine

    if str(UUID(result_id)) != result_id:
        raise ValueError("Advice requires a published candidate result ID")
    check_cancelled(cancelled)
    snapshot = project.snapshot()
    selected = next(
        (item for item in snapshot["results"] if item["id"] == result_id), None
    )
    if selected is None:
        raise ValueError("Select an existing candidate result")
    source, path, crs, runs, evidence, coverage, band = read_detection_runs(
        project.root, selected["source_id"]
    )
    if digest_file(path, cancelled) != source["checksum"]:
        raise ValueError("Review advice requires the original DEM source version")
    review_evidence = None
    statuses = {}
    if review_path is not None:
        review = import_review_snapshot(project, Path(review_path))
        if str(review.source.result_id) != result_id:
            raise ValueError(
                "The Annotation Set belongs to a different candidate result"
            )
        statuses = {
            decision.candidate_id: decision.status.value
            for decision in review.decisions
        }
        review_evidence = {
            "id": str(review.id),
            "revision": len(review.decisions),
            "checksum": "sha256:" + sha256(encode_review_snapshot(review)).hexdigest(),
        }
    notify(progress, 0.3)
    candidates, pending = build_review_advice(
        runs,
        result_id,
        statuses,
        affine=Affine(*source["metadata"]["transform"]),
        coverage=coverage,
        metres_per_unit=crs.linear_units_factor[1],
        distance_m=distance_m,
        cancelled=cancelled,
    )
    notify(progress, 0.85)
    report = {
        "schema_version": 1,
        "actor_id": actor_id,
        "job_id": job_id,
        "created_at": datetime.now(UTC).isoformat(),
        "project_id": snapshot["project_id"],
        "source_asset_id": source["asset_id"],
        "source_version_id": source["source_version_id"],
        "source_checksum": source["checksum"],
        "candidate_result_id": result_id,
        "candidate_checksum": selected["checksum"],
        "annotation_set": review_evidence,
        "band": band,
        "coverage_source_pixels": coverage,
        "crs": crs.to_wkt(),
        "ensemble": {
            "method_version": ENSEMBLE_VERSION,
            "distance_m": distance_m,
            "angular_tolerance_deg": 15,
            "minimum_overlap": 0.5,
        },
        "runs": evidence,
        "candidates": candidates,
        "pending_order": pending,
        "approval": None,
        "output": Path(destination).name,
    }
    raw = encode(report)
    if len(raw) > MAX_ADVICE_BYTES:
        raise ValueError("Review advice exceeds the display budget")
    destination = Path(destination)
    with TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "review-advice.json"
        with staged.open("xb") as output:
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        check_cancelled(cancelled)
        on_commit_started()
        os.link(staged, destination)
        notify(progress, 1)
