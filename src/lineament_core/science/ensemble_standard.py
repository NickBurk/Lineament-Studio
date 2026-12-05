"""Execute the bounded 8-azimuth, 3-scale Ensemble over one verified DEM."""

import math
import os
from pathlib import Path
from stat import S_ISREG
from tempfile import TemporaryDirectory
from time import monotonic

from lineament_core.infrastructure.data.manifest import encode
from lineament_core.infrastructure.execution import (
    check_cancelled,
    copy_stream,
    digest_file,
    notify,
)
from lineament_core.infrastructure.gis.raster import (
    open_tiff,
    read_dem_samples,
    require_self_contained,
)

from .ensemble import MAX_SEGMENTS, Run, ensemble_features, match_runs
from .multiscale import aggregate_dem, scale_grid
from .postprocess import Line
from .slope import UNITS
from .support_evidence import directional_groups

VERSION = "1.0.0"
FACTORS = (1, 2, 4)
_MAX_SOURCE_BYTES = 1024**3


def ensemble_plan(width, height, source_bytes=None):
    """Describe the agreed common source and search footprints before execution."""
    if any(type(value) is not int or value < 96 for value in (width, height)):
        raise ValueError(
            "Standard Ensemble requires at least 96 aligned cells per side"
        )
    cols, rows = (min(value, 512) // 4 * 4 for value in (width, height))
    if source_bytes is not None and (
        type(source_bytes) is not int or not 0 <= source_bytes <= _MAX_SOURCE_BYTES
    ):
        raise ValueError("Standard Ensemble supports source files up to 1 GiB")
    disk = (
        source_bytes if source_bytes is not None else _MAX_SOURCE_BYTES
    ) + 32 * 1024**2
    return {
        "configuration_count": 24,
        "azimuth_count": 8,
        "factors": FACTORS,
        "footprint_source_pixels": [0, 0, cols, rows],
        "searched_source_pixels": [4, 4, cols - 8, rows - 8],
        "estimate": {
            "time_seconds": None,
            "memory_bytes": 256 * 1024**2,
            "temporary_disk_bytes": disk,
            "scope": "bounded-workspace-budget",
        },
    }


def _assemble(source, working, *, band, distance_m, cancelled, progress):
    from affine import Affine
    from rasterio.windows import Window

    if type(distance_m) not in (int, float) or not 0 < distance_m < math.inf:
        raise ValueError(
            "Standard Ensemble requires a positive matching tolerance in metres"
        )
    elapsed = monotonic()
    with open_tiff(source) as dataset:
        if not dataset.crs or not dataset.crs.is_projected:
            raise ValueError("Standard Ensemble requires a projected DEM")
        if type(band) is not int or not 1 <= band <= dataset.count:
            raise ValueError("Standard Ensemble source band does not exist")
        plan = ensemble_plan(dataset.width, dataset.height, source.stat().st_size)
        _, _, cols, rows = plan["footprint_source_pixels"]
        crs, affine = dataset.crs, dataset.transform
        widths = {
            factor: scale_grid(dataset.width, dataset.height, affine, factor)
            for factor in FACTORS
        }
        unit = dataset.units[band - 1]
        vertical = UNITS.get(unit.strip().lower()) if unit else None
        if vertical is None:
            raise ValueError("Standard Ensemble requires a supported vertical unit")
    horizontal = crs.linear_units_factor[1]
    all_runs, scale_evidence = [], []
    total = 0
    for factor_index, factor in enumerate(FACTORS):
        check_cancelled(cancelled)
        path = working / f"factor-{factor}.tif"
        region = Window(0, 0, cols // factor, rows // factor)
        aggregate_dem(
            source, path, factor=factor, region=region, band=band, cancelled=cancelled
        )
        with open_tiff(path) as dataset:
            if dataset.crs != crs:
                raise ValueError("Standard Ensemble aggregate CRS changed")
            samples = read_dem_samples(dataset, 1, region)
            transform = dataset.transform
            if samples.mask.any() or not all(
                math.isfinite(value) for value in (samples.min(), samples.max())
            ):
                raise ValueError(
                    "Standard Ensemble requires an entirely observed DEM footprint"
                )
        evidence = {
            "scale_factor": factor,
            "scale_grid": widths[factor],
            "aggregation_transform": tuple(transform)[:6],
            "searched_transform": tuple(
                transform @ Affine.translation(4 // factor, 4 // factor)
            )[:6],
        }
        groups = directional_groups(
            samples,
            transform,
            horizontal,
            vertical,
            evidence,
            cancelled,
            extra_inset=4 // factor - 1,
        )
        for direction_index, (azimuth, lines) in enumerate(groups, 1):
            total += len(lines)
            if total > MAX_SEGMENTS:
                raise ValueError(
                    "Standard Ensemble exceeds the matching candidate budget"
                )
            run_id = f"hillshade-azimuth-{azimuth}-scale-{factor}"
            candidates = tuple(
                Line(str(index), line) for index, line in enumerate(lines, 1)
            )
            all_runs.append(Run(run_id, "canny", str(factor), "completed", candidates))
            evidence["directions"][-1]["run_id"] = run_id
            notify(progress, (factor_index * 8 + direction_index) / 26)
        scale_evidence.append(evidence)
        path.unlink()
    matches = match_runs(
        all_runs, metres_per_unit=horizontal, distance_m=distance_m, cancelled=cancelled
    )
    return {
        "type": "FeatureCollection",
        "features": ensemble_features(matches, crs, include_projected=True),
        "lineament_ensemble": {
            **plan,
            "version": VERSION,
            "mode": "standard-24",
            "source_crs": crs.to_wkt(),
            "band": band,
            "source_transform": tuple(affine)[:6],
            "horizontal_metres_per_unit": horizontal,
            "vertical_metres_per_unit": vertical,
            "vertical_unit": unit,
            "distance_m": distance_m,
            "angular_tolerance_deg": 15,
            "minimum_overlap": 0.5,
            "eligible_runs": len(all_runs),
            "eligible_scales": 3,
            "eligible_families": 1,
            "scales": scale_evidence,
            "observed_seconds": monotonic() - elapsed,
        },
    }


def export_standard_ensemble(
    project,
    source_id,
    destination,
    *,
    distance_m,
    band=1,
    cancelled=lambda: False,
    progress=lambda _: None,
    on_commit_started=lambda: None,
):
    check_cancelled(cancelled)
    snapshot = project.snapshot()
    asset = next(
        (item for item in snapshot["assets"] if item["asset_id"] == source_id), None
    )
    if asset is None:
        raise ValueError("Select an existing projected DEM for Standard Ensemble")
    source = project._asset_path(asset)
    info = source.stat()
    if not S_ISREG(info.st_mode) or info.st_size > _MAX_SOURCE_BYTES:
        raise ValueError("Standard Ensemble supports regular source files up to 1 GiB")
    destination = Path(destination)
    with TemporaryDirectory(dir=destination.parent) as temp:
        folder = Path(temp)
        copied = folder / "source.tif"
        require_self_contained(source)
        with source.open("rb") as stream, copied.open("xb") as target:
            opened = os.fstat(stream.fileno())
            if not S_ISREG(opened.st_mode) or opened.st_size > _MAX_SOURCE_BYTES:
                raise ValueError(
                    "Standard Ensemble source changed or exceeds the size limit"
                )
            copy_stream(stream, target, cancelled, max_bytes=_MAX_SOURCE_BYTES)
        require_self_contained(source)
        if digest_file(copied, cancelled) != asset["checksum"]:
            raise ValueError(
                "Standard Ensemble source differs from the declared version"
            )
        report = _assemble(
            copied,
            folder,
            band=band,
            distance_m=distance_m,
            cancelled=cancelled,
            progress=progress,
        )
        report["lineament_ensemble"].update(
            project_id=snapshot["project_id"],
            source_asset_id=source_id,
            source_version_id=asset["source_version_id"],
            source_checksum=asset["checksum"],
        )
        staged = folder / "ensemble.geojson"
        staged.write_bytes(encode(report))
        check_cancelled(cancelled)
        on_commit_started()
        os.link(staged, destination)
        notify(progress, 1)
