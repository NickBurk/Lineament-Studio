import json
import sys

import numpy as np
import rasterio
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from rasterio.transform import Affine
from rasterio.warp import transform

from lineament_core.infrastructure.data.project import Project
from lineament_desktop import controller as presentation
from lineament_desktop.controller import ProjectController
from lineament_desktop.workspace import ProjectWindow


def _wait(window):
    for _ in range(1500):
        if not window._busy:
            return
        QTest.qWait(20)
    raise AssertionError(window.statusBar().currentMessage())


def test_overpass_confirmation_worker_and_reopen(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    assert app
    source = tmp_path / "dem.tif"
    _, ys = transform("EPSG:4326", "EPSG:32633", [15.0], [50.04])
    with rasterio.open(
        source,
        "w",
        driver="GTiff",
        width=16,
        height=16,
        count=1,
        dtype="float32",
        crs="EPSG:32633",
        transform=Affine(400, 0, 500000, 0, -400, ys[0]),
    ) as dataset:
        dataset.write(np.zeros((16, 16), dtype="float32"), 1)
        dataset.set_band_unit(1, "m")
    root = tmp_path / "project"
    project = Project.create(root)
    try:
        project.add_dem(source, "copy")
    finally:
        project.close()
    worker_path = tmp_path / "mock_overpass_worker.py"
    worker_path.write_text(
        """import json
from lineament_core.infrastructure.gis import osm_online
from lineament_core.worker import main

def fetch(query, cancelled):
    assert 'way["highway"](50.0000000,15.0000000,50.1000000,15.1000000)' in query
    return json.dumps({
        "osm3s": {"timestamp_osm_base": "2026-03-01T12:00:00Z"},
        "elements": [{
            "id": 42, "type": "way", "tags": {"highway": "secondary"},
            "geometry": [{"lat": 50.01, "lon": 15.01}, {"lat": 50.02, "lon": 15.02}],
        }],
    }).encode("utf-8")

osm_online._download = fetch
raise SystemExit(main())
""",
        encoding="utf-8",
    )
    output = tmp_path / "context.geojson"
    window = ProjectWindow("en")
    controller = ProjectController(
        window, worker_command=(sys.executable, str(worker_path))
    )
    monkeypatch.setattr(
        presentation,
        "osm_settings",
        lambda _, **kw: (
            {
                "bounds": ("50", "15", "50.1", "15.1"),
                "categories": ["roads"],
            }
            if kw.get("online")
            else None
        ),
    )
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *_, **__: (str(output), "")
    )
    try:
        controller.open_project(root)
        _wait(window)
        assert window.actions["osm_online"].isEnabled()
        monkeypatch.setattr(
            QMessageBox, "question", lambda *_, **__: QMessageBox.StandardButton.No
        )
        window.actions["osm_online"].trigger()
        assert controller._process is None and not output.exists()
        monkeypatch.setattr(
            QMessageBox, "question", lambda *_, **__: QMessageBox.StandardButton.Yes
        )
        window.actions["osm_online"].trigger()
        assert controller._process is not None
        _wait(window)
        assert len(controller._osm_layers) == 1
        report = json.loads(output.read_bytes())
        assert report["lineament_osm"]["schema_version"] == 3
        assert report["features"][0]["id"] == 42
        assert len(controller.snapshot["results"]) == 0
        controller.open_project(root)
        _wait(window)
        controller.open_osm_context(output)
        _wait(window)
        assert controller._osm_layers == [output]
        assert "OpenStreetMap contributors" in window.layers.topLevelItem(1).text(0)
    finally:
        controller.shutdown()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete)
