import json
import math

import numpy as np
import pytest
import rasterio
from lineament_core.infrastructure.execution import Cancelled
from affine import Affine
from rasterio.windows import Window

from lineament_core.infrastructure.gis.vector import (
    read_candidate_lines,
    write_candidate_lines,
)
from lineament_core.science.detection import detect_dem_window, export_window_geojson


def test_projected_dem_window_step_and_nodata(tmp_path):
    path = tmp_path / "dem.tif"
    values = np.full((64, 72), 100, dtype="int16")
    values[:, 40:] = 200
    values[0, 0] = -9999
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=72,
        height=64,
        count=1,
        dtype="int16",
        nodata=-9999,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as dataset:
        dataset.write(values, 1)
        dataset.scales = (0.5,)
        dataset.offsets = (10,)
    options = dict(
        canny=dict(sigma=1, low=25, high=75),
        hough=dict(rho=1, theta=math.pi / 180, votes=20, min_length=40, max_gap=1),
        percentile=True,
    )
    progress = []
    with pytest.raises(Cancelled):
        detect_dem_window(
            path,
            Window(4, 4, 64, 48),
            **options,
            progress=progress.append,
            cancelled=lambda: bool(progress),
        )
    assert progress == [0.25]
    progress.clear()
    result = detect_dem_window(
        path, Window(4, 4, 64, 48), **options, progress=progress.append
    )
    assert progress == [0.25, 0.6, 1.0]
    assert (result.elevation_min, result.elevation_max) == (60, 110)
    assert result.thresholds.positive_gradient_count > 48
    (((start, end), length, bearing),) = result.segments
    assert start[0] == end[0] and start[0] in (500079, 500081)
    assert length >= 80 and bearing == 0
    package = tmp_path / "lines.gpkg"
    write_candidate_lines(package, result.crs_wkt, result.segments)
    stored_crs, stored_segments = read_candidate_lines(package)
    assert rasterio.crs.CRS.from_wkt(stored_crs).to_epsg() == 32633
    assert stored_segments == result.segments
    output = tmp_path / "lines.geojson"
    export_window_geojson(result, output)
    collection = json.loads(output.read_text(encoding="utf-8"))
    (feature,) = collection["features"]
    assert feature["geometry"]["type"] == "LineString"
    longitude, latitude = feature["geometry"]["coordinates"][0]
    assert 14 < longitude < 16 and 48 < latitude < 51
    assert feature["properties"]["length_m"] == length
    assert collection["lineament_detection"]["thresholds"]["high_percentile"] == 75
    assert collection["lineament_detection"]["window"] == [4, 4, 64, 48]
    assert collection["lineament_detection"]["canny"]["aperture"] == 3
    with pytest.raises(FileExistsError):
        export_window_geojson(result, output)
    with pytest.raises(ValueError, match="NoData"):
        detect_dem_window(path, Window(0, 0, 72, 64), **options)

    log = detect_dem_window(
        path,
        Window(4, 4, 64, 48),
        log={"sigma": 1.2, "threshold": 0.02},
        hough={**options["hough"], "min_length": 25},
    )
    (((first, last), metres, orientation),) = log.segments
    assert first[0] == last[0] and first[0] in (500079, 500081)
    assert metres >= 50 and orientation == 0
    log_export = tmp_path / "log-lines.geojson"
    export_window_geojson(log, log_export)
    evidence = json.loads(log_export.read_text(encoding="utf-8"))["lineament_detection"]
    assert evidence["detector"] == "log"
    assert evidence["threshold_mode"] == "response_difference"
    assert evidence["log"] == {"sigma": 1.2, "threshold": 0.02}

    lsd = detect_dem_window(path, Window(4, 4, 64, 48), lsd={"min_length": 25})
    (((first, last), metres, orientation),) = lsd.segments
    assert max(abs(first[0] - 500080), abs(last[0] - 500080)) <= 2
    assert metres >= 50 and min(orientation, 180 - orientation) <= 1
    lsd_export = tmp_path / "lsd-lines.geojson"
    export_window_geojson(lsd, lsd_export)
    evidence = json.loads(lsd_export.read_text(encoding="utf-8"))["lineament_detection"]
    assert evidence["detector"] == evidence["extractor"] == "lsd"
    assert evidence["lsd_method"]["score"] is None
    assert "hough" not in evidence


def test_detection_descriptor_validates_default_job():
    from uuid import uuid4

    from lineament_core.application import AlgorithmRegistry, Job
    from lineament_core.domain import ProjectRef, SourceAssetRef
    from lineament_core.science.detection import DESCRIPTOR

    registry = AlgorithmRegistry()
    registry.register(DESCRIPTOR)
    job = Job(
        uuid4(),
        ProjectRef(uuid4()),
        DESCRIPTOR.algorithm,
        {"source": SourceAssetRef(uuid4())},
        {"window": [4, 4, 64, 48], "canny": {}, "hough": {}},
        "standard",
    )
    parameters = registry.validate(job)
    assert parameters["window"] == (4, 4, 64, 48)
    assert parameters["band"] == 1 and parameters["percentile"] is False
    assert DESCRIPTOR.output_kinds == {"vector"}


def test_worker_publishes_and_reopens_vector(tmp_path):
    from copy import deepcopy
    from dataclasses import replace
    from io import BytesIO
    from uuid import UUID, uuid4

    from lineament_core.application import Job
    from lineament_core.lifecycle import ExitCode, JobLifecycle, JobState
    from lineament_core.domain import ProjectRef, SourceAssetRef
    from lineament_core.infrastructure.data.project import Project, ProjectError
    from lineament_core.infrastructure.data.provenance import validate_provenance
    from lineament_core.science.detection import DESCRIPTOR
    from lineament_core.wire import encode_command
    from lineament_core.worker import serve

    path = tmp_path / "source.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=64,
        height=48,
        count=1,
        dtype="uint8",
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as dataset:
        values = np.zeros((48, 64), dtype="uint8")
        values[:, 32:] = 200
        dataset.write(values, 1)
    root = tmp_path / "project"
    project = Project.create(root)
    source = project.add_dem(path, "copy")
    job = Job(
        uuid4(),
        ProjectRef(UUID(project.snapshot()["project_id"])),
        DESCRIPTOR.algorithm,
        {"source": SourceAssetRef(UUID(source))},
        {
            "window": [0, 0, 64, 48],
            "canny": {"sigma": 1, "low": 25, "high": 75},
            "percentile": True,
            "hough": {
                "rho": 1,
                "theta": math.pi / 180,
                "votes": 20,
                "min_length": 40,
                "max_gap": 1,
            },
        },
        "standard",
    )
    project.close()
    bad_job = replace(job, parameters={**job.parameters, "canny": {"sigma": 1}})
    rejected = BytesIO()
    assert (
        serve(root, BytesIO(encode_command(bad_job)), rejected)
        is ExitCode.INVALID_REQUEST
    )
    assert rejected.getvalue() == b""
    frames = BytesIO()
    status = serve(root, BytesIO(encode_command(job)), frames)
    assert status is ExitCode.COMPLETED
    lifecycle = JobLifecycle(job)
    for line in frames.getvalue().splitlines(keepends=True):
        lifecycle.accept_frame(line)
    assert lifecycle.finish(status) is JobState.COMPLETED
    (artifact,) = lifecycle.result.artifacts
    assert artifact.kind == "vector"
    (result,) = Project.open(root).snapshot()["results"]
    assert result["id"] == str(artifact.id)
    assert result["path"].endswith(".gpkg")
    _, segments = read_candidate_lines(root / result["path"])
    assert len(segments) == result["provenance"]["output"]["feature_count"] == 1

    for field, value in (("window", [0, 0, 65, 48]), ("hough", {}), ("thresholds", {})):
        tampered = deepcopy(result["provenance"])
        tampered["parameters"][field] = value
        with pytest.raises(ProjectError, match="Invalid result provenance"):
            validate_provenance(
                tampered, source_id=source, output_checksum=result["checksum"]
            )

    for field, value in (
        ("band_scale", "tampered"),
        ("format", "PNG"),
        ("transform", []),
        ("bands", 0),
    ):
        tampered = deepcopy(result["provenance"])
        tampered["source"][field] = value
        with pytest.raises(ProjectError, match="Invalid result provenance"):
            validate_provenance(
                tampered, source_id=source, output_checksum=result["checksum"]
            )
    for field, value in (("positive_gradient_count", 0), ("low_threshold", 0)):
        tampered = deepcopy(result["provenance"])
        tampered["parameters"]["thresholds"][field] = value
        with pytest.raises(ProjectError, match="Invalid result provenance"):
            validate_provenance(
                tampered, source_id=source, output_checksum=result["checksum"]
            )

    def interrupt(point):
        if point == "prepared_committed":
            raise RuntimeError(point)

    interrupted = Project.open(root, checkpoint=interrupt)
    parameters = dict(job.parameters)
    with pytest.raises(RuntimeError, match="prepared_committed"):
        interrupted.register_result(
            source_id=source, job_id=str(uuid4()), detection=parameters
        )
    interrupted.close()
    recovered = Project.open(root)
    first = recovered.snapshot()["results"]
    assert len(first) == 2
    assert recovered.snapshot()["results"] == first
    for row in first:
        assert read_candidate_lines(root / row["path"])[1] == segments
    recovered.close()

    from lineament_core.domain import AlgorithmRef

    metric_parameters = {
        **job.parameters,
        "hough": {**job.parameters["hough"], "min_length_m": 1000},
    }
    for invalid in (
        replace(job, parameters=metric_parameters),
        replace(job, algorithm=AlgorithmRef("canny_hough", "1.1.0")),
    ):
        output = BytesIO()
        assert (
            serve(root, BytesIO(encode_command(invalid)), output)
            is ExitCode.INVALID_REQUEST
        )
        assert not output.getvalue()
    metric_job = replace(
        job,
        id=uuid4(),
        parameters=metric_parameters,
        algorithm=AlgorithmRef("canny_hough", "1.1.0"),
    )
    assert (
        serve(root, BytesIO(encode_command(metric_job)), BytesIO())
        is ExitCode.COMPLETED
    )
    project = Project.open(root)
    results = {item["id"]: item for item in project.snapshot()["results"]}
    assert results[result["id"]]["provenance"] == result["provenance"]
    (metric,) = (
        item["provenance"]
        for item in results.values()
        if item["job_id"] == str(metric_job.id)
    )
    assert metric["algorithm_version"] == "1.1.0"
    assert metric["parameters"]["hough"]["min_length_m"] == 1000
    assert metric["output"]["feature_count"] == 0
    tampered = deepcopy(metric)
    del tampered["parameters"]["hough"]["min_length_m"]
    with pytest.raises(ProjectError, match="Invalid result provenance"):
        validate_provenance(
            tampered, source_id=source, output_checksum=metric["output_checksum"]
        )
    project.close()

    from lineament_core.science.detection import export_project_detection

    options = {
        **job.parameters,
        "postprocess": {
            "minimum_length_m": 20,
            "duplicate_tolerance_m": 0.15,
            "merge_gap_m": 0.2,
            "perpendicular_tolerance_m": 0.1,
            "axial_tolerance_deg": 8,
        },
    }
    post_job = replace(
        job,
        id=uuid4(),
        parameters=options,
        algorithm=AlgorithmRef("canny_hough", "1.2.0"),
    )
    assert (
        serve(root, BytesIO(encode_command(post_job)), BytesIO()) is ExitCode.COMPLETED
    )
    reopened = Project.open(root)
    (post,) = (
        item
        for item in reopened.snapshot()["results"]
        if item["job_id"] == str(post_job.id)
    )
    reopened.close()
    proof = post["provenance"]["parameters"]
    assert proof["raw_count"] == 1
    assert proof["lineage"] == [{"fid": 1, "contributors": [1]}]
    destination = tmp_path / "refined.geojson"
    export_project_detection(root, post["id"], destination)
    (feature,) = json.loads(destination.read_text(encoding="utf-8"))["features"]
    assert feature["id"] == 1 and feature["properties"]["contributors"] == [1]
    for invalid in (
        [{"fid": 2, "contributors": [1]}],
        [{"fid": 1, "contributors": [1, 1]}],
    ):
        tampered = deepcopy(post["provenance"])
        tampered["parameters"]["lineage"] = invalid
        with pytest.raises(ProjectError, match="Invalid result provenance"):
            validate_provenance(
                tampered, source_id=source, output_checksum=post["checksum"]
            )

    from lineament_core.science.ensemble import export_project_ensemble

    ensemble_file = tmp_path / "ensemble.geojson"
    export_project_ensemble(root, source, ensemble_file, distance_m=2)
    ensemble = json.loads(ensemble_file.read_text(encoding="utf-8"))
    (matched,) = ensemble["features"]
    assert matched["properties"]["run_count"] == 4
    assert matched["properties"]["run_support"] == 3
    assert matched["properties"]["detector_agreement"] == 1
    assert matched["properties"]["stability"] == 0.75
    assert len(ensemble["lineament_ensemble"]["runs"]) == 4

    from zipfile import ZipFile
    from lineament_core.science.support_map import export_project_support

    lsm_file = tmp_path / "support.zip"
    export_project_support(root, source, lsm_file, sigma_m=2, cutoff_m=6)
    with ZipFile(lsm_file) as archive:
        assert set(archive.namelist()) == {
            "LSM_DEM.tif",
            "LSM_DISAGREEMENT.tif",
            "LSM_D.tif",
            "LSM_S.tif",
            "metadata.json",
        }
        metadata = json.loads(archive.read("metadata.json"))
        assert metadata["weights"] == {"D": 0.5, "S": 0.5}
        assert metadata["disabled_components"] == ["I", "M"]
        assert metadata["sigma_m"] == 2 and metadata["cutoff_m"] == 6
        with rasterio.MemoryFile(archive.read("LSM_DEM.tif")) as packaged:
            with packaged.open() as score:
                assert score.crs.to_epsg() == 32633
                assert (score.width, score.height) == (64, 48)
                values = score.read(1, masked=True)
                assert values.max() == 100
                assert values[:, 0].max() == 0
                assert score.nodata == -1

    from csv import DictReader
    from io import StringIO
    from lineament_core.science.statistics import export_project_statistics

    geometry = tmp_path / "geometry.zip"
    export_project_statistics(root, source, geometry)
    with ZipFile(geometry) as archive:
        report = json.loads(archive.read("statistics.json"))
        assert report["count"] == 3 and report["rose"]["mean_bearing_deg"] == 0
        assert report["rank_weights"] == {"length": 0.7, "straightness": 0.3}
        rows = list(DictReader(StringIO(archive.read("line-geometry.csv").decode())))
        assert [row["geometric_class"] for row in rows] == ["G2", "G2", "G2"]
        assert all(float(row["straightness"]) == 1 for row in rows)
        assert all(float(row["length_m"]) >= 80 for row in rows)

    partial = replace(
        job, id=uuid4(), parameters={**job.parameters, "window": [0, 0, 16, 48]}
    )
    assert (
        serve(root, BytesIO(encode_command(partial)), BytesIO()) is ExitCode.COMPLETED
    )
    incompatible = tmp_path / "incompatible-ensemble.geojson"
    with pytest.raises(ValueError, match="identical DEM coverage"):
        export_project_ensemble(root, source, incompatible, distance_m=2)
    assert not incompatible.exists()
