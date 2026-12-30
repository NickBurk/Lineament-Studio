"""Desktop controller exercises real storage and a subprocess Worker."""

import faulthandler
import sys
import time

import numpy as np
import pytest
import rasterio
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QMessageBox
from rasterio.transform import Affine

from lineament_desktop.controller import ProjectController
from lineament_desktop.workspace import ProjectWindow
from lineament_core.infrastructure.data.project import Project


def _until(predicate, timeout=30, diagnostic=None):
    deadline = time.monotonic() + timeout
    while not predicate():
        if time.monotonic() >= deadline:
            faulthandler.dump_traceback()
            detail = diagnostic() if diagnostic is not None else ""
            raise AssertionError(f"Timed out waiting for Qt operation: {detail}")
        QApplication.processEvents()
        # Release the GIL between Qt event pumps so storage tasks can finish.
        time.sleep(0.01)


def _close(window, controller):
    assert window.close()
    controller.shutdown()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_project_import_slope_close_reopen(tmp_path):
    _app = QApplication.instance() or QApplication([])
    source = tmp_path / "высота.tif"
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
    root = tmp_path / "проект"
    window = ProjectWindow("ru")
    controller = ProjectController(window)
    controller.new_project(root)
    _until(lambda: not window._busy)
    assert (root / "project.lspx").is_file()
    controller.import_dem(source, "copy")
    with pytest.raises(RuntimeError, match="No idle project"):
        controller.run_selected()
    _until(lambda: not window._busy)
    assert window.dem.count() == 1
    assert window.layers.topLevelItemCount() == 1
    window.tile.setValue(3)
    controller.run_selected()
    _until(
        lambda: not window._busy and len(controller.snapshot["results"]) == 1,
        diagnostic=lambda: (
            f"busy={window._busy}; process={controller._process.state() if controller._process else None}; "
            f"lifecycle={controller._lifecycle.state}; results={len(controller.snapshot['results'])}; "
            f"status={window.statusBar().currentMessage()}"
        ),
    )
    assert controller.snapshot["results"][0]["provenance"]["algorithm"] == "hillshade"
    assert window.statusBar().currentMessage() == window.text["completed"]
    window.algorithm.setCurrentIndex(1)
    window.tile.setValue(3)
    controller.run_selected()
    _until(lambda: not window._busy and len(controller.snapshot["results"]) == 2)
    window.algorithm.setCurrentIndex(
        window.algorithm.findData("multidirectional_hillshade")
    )
    assert not window.azimuth.isEnabled()
    window.tile.setValue(3)
    controller.run_selected()
    _until(lambda: not window._busy and len(controller.snapshot["results"]) == 3)
    window.algorithm.setCurrentIndex(window.algorithm.findData("curvature_laplacian"))
    window.tile.setValue(3)
    controller.run_selected()
    _until(lambda: not window._busy and len(controller.snapshot["results"]) == 4)
    window.algorithm.setCurrentIndex(window.algorithm.findData("tpi"))
    with pytest.raises(ValueError, match="TPI"):
        controller.run_selected()
    window.tpi_radius.setValue(4)
    window.tile.setValue(3)
    controller.run_selected()
    _until(lambda: not window._busy and len(controller.snapshot["results"]) == 5)
    window.algorithm.setCurrentIndex(window.algorithm.findData("local_relief"))
    window.tpi_radius.setValue(5)
    window.tile.setValue(3)
    controller.run_selected()
    _until(lambda: not window._busy and len(controller.snapshot["results"]) == 6)
    assert window.layers.topLevelItemCount() == 7
    assert {
        item["provenance"]["algorithm"] for item in controller.snapshot["results"]
    } == {
        "hillshade",
        "slope",
        "multidirectional_hillshade",
        "curvature_laplacian",
        "tpi",
        "local_relief",
    }
    _close(window, controller)
    reopened = ProjectWindow("ru")
    second = ProjectController(reopened)
    second.open_project(root)
    _until(lambda: not reopened._busy)
    assert reopened.layers.topLevelItemCount() == 7
    assert len(second.snapshot["results"]) == 6
    (relief,) = (
        item["provenance"]
        for item in second.snapshot["results"]
        if item["provenance"]["algorithm"] == "local_relief"
    )
    assert relief["parameters"]["fit_order"] == 2
    assert relief["parameters"]["radius_m"] == 5
    (tpi,) = (
        item["provenance"]
        for item in second.snapshot["results"]
        if item["provenance"]["algorithm"] == "tpi"
    )
    assert tpi["parameters"]["radius_m"] == 4
    (curvature,) = (
        item["provenance"]
        for item in second.snapshot["results"]
        if item["provenance"]["algorithm"] == "curvature_laplacian"
    )
    assert curvature["parameters"]["output_unit"] == "1/m"
    (provenance,) = (
        item["provenance"]
        for item in second.snapshot["results"]
        if item["provenance"]["algorithm"] == "multidirectional_hillshade"
    )
    params = provenance["parameters"]
    assert params["method"] == "weighted-lambertian-average"
    assert params["azimuths"] == list(range(0, 360, 45))
    assert params["tile_size"] == 3
    _close(reopened, second)


def test_missing_worker_does_not_leave_window_busy(tmp_path, monkeypatch):
    _app = QApplication.instance() or QApplication([])
    root = tmp_path / "project"
    Project.create(root).close()
    window = ProjectWindow("en")
    controller = ProjectController(
        window, worker_command=(str(tmp_path / "missing-worker"),)
    )
    controller.open_project(root)
    _until(lambda: not window._busy)
    # A source is required before the Worker can be launched.
    source = tmp_path / "dem.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=9,
        height=9,
        count=1,
        crs="EPSG:32633",
        transform=Affine(1, 0, 500000, 0, -1, 5500000),
        dtype="float32",
    ) as dataset:
        dataset.write(np.ones((9, 9), dtype="float32"), 1)
        dataset.set_band_unit(1, "m")
    controller.import_dem(source, "reference")
    _until(lambda: not window._busy)
    controller.run_selected()
    _until(lambda: not window._busy)
    assert "Worker failed to start" in window.statusBar().currentMessage()
    assert not window.job_error.isHidden()
    detail = window.job_error.accessibleDescription()
    assert "transport_failure" in detail and str(controller._job.id) in detail
    assert str(tmp_path) not in detail
    shown = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: shown.append(box.text()))
    window.job_error.click()
    assert shown == [detail]
    controller._worker_command = (sys.executable, "-m", "lineament_desktop", "--worker")

    def fail_refresh(kind, *args):
        assert kind == "refresh"
        raise OSError("Preview unavailable")

    with monkeypatch.context() as retry:
        retry.setattr(controller, "_start", fail_refresh)
        controller.run_selected()
        assert window.job_error.isHidden()
        _until(lambda: not window._busy)
        assert not window.job_error.toolTip()
        assert controller._lifecycle.result is not None
        message = window.statusBar().currentMessage()
        assert "completed, but" in message and str(controller._job.id) in message
    controller.open_project(root)
    _until(lambda: not window._busy)
    assert window.job_error.isHidden()
    assert window.job_error.toolTip() == ""
    assert len(controller.snapshot["results"]) == 1
    assert controller._process is None
    _close(window, controller)


@pytest.mark.parametrize(
    "algorithm",
    ["canny_hough", "log_hough", "lsd", "edlines", "canny_refined", "canny_scale"],
)
def test_detection_map_visibility_export_and_reopen(tmp_path, algorithm, monkeypatch):
    import json

    from PySide6.QtCore import Qt

    _app = QApplication.instance() or QApplication([])
    source = tmp_path / "step.tif"
    with rasterio.open(
        source,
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
        dataset.set_band_unit(1, "m")
    root = tmp_path / "project"
    window = ProjectWindow("en")
    controller = ProjectController(window)
    controller.new_project(root)
    _until(lambda: not window._busy)
    controller.import_dem(source, "copy")
    _until(lambda: not window._busy)
    refine = algorithm == "canny_refined"
    scaled = algorithm == "canny_scale"
    if refine or scaled:
        algorithm = "canny_hough"
    window.algorithm.setCurrentIndex(window.algorithm.findData(algorithm))
    if refine:
        assert window.refine_lines.isEnabled()
        window.refine_lines.setChecked(True)
    if scaled:
        assert window.scale_factor.isEnabled()
        window.scale_factor.setValue(2)
    elif algorithm == "canny_hough":
        assert window.hough_length.isEnabled()
        window.hough_length.setValue(40)
    controller.run_selected()
    _until(lambda: not window._busy)
    (result,) = controller.snapshot["results"]
    assert result["provenance"]["algorithm"] == algorithm
    if refine:
        assert result["provenance"]["algorithm_version"] == "1.2.0"
        assert result["provenance"]["parameters"]["lineage"] == [
            {"fid": 1, "contributors": [1]}
        ]
    elif scaled:
        assert result["provenance"]["algorithm_version"] == "1.3.0"
        assert result["provenance"]["parameters"]["scale"]["width"] == 32
    elif algorithm == "canny_hough":
        assert result["provenance"]["algorithm_version"] == "1.1.0"
        assert result["provenance"]["parameters"]["hough"]["min_length_m"] == 40
    if algorithm == "log_hough":
        assert (
            result["provenance"]["parameters"]["log_method"]["gaussian_radius_pixels"]
            == 5
        )
    if algorithm in {"lsd", "edlines"}:
        assert (
            result["provenance"]["parameters"][f"{algorithm}_method"]["score"] is None
        )
    assert result["provenance"]["output"]["feature_count"] == 1
    _close(window, controller)
    reopened = ProjectWindow("en")
    second = ProjectController(reopened)
    second.open_project(root)
    _until(lambda: not reopened._busy)
    _until(
        lambda: (
            len(second.map._items) == 2 and not second.map._items[1].path().isEmpty()
        )
    )
    vector = reopened.layers.topLevelItem(1)
    vector.setCheckState(0, Qt.CheckState.Unchecked)
    assert not second.map._items[1].isVisible()
    # A result queued before the uncheck must not re-show the vector.
    second.map._complete(second.map._generation, [None, [(31.5, 1.5), (31.5, 45.5)]])
    assert not second.map._items[1].isVisible()
    vector.setCheckState(0, Qt.CheckState.Checked)
    assert second.map._items[1].isVisible()
    reopened.layers.setCurrentItem(vector)
    assert reopened.actions["export"].isEnabled()
    destination = tmp_path / "lines.geojson"
    second.export_selected(destination)
    _until(lambda: not reopened._busy)
    collection = json.loads(destination.read_text(encoding="utf-8"))
    (feature,) = collection["features"]
    assert feature["geometry"]["type"] == "LineString"
    assert feature["properties"]["length_m"] >= 40
    if refine:
        assert feature["properties"]["contributors"] == [1]
    if scaled:
        assert collection["lineament_detection"]["scale"]["factor"] == 2
        assert reopened.actions["ensemble"].isEnabled()
        ensemble_file = tmp_path / "ensemble.geojson"
        second.export_ensemble(ensemble_file)
        _until(lambda: not reopened._busy)
        data = json.loads(ensemble_file.read_text(encoding="utf-8"))
        assert data["lineament_ensemble"]["mode"] == "single"
        assert data["lineament_ensemble"]["runs"][0]["scale"] == "2"
        assert data["features"][0]["properties"]["stability"] == 1
        assert reopened.actions["support"].isEnabled()
        with pytest.raises(ValueError, match="sigma"):
            second.export_support(tmp_path / "missing.zip")
        reopened.support_sigma.setValue(2)
        reopened.support_cutoff.setValue(6)
        maps = tmp_path / "support.zip"
        second.export_support(maps)
        _until(lambda: not reopened._busy)
        from zipfile import ZipFile

        with ZipFile(maps) as archive:
            metadata = json.loads(archive.read("metadata.json"))
            assert "LSM_DEM.tif" in archive.namelist()
            assert metadata["coverage_source_pixels"] == [0, 0, 64, 48]
            assert metadata["weights"] == {"D": 0.5, "S": 0.5}
        assert reopened.actions["statistics"].isEnabled()
        statistics = tmp_path / "geometry.zip"
        second.export_statistics(statistics)
        _until(lambda: not reopened._busy)
        with ZipFile(statistics) as archive:
            report = json.loads(archive.read("statistics.json"))
            assert report["count"] == 1
            assert report["rose"]["mean_bearing_deg"] == 0
            assert b"G2" in archive.read("line-geometry.csv")
        assert reopened.actions["nodes"].isEnabled()
        node_path = tmp_path / "nodes.geojson"
        second.export_nodes(node_path)
        _until(lambda: not reopened._busy)
        data = json.loads(node_path.read_text(encoding="utf-8"))
        assert data["features"] == []
        assert (
            data["lineament_geometric_nodes"]["geological_interpretation"]
            == "not-assigned"
        )
        assert data["lineament_geometric_nodes"]["coverage_source_pixels"] == [
            0,
            0,
            64,
            48,
        ]
        from rasterio.io import MemoryFile

        assert reopened.actions["density"].isEnabled()
        reopened.density_radius.setValue(6)
        profile = tmp_path / "line-density.zip"
        second.export_density(profile)
        _until(lambda: not reopened._busy)
        with ZipFile(profile) as archive:
            metadata = json.loads(archive.read("metadata.json"))
            assert metadata["coverage_source_pixels"] == [0, 0, 64, 48]
            assert metadata["radius_m"] == 6 and metadata["unobserved_disk"] == "masked"
            assert metadata["resolution_m"] == [2, 2]
            for name, unit in metadata["products"].items():
                with MemoryFile(archive.read(name)) as wrapped, wrapped.open() as layer:
                    assert layer.crs.to_epsg() == 32633 and layer.units == (unit,)
                    data = layer.read(1, masked=True)
                    assert data.shape == (48, 64)
                    assert data[0].mask.all() and data[:, 0].mask.all()
                    assert 0 == data.min() < data.max()
        from csv import DictReader
        from hashlib import sha256
        from uuid import uuid4

        from PySide6.QtWidgets import QFileDialog

        from lineament_core.infrastructure.data.manifest import encode

        profile = tmp_path / "rank.json"
        rule = {
            "schema_version": 1,
            "id": str(uuid4()),
            "revision": 3,
            "title": "Field cohort",
            "criteria": [
                {
                    "feature": "length_m",
                    "normalization": "fixed",
                    "direction": "benefit",
                    "weight": 4,
                    "bounds": [0, 100],
                }
            ],
            "thresholds": [0.2, 0.6],
        }
        profile.write_text(json.dumps(rule), encoding="utf-8")
        custom = tmp_path / "custom.zip"
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName", lambda *args: (str(profile), "")
        )
        monkeypatch.setattr(
            QFileDialog, "getSaveFileName", lambda *args: (str(custom), "")
        )
        assert reopened.actions["custom_rank"].isEnabled()
        reopened.actions["custom_rank"].trigger()
        _until(lambda: not reopened._busy)
        with ZipFile(custom) as archive:
            report = json.loads(archive.read("statistics.json"))
            assert report["user_rank_profile"] == rule
            assert (
                report["user_rank_profile_checksum"]
                == "sha256:" + sha256(encode(rule)).hexdigest()
            )
            (row,) = DictReader(archive.read("line-geometry.csv").decode().splitlines())
            assert row["geometric_class"] == "G2" and row["user_rank"] == "high"
            assert float(row["user_score"]) == pytest.approx(
                float(row["length_m"]) / 100
            )
        from lineament_core.science.support_map import export_project_support

        with pytest.raises(ValueError, match="two detector families and two scales"):
            export_project_support(
                root,
                result["source_id"],
                tmp_path / "insufficient.zip",
                sigma_m=2,
                cutoff_m=6,
                full=True,
            )
        reopened.algorithm.setCurrentIndex(reopened.algorithm.findData("log_hough"))
        second.run_selected()
        _until(lambda: not reopened._busy and len(second.snapshot["results"]) == 2)
        reopened.support_full.setChecked(True)
        full_maps = tmp_path / "full-support.zip"
        second.export_support(full_maps)
        _until(lambda: not reopened._busy)

        with ZipFile(full_maps) as archive:
            metadata = json.loads(archive.read("metadata.json"))
            assert metadata["version"] == "1.1.0"
            assert metadata["weights"] == dict.fromkeys("IDSM", 0.25)
            assert metadata["disabled_components"] == []
            assert len(metadata["component_provenance"]["I"]["directions"]) == 8
            for name in ("LSM_DEM.tif", "LSM_I.tif", "LSM_M.tif"):
                with MemoryFile(archive.read(name)) as wrapped, wrapped.open() as layer:
                    assert layer.crs.to_epsg() == 32633
                    data = layer.read(1, masked=True)
                    assert data.shape == (48, 64)
                    assert data[0].mask.all() and data[:, 0].mask.all()
                    assert data[1:-1, 1:-1].count() == 46 * 62
                    assert 0 <= data.min() <= data.max() <= 100
    _close(reopened, second)


@pytest.mark.parametrize("outcome", ("completed", "stopped", "failed"))
def test_batch_project_dem_queue_round_trip(tmp_path, monkeypatch, outcome, caplog):
    from lineament_core.lifecycle import JobState

    app = QApplication.instance() or QApplication([])
    assert app
    window = ProjectWindow("en")
    controller = ProjectController(window)
    controller.new_project(tmp_path / "batch")
    _until(lambda: not window._busy)
    for index in range(3):
        dem = tmp_path / f"dem-{index}.tif"
        with rasterio.open(
            dem,
            "w",
            driver="GTiff",
            width=9,
            height=9,
            count=1,
            dtype="int16",
            crs="EPSG:32633",
            transform=Affine(2, 0, 500000, 0, -2, 5500000),
        ) as dst:
            dst.write(np.arange(81, dtype="int16").reshape(9, 9) + index, 1)
            dst.set_band_unit(1, "m")
        controller.import_dem(dem, "reference" if index == 1 else "copy")
        _until(lambda: not window._busy)
    ids = {item["asset_id"] for item in controller.snapshot["assets"]}
    started = []
    real_start = controller._start_job

    def observe_start(job):
        assert controller._process is None
        started.append(job)
        real_start(job)

    monkeypatch.setattr(controller, "_start_job", observe_start)
    if outcome == "failed":
        (tmp_path / "dem-1.tif").unlink()
    if outcome == "stopped":
        real_show = window.show_job

        def stop_queue(lifecycle, **kwargs):
            real_show(lifecycle, **kwargs)
            if lifecycle.state is JobState.COMMITTING and not controller._batch_stop:
                assert window.actions["cancel"].isEnabled()
                window.actions["cancel"].trigger()

        monkeypatch.setattr(window, "show_job", stop_queue)
    window.algorithm.setCurrentIndex(window.algorithm.findData("slope"))
    window.tile.setValue(3)
    assert window.actions["batch"].isEnabled()
    window.actions["batch"].trigger()
    assert window._busy
    with pytest.raises(RuntimeError, match="No idle project"):
        controller.run_selected()
    _until(lambda: not window._busy)
    done = 3 if outcome == "completed" else 1
    attempts = 2 if outcome == "failed" else done
    assert len(started) == attempts
    assert len(controller.snapshot["results"]) == done
    assert len({job.id for job in started}) == attempts
    assert window.statusBar().currentMessage() == f"Batch {outcome} ({done}/3)"
    if outcome == "failed":
        detail = window.job_error.toolTip()
        assert not window.job_error.isHidden()
        assert "execution_failed" in detail and "slope" in detail
        assert str(started[-1].id) in detail and str(started[0].id) not in detail
        assert str(started[-1].id) in caplog.text
        assert "dem-1.tif" not in caplog.text and "Traceback" not in caplog.text
        assert str(tmp_path) not in detail
    else:
        assert window.job_error.isHidden()
    root = controller.root
    _close(window, controller)
    project = Project.open(root)
    try:
        results = project.snapshot()["results"]
        assert {item["source_id"] for item in results} == (
            ids if outcome == "completed" else {str(started[0].inputs["source"].id)}
        )
        assert {item["provenance"]["algorithm"] for item in results} == {"slope"}
        assert {item["provenance"]["parameters"]["tile_size"] for item in results} == {
            3
        }
    finally:
        project.close()


@pytest.mark.parametrize("factor", [1, 2])
def test_desktop_subset_detection_on_a_dem_larger_than_worker_window(
    tmp_path, monkeypatch, factor
):
    from PySide6.QtWidgets import QDialog, QSpinBox

    from lineament_core.infrastructure.gis.vector import read_candidate_lines

    app = QApplication.instance() or QApplication([])
    dem = tmp_path / "большой рельеф.tif"
    width, height = 1200, 900
    transform = Affine(2, 0, 500000, 0, -2, 5500000)
    with rasterio.open(
        dem,
        "w",
        driver="GTiff",
        width=width,
        height=height,
        count=1,
        dtype="uint8",
        crs="EPSG:32633",
        transform=transform,
    ) as layer:
        pixels = np.zeros((height, width), dtype="uint8")
        pixels[:, 680:] = 200
        layer.write(pixels, 1)
        layer.set_band_unit(1, "m")
    root = tmp_path / "project"
    view = ProjectWindow("en")
    controller = ProjectController(view)
    expected = [value // factor for value in (640, 200, 80, 64)]
    try:
        controller.new_project(root)
        _until(lambda: not view._busy)
        controller.import_dem(dem, "copy")
        _until(lambda: not view._busy)
        assert not view.actions["detection_window"].isEnabled()
        view.algorithm.setCurrentIndex(view.algorithm.findData("canny_hough"))
        assert view.actions["detection_window"].isEnabled()
        if factor == 1:
            with pytest.raises(ValueError, match="one million pixels"):
                controller.run_selected()
        else:
            view.scale_factor.setValue(factor)
        with pytest.raises(ValueError, match="in-bounds"):
            controller.run_selected(window=[width // factor - 1, 200, 80, 64])

        def pick(dialog):
            keys = ("column", "row", "width", "height")
            fields = [dialog.findChild(QSpinBox, f"detection_{key}") for key in keys]
            for field, value in zip(fields, expected, strict=True):
                field.setValue(value)
            assert [field.value() for field in fields] == expected
            return QDialog.DialogCode.Accepted

        monkeypatch.setattr(QDialog, "exec", pick)
        view.actions["detection_window"].trigger()
        _until(lambda: not view._busy)
        (result,) = controller.snapshot["results"]
        assert result["provenance"]["parameters"]["window"] == expected
        crs, segments = read_candidate_lines(root / result["path"])
        assert rasterio.crs.CRS.from_wkt(crs).to_epsg() == 32633
        assert segments
        for line, _, _ in segments:
            for x, y in line:
                col, row = (~transform) @ (x, y)
                assert 640 <= col < 720 and 200 <= row < 264
        controller.open_project(root)
        _until(lambda: not view._busy)
        assert controller.snapshot["results"][0]["id"] == result["id"]
    finally:
        _close(view, controller)
    assert app


@pytest.mark.parametrize("percentile", [False, True])
def test_guarded_detection_requires_explicit_upgrade_and_reopens(
    tmp_path, monkeypatch, percentile
):
    import json

    from pyogrio import read_info
    from PySide6.QtWidgets import QFileDialog, QMessageBox

    app = QApplication.instance() or QApplication([])
    source = tmp_path / "смешанная-маска.tif"
    image = np.zeros((96, 64), dtype=np.int16)
    image[:, 32:] = 100
    if percentile:
        # A lone ideal step can put p80 at the maximum. Weak flanking
        # steps leave the central edge strictly above the strong threshold.
        image[:, 8:16] += 3
        image[:, 48:56] -= 3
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
    root = tmp_path / "проект"
    window = ProjectWindow("en")
    controller = ProjectController(window)
    try:
        controller.new_project(root)
        _until(lambda: not window._busy)
        controller.import_dem(source, "copy")
        _until(lambda: not window._busy)
        window.algorithm.setCurrentIndex(window.algorithm.findData("canny_hough"))
        window.scale_factor.setValue(2)
        window.hough_length.setValue(40)
        window.refine_lines.setChecked(True)
        window.algorithm.setCurrentIndex(window.algorithm.findData("canny_guarded"))
        assert (
            not window.scale_factor.isEnabled() and not window.hough_length.isEnabled()
        )
        assert not window.refine_lines.isEnabled()
        assert not window.actions["detection_window"].isEnabled()
        with pytest.raises(ValueError, match="Upgrade"):
            controller.run_selected()
        before = (root / "project.lspx").read_bytes()
        detached = tmp_path / "отдельный.geojson"
        assert window.actions["export_guarded"].isEnabled()
        controller.export_guarded_detection(detached)
        _until(lambda: not window._busy)
        assert detached.read_bytes().count(b"LineString") == 2
        assert b'"algorithm_version": "1.4.0"' in detached.read_bytes()
        assert (root / "project.lspx").read_bytes() == before
        assert controller.snapshot["results"] == []
        from lineament_core.infrastructure.gis.vector import read_candidate_lines

        assert not window.global_min_votes.isEnabled()
        window.algorithm.setCurrentIndex(window.algorithm.findData("canny_global"))
        assert window.global_min_votes.isEnabled()
        assert window.global_min_votes.value() == 20
        assert window.hough_length.value() == 40
        window.hough_length.setValue(0)
        defaults = controller._global_parameters(window.dem.currentData())
        assert defaults["hough"]["min_length_m"] == 20.0
        assert defaults["canny"] == {"sigma": 1.0, "low": 20.0, "high": 80.0}
        window.global_percentile.setChecked(percentile)
        window.hough_length.setValue(40)
        window.global_min_votes.setValue(21)
        assert window.actions["export_global"].isEnabled()
        native = tmp_path / "вся-цмр.gpkg"
        controller.export_global_detection(native)
        _until(lambda: not window._busy)
        metadata = read_info(native)["dataset_metadata"]["LINEAMENT_GLOBAL_DETECTION"]
        assert json.loads(metadata)["hough"]["min_votes"] == 21
        detached = json.loads(metadata)
        assert detached["canny"].get("percentile", False) is percentile
        thresholds = detached["edge_grid"]["thresholds"]
        if percentile:
            assert thresholds["positive_gradient_count"] > 0
            assert thresholds["low_percentile"] == 20
            assert thresholds["high_percentile"] == 80
            assert 0 < thresholds["low_threshold"] <= thresholds["high_threshold"]
        else:
            assert thresholds is None
        assert json.loads(metadata)["hough"]["min_length_m"] == 40.0
        crs, segments = read_candidate_lines(native)
        assert rasterio.crs.CRS.from_wkt(crs).to_epsg() == 32633
        assert {geometry[0][0] for geometry, _, _ in segments} == {500063}
        assert len(segments) >= 2
        assert (root / "project.lspx").read_bytes() == before
        assert controller.snapshot["results"] == []
        window.algorithm.setCurrentIndex(window.algorithm.findData("canny_guarded"))
        monkeypatch.setattr(
            QFileDialog, "getExistingDirectory", lambda *args: str(root)
        )
        monkeypatch.setattr(
            QMessageBox, "question", lambda *args: QMessageBox.StandardButton.No
        )
        window.actions["upgrade"].trigger()
        assert not window._busy and (root / "project.lspx").read_bytes() == before
        monkeypatch.setattr(
            QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes
        )
        window.actions["upgrade"].trigger()
        _until(lambda: not window._busy)
        assert controller.snapshot["format_version"] == "2.1"
        assert "Backup saved" in window.statusBar().currentMessage()
        (backup,) = (root / "cache").glob("migration-*")
        assert (backup / "project.lspx").read_bytes() == before
        controller.run_selected()
        _until(lambda: not window._busy)
        (saved,) = controller.snapshot["results"]
        assert saved["provenance"]["algorithm_version"] == "1.4.0"
        assert saved["provenance"]["output"]["feature_count"] == 2
        assert window.layers.topLevelItem(1).text(0) == window.text["canny_guarded"]
        window.layers.setCurrentItem(window.layers.topLevelItem(1))
        output = tmp_path / "вектор.geojson"
        controller.export_selected(output)
        _until(lambda: not window._busy)
        assert output.read_bytes().count(b"LineString") == 2
        window.algorithm.setCurrentIndex(window.algorithm.findData("canny_global"))
        assert window.global_min_votes.value() == 21
        with pytest.raises(ValueError, match="2.2"):
            controller.run_selected()
        window.actions["upgrade"].trigger()
        _until(lambda: not window._busy)
        assert controller.snapshot["format_version"] == "2.2"
        controller.run_selected()
        _until(lambda: not window._busy)
        global_result = next(
            result
            for result in controller.snapshot["results"]
            if result["provenance"]["algorithm_version"] == "1.5.0"
        )
        parameters = global_result["provenance"]["parameters"]
        assert parameters["canny"] == detached["canny"]
        assert parameters["edge_grid"]["thresholds"] == thresholds
        hough = parameters["hough"]
        assert hough["min_votes"] == 21 and hough["min_length_m"] == 40.0
        index = next(
            i
            for i in range(window.layers.topLevelItemCount())
            if window.layers.topLevelItem(i).text(0) == window.text["canny_global"]
        )
        _until(lambda: not controller.map._items[index].path().isEmpty())
        window.layers.setCurrentItem(window.layers.topLevelItem(index))
        global_export = tmp_path / "вся-цмр.geojson"
        controller.export_selected(global_export)
        _until(lambda: not window._busy)
        contents = json.loads(global_export.read_bytes())
        assert contents["lineament_detection"]["parameters"]["hough"]["min_votes"] == 21
        assert len(contents["features"]) >= 2
        for line in contents["features"]:
            assert all(
                14 < x < 16 and 49 < y < 51 for x, y in line["geometry"]["coordinates"]
            )
    finally:
        _close(window, controller)
    reopened = ProjectWindow("en")
    second = ProjectController(reopened)
    try:
        second.open_project(root)
        _until(lambda: not reopened._busy)
        assert {result["id"]: result for result in second.snapshot["results"]} == {
            saved["id"]: saved,
            global_result["id"]: global_result,
        }
        reopened.algorithm.setCurrentIndex(reopened.algorithm.findData("canny_global"))
        reopened.global_min_votes.setValue(100_000)
        second.run_selected()
        _until(lambda: not reopened._busy)
        assert len(second.snapshot["results"]) == 3
        labels = set()
        for i, record in enumerate(second.snapshot["results"], start=1):
            if record["id"] == saved["id"]:
                continue
            item = reopened.layers.topLevelItem(i)
            labels.add(item.text(0))
            assert record["id"][:8] in item.text(0)
            assert record["id"] in item.toolTip(0)
            reopened.layers.setCurrentItem(item)
            assert second._selected_vector() == record["id"]
            properties = {
                reopened.properties.item(row, 0).text(): reopened.properties.item(
                    row, 1
                ).text()
                for row in range(reopened.properties.rowCount())
            }
            assert record["id"] in properties.values()
            count = record["provenance"]["output"]["feature_count"]
            assert properties[reopened.text["candidate_count"]] == str(count)
            if record["id"] == global_result["id"]:
                assert properties[reopened.text["global_min_votes"]] == "21"
                assert count > 0
            else:
                assert properties[reopened.text["global_min_votes"]] == "100000"
                assert count == 0
                assert reopened.text["no_candidates"] in item.text(0)
        assert len(labels) == 2
    finally:
        _close(reopened, second)
    assert app is QApplication.instance()


def test_survey_foot_slope_preserves_vertical_conversion(tmp_path):
    _app = QApplication.instance() or QApplication([])
    source = tmp_path / "геодезические футы.tif"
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
        dataset.set_band_unit(1, "us survey foot")
    root = tmp_path / "проект"
    window = ProjectWindow("en")
    controller = ProjectController(window)
    try:
        controller.new_project(root)
        _until(lambda: not window._busy)
        controller.import_dem(source, "reference")
        _until(lambda: not window._busy)
        window.algorithm.setCurrentIndex(window.algorithm.findData("slope"))
        window.vertical_factor.setValue(0.3048006096012)
        assert window.vertical_factor.value() == pytest.approx(1200 / 3937, rel=1e-12)
        controller.run_selected()
        _until(lambda: not window._busy)
        (result,) = controller.snapshot["results"]
        assert result["provenance"]["algorithm"] == "slope"
        with rasterio.open(root / result["path"]) as dataset:
            expected = np.degrees(np.arctan((1200 / 3937) / 2))
            assert dataset.read(1)[4, 4] == pytest.approx(expected, abs=1e-5)
    finally:
        _close(window, controller)


def test_worker_stream_limits_and_clean_retry(tmp_path, caplog):
    """Stop a stalled record without waiting for EOF, then handle a noisy real job."""
    import logging

    from lineament_core.wire import MAX_FRAME_BYTES

    root = tmp_path / "project"
    source = tmp_path / "dem.tif"
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=16,
        height=16,
        count=1,
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
        dtype="float32",
    ) as dataset:
        dataset.write(np.arange(256, dtype="float32").reshape(16, 16), 1)
        dataset.set_band_unit(1, "m")
    project = Project.create(root)
    try:
        project.add_dem(source, "reference")
    finally:
        project.close()
    stalled = f"""
import sys
sys.stdin.buffer.readline()
sys.stdout.buffer.write(b'x' * {MAX_FRAME_BYTES})
sys.stdout.buffer.flush()
sys.stdin.buffer.read()
"""
    window = ProjectWindow("en")
    controller = ProjectController(
        window, worker_command=(sys.executable, "-c", stalled)
    )
    try:
        controller.open_project(root)
        _until(lambda: not window._busy)
        controller.run_selected()
        _until(lambda: not window._busy, timeout=8)
        assert controller._process is None
        assert "transport_failure" in window.job_error.toolTip()
        assert not controller.snapshot["results"]

        caplog.clear()
        noisy = """
import sys, time
from pathlib import Path
sys.stderr.buffer.write(b'private-data' * 32768)
sys.stderr.buffer.flush()
while not Path(sys.argv[1]).exists():
    time.sleep(0.01)
from lineament_core.worker import serve
from lineament_core.wire import MAX_FRAME_BYTES
class PaddedOutput:
    def write(self, frame):
        # A legal full-size frame may receive its final LF separately.
        sys.stdout.buffer.write(frame[:-1].ljust(MAX_FRAME_BYTES - 1))
        sys.stdout.buffer.flush()
        sys.stdout.buffer.write(bytes([10]))
    def flush(self):
        sys.stdout.buffer.flush()
raise SystemExit(serve(Path(sys.argv[2]), sys.stdin.buffer.raw, PaddedOutput()))
"""
        marker = tmp_path / "allow-worker"
        controller._worker_command = (sys.executable, "-c", noisy, str(marker))
        controller.run_selected()
        _until(lambda: controller._stderr_size >= len(b"private-data") * 32768)
        assert window._busy
        marker.touch()
        _until(lambda: not window._busy)
        assert len(controller.snapshot["results"]) == 1
        assert controller._process is None
        assert window.job_error.isHidden()
        assert "private-data" not in caplog.text
        assert not any(r.levelno >= logging.ERROR for r in caplog.records)
        assert "stderr bytes:" in caplog.text
    finally:
        if controller._process is not None:
            process = controller._process
            process.kill()
            process.waitForFinished(5000)
        _close(window, controller)


@pytest.mark.parametrize("language", ["ru", "en"])
def test_preflight_shows_grid_and_calibration_from_stored_dem(tmp_path, language):
    app = QApplication.instance() or QApplication([])
    dem = tmp_path / "поверхность.tif"
    affine = Affine(2, 0, 500000, 0, -3, 5500000)
    with rasterio.open(
        dem,
        "w",
        driver="GTiff",
        width=8,
        height=6,
        count=1,
        dtype="int16",
        crs="EPSG:32633",
        transform=affine,
        nodata=-9999,
    ) as ds:
        values = np.arange(48, dtype="int16").reshape(6, 8)
        values[0, 0] = -9999
        ds.write(values, 1)
        ds.scales = (2.0,)
        ds.offsets = (-5.0,)
    root = tmp_path / "project"
    view = ProjectWindow(language)
    controller = ProjectController(view)
    try:
        controller.new_project(root)
        _until(lambda: not view._busy)
        controller.import_dem(dem, "reference")
        _until(lambda: not view._busy)
        metadata = controller.snapshot["assets"][0]["metadata"]

        def displayed(view):
            view.layers.setCurrentItem(view.layers.topLevelItem(0))
            return {
                view.properties.item(i, 0).text(): view.properties.item(i, 1).text()
                for i in range(view.properties.rowCount())
            }

        properties = displayed(view)
        ru = language == "ru"
        assert properties["Ширина, пикс." if ru else "Width, px"] == "8"
        assert properties["Высота, пикс." if ru else "Height, px"] == "6"
        assert (
            properties["Размер пикселя X, Y" if ru else "Pixel size X, Y"] == "2.0, 3.0"
        )
        assert properties[
            "Аффинное преобразование" if ru else "Affine transform"
        ] == ", ".join(map(str, affine[:6]))
        assert properties["Валидные пиксели" if ru else "Valid pixels"] == "47"
        assert properties["Исходный минимум" if ru else "Raw minimum"] == "1.0"
        assert (
            properties["Минимум с калибровкой" if ru else "Calibrated minimum"]
            == "-3.0"
        )
        assert properties[view.text["vertical"]] == view.text["missing"]
        assert properties["NoData"] == "-9999.0"
        assert len(properties) == view.properties.rowCount() == len(metadata)
        assert properties["Поворот или сдвиг осей" if ru else "Rotation or shear"] == (
            "Нет" if ru else "No"
        )
    finally:
        controller.shutdown()
        view.close()
        view.deleteLater()
        QCoreApplication.sendPostedEvents(view, QEvent.Type.DeferredDelete)

    dem.rename(tmp_path / "moved.tif")
    view = ProjectWindow(language)
    controller = ProjectController(view)
    try:
        controller.open_project(root)
        _until(lambda: not view._busy)
        assert not view.actions["run"].isEnabled()
        assert displayed(view) == properties
        assert controller.snapshot["assets"][0]["metadata"] == metadata
        assert app is QApplication.instance()
    finally:
        controller.shutdown()
        view.close()
        view.deleteLater()
        QCoreApplication.sendPostedEvents(view, QEvent.Type.DeferredDelete)
