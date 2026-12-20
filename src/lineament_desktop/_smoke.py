"""Internal bundle acceptance path through the real Qt controller."""

import json
import platform
import sys
import time
from pathlib import Path
from zipfile import ZipFile

from PySide6.QtWidgets import QApplication, QGraphicsPathItem

from lineament_core.review import ReviewStatus

from .controller import ProjectController
from .review_dialog import ReviewEntry
from .workspace import ProjectWindow


def _until(application, predicate, label):
    deadline = time.monotonic() + 60
    while not predicate():
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Desktop smoke timed out: {label}")
        application.processEvents()
        time.sleep(0.01)


def main(arguments):
    if len(arguments) != 2:
        raise ValueError("Expected source GeoTIFF and new project folder")
    import pyogrio
    import rasterio

    with rasterio.Env() as env:
        raster = set(env.drivers())
    vector = set(pyogrio.list_drivers())
    if {"netCDF", "HDF4", "HDF4Image"} & (raster | vector):
        raise RuntimeError("Unexpected GDAL input driver enabled")
    if "GTiff" not in raster or not {"GPKG", "GeoJSON", "ESRI Shapefile"} <= vector:
        raise RuntimeError("Missing required GDAL input driver")

    source, root = map(Path, arguments)
    application = QApplication.instance() or QApplication([sys.argv[0]])
    view = ProjectWindow("ru")
    view.show()
    worker_command = (
        (sys.executable, "--worker")
        if getattr(sys, "frozen", False)
        else (sys.executable, "-m", "lineament_desktop", "--worker")
    )

    algorithms = ("hillshade", "slope", "canny_hough", "log_hough", "lsd", "edlines")

    def ready(canvas):
        items = canvas._items
        return len(items) == len(algorithms) + 1 and all(
            not item.path().isEmpty()
            if isinstance(item, QGraphicsPathItem)
            else not item.pixmap().isNull()
            for item in items
        )

    controller = ProjectController(view, worker_command=worker_command)
    try:
        controller.new_project(root)
        _until(application, lambda: not view._busy, "project create")
        assert (root / "project.lspx").is_file()
        controller.import_dem(source, "copy")
        _until(
            application, lambda: not view._busy and view.dem.count() == 1, "DEM import"
        )
        # Exercise the same detached whole-DEM export in both distribution forms.
        native = root.parent / "вся-цмр.gpkg"
        view.algorithm.setCurrentIndex(view.algorithm.findData("canny_global"))
        assert view.actions["export_global"].isEnabled()
        controller.export_global_detection(native)
        _until(application, lambda: not view._busy, "whole-DEM GeoPackage")
        info = pyogrio.read_info(native)
        assert info["features"] > 0
        with rasterio.open(source) as dem:
            assert dem.crs == rasterio.crs.CRS.from_user_input(info["crs"])
        parameters = json.loads(info["dataset_metadata"]["LINEAMENT_GLOBAL_DETECTION"])
        assert parameters["hough"]["min_votes"] == view.global_min_votes.value()
        assert not controller.snapshot["results"]
        for expected, algorithm in enumerate(algorithms, 1):
            view.algorithm.setCurrentIndex(view.algorithm.findData(algorithm))
            view.tile.setValue(64)
            controller.run_selected()
            _until(
                application,
                lambda: (
                    not view._busy and len(controller.snapshot["results"]) == expected
                ),
                algorithm,
            )
        _until(
            application,
            lambda: ready(controller.map),
            "map preview",
        )
        assert view.close()
    finally:
        controller.shutdown()

    reopened = ProjectWindow("ru")
    second = ProjectController(reopened, worker_command=worker_command)
    reopened.show()
    try:
        second.open_project(root)
        _until(application, lambda: not reopened._busy, "project reopen")
        assert reopened.layers.topLevelItemCount() == len(algorithms) + 1
        assert len(second.snapshot["results"]) == len(algorithms)
        _until(
            application,
            lambda: ready(second.map),
            "reopened map preview",
        )
        index = next(
            i
            for i, item in enumerate(
                second.snapshot["results"], len(second.snapshot["assets"])
            )
            if item["provenance"]["algorithm"] == "edlines"
        )
        reopened.layers.setCurrentItem(reopened.layers.topLevelItem(index))
        destination = root.parent / "smoke-lines.geojson"
        second.export_selected(destination)
        _until(application, lambda: not reopened._busy, "GeoJSON export")
        exported = json.loads(destination.read_text(encoding="utf-8"))
        assert exported["features"]
        assert exported["lineament_detection"]["detector"] == "edlines"
        review = root.parent / "smoke-review.json"
        second.save_review(
            ReviewEntry(1, "Smoke review", "", ReviewStatus.ACCEPTED, "", False, None),
            review,
        )
        _until(application, lambda: not reopened._busy, "expert snapshot")
        archive = root.parent / "smoke-dataset.zip"
        second.export_review_dataset(review, archive, size=4, stride=4)
        _until(application, lambda: not reopened._busy, "training dataset")
        with ZipFile(archive) as bundle:
            manifest = json.loads(bundle.read("manifest.json"))
            assert manifest["annotation_set_revision"] == 1
            assert {row["split"] for row in manifest["samples"]} == {
                "train",
                "validation",
                "test",
            }
            assert any(
                row["status"] == "accepted" for row in manifest["annotations"].values()
            )
        report = root.parent / "Научный отчёт.pdf"
        second.export_scientific_report(report)
        _until(application, lambda: not reopened._busy, "PDF report")
        assert report.read_bytes().startswith(b"%PDF-")

        previous_results = {row["id"] for row in second.snapshot["results"]}
        second.import_dem(source, "reference")
        _until(
            application,
            lambda: not reopened._busy and reopened.dem.count() == 2,
            "reference DEM",
        )
        reopened.algorithm.setCurrentIndex(reopened.algorithm.findData("slope"))
        reopened.tile.setValue(64)
        reopened.actions["batch"].trigger()
        _until(application, lambda: not reopened._busy, "batch complete")
        second.open_project(root)
        _until(application, lambda: not reopened._busy, "batch project reopen")
        batch = [
            row
            for row in second.snapshot["results"]
            if row["id"] not in previous_results
        ]
        assert len(batch) == 2
        assert {row["provenance"]["algorithm"] for row in batch} == {"slope"}
        assert {row["source_id"] for row in batch} == {
            item["asset_id"] for item in second.snapshot["assets"]
        }
        assert {item["storage_mode"] for item in second.snapshot["assets"]} == {
            "copy",
            "reference",
        }
        assert reopened.close()
    finally:
        second.shutdown()
    print(
        json.dumps(
            {
                "project": str(root),
                "python": platform.python_version(),
                "results": len(algorithms),
                "preview": "passed",
                "driver_policy": "passed",
                "gpkg_features": int(info["features"]),
                "review_dataset": "passed",
                "pdf_report": "passed",
                "batch_results": len(batch),
            }
        )
    )
    return 0
