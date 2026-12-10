"""Exercise a copied Windows Onedir app without Python or QGIS on its PATH."""

import argparse
import json
import os
import platform
import subprocess
from uuid import uuid4
from zipfile import ZipFile
from pathlib import Path
from uuid import UUID

import numpy as np
import rasterio
from rasterio.transform import Affine

from lineament_core.application import Job
from lineament_core.domain import ProjectRef
from lineament_core.infrastructure.data.exchange_jobs import CLASSICAL_MODELS, OSM_PBF
from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.gis.osm_context import read_osm_lines
from lineament_core.lifecycle import JobLifecycle, JobState
from lineament_core.wire import decode_version_offer, encode_command

from qa_training_project import training_project


def _smoke_models(bundled, directory):
    directory.mkdir()
    outcomes = {}
    with training_project(directory) as (project, source, result, _, review, dataset):
        for algorithm, (descriptor, method) in CLASSICAL_MODELS.items():
            output = directory / f"{algorithm}.zip"
            job = Job(
                uuid4(),
                ProjectRef(source.project_id),
                descriptor.algorithm,
                {},
                {},
                "standard",
            )
            worker = bundled(
                "--worker",
                project.root,
                "--exchange-target",
                output,
                "--review-snapshot",
                review,
                "--dataset-archive",
                dataset,
                request=encode_command(job),
            )
            assert worker.returncode == 0, worker.stderr.decode(
                errors="replace"
            ) + worker.stdout.decode(errors="replace")
            lifecycle = JobLifecycle(job)
            for frame in worker.stdout.splitlines(keepends=True):
                lifecycle.accept_frame(frame)
            assert lifecycle.finish(worker.returncode) is JobState.COMPLETED
            assert lifecycle.result.artifacts[0].kind in descriptor.output_kinds
            with ZipFile(output) as archive:
                metadata = json.loads(archive.read("metadata.json"))
                assert metadata["source_result_id"] == result
                assert set(metadata["metrics"]) == {"train", "validation", "test"}
                if method is not None:
                    assert json.loads(archive.read("model.json"))["method"] == method
                outcomes[algorithm] = metadata["runtime"]
    return outcomes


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

    def bundled(*arguments, request=None):
        return subprocess.run(
            [str(exe), *map(str, arguments)],
            cwd=work,
            env=env,
            capture_output=True,
            input=request,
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
    assert evidence["batch_results"] == 2
    assert evidence["python"] == platform.python_version()

    # Independently inspect the bundled app's persisted output from the runner.
    reopened = Project.open(root)
    snapshot = reopened.snapshot()
    results = snapshot["results"]
    assert len(results) == 8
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
    pbf = (
        Path(__file__).resolve().parents[1]
        / "tests"
        / "fixtures"
        / "osm-context.osm.pbf"
    )
    overlay = work / "контекст.geojson"
    job = Job(
        uuid4(),
        ProjectRef(UUID(snapshot["project_id"])),
        OSM_PBF.algorithm,
        {},
        {
            "source_label": "Synthetic smoke fixture",
            "acquisition_date": "2026-01-02",
            "categories": ["roads", "buildings"],
        },
        "standard",
    )
    run = bundled(
        "--worker",
        root,
        "--exchange-target",
        overlay,
        "--osm-source",
        pbf,
        request=encode_command(job),
    )
    assert run.returncode == 0, run.stderr.decode(errors="replace") + run.stdout.decode(
        errors="replace"
    )
    state = JobLifecycle(job)
    for frame in run.stdout.splitlines(keepends=True):
        state.accept_frame(frame)
    assert state.finish(run.returncode) is JobState.COMPLETED
    assert len(read_osm_lines(overlay)) == 4
    evidence["osm_pbf"] = "passed"
    models = _smoke_models(bundled, work / "модели")
    print(
        json.dumps(
            {
                "bundle": str(exe),
                "worker": "passed",
                "desktop": evidence,
                "models": models,
            }
        )
    )


if __name__ == "__main__":
    main()
