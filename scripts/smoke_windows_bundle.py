"""Exercise a copied Windows Onedir bundle without Python or QGIS on its PATH."""

import argparse
import json
import os
import subprocess
import time
from pathlib import Path
from uuid import UUID, uuid4

import numpy as np
import rasterio
from rasterio.transform import Affine

from lineament_core.application import Job
from lineament_core.domain import AlgorithmRef, ProjectRef, SourceAssetRef
from lineament_core.infrastructure.data.project import Project
from lineament_core.lifecycle import ExitCode, JobLifecycle, JobState
from lineament_core.science.hillshade import VERSION as HILLSHADE_VERSION
from lineament_core.science.slope import VERSION as SLOPE_VERSION
from lineament_core.wire import decode_version_offer, encode_command


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    exe = args.bundle.resolve()
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    for name in ("PYTHONPATH", "PYTHONHOME", "GDAL_DATA", "PROJ_LIB", "PROJ_DATA"):
        env.pop(name, None)
    windows = Path(env["SystemRoot"])
    env["PATH"] = os.pathsep.join(
        (str(exe.parent), str(windows / "System32"), str(windows))
    )

    def bundled(*arguments, input=None):
        return subprocess.run(
            [str(exe), *map(str, arguments)],
            cwd=work,
            env=env,
            input=input,
            capture_output=True,
            timeout=120,
            check=False,
        )

    hello = bundled("--worker", "--probe")
    assert hello.returncode == 0, hello.stderr.decode(errors="replace")
    assert decode_version_offer(hello.stdout) == ("1.0",)

    source = work / "высота.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=9,
        height=9,
        count=1,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
        dtype="float32",
    ) as dataset:
        dataset.write(np.tile(np.arange(9, dtype="float32"), (9, 1)), 1)
        dataset.set_band_unit(1, "m")
    root = work / "проект"
    project = Project.create(root)
    source_id = project.add_dem(source, "copy")
    project_id = project.snapshot()["project_id"]
    project.close()

    for algorithm, version, parameters in (
        (
            "hillshade",
            HILLSHADE_VERSION,
            {
                "azimuth": 315,
                "altitude": 45,
                "z_factor": 1,
                "vertical_metres_per_unit": 1,
                "tile": 3,
            },
        ),
        ("slope", SLOPE_VERSION, {"vertical_metres_per_unit": 1, "tile": 3}),
    ):
        job = Job(
            uuid4(),
            ProjectRef(UUID(project_id)),
            AlgorithmRef(algorithm, version),
            {"source": SourceAssetRef(UUID(source_id))},
            parameters,
            "standard",
        )
        run = bundled("--worker", root, input=encode_command(job))
        assert run.returncode == ExitCode.COMPLETED, run.stderr.decode(errors="replace")
        lifecycle = JobLifecycle(job)
        for frame in run.stdout.splitlines(keepends=True):
            lifecycle.accept_frame(frame)
        assert lifecycle.finish(run.returncode) is JobState.COMPLETED

    reopened = Project.open(root)
    results = reopened.snapshot()["results"]
    reopened.close()
    assert {item["provenance"]["algorithm"] for item in results} == {
        "hillshade",
        "slope",
    }
    for item in results:
        with rasterio.open(root / item["path"]) as raster:
            assert raster.crs.to_epsg() == 32633
            assert raster.read(1, masked=True).count() > 0

    gui = subprocess.Popen([str(exe), "--lang", "ru", str(root)], cwd=work, env=env)
    try:
        time.sleep(8)
        assert gui.poll() is None, "Desktop exited during startup"
    finally:
        gui.terminate()
        gui.wait(timeout=15)
    print(
        json.dumps(
            {
                "bundle": str(exe),
                "worker": "passed",
                "project_results": 2,
                "gui_alive_after_seconds": 8,
            }
        )
    )


if __name__ == "__main__":
    main()
