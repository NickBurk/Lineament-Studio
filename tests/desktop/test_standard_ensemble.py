"""Exercise the standard Ensemble command through Qt and the actual Worker."""

import json
from time import monotonic

import numpy as np
import pytest
import rasterio
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from rasterio.transform import Affine

from lineament_core.infrastructure.data.project import Project
from lineament_desktop.controller import ProjectController
from lineament_desktop.workspace import ProjectWindow


def _wait(view):
    deadline = monotonic() + 30
    while view._busy and monotonic() < deadline:
        QTest.qWait(20)
    assert not view._busy, view.statusBar().currentMessage()


@pytest.mark.parametrize("language", ["en", "ru"])
def test_desktop_confirms_and_runs_standard_ensemble(tmp_path, monkeypatch, language):
    app = QApplication.instance() or QApplication([])
    dem = tmp_path / "dem.tif"
    values = np.zeros((112, 128), dtype="int16")
    values[:, 62:] = 300
    with rasterio.open(
        dem,
        "w",
        driver="GTiff",
        width=128,
        height=112,
        count=1,
        dtype="int16",
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as layer:
        layer.write(values, 1)
        layer.set_band_unit(1, "m")
    root = tmp_path / "project"
    project = Project.create(root)
    try:
        project.add_dem(dem, "copy")
    finally:
        project.close()
    window = ProjectWindow(language)
    controller = ProjectController(window)
    try:
        controller.open_project(root)
        _wait(window)
        assert window.actions["standard_ensemble"].isEnabled()
        assert not controller.snapshot["results"]
        window.ensemble_distance.setValue(12)
        output = tmp_path / "standard.geojson"
        confirmations = []

        def confirm(_, title, description, buttons):
            confirmations.append(description)
            if len(confirmations) > 1:
                return QMessageBox.StandardButton.No
            return QMessageBox.StandardButton.Yes

        monkeypatch.setattr(QMessageBox, "question", confirm)
        monkeypatch.setattr(
            QFileDialog, "getSaveFileName", lambda *args: (str(output), "")
        )
        window.actions["standard_ensemble"].trigger()
        _wait(window)
        assert "24" in confirmations[0] and "128×112" in confirmations[0]
        assert window.text["standard_reference"] in confirmations[0]
        assert window.statusBar().currentMessage() == window.text["artifact_saved"]
        report = json.loads(output.read_bytes())
        assert report["lineament_ensemble"]["eligible_runs"] == 24
        assert report["features"] and not controller.snapshot["results"]
        window.actions["standard_ensemble"].trigger()
        assert not window._busy
        assert window.text["standard_reference"] not in confirmations[1]
        label = "Last run" if language == "en" else "Прошлый запуск"
        assert label in confirmations[1]
        window.ensemble_distance.setValue(20)
        window.actions["standard_ensemble"].trigger()
        assert window.text["standard_reference"] in confirmations[2]
        window.ensemble_distance.setValue(12)
        controller.snapshot["assets"][0]["source_version_id"] = "changed"
        window.actions["standard_ensemble"].trigger()
        assert window.text["standard_reference"] in confirmations[3]
        assert not window._busy and len(confirmations) == 4
        assert app is QApplication.instance()
    finally:
        controller.shutdown()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
