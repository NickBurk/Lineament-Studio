"""Reproduce the UI shell acceptance path on a fresh fixture, optionally with a frozen Worker."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QGraphicsPathItem

from lineament_core.review import ReviewStatus
from lineament_desktop._smoke import _until
from lineament_desktop.controller import ProjectController
from lineament_desktop.review_dialog import ReviewEntry
from lineament_desktop.workspace import ProjectWindow


def check(source, work, exe=None):
    if not __debug__:
        raise RuntimeError("Enable assertions for QA")
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    work.mkdir(parents=True, exist_ok=False)
    images = work / "qt"
    images.mkdir()
    root = work / "Проект"
    original = hashlib.sha256(source.read_bytes()).digest()
    worker = (str(exe), "--worker") if exe else None

    def open_window():
        window = ProjectWindow("ru")
        controller = ProjectController(window, worker_command=worker)
        window.resize(1580, 1000)
        window._set_theme("light")
        window.show()
        window.activateWindow()
        app.processEvents()
        return window, controller

    def route(name):
        index = w.workspace.findData("ws." + name, Qt.ItemDataRole.UserRole + 1)
        assert index >= 0
        w.workspace_menu.actions()[index].trigger()
        assert w.workspace.currentIndex() == index

    def capture(name):
        QTest.qWait(120)
        assert w.grab().save(str(images / (name + ".png")))

    def perform(label, start):
        start()
        _until(app, lambda: not w._busy, label)
        print(label, w.statusBar().currentMessage(), flush=True)

    def export(method, filename):
        target = work / filename
        perform(filename, lambda: method(target))
        assert target.stat().st_size
        return target

    def choose(key):
        index = w.algorithm.findData(key)
        assert index >= 0
        w.algorithm.setCurrentIndex(index)

    def run(key):
        choose(key)
        ids = {x["id"] for x in c.snapshot["results"]}
        perform(key, c.run_selected)
        (result,) = (x for x in c.snapshot["results"] if x["id"] not in ids)
        assert result["provenance"]["algorithm"] == key
        path = root / result["path"]
        assert (
            result["checksum"]
            == "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
        )
        return result

    def select():
        i = 1 + next(
            i for i, t in enumerate(c.snapshot["results"]) if t["id"] == detection["id"]
        )
        w.layers.setCurrentItem(w.layers.topLevelItem(i))
        assert c._selected_vector() == detection["id"]
        for n in range(w.layers.topLevelItemCount()):
            w.layers.topLevelItem(n).setCheckState(
                0, Qt.CheckState.Checked if n in (0, i) else Qt.CheckState.Unchecked
            )
        _until(
            app,
            lambda: (
                len(c.map._items) > i
                and isinstance(c.map._items[i], QGraphicsPathItem)
                and not c.map._items[i].path().isEmpty()
            ),
            "geometry",
        )

    w, c = open_window()
    try:
        capture("01-home")
        perform("create", lambda: c.new_project(root))
        perform("import", lambda: c.import_dem(source, "copy"))
        assert w.dem.count() == 1
        meta = c.snapshot["assets"][0]["metadata"]
        assert (meta["width"], meta["height"], meta["valid_percent"]) == (256, 192, 100)
        route("data")
        _until(
            app,
            lambda: c.map._items and not c.map._items[0].pixmap().isNull(),
            "DEM preview",
        )
        capture("02-data")
        route("detect")
        run("hillshade")
        _until(
            app,
            lambda: len(c.map._items) == 2 and not c.map._items[1].pixmap().isNull(),
            "Hillshade",
        )
        capture("03-hillshade")
        w.z_factor.setFocus()
        app.processEvents()
        QTest.keyClick(w, Qt.Key.Key_F1)
        app.processEvents()
        assert (
            w.assistant.isVisible()
            and w.z_factor.whatsThis() in w.assistant.body.text()
        )
        capture("09-help")
        QTest.keyClick(w, Qt.Key.Key_F1)
        run("slope")
        choose("canny_hough")
        w.scale_factor.setValue(2)
        detection = run("canny_hough")
        assert detection["provenance"]["output"]["feature_count"] >= 2
        assert detection["path"].endswith(".gpkg")
        w.scale_factor.setValue(0)
        w.refine_lines.setChecked(True)
        assert run("canny_hough")["provenance"]["algorithm_version"] == "1.2.0"
        w.refine_lines.setChecked(False)
        run("log_hough")
        select()
        choose("canny_hough")
        w.scale_factor.setValue(2)
        capture("04-detection")
        w._set_theme("dark")
        capture("12-dark")
        w._set_theme("light")
        w.ensemble_distance.setValue(6)
        ensemble = json.loads(
            export(c.export_ensemble, "ensemble.geojson").read_bytes()
        )
        assert (
            ensemble["lineament_ensemble"]["mode"] == "ensemble"
            and ensemble["features"]
        )
        w.ensemble_distance.setFocus()
        capture("05-ensemble")
        route("lsm")
        w.support_sigma.setValue(2)
        w.support_cutoff.setValue(6)
        w.support_full.setChecked(True)
        w.support_full.setFocus()
        with ZipFile(export(c.export_support, "lsm.zip")) as z:
            assert json.loads(z.read("metadata.json"))["weights"] == dict.fromkeys(
                "IDSM", 0.25
            )
        capture("06-support")
        route("overview")
        with ZipFile(export(c.export_statistics, "statistics.zip")) as z:
            assert z.read("line-geometry.csv") and json.loads(z.read("statistics.json"))
        capture("07-analysis")
        route("review")
        select()
        previous = None
        for i, state in [(1, ReviewStatus.ACCEPTED), (2, ReviewStatus.REJECTED)]:
            w.set_review_candidate(i)
            decision = ReviewEntry(
                i, "" if previous else "Тест", "", state, "", False, previous
            )
            previous = export(lambda p: c.save_review(decision, p), f"review-{i}.json")

        def decisions():
            return [x["status"] for x in json.loads(previous.read_bytes())["decisions"]]

        assert decisions() == ["accepted", "rejected"]
        assert len(json.loads((work / "review-1.json").read_bytes())["decisions"]) == 1
        capture("08-review")
        route("dataset")
        with ZipFile(
            export(
                lambda path: c.export_review_dataset(
                    previous, path, size=16, stride=16
                ),
                "dataset.zip",
            )
        ) as z:
            assert json.loads(z.read("manifest.json"))["annotation_set_revision"] == 2
        before = c.snapshot["results"]
        assert w.close()
    finally:
        c.shutdown()
    w, c = open_window()
    try:
        perform("open", lambda: c.open_project(root))
        assert c.snapshot["results"] == before and decisions() == [
            "accepted",
            "rejected",
        ]
        select()
        route("report")
        result = json.loads(export(c.export_selected, "export.geojson").read_bytes())
        assert (
            len(result["features"])
            == detection["provenance"]["output"]["feature_count"]
        )
        assert (
            export(c.export_scientific_report, "Отчёт.pdf")
            .read_bytes()
            .startswith(b"%PDF-")
        )
        capture("10-export")
        route("settings")
        capture("11-preferences")
        assert hashlib.sha256(source.read_bytes()).digest() == original
        print(
            "PASS",
            len(before),
            "results,",
            len(ensemble["features"]),
            "representatives. Worker",
            exe or "source",
        )
        assert w.close()
    finally:
        c.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    parser.add_argument("--exe", type=Path)
    args = parser.parse_args()
    check(
        Path(__file__).with_name("steps.tif").resolve(),
        args.work.resolve(),
        args.exe.resolve() if args.exe else None,
    )
