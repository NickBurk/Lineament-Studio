"""Run the installed qgis_process with a fresh profile and isolated Core runtime."""

import argparse
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.transform import Affine

from lineament_core.infrastructure.gis.vector import read_candidate_lines


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--qgis-process", default=shutil.which("qgis_process"))
    parser.add_argument("--runtime", type=Path)
    args = parser.parse_args()
    if not args.qgis_process:
        parser.error("Provide the native qgis_process executable")
    checkout = Path(__file__).resolve().parents[1]
    with TemporaryDirectory(prefix="lineament-clean-qgis-") as temp:
        scratch = Path(temp)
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
            QGIS_PLUGINPATH=str(checkout / "integrations" / "qgis"),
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
            return result.stdout.decode("utf-8")

        process("plugins", "enable", "lineament_studio")
        assert "Candidate GeoPackage" in process("help", "lineamentstudio:lineaments")
        source = scratch / "terrain.tif"
        output = scratch / "candidates.gpkg"
        values = np.zeros((80, 64), dtype="int16")
        values[:, 32:] = 200
        with rasterio.open(
            source,
            "w",
            driver="GTiff",
            width=64,
            height=80,
            count=1,
            dtype="int16",
            crs="EPSG:32633",
            transform=Affine(2, 0, 500000, 0, -2, 5500000),
        ) as layer:
            layer.write(values, 1)
            layer.set_band_unit(1, "m")
        print(
            process(
                "--json",
                "run",
                "lineamentstudio:lineaments",
                "--",
                f"DEM={source}",
                f"RUNTIME={runtime.absolute()}",
                f"OUTPUT={output}",
                "MODE=0",
            )
        )
        crs, segments = read_candidate_lines(output)
        assert CRS.from_wkt(crs).to_epsg() == 32633
        assert segments and all(row[1] > 0 for row in segments)


if __name__ == "__main__":
    main()
