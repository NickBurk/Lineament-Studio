"""Versioned launcher for isolated QGIS Processing jobs."""

import argparse
import json
import logging
import math
import os
import struct
import sys
from pathlib import Path
from stat import S_ISREG
from tempfile import TemporaryDirectory
from uuid import UUID

from .application import Job
from .domain import AlgorithmRef, ProjectRef, SourceAssetRef
from .infrastructure.data.exchange_jobs import STANDARD_ENSEMBLE
from .infrastructure.data.manifest import external
from .infrastructure.data.project import Project
from .infrastructure.execution import copy_stream, digest_file
from .infrastructure.gis.raster import open_tiff, require_self_contained
from .infrastructure.gis.vector import read_candidate_lines, write_candidate_lines
from .lifecycle import ExitCode
from .science.detection import DESCRIPTOR, MASKED_DESCRIPTOR
from .science.ensemble import MAX_SEGMENTS
from .science.ensemble_standard import ensemble_plan
from .science.hillshade import VERSION as HILLSHADE_VERSION
from .science.slope import UNITS
from .wire import encode_command
from .worker import serve


_MAX_SOURCE_BYTES = 256 * 1024**2
_MODE_SUFFIX = {
    "SINGLE": ".gpkg",
    "GUARDED": ".gpkg",
    "ENSEMBLE": ".gpkg",
    "HILLSHADE": ".tif",
}


class _InitialJobInput:
    """Supply the validated Job first and pass subsequent Cancel frames to Core."""

    def __init__(self, stream, job):
        self._stream = stream
        self._initial = encode_command(job)

    def readline(self, limit):
        if self._initial is None:
            return self._stream.readline(limit)
        frame, self._initial = self._initial, None
        return frame[:limit]

    def fileno(self):
        return self._stream.fileno()


def _single(dem, destination, job_id, source, target):
    return _processing("SINGLE", dem, destination, job_id, source, target)


def _job_parameters(mode, metadata, distance_m):
    if mode == "HILLSHADE":
        unit = metadata["vertical_unit"]
        vertical = UNITS.get(unit.strip().lower()) if unit else None
        if vertical is None:
            raise ValueError("Hillshade requires declared vertical units")
        return AlgorithmRef("hillshade", HILLSHADE_VERSION), {
            "azimuth": 315,
            "altitude": 45,
            "z_factor": 1,
            "vertical_metres_per_unit": vertical,
        }
    if mode == "ENSEMBLE":
        if not math.isfinite(distance_m) or distance_m <= 0:
            raise ValueError("Ensemble matching distance must be finite and positive")
        return STANDARD_ENSEMBLE.algorithm, {"distance_m": distance_m}
    guarded = mode == "GUARDED"
    descriptor = MASKED_DESCRIPTOR if guarded else DESCRIPTOR
    return descriptor.algorithm, {
        "window": [0, 0, metadata["width"], metadata["height"]],
        "canny": {
            "sigma": 1,
            "low": 20 if guarded else 25,
            "high": 60 if guarded else 75,
        },
        "hough": {
            "rho": 1,
            "theta": math.pi / 180,
            "votes": 20,
            "min_length": 20,
            "max_gap": 2,
        },
        "percentile": not guarded,
    }


def _write_ensemble_geopackage(report, destination, source_crs):
    import numpy as np
    from pyogrio.raw import write
    from rasterio.crs import CRS

    document = json.loads(report.read_bytes())
    metadata = document["lineament_ensemble"]
    if (
        metadata["mode"] != "standard-24"
        or metadata["eligible_runs"] != 24
        or CRS.from_wkt(metadata["source_crs"]) != CRS.from_wkt(source_crs)
        or len(document["features"]) > MAX_SEGMENTS
    ):
        raise ValueError("Unexpected Ensemble Worker report")
    geometry = []
    counts = (
        "run_support",
        "run_count",
        "family_support",
        "family_count",
        "scale_support",
        "scale_count",
        "ambiguous_count",
    )
    fields = dict.fromkeys(counts, "int32")
    fields.update(
        stability="float64",
        detector_agreement="float64",
        scale_persistence="float64",
        members_json="object",
    )
    values = {key: [] for key in fields}
    for feature in document["features"]:
        properties = feature["properties"]
        start, end = properties["projected_representative"]
        if start == end or not all(map(math.isfinite, (*start, *end))):
            raise ValueError("Invalid projected Ensemble representative")
        geometry.append(struct.pack("<BII4d", 1, 2, 2, *start, *end))
        for key in values:
            values[key].append(
                json.dumps(properties["members"], separators=(",", ":"))
                if key == "members_json"
                else properties[key]
            )
    columns = [np.asarray(values[key], dtype=dtype) for key, dtype in fields.items()]
    write(
        destination,
        np.asarray(geometry, dtype="object"),
        columns,
        list(fields),
        layer="ensemble_candidates",
        driver="GPKG",
        geometry_type="LineString",
        crs=source_crs,
        dataset_metadata={
            "LINEAMENT_ENSEMBLE": json.dumps(
                metadata, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            )
        },
    )


def _processing(mode, dem, destination, job_id, source, target, *, distance_m=0):
    suffix = _MODE_SUFFIX[mode]

    if not dem.is_file() or dem.suffix.lower() not in (".tif", ".tiff"):
        raise ValueError("Select a local GeoTIFF DEM")
    if (
        destination.suffix.lower() != suffix
        or destination.exists()
        or destination.is_symlink()
    ):
        raise ValueError(f"Select a new {suffix} output")
    initial = dem.stat()
    if not S_ISREG(initial.st_mode) or initial.st_size > _MAX_SOURCE_BYTES:
        raise ValueError("QGIS Processing supports regular GeoTIFF files up to 256 MiB")
    with TemporaryDirectory(prefix="lineament-qgis-") as temp:
        fixed_dem = Path(temp) / "source.tif"
        require_self_contained(dem)
        with dem.open("rb") as stream, fixed_dem.open("xb") as target_file:
            opened = os.fstat(stream.fileno())
            if not S_ISREG(opened.st_mode) or opened.st_size > _MAX_SOURCE_BYTES:
                raise ValueError(
                    "QGIS Processing supports regular GeoTIFF files up to 256 MiB"
                )
            copy_stream(stream, target_file, lambda: False, max_bytes=_MAX_SOURCE_BYTES)
        require_self_contained(dem)
        with open_tiff(fixed_dem) as dataset:
            if (
                dataset.width * dataset.height > 1_000_000
                or not dataset.crs
                or not dataset.crs.is_projected
            ):
                raise ValueError(
                    "QGIS Processing requires a projected DEM of at most one million cells"
                )
            if mode == "ENSEMBLE":
                ensemble_plan(dataset.width, dataset.height, opened.st_size)
        root = Path(temp) / "scratch.lspx-project"
        project = Project.create(root)
        try:
            asset_id = project.add_dem(fixed_dem, "reference")
            if mode == "GUARDED":
                # This project belongs to this explicitly selected Processing job.
                project.migrate(confirmed=True)
            snapshot = project.snapshot()
            metadata = snapshot["assets"][0]["metadata"]
            algorithm, parameters = _job_parameters(mode, metadata, distance_m)
            job = Job(
                job_id,
                ProjectRef(UUID(snapshot["project_id"])),
                algorithm,
                {"source": SourceAssetRef(UUID(asset_id))},
                parameters,
                "standard",
            )
            report = Path(temp) / "ensemble.geojson"
            result = serve(
                root,
                _InitialJobInput(source, job),
                target,
                exchange_target=report if mode == "ENSEMBLE" else None,
            )
            if result is not ExitCode.COMPLETED:
                return result
            with TemporaryDirectory(dir=destination.parent) as staged:
                candidate = Path(staged) / f"candidate{suffix}"
                if mode == "ENSEMBLE":
                    _write_ensemble_geopackage(report, candidate, metadata["crs"])
                    with candidate.open("rb+") as output_file:
                        os.fsync(output_file.fileno())
                else:
                    (output,) = (
                        row
                        for row in project.snapshot()["results"]
                        if row["job_id"] == str(job_id)
                    )
                    artifact = root / output["path"]
                    if artifact.suffix != suffix:
                        raise ValueError(
                            "Processing Worker did not produce the requested format"
                        )
                    if mode == "GUARDED":
                        crs, segments = read_candidate_lines(artifact)
                        provenance = dict(output["provenance"])
                        provenance["project_artifact_checksum"] = provenance.pop(
                            "output_checksum"
                        )
                        write_candidate_lines(
                            candidate,
                            crs,
                            segments,
                            dataset_metadata={
                                "LINEAMENT_DETECTION": json.dumps(
                                    provenance,
                                    ensure_ascii=False,
                                    allow_nan=False,
                                    separators=(",", ":"),
                                )
                            },
                        )
                        with candidate.open("rb+") as output_file:
                            os.fsync(output_file.fileno())
                    else:
                        with (
                            artifact.open("rb") as stream,
                            candidate.open("xb") as write,
                        ):
                            copy_stream(stream, write, lambda: False)
                            write.flush()
                            os.fsync(write.fileno())
                        if digest_file(candidate, lambda: False) != output["checksum"]:
                            raise ValueError(
                                "Processing output differs from Worker publication"
                            )
                os.link(candidate, destination)
        finally:
            project.close()
    return ExitCode.COMPLETED


def main(argv=None):
    parser = argparse.ArgumentParser(prog="lineament-studio --qgis-process")
    parser.add_argument("--version", choices=("1",), required=True)
    parser.add_argument("--job-id", type=UUID, required=True)
    parser.add_argument("--mode", choices=tuple(_MODE_SUFFIX), required=True)
    parser.add_argument("--distance-m", type=float, default=0)
    parser.add_argument("--dem", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        dem, output = external(str(args.dem)), external(str(args.output))
        if args.mode == "SINGLE":
            return _single(
                dem, output, args.job_id, sys.stdin.buffer.raw, sys.stdout.buffer
            )
        return _processing(
            args.mode,
            dem,
            output,
            args.job_id,
            sys.stdin.buffer.raw,
            sys.stdout.buffer,
            distance_m=args.distance_m,
        )
    except (ValueError, OSError):
        logging.getLogger(__name__).exception("QGIS Processing launcher failed")
        return ExitCode.FAILED


if __name__ == "__main__":
    raise SystemExit(main())
