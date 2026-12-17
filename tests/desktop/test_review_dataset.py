"""Exercise user-facing review and dataset export over a published GeoPackage."""

import base64
import json
from hashlib import sha256
import struct
import time
from dataclasses import replace
import re
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile

import numpy as np
import pytest
import rasterio
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication
from rasterio.transform import Affine

from lineament_core.infrastructure.data.consensus import Adjudication
from lineament_core.infrastructure.data.project import Project
from lineament_core.infrastructure.data.review_snapshot import (
    export_review_snapshot,
    import_review_snapshot,
)
from lineament_core.review import GeologicalAction, ReviewStatus
from lineament_desktop import controller as presentation
from lineament_desktop.controller import ProjectController
from lineament_desktop.review_dialog import ReviewEntry
from lineament_desktop.workspace import ProjectWindow


def _wait(window):
    for _ in range(1500):
        if not window._busy:
            return
        QCoreApplication.processEvents()
        time.sleep(0.02)
    raise AssertionError(window.statusBar().currentMessage())


@pytest.mark.parametrize("source_format", ("geojson", "gpkg", "pbf"))
def test_review_and_dataset_actions_save_then_extend_without_overwrite(
    tmp_path, monkeypatch, source_format
):
    app = QApplication.instance() or QApplication([])
    dem = tmp_path / "source.tif"
    values = np.zeros((64, 64), dtype="int16")
    values[:, 26:] = 100
    north = 5500000
    if source_format == "pbf":
        from rasterio.warp import transform

        north = transform("EPSG:4326", "EPSG:32633", [15.0], [50.0])[1][0] + 10
    with rasterio.open(
        dem,
        "w",
        driver="GTiff",
        count=1,
        width=64,
        height=64,
        dtype="int16",
        crs="EPSG:32633",
        transform=Affine(2, 0, 500000, 0, -2, north),
    ) as dst:
        dst.write(values, 1)
        dst.set_band_unit(1, "m")
    root = tmp_path / "project"
    project = Project.create(root)
    asset = project.add_dem(dem, "copy")
    result = project.register_result(
        source_id=asset,
        job_id=str(uuid4()),
        detection={
            "window": [0, 0, 64, 64],
            "canny": {"sigma": 1, "low": 25, "high": 75},
            "hough": {
                "rho": 1,
                "theta": np.pi / 180,
                "votes": 20,
                "min_length": 40,
                "max_gap": 1,
            },
            "percentile": True,
        },
    )
    assert project.snapshot()["results"][0]["provenance"]["output"]["feature_count"] > 0
    project.close()

    window = ProjectWindow("ru")
    controller = ProjectController(window)
    controller.open_project(root)
    _wait(window)
    assert not window.actions["review_snapshot"].isEnabled()
    window.layers.setCurrentItem(window.layers.topLevelItem(1))
    assert window.actions["review_snapshot"].isEnabled()
    initial, updated, archive = (
        tmp_path / name for name in ("original.json", "updated.json", "training.zip")
    )
    reviewer = uuid4()
    items = iter(
        (
            ReviewEntry(
                1,
                "Экспертная проверка",
                str(reviewer),
                ReviewStatus.UNCERTAIN,
                "initial",
                True,
                None,
            ),
            ReviewEntry(
                1,
                "",
                "",
                ReviewStatus.ACCEPTED,
                "checked",
                False,
                initial,
                GeologicalAction.ASSIGN,
                "II",
                "Field set",
                "Field book B7",
                4,
            ),
        )
    )
    destinations = iter((initial, updated, archive))
    monkeypatch.setattr(presentation, "review_entry", lambda _: next(items))
    monkeypatch.setattr(
        presentation.QFileDialog,
        "getSaveFileName",
        lambda *args: (str(next(destinations)), ""),
    )
    monkeypatch.setattr(
        presentation.QFileDialog, "getOpenFileName", lambda *args: (str(updated), "")
    )

    def inspect(_, snapshot):
        assert (snapshot.width, snapshot.height) == (64, 64)
        assert snapshot.filename == updated.name
        assert snapshot.title == "Экспертная проверка"
        assert snapshot.revision == 2
        assert snapshot.statuses[ReviewStatus.ACCEPTED] == 1
        assert snapshot.statuses[ReviewStatus.UNCERTAIN] == 0
        assert snapshot.field_check_count == 0
        updated.write_text("changed after verification", encoding="utf-8")
        return 4, 4

    monkeypatch.setattr(presentation, "chip_settings", inspect)
    try:
        window.actions["review_snapshot"].trigger()
        _wait(window)
        assert initial.exists()
        original_bytes = initial.read_bytes()
        window.actions["review_snapshot"].trigger()
        _wait(window)
        assert initial.read_bytes() == original_bytes
        project = Project.open(root)
        try:
            assert len(import_review_snapshot(project, initial).decisions) == 1
            review = import_review_snapshot(project, updated)
            assert str(review.source.result_id) == result
            assert review.reviewer_id == reviewer
            assert review.format_version == 2
            assert review.decisions[-1].geological_order.order.label == "II"
            assert review.decisions[-1].geological_order.assigned_by == reviewer
            assert [item.status for item in review.decisions] == [
                ReviewStatus.UNCERTAIN,
                ReviewStatus.ACCEPTED,
            ]
        finally:
            project.close()
        verified_snapshot = updated.read_bytes()
        window.actions["dataset_export"].trigger()
        assert controller._future is not None
        _wait(window)
        assert controller._dataset_snapshot is None
        updated.write_bytes(verified_snapshot)
        assert not window.actions["cancel"].isEnabled()
        assert window.statusBar().currentMessage() == "Файл сохранён"
        with ZipFile(archive) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            assert manifest["annotation_set_revision"] == 2
            assert manifest["annotation_schema_version"] == 2
            assert manifest["annotation_snapshot_checksum"] == (
                "sha256:" + sha256(verified_snapshot).hexdigest()
            )
            assert {item["status"] for item in manifest["annotations"].values()} == {
                "accepted"
            }
        updated.write_text("invalid snapshot", encoding="utf-8")
        window.actions["dataset_export"].trigger()
        _wait(window)
        assert "Invalid detached review snapshot" in window.statusBar().currentMessage()
        assert controller._process is None and controller._dataset_snapshot is None
        updated.write_bytes(verified_snapshot)
        # The Desktop action launches the comparison and confirmation Workers.
        peer_path = tmp_path / "peer.json"
        project = Project.open(root)
        try:
            peer = replace(
                review,
                id=uuid4(),
                reviewer_id=uuid4(),
                decisions=(replace(review.decisions[0], status=ReviewStatus.REJECTED),),
                format_version=1,
            )
            export_review_snapshot(project, peer, peer_path)
        finally:
            project.close()
        consensus = tmp_path / "consensus.json"
        adjudicator = uuid4()
        monkeypatch.setattr(
            presentation.QFileDialog,
            "getOpenFileNames",
            lambda *args: ([str(updated), str(peer_path)], ""),
        )
        monkeypatch.setattr(
            presentation.QFileDialog,
            "getSaveFileName",
            lambda *args: (str(consensus), ""),
        )
        monkeypatch.setattr(
            presentation.QMessageBox,
            "question",
            lambda *args: presentation.QMessageBox.StandardButton.Yes,
        )

        def choose(_, displayed, paths):
            assert paths == (updated, peer_path)
            assert displayed["rows"][0]["disputed"]
            assert displayed["schema_version"] == 2
            assert [entry["checksum"] for entry in displayed["sources"]] == [
                "sha256:" + sha256(content).hexdigest()
                for content in (verified_snapshot, peer_path.read_bytes())
            ]
            assert displayed["rows"][0]["geological_order_status"] == "unresolved"
            assert displayed["rows"][0]["alternatives"][0]["geological_order"][
                "assigned_by"
            ] == str(reviewer)
            return adjudicator, {1: Adjudication(peer.id, "Independent field evidence")}

        monkeypatch.setattr(presentation, "consensus_choices", choose)
        assert window.actions["consensus_preview"].isEnabled()
        window.actions["consensus_preview"].trigger()
        _wait(window)
        assert window.statusBar().currentMessage() == "Файл сохранён"
        summary = json.loads(consensus.read_bytes())
        assert summary["decisions"][0]["decision"]["status"] == "rejected"
        assert summary["confirmation"]["adjudicator_id"] == str(adjudicator)
        tuning = tmp_path / "tuning.json"
        shown = []
        monkeypatch.setattr(
            presentation.QFileDialog, "getSaveFileName", lambda *args: (str(tuning), "")
        )
        monkeypatch.setattr(
            presentation,
            "show_tuning_preview",
            lambda owner, path: shown.append((owner, path)),
        )
        assert window.actions["tuning_preview"].isEnabled()
        window.actions["tuning_preview"].trigger()
        _wait(window)
        assert shown == [(window, str(tuning))]
        assert json.loads(tuning.read_bytes())["approval"] is None
        advice = tmp_path / "Подсказки.json"
        shown = []
        from PySide6.QtWidgets import QAbstractItemView, QDialog, QTableWidget

        def inspect_advice_dialog(dialog):
            table = dialog.findChild(QTableWidget)
            assert table.columnCount() == 5
            assert table.editTriggers() == QAbstractItemView.EditTrigger.NoEditTriggers
            shown.append(dialog.windowTitle())
            return QDialog.DialogCode.Rejected

        monkeypatch.setattr(QDialog, "exec", inspect_advice_dialog)
        previous_bytes = updated.read_bytes()
        assert window.actions["review_advice"].isEnabled()
        controller.export_review_advice(advice, review=updated, show_result=True)
        assert window._busy
        _wait(window)
        assert shown == ["Подсказки разметки и QA"]
        report = json.loads(advice.read_bytes())
        assert report["candidate_result_id"] == result
        assert report["annotation_set"]["revision"] == 2
        assert report["approval"] is None and report["actor_id"] == "desktop-user"
        assert report["candidates"][0]["status"] == "accepted"
        assert 1 not in report["pending_order"]
        assert report["candidates"][0]["family_agreement"] is None
        assert report["candidates"][0]["stability"] is None
        assert updated.read_bytes() == previous_bytes
        report = tmp_path / "report.html"
        assert window.actions["scientific_report"].isEnabled()
        controller.export_scientific_report(report)
        _wait(window)
        assert window.statusBar().currentMessage() == "Файл сохранён"
        content = report.read_text(encoding="utf-8")
        assert "Научный отчёт Lineament Studio" in content
        assert "&quot;canny&quot;" in content and "&quot;thresholds&quot;" in content
        assert "Осевая ориентация" in content
        import cv2

        encoded = re.search(r'data:image/png;base64,([^"]+)', content).group(1)
        image = cv2.imdecode(
            np.frombuffer(base64.b64decode(encoded), dtype="uint8"), cv2.IMREAD_COLOR
        )
        assert image.shape == (64, 64, 3)
        rows, columns = np.nonzero(image[..., 0] > image[..., 2] + 30.0)
        assert len(rows) >= 40 and np.all((24 <= columns) & (columns <= 28))
        assert window.actions["scientific_report"].isEnabled()
        from PySide6.QtCore import QSize
        from PySide6.QtPdf import QPdfDocument

        pdf = tmp_path / "Научный отчёт.pdf"
        controller.export_scientific_report(pdf)
        _wait(window)
        assert window.statusBar().currentMessage() == "Файл сохранён"
        document = QPdfDocument()
        assert document.load(str(pdf)) is QPdfDocument.Error.None_
        try:
            assert document.pageCount() >= 1
            extracted = "\n".join(
                document.getAllText(page).text() for page in range(document.pageCount())
            )
            assert "Научный отчёт Lineament Studio" in extracted
            assert "Осевая ориентация" in extracted
            assert "thresholds" in extracted and "source_checksum" in extracted
            page = document.render(0, QSize(596, 842))
            bgr = np.frombuffer(page.bits(), dtype=np.uint8).reshape(842, 596, 4)
            assert (
                np.count_nonzero(
                    (bgr[..., 0] > bgr[..., 2].astype("int16") + 30)
                    & (bgr[..., 1] > 170)
                )
                >= 20
            )
        finally:
            document.close()

        osm_source = tmp_path / f"osm-source.{source_format}"
        osm_options = {
            "source_label": "Offline OSM extract",
            "acquisition_date": "2026-01-02",
            "categories": ["roads"],
        }
        if source_format == "gpkg":
            from pyogrio.raw import write

            write(
                osm_source,
                np.asarray(
                    [struct.pack("<BII4d", 1, 2, 2, 500010, 5499990, 500100, 5499900)],
                    dtype=object,
                ),
                [np.asarray(["service"], dtype=object)],
                ["highway"],
                layer="roads",
                driver="GPKG",
                geometry_type="LineString",
                crs="EPSG:32633",
            )
            osm_options["source_layer"] = ""
        elif source_format == "pbf":
            osm_source.write_bytes(
                (
                    Path(__file__).parents[1] / "fixtures" / "osm-context.osm.pbf"
                ).read_bytes()
            )
        else:
            from rasterio.warp import transform

            lon, lat = transform(
                "EPSG:32633", "EPSG:4326", [500010, 500100], [5499990, 5499900]
            )
            osm_source.write_text(
                json.dumps(
                    {
                        "type": "FeatureCollection",
                        "features": [
                            {
                                "type": "Feature",
                                "properties": {"highway": "service"},
                                "geometry": {
                                    "type": "LineString",
                                    "coordinates": list(zip(lon, lat, strict=True)),
                                },
                            }
                        ],
                    }
                )
            )
        osm = tmp_path / "osm-context.geojson"
        assert window.actions["osm_import"].isEnabled()
        controller.import_osm_context(osm_source, osm, osm_options)
        _wait(window)
        assert window.statusBar().currentMessage() == "Файл сохранён"
        assert window.layers.topLevelItemCount() == 3
        assert controller.map._layers[-1].kind == "osm_context"
        controller.map._request()
        for _ in range(500):
            if not controller.map._items[-1].path().isEmpty():
                break
            QCoreApplication.processEvents()
            time.sleep(0.02)
        assert not controller.map._items[-1].path().isEmpty()
        assert "OpenStreetMap contributors" in window.layers.topLevelItem(2).text(0)
        assert len(controller.snapshot["results"]) == 1
        controller.shutdown()
        assert window.close()
        reopened = ProjectWindow("ru")
        second = ProjectController(reopened)
        try:
            second.open_project(root)
            _wait(reopened)
            assert reopened.layers.topLevelItemCount() == 2
            second.open_osm_context(osm)
            _wait(reopened)
            assert reopened.layers.topLevelItemCount() == 3
            # A context file can disappear after validation. The DEM remains visible.
            osm.unlink()
            second.map.refresh()
            for _ in range(500):
                if (
                    not second.map._items[0].pixmap().isNull()
                    and not second.map._items[-1].isVisible()
                ):
                    break
                QCoreApplication.processEvents()
                time.sleep(0.02)
            assert not second.map._items[0].pixmap().isNull()
            assert not second.map._items[-1].isVisible()
            assert reopened.actions["osm_open"].isEnabled()
            second.open_osm_context(tmp_path / "missing.geojson")
            _wait(reopened)
            assert reopened.layers.topLevelItemCount() == 3
            assert not second.map._items[0].pixmap().isNull()
            rerun = tmp_path / "reopened-training.zip"
            second.export_review_dataset(updated, rerun, size=4, stride=4)
            _wait(reopened)
            with ZipFile(rerun) as bundle:
                reopened_manifest = json.loads(bundle.read("manifest.json"))
                assert reopened_manifest == manifest
        finally:
            second.shutdown()
            reopened.close()
            reopened.deleteLater()
        assert app is QApplication.instance()
    finally:
        controller.shutdown()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_switch_to_existing_snapshot_discards_new_attribution(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QDialog, QFileDialog, QLineEdit, QPushButton

    from lineament_desktop.review_dialog import review_entry

    app = QApplication.instance() or QApplication([])
    window = ProjectWindow("en")
    prior = tmp_path / "existing.json"
    window.set_review_candidate(7)

    def switch(dialog):
        title = dialog.findChild(QLineEdit, "reviewTitle")
        reviewer = dialog.findChild(QLineEdit, "reviewAuthor")
        title.setText("An abandoned new draft")
        reviewer.setText(str(uuid4()))
        dialog.findChild(QPushButton, "reviewPrevious").click()
        assert not title.isEnabled() and not reviewer.isEnabled()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", switch)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(prior), ""))
    entry = review_entry(window)
    assert entry.previous == prior
    assert entry.candidate_id == 7
    assert (entry.title, entry.reviewer_id) == ("", "")
    window.close()
    window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert app


def test_consensus_geometry_detail_shows_distinct_intermediate_vertices(
    tmp_path, monkeypatch
):
    from PySide6.QtWidgets import QDialog, QPlainTextEdit, QTableWidget

    from lineament_desktop.consensus_dialog import consensus_choices

    app = QApplication.instance() or QApplication([])
    view = ProjectWindow("en")
    states = []
    alternatives = [
        {
            "set_id": str(uuid4()),
            "status": "accepted",
            "feature_type": None,
            "geometry_version": 1,
            "field_check": False,
            "geometry": [
                (500000, 5500000),
                (500001, 5500000 + offset),
                (500002, 5500000),
            ],
        }
        for offset in (0.000001, 0.000002)
    ]
    comparison = {
        "sources": [{"reviewer_id": str(uuid4())}, {"reviewer_id": str(uuid4())}],
        "rows": [{"candidate_id": 1, "disputed": True, "alternatives": alternatives}],
    }

    def inspect(dialog):
        if (table := dialog.findChild(QTableWidget)) is not None:
            table.cellDoubleClicked.emit(0, 1)
            table.cellDoubleClicked.emit(0, 2)
        else:
            states.append(dialog.findChild(QPlainTextEdit).toPlainText())
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(QDialog, "exec", inspect)
    try:
        assert (
            consensus_choices(
                view, comparison, (tmp_path / "a.json", tmp_path / "b.json")
            )
            is None
        )
        assert ["2. 500001, 5500000.000001", "2. 500001, 5500000.000002"] == [
            item.splitlines()[1] for item in states
        ]
        assert app is QApplication.instance()
    finally:
        view.close()
        view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_finishing_a_preview_during_shutdown_does_not_open_a_dialog(
    monkeypatch, tmp_path
):
    from tempfile import TemporaryDirectory

    app = QApplication.instance() or QApplication([])
    view = ProjectWindow("en")
    controller = ProjectController(view)
    stage = TemporaryDirectory(dir=tmp_path)
    staged = tmp_path / stage.name / "comparison.json"
    staged.write_text("{}", encoding="utf-8")
    controller._consensus_preview = stage, staged, ()
    controller._closing = True

    def unexpected(*args):
        pytest.fail("A consensus dialog opened during shutdown")

    import pytest

    monkeypatch.setattr(presentation, "consensus_choices", unexpected)
    try:
        controller._finish_consensus_preview()
        assert not staged.exists()
        assert app is QApplication.instance()
    finally:
        controller.shutdown()
        view.close()
        view.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_ccr007_desktop_catalog_registers_and_exports_selected_revision(
    training_project, tmp_path, monkeypatch
):
    from time import monotonic, sleep

    from PySide6.QtWidgets import QFileDialog, QInputDialog

    def wait_for_catalog(view):
        deadline = monotonic() + 30
        while view._busy and monotonic() < deadline:
            QCoreApplication.processEvents()
            sleep(0.01)
        assert not view._busy, view.statusBar().currentMessage()

    project, _, _, review, snapshot, _ = training_project
    while project.snapshot()["format_version"] != "2.3":
        project.migrate(confirmed=True)
    view = ProjectWindow("en")
    controller = ProjectController(view)
    try:
        controller.open_project(project.root)
        wait_for_catalog(view)
        action = view.actions["artifact_catalog"]
        assert action.isEnabled()
        choices = iter(
            (
                view.text["catalog_add_review"],
                view.text["catalog_dataset"],
                f"{review.id} · 1",
            )
        )
        monkeypatch.setattr(
            QInputDialog, "getItem", lambda *args: (next(choices), True)
        )
        monkeypatch.setattr(
            QFileDialog, "getOpenFileName", lambda *args: (str(snapshot), "")
        )
        action.trigger()
        wait_for_catalog(view)
        assert view.statusBar().currentMessage() == view.text["artifact_saved"]
        output = tmp_path / "historical-desktop.zip"
        monkeypatch.setattr(presentation, "chip_settings", lambda *args: (8, 8))
        monkeypatch.setattr(
            QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(output), "")
        )
        action.trigger()
        wait_for_catalog(view)
        with ZipFile(output) as archive:
            saved = json.loads(archive.read("manifest.json"))
        assert saved["annotation_set_id"] == str(review.id)
        assert saved["annotation_set_revision"] == 1
    finally:
        controller.shutdown()
        view.close()
        view.deleteLater()
        QCoreApplication.sendPostedEvents(view, QEvent.Type.DeferredDelete)


@pytest.mark.parametrize("language", ["ru", "en"])
def test_chip_grid_rejects_impossible_split_and_recovers(monkeypatch, language):
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QSpinBox

    from lineament_desktop.review_dialog import DatasetSnapshot, chip_settings

    app = QApplication.instance() or QApplication([])
    view = ProjectWindow(language)
    summary = DatasetSnapshot(
        "review.json", "Review", 1, dict.fromkeys(ReviewStatus, 0), 0, 256, 256
    )

    def configure(dialog):
        size, stride = dialog.findChildren(QSpinBox)
        ok = dialog.findChild(QDialogButtonBox).button(
            QDialogButtonBox.StandardButton.Ok
        )
        preview = dialog.findChild(QLabel, "chipPlan")
        assert not ok.isEnabled()
        size.setValue(32)
        assert not ok.isEnabled()
        assert preview.text() == view.text["chip_invalid"].format(width=256, height=256)
        size.setValue(16)
        assert stride.value() == 16 and ok.isEnabled()
        assert preview.text() == view.text["chip_plan"].format(
            width=256, height=256, train=160, validation=16, test=16
        )
        stride.setValue(1)
        assert not ok.isEnabled()
        stride.setValue(16)
        assert ok.isEnabled()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(QDialog, "exec", configure)
    try:
        assert chip_settings(view, summary) == (16, 16)
    finally:
        view.close()
        view.deleteLater()
        app.processEvents()


def test_chip_grid_rejects_excess_pixels_even_when_chip_count_fits():
    from lineament_core.infrastructure.data.dataset_export import plan_dataset_export

    with pytest.raises(ValueError, match="bounded output size"):
        plan_dataset_export(10000, 10000, size=256, stride=256)
