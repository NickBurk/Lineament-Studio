"""Run the installed qgis_process with a fresh profile and isolated Core runtime."""

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np
import rasterio
from pyogrio import read_info
from rasterio.crs import CRS
from rasterio.transform import Affine

from lineament_core.infrastructure.gis.vector import read_candidate_lines

from package_qgis_plugin import PLUGIN_FILES, PLUGIN_ROOT, package_plugin


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--qgis-process", default=shutil.which("qgis_process"))
    parser.add_argument("--runtime", type=Path)
    parser.add_argument("--plugin-zip", type=Path)
    parser.add_argument("--qgis-python", type=Path)
    parser.add_argument("--qgis-prefix", type=Path)
    args = parser.parse_args()
    if not args.qgis_process:
        parser.error("Provide the native qgis_process executable")
    if bool(args.qgis_python) != bool(args.qgis_prefix):
        parser.error("Provide --qgis-python and --qgis-prefix together")
    checkout = Path(__file__).resolve().parents[1]
    with TemporaryDirectory(prefix="lineament-clean-qgis-") as temp:
        scratch = Path(temp)
        package = args.plugin_zip or scratch / "lineament_studio.zip"
        package_plugin(package)
        plugins = scratch / "plugins"
        with ZipFile(package) as archive:
            assert set(archive.namelist()) == {
                f"{PLUGIN_ROOT.name}/{name}" for name in PLUGIN_FILES
            }
            archive.extractall(plugins)
        runtime = args.runtime
        if runtime is None:
            if os.name == "nt":
                parser.error("Provide --runtime with the Windows standalone executable")
            runtime = scratch / "runtime.exe"
            runtime.write_text(
                "#!/bin/sh\nexport PYTHONPATH="
                + shlex.quote(str(checkout / "src"))
                + "\nexec "
                + shlex.quote(sys.executable)
                + ' -m lineament_desktop "$@"\n',
                encoding="utf-8",
            )
            runtime.chmod(0o755)
        env = os.environ.copy()
        env.update(
            QT_QPA_PLATFORM="offscreen",
            QGIS_PLUGINPATH=str(plugins),
            QGIS_CUSTOM_CONFIG_PATH=str(scratch / "profile"),
            XDG_DATA_HOME=str(scratch / "data"),
            XDG_CONFIG_HOME=str(scratch / "config"),
            XDG_CACHE_HOME=str(scratch / "cache"),
        )

        def process(*arguments):
            result = subprocess.run(
                [args.qgis_process, *map(str, arguments)],
                env=env,
                capture_output=True,
                timeout=60,
                check=False,
            )
            if result.returncode:
                raise RuntimeError(result.stderr.decode(errors="replace")[-4096:])
            return result.stdout.decode("utf-8", errors="replace")

        process("plugins", "enable", "lineament_studio")
        assert "Candidate GeoPackage" in process("help", "lineamentstudio:lineaments")
        source = scratch / "terrain.tif"
        output = scratch / "candidates.gpkg"
        values = np.zeros((128, 128), dtype="int16")
        values[:, 64:] = 200
        with rasterio.open(
            source,
            "w",
            driver="GTiff",
            width=128,
            height=128,
            count=1,
            dtype="int16",
            crs="EPSG:32633",
            transform=Affine(2, 0, 500000, 0, -2, 5500000),
        ) as layer:
            layer.write(values, 1)
            layer.set_band_unit(1, "m")

        def run(algorithm, output, *parameters):
            process(
                "--json",
                "run",
                f"lineamentstudio:{algorithm}",
                "--",
                f"DEM={source}",
                f"RUNTIME={runtime.absolute()}",
                f"OUTPUT={output}",
                "MODE=0",
                *parameters,
            )

        run("lineaments", output)
        crs, segments = read_candidate_lines(output)
        assert CRS.from_wkt(crs).to_epsg() == 32633
        assert segments and all(row[1] > 0 for row in segments)

        hillshade = scratch / "hillshade.tif"
        assert "Hillshade GeoTIFF" in process("help", "lineamentstudio:hillshade")
        run("hillshade", hillshade)
        with rasterio.open(hillshade) as layer:
            assert layer.crs.to_epsg() == 32633
            assert layer.dtypes == ("float32",) and layer.nodata == -1
            shaded = layer.read(1, masked=True)
            assert shaded.mask[0].all() and not shaded.mask[40, 16]
            assert 0 <= shaded.min() <= shaded.max() <= 1

        ensemble = scratch / "ensemble.gpkg"
        assert "Ensemble GeoPackage" in process("help", "lineamentstudio:ensemble")
        run("ensemble", ensemble, "DISTANCE_M=8")
        info = read_info(ensemble)
        assert info["layer_name"] == "ensemble_candidates"
        assert CRS.from_string(info["crs"]).to_epsg() == 32633
        metadata = json.loads(info["dataset_metadata"]["LINEAMENT_ENSEMBLE"])
        assert metadata["eligible_runs"] == 24
        assert info["features"] > 0
        print("QGIS Processing SINGLE, Hillshade and Ensemble passed.")

        if args.qgis_python:
            with subprocess.Popen(
                [
                    str(args.qgis_python),
                    str(checkout / "scripts" / "smoke_qgis_model_batch.py"),
                    "--prefix",
                    str(args.qgis_prefix),
                    "--dem",
                    str(source),
                    "--runtime",
                    str(runtime.absolute()),
                    "--scratch",
                    str(scratch),
                ],
                env=env,
            ) as native:
                try:
                    code = native.wait(timeout=90)
                except subprocess.TimeoutExpired:
                    if os.name == "nt":
                        subprocess.run(
                            ["taskkill", "/PID", str(native.pid), "/T", "/F"],
                            check=False,
                            timeout=10,
                        )
                    if native.poll() is None:
                        native.kill()
                    raise
                if code:
                    raise subprocess.CalledProcessError(code, native.args)


if __name__ == "__main__":
    main()
