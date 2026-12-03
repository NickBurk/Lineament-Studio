"""Versioned launcher for an isolated SINGLE QGIS Processing job."""

import argparse
import logging
import math
import os
import sys
from pathlib import Path
from stat import S_ISREG
from tempfile import TemporaryDirectory
from uuid import UUID

from .application import Job
from .domain import ProjectRef, SourceAssetRef
from .infrastructure.data.manifest import external
from .infrastructure.data.project import Project
from .infrastructure.execution import copy_stream, digest_file
from .infrastructure.gis.raster import open_tiff, require_self_contained
from .lifecycle import ExitCode
from .science.detection import DESCRIPTOR
from .wire import encode_command
from .worker import serve


_MAX_SOURCE_BYTES = 256 * 1024**2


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
    if not dem.is_file() or dem.suffix.lower() not in (".tif", ".tiff"):
        raise ValueError("Select a local GeoTIFF DEM")
    if (
        destination.suffix.lower() != ".gpkg"
        or destination.exists()
        or destination.is_symlink()
    ):
        raise ValueError("Select a new GeoPackage output")
    initial = dem.stat()
    if not S_ISREG(initial.st_mode) or initial.st_size > _MAX_SOURCE_BYTES:
        raise ValueError(
            "SINGLE Processing supports regular GeoTIFF files up to 256 MiB"
        )
    with TemporaryDirectory(prefix="lineament-qgis-") as temp:
        fixed_dem = Path(temp) / "source.tif"
        require_self_contained(dem)
        with dem.open("rb") as stream, fixed_dem.open("xb") as target_file:
            opened = os.fstat(stream.fileno())
            if not S_ISREG(opened.st_mode) or opened.st_size > _MAX_SOURCE_BYTES:
                raise ValueError(
                    "SINGLE Processing supports regular GeoTIFF files up to 256 MiB"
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
                    "SINGLE Processing requires a projected DEM of at most one million cells"
                )
        root = Path(temp) / "scratch.lspx-project"
        project = Project.create(root)
        try:
            asset_id = project.add_dem(fixed_dem, "reference")
            snapshot = project.snapshot()
            item = snapshot["assets"][0]
            job = Job(
                job_id,
                ProjectRef(UUID(snapshot["project_id"])),
                DESCRIPTOR.algorithm,
                {"source": SourceAssetRef(UUID(asset_id))},
                {
                    "window": [
                        0,
                        0,
                        item["metadata"]["width"],
                        item["metadata"]["height"],
                    ],
                    "canny": {"sigma": 1, "low": 25, "high": 75},
                    "hough": {
                        "rho": 1,
                        "theta": math.pi / 180,
                        "votes": 20,
                        "min_length": 20,
                        "max_gap": 2,
                    },
                    "percentile": True,
                },
                "standard",
            )
            result = serve(root, _InitialJobInput(source, job), target)
            if result is not ExitCode.COMPLETED:
                return result
            (output,) = (
                row
                for row in project.snapshot()["results"]
                if row["job_id"] == str(job_id)
            )
            artifact = root / output["path"]
            if artifact.suffix != ".gpkg":
                raise ValueError("Processing Worker did not produce a vector result")
            with TemporaryDirectory(dir=destination.parent) as staged:
                candidate = Path(staged) / "candidate.gpkg"
                with artifact.open("rb") as stream, candidate.open("xb") as write:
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
    parser.add_argument("--mode", choices=("SINGLE",), required=True)
    parser.add_argument("--dem", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        dem, output = external(str(args.dem)), external(str(args.output))
        return _single(
            dem, output, args.job_id, sys.stdin.buffer.raw, sys.stdout.buffer
        )
    except (ValueError, OSError):
        logging.getLogger(__name__).exception("QGIS Processing launcher failed")
        return ExitCode.FAILED


if __name__ == "__main__":
    raise SystemExit(main())
