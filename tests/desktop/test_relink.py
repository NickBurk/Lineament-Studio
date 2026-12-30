"""Locate and replace a missing Reference DEM through the live Qt controller."""

import time
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest
import rasterio
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from rasterio.transform import Affine

from lineament_core.infrastructure.data.project import (
    Project,
    RelinkConfirmationRequired,
)
from lineament_core.science.hillshade import Illumination
from lineament_desktop.controller import ProjectController
from lineament_desktop.workspace import ProjectWindow


def _dem(path, offset=0, *, crs="EPSG:32633"):
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=16,
        height=16,
        count=1,
        dtype="float32",
        crs=crs,
        transform=Affine(2, 0, 500000, 0, -2, 5500000),
    ) as dataset:
        pixels = np.tile(np.arange(16, dtype="float32"), (16, 1))
        dataset.write(pixels + offset, 1)
        dataset.set_band_unit(1, "m")


def _wait(window):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if not window._busy:
            return
        QCoreApplication.processEvents()
        time.sleep(0.01)  # Yield the GIL to the project executor.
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
            QFileDialog, "getExistingDirectory", lambda *_, **__: str(root)
        )
        monkeypatch.setattr(
            QMessageBox, "question", lambda *_, **__: QMessageBox.StandardButton.Yes
        )
        window.actions["upgrade"].trigger()
        _wait(window)
        assert controller.snapshot["schema_version"] == "4"
        assert controller.snapshot["results"] == initial["results"]
        assert "Файл отсутствует" in window.layers.topLevelItem(0).text(0)
        assert not window.actions["run"].isEnabled()
        assert window.actions["relink"].isEnabled()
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
        assert window.statusBar().currentMessage() == window.text["cancelled"]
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


def test_shutdown_discards_completed_relink_confirmation(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    original = tmp_path / "source.tif"
    replacement = tmp_path / "changed.tif"
    _dem(original)
    _dem(replacement, 10)
    root = tmp_path / "project"
    project = Project.create(root)
    try:
        asset = project.add_dem(original, "reference")
        before = project.snapshot()
    finally:
        project.close()
    window = ProjectWindow("en")
    controller = ProjectController(window)
    prompts = []
    monkeypatch.setattr(QMessageBox, "question", lambda *args: prompts.append(args))
    try:
        controller.open_project(root)
        _wait(window)
        controller._start("relink", root, replacement, (asset, None))
        assert isinstance(
            controller._future.exception(timeout=10), RelinkConfirmationRequired
        )
        assert window._busy
        controller.shutdown()
        controller._poll_operation()  # A queued timeout may outlive stopping the timer.
        app.processEvents()
        assert not prompts and not window._busy
        assert controller._future is None and not controller._poll.isActive()
        project = Project.open(root)
        try:
            assert project.snapshot() == before
        finally:
            project.close()
    finally:
        controller.shutdown()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete)


def test_relink_second_dem_preserves_job_input_and_excludes_old_detections(
    tmp_path, monkeypatch
):
    app = QApplication.instance() or QApplication([])
    first = tmp_path / "dem.tif"
    second = tmp_path / "второй" / first.name
    second.parent.mkdir()
    _dem(first)
    _dem(second, 20)
    root = tmp_path / "project"
    project = Project.create(root)
    try:
        first_id = project.add_dem(first, "reference")
        second_id = project.add_dem(second, "reference")
    finally:
        project.close()
    located = tmp_path / "новый путь" / first.name
    located.parent.mkdir()
    second.rename(located)
    window = ProjectWindow("ru")
    controller = ProjectController(window)
    try:
        controller.open_project(root)
        _wait(window)
        window.dem.setCurrentIndex(window.dem.findData(second_id))
        assert not window.actions["run"].isEnabled()
        assert window.actions["relink"].isEnabled()
        window.algorithm.setCurrentIndex(window.algorithm.findData("canny_guarded"))
        for key in (
            "export_global",
            "export_guarded",
            "standard_ensemble",
            "tuning_preview",
            "batch",
        ):
            assert not window.actions[key].isEnabled(), key
        window.dem.setCurrentIndex(window.dem.findData(first_id))
        assert window.actions["run"].isEnabled()
        assert not window.actions["batch"].isEnabled()
        window.dem.setCurrentIndex(window.dem.findData(second_id))
        selected = []
        window.dem.currentIndexChanged.connect(
            lambda _: selected.append(window.dem.currentData())
        )
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName", lambda *_, **__: (str(located), "")
        )
        window.actions["relink"].trigger()
        _wait(window)
        assert window.dem.currentData() == second_id
        assert first_id not in selected
        assert window.actions["batch"].isEnabled()
        assert window.actions["export_guarded"].isEnabled()
        assert window.actions["run"].isEnabled()
        window.algorithm.setCurrentIndex(window.algorithm.findData("canny_hough"))
        controller.run_selected()
        _wait(window)
        (saved,) = controller.snapshot["results"]
        assert saved["source_id"] == second_id
        assert window.dem.currentData() == second_id
        assert window.actions["ensemble"].isEnabled()
        assert window.actions["support"].isEnabled()
        window.layers.setCurrentItem(window.layers.topLevelItem(2))
        before_export = tmp_path / "до.geojson"
        controller.export_selected(before_export)
        _wait(window)
        assert before_export.stat().st_size > 0
        moved = located.with_name("перенесённая.tif")
        located.rename(moved)
        controller.open_project(root)
        _wait(window)
        window.dem.setCurrentIndex(window.dem.findData(second_id))
        assert window.actions["ensemble"].isEnabled()
        assert not window.actions["support"].isEnabled()
        window.support_sigma.setValue(50)
        window.support_cutoff.setValue(130)
        with pytest.raises(ValueError):
            controller.export_support(tmp_path / "missing.tif")
        assert not window._busy
        assert controller.snapshot["results"] == [saved]
        moved.rename(located)
        controller.open_project(root)
        _wait(window)
        window.dem.setCurrentIndex(window.dem.findData(second_id))
        assert window.actions["support"].isEnabled()
        selected.clear()
        replacement = tmp_path / "замена.tif"
        _dem(replacement, 30)
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName", lambda *_, **__: (str(replacement), "")
        )
        monkeypatch.setattr(
            QMessageBox, "question", lambda *_, **__: QMessageBox.StandardButton.Yes
        )
        window.actions["relink"].trigger()
        _wait(window)
        assert window.dem.currentData() == second_id
        updated = next(
            a for a in controller.snapshot["assets"] if a["asset_id"] == second_id
        )
        assert Path(updated["uri"]) == replacement
        assert not window.actions["ensemble"].isEnabled()
        assert window.actions["standard_ensemble"].isEnabled()
        assert controller.snapshot["results"] == [saved]
        window.layers.setCurrentItem(window.layers.topLevelItem(2))
        assert window.actions["export"].isEnabled()
        after_export = tmp_path / "после.geojson"
        controller.export_selected(after_export)
        _wait(window)
        assert after_export.read_bytes() == before_export.read_bytes()

        # Returning to identical bytes creates another revision, not the original.
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName", lambda *_, **__: (str(located), "")
        )
        window.actions["relink"].trigger()
        _wait(window)
        controller.open_project(root)
        _wait(window)
        window.dem.setCurrentIndex(window.dem.findData(second_id))
        restored = next(
            a for a in controller.snapshot["assets"] if a["asset_id"] == second_id
        )
        assert restored["checksum"] == saved["provenance"]["source_checksum"]
        assert restored["source_version_id"] != saved["provenance"]["source_version_id"]
        assert not window.actions["ensemble"].isEnabled()
        assert controller.snapshot["results"] == [saved]
        assert app is QApplication.instance()
    finally:
        controller.shutdown()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete)


def test_two_missing_same_named_references_are_distinct_and_recover_independently(
    tmp_path, monkeypatch
):
    app = QApplication.instance() or QApplication([])
    root = tmp_path / "Проект"
    files = [tmp_path / area / "съёмка" / "dem.tif" for area in ("север", "юг")]
    project = Project.create(root)
    try:
        ids = []
        for number, path in enumerate(files):
            path.parent.mkdir(parents=True)
            _dem(path, 10 * number)
            ids.append(project.add_dem(path, "reference"))
        initial = {a["asset_id"]: a for a in project.snapshot()["assets"]}
    finally:
        project.close()
    moved = [tmp_path / "Архив" / p.relative_to(tmp_path) for p in files]
    for path, dest in zip(files, moved, strict=True):
        dest.parent.mkdir(parents=True)
        path.rename(dest)
    window = ProjectWindow("ru")
    controller = ProjectController(window)
    try:

        def reopen():
            controller.open_project(root)
            _wait(window)
            return {a["asset_id"]: a for a in controller.snapshot["assets"]}

        assert reopen() == initial
        combo = window.dem
        assert combo.itemText(0) != combo.itemText(1)
        for key in ids:
            row = combo.findData(key)
            assert (
                combo.itemData(row, Qt.ItemDataRole.ToolTipRole) == initial[key]["uri"]
            )
            assert window.layers.topLevelItem(row).text(0) == combo.itemText(row)
        choices = iter(["", str(moved[0]), str(moved[1]), str(moved[0])])
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName", lambda *_, **__: (next(choices), "")
        )
        prompts = []

        def decline(parent, title, text, buttons, default):
            prompts.append((text, default))
            return QMessageBox.StandardButton.No

        monkeypatch.setattr(QMessageBox, "question", decline)
        for expected in (0, 1):
            combo.setCurrentIndex(combo.findData(ids[1]))
            assert not window.actions["run"].isEnabled()
            window.actions["relink"].trigger()
            _wait(window)
            assert len(prompts) == expected
            assert reopen() == initial
        assert str(files[1]) in prompts[0][0]
        assert str(moved[0]) in prompts[0][0]
        assert initial[ids[0]]["checksum"] in prompts[0][0]
        assert prompts[0][1] == QMessageBox.StandardButton.No

        for idx in (1, 0):
            combo.setCurrentIndex(combo.findData(ids[idx]))
            window.actions["relink"].trigger()
            _wait(window)
            assert combo.currentData() == ids[idx]
            assert window.actions["run"].isEnabled()
            assert window.actions["batch"].isEnabled() == (idx == 0)
            current = reopen()
            original = initial[ids[idx]]
            original["uri"] = str(moved[idx])
            # Successful relink refreshes preflight, including current free disk space.
            available = current[ids[idx]]["metadata"]["available_disk_bytes"]
            assert available >= 0
            original["metadata"]["available_disk_bytes"] = available
            assert current == initial
        assert len(prompts) == 1
        assert combo.itemText(0) != combo.itemText(1)
        assert app is QApplication.instance()
    finally:
        controller.shutdown()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete)


@pytest.mark.parametrize("language", ["ru", "en"])
def test_project_status_recovers_after_import_error_and_source_loss(tmp_path, language):
    app = QApplication.instance() or QApplication([])
    dem = tmp_path / "исходный.tif"
    root = tmp_path / "project"
    window = ProjectWindow(language)
    controller = ProjectController(window)
    status = window.statusBar().currentMessage
    try:
        assert not window.actions["run"].isEnabled()
        controller.new_project(root)
        assert window._busy and status() == window.text["new"]
        assert not window.actions["open"].isEnabled()
        _wait(window)
        assert window.actions["import"].isEnabled()
        assert not window.actions["run"].isEnabled()
        assert status() == window.text["completed"]

        controller.import_dem(dem, "reference")
        _wait(window)
        assert status().startswith(window.text["error"])
        assert window.actions["import"].isEnabled()
        assert not window.actions["run"].isEnabled()
        _dem(dem)
        controller.import_dem(dem, "reference")
        _wait(window)
        assert status() == window.text["completed"]
        assert window.actions["run"].isEnabled()

        dem.rename(tmp_path / "moved.tif")
        controller.open_project(root)
        assert status() == window.text["open"]
        _wait(window)
        assert status().startswith(window.text["warning"])
        assert window.text["source_missing"].format(name=dem.name) in status()
        assert window.actions["relink"].isEnabled()
        assert not window.actions["run"].isEnabled()
        assert not window.actions["cancel"].isEnabled()
        (tmp_path / "moved.tif").rename(dem)
        controller.open_project(root)
        _wait(window)
        assert status() == window.text["completed"]
        assert window.actions["run"].isEnabled()
    finally:
        _wait(window)
        controller.shutdown()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete)
        assert app


def test_unknown_grid_error_survives_import_and_reopen(tmp_path):
    app = QApplication.instance() or QApplication([])
    dem = tmp_path / "unknown.tif"
    _dem(dem, crs=None)
    window = ProjectWindow("en")
    controller = ProjectController(window)
    try:
        root = tmp_path / "project"
        controller.new_project(root)
        _wait(window)
        controller.import_dem(dem, "copy")
        _wait(window)
        expected = "Error — Map preview requires a known CRS"
        assert window.statusBar().currentMessage() == expected
        controller.open_project(root)
        _wait(window)
        assert window.statusBar().currentMessage() == expected
        assert window.layers.topLevelItemCount() == 1
        assert window.actions["open"].isEnabled()
        assert controller.map._grid is None
    finally:
        _wait(window)
        controller.shutdown()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete)
        assert app
