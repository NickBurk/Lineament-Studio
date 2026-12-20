"""The bundled acceptance path must exercise the actual Qt controller."""

import json
import os
import platform
import sqlite3
import subprocess
import sys
from contextlib import closing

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
    assert evidence["driver_policy"] == "passed"
    assert evidence["pdf_report"] == "passed"
    assert evidence["batch_results"] == 2
    assert evidence["gpkg_features"] > 0
    uri = (tmp_path / "вся-цмр.gpkg").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        assert db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert db.execute("SELECT srs_id FROM gpkg_geometry_columns").fetchall() == [
            (32633,)
        ]
    assert evidence["python"] == platform.python_version()


def test_driver_policy_keeps_existing_exclusions(monkeypatch):
    from lineament_desktop.__main__ import _restrict_gdal_drivers

    for original, retained in (
        ("PNG JPEG", ["PNG", "JPEG"]),
        ("ESRI Shapefile,PNG", ["ESRI Shapefile", "PNG"]),
    ):
        monkeypatch.setenv("GDAL_SKIP", original)
        _restrict_gdal_drivers()
        _restrict_gdal_drivers()
        assert os.environ["GDAL_SKIP"].split(",") == [
            *retained,
            "netCDF",
            "HDF4",
            "HDF4Image",
        ]
