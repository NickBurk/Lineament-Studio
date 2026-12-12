"""Measure the 20k projected DET-001 fixture through the frozen Windows Worker."""

import ctypes
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import closing
from pathlib import Path
from uuid import UUID, uuid4

import numpy as np
import rasterio
from affine import Affine

from lineament_core.application import Job
from lineament_core.domain import ProjectRef, SourceAssetRef
from lineament_core.infrastructure.data.exchange_jobs import GLOBAL_DETECTION_EXPORT
from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.gis.raster import windows
from lineament_core.infrastructure.gis.vector import read_candidate_lines
from lineament_core.lifecycle import JobLifecycle, JobState
from lineament_core.wire import encode_command


def worker_peak(process):
    from ctypes import wintypes

    class MemoryCounters(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD),
            ("faults", wintypes.DWORD),
            *(
                (key, ctypes.c_size_t)
                for key in (
                    "peak",
                    "current",
                    "paged_peak",
                    "paged",
                    "nonpaged_peak",
                    "nonpaged",
                    "pagefile",
                    "pagefile_peak",
                )
            ),
        ]

    query = ctypes.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    query.argtypes = (wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD)
    query.restype = wintypes.BOOL
    counters = MemoryCounters(size=ctypes.sizeof(MemoryCounters))
    if not query(int(process._handle), ctypes.byref(counters), counters.size):
        raise ctypes.WinError(ctypes.get_last_error())
    return counters.peak


def fixture(work):
    size = 20000
    source = work / "высота.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=size,
        height=size,
        count=1,
        dtype="int16",
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
        nodata=-9999,
        tiled=True,
        blockxsize=256,
        blockysize=256,
        compress="deflate",
    ) as dataset:
        for window in windows(size, size, 512):
            rows, cols = (np.arange(s.start, s.stop) for s in window.toslices())
            height = np.where(cols >= 10_000, 500, 100)
            values = np.broadcast_to(height, (len(rows), len(cols))).astype("int16")
            values[np.ix_(abs(rows - 10_000) < 70, abs(cols - 10_000) < 61)] = -9999
            dataset.write(values, 1, window=window)
    return source


def main():
    executable = Path(sys.argv[1]).absolute()
    with tempfile.TemporaryDirectory(prefix="det001-20k-") as directory:
        work = Path(directory)
        source = fixture(work)
        root = work / "проект"
        with closing(Project.create(root)) as project:
            asset = project.add_dem(source, "copy")
            snapshot = project.snapshot()
        job = Job(
            uuid4(),
            ProjectRef(UUID(snapshot["project_id"])),
            GLOBAL_DETECTION_EXPORT.algorithm,
            {"source": SourceAssetRef(UUID(asset))},
            {
                "tile": 512,
                "canny": {"sigma": 1, "low": 20, "high": 84},
                "hough": {
                    "angle_count": 180,
                    "rho_step": 1.0,
                    "min_votes": 8000,
                    "max_peaks": 32,
                    "max_votes": 200_000_000,
                    "max_support_work": 200_000_000,
                    "max_segments": 64,
                    "max_step_m": 7.0,
                    "min_length_m": 2000.0,
                    "duplicate_tolerance_m": 3.0,
                },
            },
            "standard",
        )
        output = work / "линии.gpkg"
        env = os.environ.copy()
        for key in ("PYTHONPATH", "PYTHONHOME", "GDAL_DATA", "PROJ_LIB", "PROJ_DATA"):
            env.pop(key, None)
        env.update(
            PATH=str(executable.parent),
            QT_QPA_PLATFORM="offscreen",
            TEMP=directory,
            TMP=directory,
        )
        started = time.perf_counter()
        stop = threading.Event()
        peak_scratch = 0

        def sample_scratch():
            nonlocal peak_scratch
            while not stop.is_set():
                total = 0
                for folder in work.iterdir():
                    if folder == root or not folder.is_dir():
                        continue
                    for path in folder.rglob("*"):
                        try:
                            if path.is_file():
                                total += path.stat().st_size
                        except FileNotFoundError:
                            pass
                peak_scratch = max(peak_scratch, total)
                stop.wait(0.1)

        monitor = threading.Thread(target=sample_scratch, daemon=True)
        monitor.start()
        try:
            with subprocess.Popen(
                [
                    str(executable),
                    "--worker",
                    str(root),
                    "--exchange-target",
                    str(output),
                ],
                cwd=work,
                env=env,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            ) as process:
                try:
                    stdout, stderr = process.communicate(
                        encode_command(job), timeout=600
                    )
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.communicate()
                    raise
                assert process.returncode == 0, stderr.decode(errors="replace")
                peak = worker_peak(process)
                state = JobLifecycle(job)
                for frame in stdout.splitlines(keepends=True):
                    state.accept_frame(frame)
                assert state.finish(process.returncode) is JobState.COMPLETED
        finally:
            stop.set()
            monitor.join()
        seconds = time.perf_counter() - started
        crs, segments = read_candidate_lines(output)
        assert rasterio.crs.CRS.from_wkt(crs).to_epsg() == 32633
        assert sorted(line[1] for line in segments) == [19850.0, 19852.0]
        with closing(Project.open(root)) as project:
            assert project.snapshot() == snapshot
        print(
            json.dumps(
                {
                    "cells": 400_000_000,
                    "seconds": seconds,
                    "worker_peak_working_set_bytes": peak,
                    "sampled_scratch_bytes": peak_scratch,
                    "geometry_count": len(segments),
                    "projection": "EPSG:32633",
                },
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
