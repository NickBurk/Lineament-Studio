"""Exercise a copied Windows Onedir app without Python or QGIS on its PATH."""

import argparse
import json
import os
import subprocess
from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import Affine

from lineament_core.infrastructure.data.project import Project
from lineament_core.wire import decode_version_offer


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
    env["PATH"] = str(exe.parent)
    env["QT_QPA_PLATFORM"] = "offscreen"

    def bundled(*arguments):
        return subprocess.run(
            [str(exe), *map(str, arguments)],
            cwd=work,
            env=env,
            capture_output=True,
            timeout=180,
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

    root = work / "проект"
    smoke = bundled("--smoke-desktop", source, root)
    assert smoke.returncode == 0, smoke.stderr.decode(errors="replace")
    evidence = json.loads(smoke.stdout.decode().splitlines()[-1])
    assert evidence["results"] == 6 and evidence["preview"] == "passed"
    assert evidence["review_dataset"] == "passed"
    assert evidence["pdf_report"] == "passed"

    # Independently inspect the bundled app's persisted output from the runner.
    reopened = Project.open(root)
    results = reopened.snapshot()["results"]
    reopened.close()
    assert {item["provenance"]["algorithm"] for item in results} == {
        "hillshade",
        "canny_hough",
        "log_hough",
        "lsd",
        "edlines",
        "slope",
    }
    for item in results:
        if item["provenance"]["algorithm"] in {
            "canny_hough",
            "log_hough",
            "lsd",
            "edlines",
        }:
            assert item["provenance"]["output"]["feature_count"] == 1
            continue
        with rasterio.open(root / item["path"]) as raster:
            assert raster.crs.to_epsg() == 32633
            assert raster.read(1, masked=True).count() > 0
    print(json.dumps({"bundle": str(exe), "worker": "passed", "desktop": evidence}))


if __name__ == "__main__":
    main()
