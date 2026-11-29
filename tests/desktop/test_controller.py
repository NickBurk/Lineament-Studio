"""Desktop controller exercises real storage and a subprocess Worker."""

import faulthandler
import time

import numpy as np
import pytest
import rasterio
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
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
        QTest.qWait(10)


def test_project_import_slope_close_reopen(tmp_path):
    app = QApplication.instance() or QApplication([])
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
    assert window.layers.topLevelItemCount() == 4
    assert {
        item["provenance"]["algorithm"] for item in controller.snapshot["results"]
    } == {"hillshade", "slope", "multidirectional_hillshade"}
    assert window.close()
    window.deleteLater()
    app.processEvents()
    reopened = ProjectWindow("ru")
    second = ProjectController(reopened)
    second.open_project(root)
    _until(lambda: not reopened._busy)
    assert reopened.layers.topLevelItemCount() == 4
    assert len(second.snapshot["results"]) == 3
    (provenance,) = (
        item["provenance"]
        for item in second.snapshot["results"]
        if item["provenance"]["algorithm"] == "multidirectional_hillshade"
    )
    params = provenance["parameters"]
    assert params["method"] == "weighted-lambertian-average"
    assert params["azimuths"] == list(range(0, 360, 45))
    assert params["tile_size"] == 3
    assert reopened.close()


def test_missing_worker_does_not_leave_window_busy(tmp_path):
    app = QApplication.instance() or QApplication([])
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
    assert controller._process is None
    assert window.close()
    app.processEvents()
