"""The bundled acceptance path must exercise the actual Qt controller."""

import json
import platform
import subprocess
import sys

import numpy as np
import rasterio
from rasterio.transform import Affine


def test_smoke_desktop_creates_runs_and_reopens(tmp_path):
    source = tmp_path / "height.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=64,
        height=48,
        count=1,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
        dtype="float32",
    ) as dataset:
        values = np.zeros((48, 64), dtype="float32")
        values[:, 32:] = 200
        dataset.write(values, 1)
        dataset.set_band_unit(1, "m")
    root = tmp_path / "project"
    run = subprocess.run(
        [
            sys.executable,
            "-m",
            "lineament_desktop",
            "--smoke-desktop",
            str(source),
            str(root),
        ],
        capture_output=True,
        check=False,
        timeout=90,
    )
    assert run.returncode == 0, run.stderr.decode(errors="replace")
    evidence = json.loads(run.stdout.decode().splitlines()[-1])
    assert evidence["results"] == 6 and evidence["preview"] == "passed"
    assert evidence["pdf_report"] == "passed"
    assert evidence["batch_results"] == 2
    assert evidence["python"] == platform.python_version()
