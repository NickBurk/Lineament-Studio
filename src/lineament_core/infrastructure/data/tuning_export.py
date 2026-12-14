"""Publish an offline tuning comparison for a verified project DEM."""

import os
from datetime import UTC, datetime
from pathlib import Path
from stat import S_ISREG
from tempfile import TemporaryDirectory

from lineament_core.science.tuning import tuning_preview

from ..execution import check_cancelled, copy_stream, digest_file, notify
from ..gis.raster import require_self_contained
from .manifest import encode

_MAX_SOURCE_BYTES = 1024**3
MAX_PREVIEW_BYTES = 8 * 1024**2


def export_tuning_preview(
    project,
    source_id,
    destination,
    *,
    actor_id,
    job_id,
    band=1,
    cancelled=lambda: False,
    progress=lambda _: None,
    on_commit_started=lambda: None,
):
    check_cancelled(cancelled)
    snapshot = project.snapshot()
    asset = next(
        (row for row in snapshot["assets"] if row["asset_id"] == source_id), None
    )
    if asset is None:
        raise ValueError("Select an existing projected DEM")
    source = project._asset_path(asset)
    info = source.stat()
    if not S_ISREG(info.st_mode) or info.st_size > _MAX_SOURCE_BYTES:
        raise ValueError("Tuning preview requires a regular DEM no larger than 1 GiB")
    destination = Path(destination)
    with TemporaryDirectory(dir=destination.parent) as temp:
        folder = Path(temp)
        copied = folder / "source.tif"
        require_self_contained(source)
        with source.open("rb") as stream, copied.open("xb") as target:
            info = os.fstat(stream.fileno())
            if not S_ISREG(info.st_mode) or info.st_size > _MAX_SOURCE_BYTES:
                raise ValueError("Tuning DEM changed or exceeds the supported size")
            copy_stream(stream, target, cancelled, max_bytes=_MAX_SOURCE_BYTES)
        require_self_contained(source)
        digest = digest_file(copied, cancelled)
        if digest != asset["checksum"]:
            raise ValueError("Tuning DEM differs from the declared source version")
        report = tuning_preview(
            copied, band=band, cancelled=cancelled, progress=progress
        )
        report.update(
            project_id=snapshot["project_id"],
            source_asset_id=source_id,
            source_version_id=asset["source_version_id"],
            source_checksum=digest,
            actor_id=actor_id,
            job_id=job_id,
            approval=None,
            created_at=datetime.now(UTC).isoformat(),
        )
        raw = encode(report)
        if len(raw) > MAX_PREVIEW_BYTES:
            raise ValueError("Tuning preview exceeds the display budget")
        staged = folder / "tuning.json"
        with staged.open("xb") as output:
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        check_cancelled(cancelled)
        on_commit_started()
        os.link(staged, destination)
        notify(progress, 1)
