"""Verify a Dataset Builder archive before deriving geometric training rows."""

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile
from stat import S_ISREG
import json
import os

from lineament_core.science.classical_ensembles import train_ensemble
from lineament_core.science.classical_forest import Example, train_forest
from lineament_core.science.dataset_chips import plan_chips

from ..execution import check_cancelled, copy_stream, digest_file, notify
from ..gis.vector import read_candidate_lines
from .dataset_export import _snapshot_labels
from .manifest import encode, internal
from .model_archive import MAX_MODEL_BYTES as _MAX_MODEL_BYTES, validate_model_archive
from .review_snapshot import encode_review_snapshot, import_review_snapshot

MAX_ARCHIVE_BYTES = 256 * 1024**2
_MAX_MANIFEST_BYTES = 32 * 1024**2
_MAX_MEMBER_BYTES = 16 * 1024**2
_MAX_EXAMINED_PIXELS = 256_000_000


@dataclass(frozen=True, slots=True)
class _Label:
    evidence: dict
    geometry: tuple


def _member(archive, name, maximum):
    info = archive.getinfo(name)
    if info.file_size > maximum or info.flag_bits & 1:
        raise ValueError("Malformed dataset member size or encryption")
    with archive.open(info) as stream:
        raw = stream.read(maximum + 1)
    if len(raw) != info.file_size:
        raise ValueError("Dataset member size mismatch")
    return raw


def _surviving_labels(raw_mask, *, transform, crs, size, labels, cancelled):
    import numpy as np
    import rasterio
    from rasterio.features import rasterize
    from rasterio.io import MemoryFile

    with (
        rasterio.Env(GDAL_PAM_ENABLED="NO", PROJ_NETWORK="OFF"),
        MemoryFile(raw_mask) as buffer,
    ):
        with buffer.open() as mask:
            if (
                mask.driver != "GTiff"
                or mask.crs != crs
                or mask.transform != transform
                or (mask.width, mask.height, mask.count) != (size, size, 1)
                or mask.dtypes != ("uint8",)
                or mask.nodata != 255
            ):
                raise ValueError("Dataset mask grid, CRS or type mismatch")
            values = mask.read(1)
    if not np.isin(values, [0, 1, 2, 255]).all():
        raise ValueError("Unexpected dataset mask value")
    for item in labels:
        check_cancelled(cancelled)
        pixels = rasterize(
            [{"type": "LineString", "coordinates": item.geometry}],
            out_shape=(size, size),
            transform=transform,
            all_touched=True,
        )
        expected = item.evidence["mask_value"]
        if ((pixels != 0) & (values == expected)).any():
            yield item.evidence["annotation_id"]


def _dataset_rows(archive, project, review, snapshot_checksum, cancelled, progress):
    from affine import Affine
    from rasterio.crs import CRS

    raw = _member(archive, "manifest.json", _MAX_MANIFEST_BYTES)
    manifest = json.loads(raw.decode("utf-8"))
    if (
        encode(manifest) != raw
        or type(manifest["schema_version"]) is not int
        or manifest["schema_version"] != 1
    ):
        raise ValueError("Dataset manifest is not canonical schema 1")
    binding = review.source
    project_record = project.snapshot()
    result = next(
        row for row in project_record["results"] if row["id"] == str(binding.result_id)
    )
    provenance = result["provenance"]
    asset_id = result["source_id"]
    source_grid = provenance["source"]
    required = {
        "profile": "bounded-spatial-reviewed-chips",
        "project_id": str(binding.project_id),
        "result_id": str(binding.result_id),
        "result_checksum": binding.result_checksum,
        "source_asset_id": asset_id,
        "source_version_id": provenance["source_version_id"],
        "source_checksum": binding.source_checksum,
        "crs": binding.projected_crs,
        "band": provenance["band"],
        "annotation_set_id": str(review.id),
        "annotation_set_revision": len(review.decisions),
        "reviewer_id": str(review.reviewer_id),
        "annotation_snapshot_checksum": snapshot_checksum,
    }
    if any(manifest.get(key) != value for key, value in required.items()):
        raise ValueError(
            "Dataset does not match the project's exact annotation snapshot"
        )
    path = internal(project.root, result["path"])
    if digest_file(path, cancelled) != binding.result_checksum:
        raise ValueError("Candidate artifact changed before training")
    crs_wkt, segments = read_candidate_lines(path)
    if (
        crs_wkt != binding.projected_crs
        or digest_file(path, cancelled) != binding.result_checksum
    ):
        raise ValueError("Candidate artifact changed during training read")
    size = manifest["size"]
    plan = plan_chips(
        source_grid["width"],
        source_grid["height"],
        size=size,
        stride=manifest["stride"],
        ratios=tuple(manifest["territory_ratios"]),
    )
    transform = Affine(*source_grid["transform"])
    crs = CRS.from_wkt(crs_wkt)
    metres = crs.linear_units_factor[1]
    groups, excluded = _snapshot_labels(review, segments, ~transform, plan)
    labels = {
        row["annotation_id"]: _Label(row, geometry["coordinates"])
        for entries in groups.values()
        for _, geometry, row in entries
    }
    territory = {
        row["annotation_id"]: split
        for split, entries in groups.items()
        for _, _, row in entries
    }
    references = manifest["annotations"]
    if (
        manifest.get("excluded_candidate_ids") != excluded
        or type(references) is not dict
        or any(
            key not in labels or value != labels[key].evidence
            for key, value in references.items()
        )
    ):
        raise ValueError(
            "Dataset references an unknown, inconsistent or cross-territory expert label"
        )
    declared, survived, checked_names = {}, {}, {"manifest.json"}
    used = set()
    work = 0
    for index, (chip, sample) in enumerate(zip(plan, manifest["samples"], strict=True)):
        check_cancelled(cancelled)
        name = f"{chip.split}/{chip.row}-{chip.column}"
        affine = transform @ Affine.translation(chip.column, chip.row)
        if (
            sample["split"] != chip.split
            or sample["path"] != name
            or sample["window"] != [chip.column, chip.row, size, size]
            or sample["transform"] != list(affine)[:6]
        ):
            raise ValueError("Dataset chip does not match its planned territory")
        ids = sample["annotation_ids"]
        if type(ids) is not list or any(
            type(key) is not str or key not in references for key in ids
        ):
            raise ValueError("Dataset sample references an unknown expert label")
        if len(set(ids)) != len(ids):
            raise ValueError("Dataset sample repeats an annotation")
        for key in ids:
            if (
                territory[key] != chip.split
                or declared.setdefault(key, chip.split) != chip.split
            ):
                raise ValueError("Dataset annotation leaks across split territories")
            used.add(key)
        work += len(ids) * size**2
        if work > _MAX_EXAMINED_PIXELS:
            raise ValueError("Dataset mask verification workload exceeded")
        raw_mask = None
        for filename in ("chip.tif", "mask.tif"):
            member_path = f"{name}/{filename}"
            raw_file = _member(archive, member_path, _MAX_MEMBER_BYTES)
            if (
                sample["checksums"][filename]
                != "sha256:" + sha256(raw_file).hexdigest()
            ):
                raise ValueError("Dataset chip checksum mismatch")
            checked_names.add(member_path)
            if filename == "mask.tif":
                raw_mask = raw_file
        if ids:
            for key in _surviving_labels(
                raw_mask,
                transform=affine,
                crs=crs,
                size=size,
                labels=[labels[key] for key in ids],
                cancelled=cancelled,
            ):
                survived[key] = chip.split
        notify(progress, 0.6 * (index + 1) / len(plan))
    if used != references.keys() or set(archive.namelist()) != checked_names:
        raise ValueError("Dataset has unreferenced annotations or archive members")
    rows = tuple(
        Example(
            key,
            labels[key].geometry,
            split,
            1 if labels[key].evidence["mask_value"] == 1 else 0,
        )
        for key, split in sorted(survived.items())
    )
    return rows, metres, plan


def _validated_dataset_copy(
    project,
    dataset_path,
    copied,
    review,
    checksum,
    cancelled,
    progress,
    *,
    expected=None,
):
    dataset_path = Path(dataset_path)
    if not S_ISREG(dataset_path.stat().st_mode):
        raise ValueError("Training dataset must be a regular file")
    with dataset_path.open("rb") as source, copied.open("xb") as target:
        info = os.fstat(source.fileno())
        if not S_ISREG(info.st_mode) or info.st_size > MAX_ARCHIVE_BYTES:
            raise ValueError("Training dataset exceeds the 256 MiB archive profile")
        copy_stream(source, target, cancelled, max_bytes=MAX_ARCHIVE_BYTES)
    dataset_checksum = digest_file(copied, cancelled)
    if expected is not None and dataset_checksum != expected:
        raise ValueError("Training dataset differs from the model provenance")
    with ZipFile(copied) as archive:
        names = archive.namelist()
        infos = archive.infolist()
        if len(names) > 20_001 or len(names) != len(set(names)):
            raise ValueError("Too many or duplicate dataset archive members")
        if sum(item.file_size for item in infos) > MAX_ARCHIVE_BYTES or any(
            item.compress_type != ZIP_STORED or item.file_size != item.compress_size
            for item in infos
        ):
            raise ValueError(
                "Training input requires a bounded uncompressed Dataset Builder ZIP"
            )
        try:
            rows, metres, plan = _dataset_rows(
                archive,
                project,
                review,
                checksum,
                cancelled,
                progress,
            )
        except (
            TypeError,
            KeyError,
            AttributeError,
            RecursionError,
            StopIteration,
        ) as error:
            raise ValueError("Malformed physical dataset archive") from error
    return rows, metres, plan, dataset_checksum


def validate_registered_dataset(
    project, dataset_path, review, review_checksum, dataset_checksum, cancelled
):
    """Verify the exact physical Dataset Builder archive bound to a model."""
    with TemporaryDirectory(prefix="lineament-model-dataset-") as temp:
        _validated_dataset_copy(
            project,
            dataset_path,
            Path(temp) / "dataset.zip",
            review,
            review_checksum,
            cancelled,
            lambda fraction: None,
            expected=dataset_checksum,
        )


def export_trained_forest(
    project,
    dataset_path,
    review_path,
    destination,
    *,
    seed=1,
    method=None,
    cancelled=lambda: False,
    progress=lambda _: None,
    on_commit_started=lambda: None,
):
    """Validate training inputs and publish a new generated model archive."""
    check_cancelled(cancelled)
    review = import_review_snapshot(project, Path(review_path))
    checksum = "sha256:" + sha256(encode_review_snapshot(review)).hexdigest()
    destination = Path(destination)
    with TemporaryDirectory(dir=destination.parent) as temp:
        folder = Path(temp)
        rows, metres, plan, dataset_checksum = _validated_dataset_copy(
            project,
            dataset_path,
            folder / "dataset.zip",
            review,
            checksum,
            cancelled,
            progress,
        )
        model = folder / ("forest.yml" if method is None else "model.json")
        training = {"seed": seed, "cancelled": cancelled, "progress": progress}
        if method is None:
            report = train_forest(rows, metres, model, **training)
        else:
            report = train_ensemble(method, rows, metres, model, **training)
        if not 0 < model.stat().st_size <= _MAX_MODEL_BYTES:
            raise ValueError("Generated model exceeds the 16 MiB model profile")
        report.update(
            dataset_checksum=dataset_checksum,
            annotation_snapshot_checksum=checksum,
            annotation_set_id=str(review.id),
            annotation_set_revision=len(review.decisions),
            source_result_id=str(review.source.result_id),
            candidate_checksum=review.source.result_checksum,
            source_checksum=review.source.source_checksum,
            chip_count=len(plan),
            model_checksum=digest_file(model, cancelled),
        )
        staged = folder / "model.zip"
        with ZipFile(staged, "x", ZIP_DEFLATED) as archive:
            archive.write(model, model.name)
            archive.writestr("metadata.json", encode(report))
        validate_model_archive(staged, cancelled=cancelled)
        check_cancelled(cancelled)
        on_commit_started()
        os.link(staged, destination)
        notify(progress, 1)
