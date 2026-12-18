"""Exercise the standard Ensemble command through Qt and the actual Worker."""

import json
import pytest
from time import monotonic

import numpy as np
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


@pytest.mark.parametrize("size", [96,256,512])
@pytest.mark.parametrize("stride", [0,48])
def test_desktop_confirms_and_runs_standard_ensemble(tmp_path, monkeypatch,size,stride):
    app = QApplication.instance() or QApplication([])
    dem = tmp_path / "dem.tif"
    values = np.zeros((size,size), dtype="int16")
    values[:, size//2:] = 300
    if stride:
        values[:] = ((np.arange(size)//stride)%2)*300
    with rasterio.open(
        dem,
        "w",
        driver="GTiff",
        width=size,
        height=size,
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
    window = ProjectWindow("en")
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
            return QMessageBox.StandardButton.Yes

        monkeypatch.setattr(QMessageBox, "question", confirm)
        monkeypatch.setattr(
            QFileDialog, "getSaveFileName", lambda *args: (str(output), "")
        )
        start=monotonic()
        window.actions["standard_ensemble"].trigger()
        _wait(window)
        print("MEASURE",size,stride,round(monotonic()-start,3),flush=True)
        assert (
            "24 runs" in confirmations[0]
            and "Duration estimate unavailable" in confirmations[0]
        )
        assert window.statusBar().currentMessage() == "Artifact saved"
        report = json.loads(output.read_bytes())
        assert report["lineament_ensemble"]["eligible_runs"] == 24
        assert report["features"] and not controller.snapshot["results"]
        assert app is QApplication.instance()
    finally:
        controller.shutdown()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
