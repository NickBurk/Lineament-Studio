"""Bounded offline dataset archive from a verified independent review snapshot."""

import os
from math import hypot
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from stat import S_ISREG
from tempfile import TemporaryDirectory
from zipfile import ZIP_STORED, ZipFile

from lineament_core.review import ReviewStatus
from lineament_core.science.dataset_chips import plan_chips

from ..execution import check_cancelled, copy_stream, digest_file, notify
from ..gis.raster import open_tiff, read_dem_samples, require_self_contained
from ..gis.vector import read_candidate_lines
from .manifest import encode, internal
from .review_snapshot import encode_review_snapshot, import_review_snapshot

_VALUE = {ReviewStatus.ACCEPTED: 1, ReviewStatus.REJECTED: 2}
_MAX_SOURCE_BYTES = 1024**3
_MAX_OUTPUT_PIXELS = 64_000_000
_MAX_LABEL_CHECKS = 2_000_000
_MAX_LABEL_PIXELS = 256_000_000
_MAX_MANIFEST_ANNOTATIONS = 100_000


def dataset_source(project, review):
    """Resolve the published source binding for both the dialog and export."""
    snapshot = project.snapshot()
    ref = review.source
    result = next(row for row in snapshot["results"] if row["id"] == str(ref.result_id))
    record = result["provenance"]
    asset = next(
        row for row in snapshot["assets"] if row["asset_id"] == result["source_id"]
    )
    if (
        asset["source_version_id"] != record["source_version_id"]
        or asset["checksum"] != ref.source_checksum
    ):
        raise ValueError("Current DEM differs from the publication's source version")
    return result, asset


def plan_dataset_export(width, height, *, size, stride, ratios=(70, 15, 15)):
    """Apply the same spatial and output limits before and during export."""
    plan = plan_chips(width, height, size=size, stride=stride, ratios=ratios)
    if len(plan) * size**2 > _MAX_OUTPUT_PIXELS:
        raise ValueError("Dataset export exceeds the bounded output size")
    return plan


def _overlaps(a, b):
    return a[0] <= b[2] and b[0] < a[2] and a[1] <= b[3] and b[1] < a[3]


def _snapshot_labels(review, segments, inverse, chips):
    history = {}
    geometry_versions = {}
    for decision in review.decisions:
        history[decision.candidate_id] = decision
        if decision.geometry is not None:
            geometry_versions[decision.revision] = decision.geometry

    territories = defaultdict(list)
    for chip in chips:
        territories[chip.split].append(chip)
    extents = {
        split: (
            min(chip.column for chip in windows),
            min(chip.row for chip in windows),
            max(chip.column + chip.size for chip in windows),
            max(chip.row + chip.size for chip in windows),
        )
        for split, windows in territories.items()
    }
    groups = defaultdict(list)
    skipped = []
    for fid, decision in history.items():
        if decision.status not in _VALUE or decision.needs_field_check:
            continue
        points = geometry_versions.get(decision.geometry_version, segments[fid - 1][0])
        columns, rows = zip(*(inverse @ point for point in points), strict=True)
        bounds = min(columns), min(rows), max(columns), max(rows)
        splits = [split for split, area in extents.items() if _overlaps(area, bounds)]
        if len(splits) != 1:
            skipped.append(fid)
            continue
        groups[splits[0]].append(
            (
                bounds,
                {"type": "LineString", "coordinates": points},
                {
                    "annotation_id": str(review.annotation_id(fid)),
                    "candidate_id": fid,
                    "revision": decision.revision,
                    "geometry_version": decision.geometry_version,
                    "status": decision.status.value,
                    "feature_type": decision.feature_type,
                    "mask_value": _VALUE[decision.status],
                },
            )
        )
    return groups, sorted(skipped)


def _write_chip(dataset, band, chip, labels, output):
    import numpy as np
    import rasterio
    from rasterio.features import rasterize
    from rasterio.windows import Window

    window = Window(chip.column, chip.row, chip.size, chip.size)
    transform = dataset.window_transform(window)
    data = read_dem_samples(dataset, band, window)
    mask = ~np.ma.getmaskarray(data) & np.isfinite(data.data)
    hits = np.zeros(data.shape, dtype="uint8")
    painted = []
    bounds = chip.column, chip.row, chip.column + chip.size, chip.row + chip.size
    for extent, geometry, evidence in labels:
        if _overlaps(bounds, extent):
            pixels = (
                rasterize(
                    [geometry],
                    out_shape=data.shape,
                    transform=transform,
                    all_touched=True,
                )
                != 0
            ) & mask
            if pixels.any():
                hits[pixels] |= evidence["mask_value"]
                painted.append(evidence)
    hits[hits == 3] = 0  # Contradictory labels are unknown.
    hits[~mask] = 255
    options = dict(
        driver="GTiff",
        width=chip.size,
        height=chip.size,
        count=1,
        crs=dataset.crs,
        transform=transform,
        compress="deflate",
    )
    with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True):
        with rasterio.open(
            output / "chip.tif", "w", dtype=data.dtype, **options
        ) as dst:
            dst.write(data.data, 1)
            dst.write_mask(mask)
            dst.scales = (dataset.scales[band - 1],)
            dst.offsets = (dataset.offsets[band - 1],)
            if dataset.units[band - 1]:
                dst.set_band_unit(1, dataset.units[band - 1])
        with rasterio.open(
            output / "mask.tif", "w", dtype="uint8", nodata=255, **options
        ) as dst:
            dst.write(hits, 1)
    metres = dataset.crs.linear_units_factor[1]
    resolution = [
        hypot(transform.a, transform.d) * metres,
        hypot(transform.b, transform.e) * metres,
    ]
    return {
        "window": [chip.column, chip.row, chip.size, chip.size],
        "transform": tuple(transform)[:6],
        "resolution_m": resolution,
        "size_m": [value * chip.size for value in resolution],
        "annotations": painted,
    }


def export_dataset(
    project,
    review_path,
    destination,
    *,
    catalog_revision=None,
    size=256,
    stride=128,
    ratios=(70, 15, 15),
    cancelled=lambda: False,
    progress=lambda _: None,
    on_commit_started=lambda: None,
):
    """Write a new GeoTIFF chip/mask archive. Cancellation leaves no published output."""
    from rasterio.crs import CRS

    check_cancelled(cancelled)
    if catalog_revision is None:
        review = import_review_snapshot(project, Path(review_path))
        review_digest = "sha256:" + sha256(encode_review_snapshot(review)).hexdigest()
    else:
        if review_path is not None:
            raise ValueError("Select either a detached snapshot or a catalog revision")
        from .artifact_catalog import select_review_revision

        review, review_digest = select_review_revision(project, *catalog_revision)
    result, asset = dataset_source(project, review)
    record = result["provenance"]
    ref = review.source
    vector_path = internal(project.root, result["path"])
    if digest_file(vector_path, cancelled) != ref.result_checksum:
        raise ValueError("Candidate layer changed before dataset export")
    crs, segments = read_candidate_lines(vector_path)
    if (
        crs != ref.projected_crs
        or digest_file(vector_path, cancelled) != ref.result_checksum
    ):
        raise ValueError("Candidate layer changed during dataset export")
    source_path = project._asset_path(asset)
    info = source_path.stat()
    if not S_ISREG(info.st_mode) or info.st_size > _MAX_SOURCE_BYTES:
        raise ValueError("Dataset export requires an available DEM of at most 1 GiB")
    destination = Path(destination)
    band = record["band"]
    manifest = {
        "schema_version": 1,
        "profile": "bounded-spatial-reviewed-chips",
        "project_id": str(ref.project_id),
        "result_id": str(ref.result_id),
        "result_checksum": ref.result_checksum,
        "source_asset_id": result["source_id"],
        "source_version_id": record["source_version_id"],
        "source_checksum": ref.source_checksum,
        "crs": crs,
        "band": band,
        "annotation_set_id": str(review.id),
        "annotation_set_revision": len(review.decisions),
        "annotation_schema_version": review.format_version,
        "annotation_snapshot_checksum": review_digest,
        "reviewer_id": str(review.reviewer_id),
        "size": size,
        "stride": stride,
        "territory_ratios": ratios,
        "mask_classes": {
            "0": "unlabelled_or_conflicting",
            "1": "accepted",
            "2": "explicitly_rejected",
            "255": "invalid",
        },
        "annotations": {},
        "samples": [],
    }
    with TemporaryDirectory(dir=destination.parent) as temp:
        folder = Path(temp)
        dem = folder / "source.tif"
        require_self_contained(source_path)
        with source_path.open("rb") as source, dem.open("xb") as target:
            opened = os.fstat(source.fileno())
            if not S_ISREG(opened.st_mode) or opened.st_size > _MAX_SOURCE_BYTES:
                raise ValueError(
                    "Dataset export requires an available DEM of at most 1 GiB"
                )
            copy_stream(source, target, cancelled, max_bytes=_MAX_SOURCE_BYTES)
        require_self_contained(source_path)
        if digest_file(dem, cancelled) != ref.source_checksum:
            raise ValueError("DEM differs from the publication's source version")
        staged = folder / "dataset.zip"
        with open_tiff(dem) as dataset, ZipFile(staged, "x", ZIP_STORED) as archive:
            if dataset.crs != CRS.from_wkt(crs) or not 1 <= band <= dataset.count:
                raise ValueError(
                    "DEM CRS or band differs from the candidate publication"
                )
            plan = plan_dataset_export(
                dataset.width, dataset.height, size=size, stride=stride, ratios=ratios
            )
            groups, skipped = _snapshot_labels(
                review, segments, ~dataset.transform, plan
            )
            checks = sum(len(groups[chip.split]) for chip in plan)
            if checks > _MAX_LABEL_CHECKS or checks * size**2 > _MAX_LABEL_PIXELS:
                raise ValueError("Dataset export exceeds the bounded label workload")
            manifest["excluded_candidate_ids"] = skipped
            painted = 0
            for index, chip in enumerate(plan):
                check_cancelled(cancelled)
                sample = _write_chip(dataset, band, chip, groups[chip.split], folder)
                evidence = sample.pop("annotations")
                painted += len(evidence)
                sample["annotation_ids"] = [item["annotation_id"] for item in evidence]
                for item in evidence:
                    manifest["annotations"][item["annotation_id"]] = item
                if painted > _MAX_MANIFEST_ANNOTATIONS:
                    raise ValueError("Dataset export exceeds the bounded manifest size")
                name = f"{chip.split}/{chip.row}-{chip.column}"
                sample.update(split=chip.split, path=name)
                sample["checksums"] = {}
                for filename in ("chip.tif", "mask.tif"):
                    artifact = folder / filename
                    sample["checksums"][filename] = digest_file(artifact, cancelled)
                    archive.write(artifact, f"{name}/{filename}")
                manifest["samples"].append(sample)
                notify(progress, (index + 1) / (len(plan) + 1))
            raw = encode(manifest)
            if len(raw) > 32 * 1024**2:
                raise ValueError("Dataset export exceeds the bounded manifest size")
            archive.writestr("manifest.json", raw)
        check_cancelled(cancelled)
        on_commit_started()
        os.link(staged, destination)
        notify(progress, 1.0)
