"""Locate and replace a missing Reference DEM through the live Qt controller."""

from pathlib import Path
from uuid import uuid4

import numpy as np
import rasterio
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from rasterio.transform import Affine

from lineament_core.infrastructure.data.project import Project
from lineament_core.science.hillshade import Illumination
from lineament_desktop.controller import ProjectController
from lineament_desktop.workspace import ProjectWindow


def _dem(path, offset=0):
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=16,
        height=16,
        count=1,
        dtype="float32",
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as dataset:
        pixels = np.tile(np.arange(16, dtype="float32"), (16, 1))
        dataset.write(pixels + offset, 1)
        dataset.set_band_unit(1, "m")


def _wait(window):
    for _ in range(1500):
        if not window._busy:
            return
        QTest.qWait(20)
    raise AssertionError(window.statusBar().currentMessage())


def test_locate_relink_preserves_history_and_requires_confirmation_for_new_bytes(
    tmp_path, monkeypatch
):
    app = QApplication.instance() or QApplication([])
    assert app
    original = tmp_path / "исходный.tif"
    _dem(original)
    root = tmp_path / "project"
    project = Project.create(root)
    try:
        asset = project.add_dem(original, "reference")
        result = project.register_result(
            source_id=asset,
            job_id=str(uuid4()),
            light=Illumination(azimuth=315, vertical_metres_per_unit=1, z_factor=1),
        )
        initial = project.snapshot()
    finally:
        project.close()
    located = tmp_path / "найденный.tif"
    original.rename(located)
    window = ProjectWindow("ru")
    controller = ProjectController(window)
    try:
        controller.open_project(root)
        _wait(window)
        assert not window.actions["run"].isEnabled()
        assert window.actions["relink"].isEnabled()
        assert "Файл отсутствует" in window.layers.topLevelItem(0).text(0)
        assert Path(window.layers.topLevelItem(0).toolTip(0)) == original
        assert window.layers.topLevelItem(0).checkState(0) == Qt.CheckState.Unchecked
        assert window.layers.topLevelItemCount() == 2
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName", lambda *_, **__: (str(located), "")
        )
        window.actions["relink"].trigger()
        _wait(window)
        restored = controller.snapshot["assets"][0]
        assert (
            restored["source_version_id"] == initial["assets"][0]["source_version_id"]
        )
        assert Path(restored["uri"]) == located
        assert window.actions["run"].isEnabled()

        _dem(located, 50)
        controller.open_project(root)
        _wait(window)
        assert "Checksum изменился" in window.layers.topLevelItem(0).text(0)
        candidate = tmp_path / "замена.tif"
        _dem(candidate, 100)
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName", lambda *_, **__: (str(candidate), "")
        )
        monkeypatch.setattr(
            QMessageBox, "question", lambda *_, **__: QMessageBox.StandardButton.No
        )
        window.actions["relink"].trigger()
        _wait(window)
        assert controller.snapshot["assets"][0] == restored

        def replace_before_confirmation(*_, **__):
            _dem(candidate, 101)
            return QMessageBox.StandardButton.Yes

        monkeypatch.setattr(QMessageBox, "question", replace_before_confirmation)
        window.actions["relink"].trigger()
        _wait(window)
        assert "Replacement bytes changed" in window.statusBar().currentMessage()
        assert controller.snapshot["assets"][0] == restored

        monkeypatch.setattr(
            QMessageBox, "question", lambda *_, **__: QMessageBox.StandardButton.Yes
        )
        window.actions["relink"].trigger()
        _wait(window)
        current = controller.snapshot["assets"][0]
        assert current["asset_id"] == asset
        assert current["source_version_id"] != restored["source_version_id"]
        assert Path(current["uri"]) == candidate
        assert controller.snapshot["results"] == initial["results"]
        assert controller.snapshot["results"][0]["id"] == result
        assert window.actions["run"].isEnabled()
        controller.open_project(root)
        _wait(window)
        assert controller.snapshot["assets"][0] == current
    finally:
        controller.shutdown()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete)
