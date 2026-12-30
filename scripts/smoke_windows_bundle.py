"""Exercise a copied Windows Onedir app without Python or QGIS on its PATH."""

import argparse
import json
import os
import platform
import subprocess
from uuid import uuid4
from zipfile import ZipFile
from pathlib import Path
from contextlib import closing
from uuid import UUID

import numpy as np
import rasterio
from rasterio.transform import Affine

from lineament_core.application import Job
from lineament_core.domain import ProjectRef, SourceAssetRef
from lineament_core.infrastructure.data.exchange_jobs import (
    CLASSICAL_MODELS,
    GLOBAL_DETECTION_EXPORT,
    GLOBAL_DETECTION_RESULT,
    GUARDED_DETECTION_EXPORT,
    OSM_PBF,
)
from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.gis.osm_context import read_osm_lines
from lineament_core.infrastructure.gis.vector import read_candidate_lines
from lineament_core.lifecycle import JobLifecycle, JobState
from lineament_core.science.detection import MASKED_DESCRIPTOR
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


def _smoke_guarded_detection(bundled, directory):
    directory.mkdir()
    source = directory / "маска.tif"
    image = np.zeros((96, 64), dtype=np.int16)
    image[:, 32:] = 100
    image[43:53, 24:40] = -9999
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=64,
        height=96,
        count=1,
        dtype=image.dtype,
        nodata=-9999,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as dataset:
        dataset.write(image, 1)
    root = directory / "проект"
    with closing(Project.create(root)) as project:
        asset = project.add_dem(source, "copy")
        before = project.snapshot()
    ref = ProjectRef(UUID(before["project_id"]))
    inputs = {"source": SourceAssetRef(UUID(asset))}
    bounded = dict(
        window=[0, 0, 64, 96],
        canny=dict(sigma=1, low=20, high=80),
        hough=dict(rho=1.0, theta=np.pi / 180, votes=10, min_length=16, max_gap=1),
    )
    global_options = dict(
        tile=9,
        canny=bounded["canny"],
        hough=dict(
            angle_count=12,
            rho_step=1.0,
            min_votes=20,
            max_peaks=8,
            max_votes=150_000,
            max_support_work=100_000,
            max_segments=64,
            max_step_m=7,
            min_length_m=20,
            duplicate_tolerance_m=2,
        ),
    )

    def run_detection(descriptor, options, output=None):
        job = Job(uuid4(), ref, descriptor.algorithm, inputs, options, "standard")
        extra = () if output is None else ("--exchange-target", output)
        worker = bundled("--worker", root, *extra, request=encode_command(job))
        assert worker.returncode == 0, worker.stderr.decode(
            errors="replace"
        ) + worker.stdout.decode(errors="replace")
        lifecycle = JobLifecycle(job)
        for frame in worker.stdout.splitlines(keepends=True):
            lifecycle.accept_frame(frame)
        assert lifecycle.finish(worker.returncode) is JobState.COMPLETED
        assert lifecycle.result.artifacts[0].kind in descriptor.output_kinds

    geojson, gpkg = directory / "отдельно.geojson", directory / "вся-цмр.gpkg"
    for descriptor, options, output in (
        (GUARDED_DETECTION_EXPORT, bounded, geojson),
        (GLOBAL_DETECTION_EXPORT, global_options, gpkg),
        (MASKED_DESCRIPTOR, bounded, None),
    ):
        if output is None:
            with closing(Project.open(root)) as project:
                assert project.snapshot() == before
                project.migrate(confirmed=True)
        run_detection(descriptor, options, output)
    detached = json.loads(geojson.read_bytes())
    assert len(detached["features"]) == 2
    assert detached["lineament_detection"]["source"]["asset_id"] == asset
    crs, segments = read_candidate_lines(gpkg)
    assert rasterio.crs.CRS.from_wkt(crs).to_epsg() == 32633 and len(segments) == 2
    with closing(Project.open(root)) as project:
        after = project.snapshot()
    assert after["format_version"] == "2.1" and after["schema_version"] == "4"
    (persisted,) = after["results"]
    assert persisted["provenance"]["algorithm_version"] == "1.4.0"
    assert (
        persisted["provenance"]["parameters"]["mask"]["valid_sample_count"]
        == 64 * 96 - 160
    )
    assert read_candidate_lines(root / persisted["path"])[1] == segments
    with closing(Project.open(root)) as project:
        project.migrate(confirmed=True)
    run_detection(GLOBAL_DETECTION_RESULT, global_options)
    with closing(Project.open(root)) as project:
        latest = project.snapshot()
    assert latest["format_version"] == "2.2" and latest["schema_version"] == "5"
    by_version = {r["provenance"]["algorithm_version"]: r for r in latest["results"]}
    assert by_version["1.4.0"] == persisted
    assert read_candidate_lines(root / by_version["1.5.0"]["path"])[1] == segments
    return {
        "guarded_detached": "passed",
        "global_detached": "passed",
        "guarded_reopen": "passed",
        "global_catalog_reopen": "passed",
    }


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
    assert evidence["driver_policy"] == "passed"
    assert evidence["review_dataset"] == "passed"
    assert evidence["pdf_report"] == "passed"
    assert evidence["batch_results"] == 2
    assert evidence["comparison_results"] == 2
    assert evidence["ensemble_support_statistics"] == "passed"
    assert evidence["python"] == platform.python_version()

    # Independently inspect the bundled app's persisted output from the runner.
    reopened = Project.open(root)
    snapshot = reopened.snapshot()
    results = snapshot["results"]
    assert len(results) == 10
    assert sum(r["provenance"]["algorithm"] == "canny_hough" for r in results) == 3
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
    detection = _smoke_guarded_detection(bundled, work / "детекция")
    print(
        json.dumps(
            {
                "bundle": str(exe),
                "worker": "passed",
                "desktop": evidence,
                "models": models,
                "detection": detection,
            }
        )
    )


if __name__ == "__main__":
    main()
