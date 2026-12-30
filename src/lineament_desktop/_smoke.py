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
    if any(root.parent.glob("smoke-*")) or (root.parent / "Научный отчёт.pdf").exists():
        raise FileExistsError("Use a fresh smoke output directory")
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
            if algorithm == "canny_hough":
                single = root.parent / "smoke-single.geojson"
                view.ensemble_distance.setValue(6)
                controller.export_ensemble(single)
                _until(application, lambda: not view._busy, "single detection")
                data = json.loads(single.read_bytes())
                assert (
                    data["features"] and data["lineament_ensemble"]["mode"] == "single"
                )
                assert len(data["lineament_ensemble"]["runs"]) == 1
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
        # Extend the six original maps only after checking all six on reopen.
        # Keep the native run and add both a second scale and a refined result.
        reopened.algorithm.setCurrentIndex(reopened.algorithm.findData("canny_hough"))
        for scale, refine in ((2, False), (0, True)):
            reopened.scale_factor.setValue(scale)
            reopened.refine_lines.setChecked(refine)
            prior = {r["id"] for r in second.snapshot["results"]}
            second.run_selected()
            _until(application, lambda: not reopened._busy, "comparison run")
            (new,) = (r for r in second.snapshot["results"] if r["id"] not in prior)
            record = new["provenance"]
            assert record["algorithm"] == "canny_hough"
            assert record["output"]["feature_count"] == 1
            if refine:
                assert record["algorithm_version"] == "1.2.0"
                assert record["parameters"]["postprocess"]
            else:
                assert record["parameters"]["scale"]["factor"] == 2

        reopened.ensemble_distance.setValue(6)
        ensemble = root.parent / "smoke-ensemble.geojson"
        second.export_ensemble(ensemble)
        _until(application, lambda: not reopened._busy, "ensemble comparison")
        collection = json.loads(ensemble.read_bytes())
        summary = collection["lineament_ensemble"]
        assert collection["features"] and summary["mode"] == "ensemble"
        assert {r["scale"] for r in summary["runs"]} == {"1", "2"}
        assert len(summary["runs"]) == 6
        assert {r["id"] for r in summary["runs"]} == {
            r["id"] for r in second.snapshot["results"] if r["path"].endswith(".gpkg")
        }
        reopened.support_sigma.setValue(2)
        reopened.support_cutoff.setValue(6)
        reopened.support_full.setChecked(True)
        maps = root.parent / "smoke-support.zip"
        second.export_support(maps)
        _until(application, lambda: not reopened._busy, "four-component support")
        with ZipFile(maps) as archive:
            metadata = json.loads(archive.read("metadata.json"))
            assert metadata["weights"] == dict.fromkeys("IDSM", 0.25)
            assert metadata["disabled_components"] == []
            assert archive.testzip() is None
            for component in ("DEM", "I", "D", "S", "M"):
                assert archive.getinfo(f"LSM_{component}.tif").file_size > 0
        stats = root.parent / "smoke-statistics.zip"
        second.export_statistics(stats)
        _until(application, lambda: not reopened._busy, "structural analysis")
        with ZipFile(stats) as archive:
            assert json.loads(archive.read("statistics.json"))["count"] > 0
            assert len(archive.read("line-geometry.csv").splitlines()) > 1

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
        accepted = review.read_bytes()
        revised = root.parent / "smoke-rejected.json"
        second.save_review(
            ReviewEntry(1, "", "", ReviewStatus.REJECTED, "", False, review),
            revised,
        )
        _until(application, lambda: not reopened._busy, "second expert snapshot")
        decisions = json.loads(revised.read_bytes())
        assert decisions["id"] == json.loads(accepted)["id"]
        assert [(d["revision"], d["status"]) for d in decisions["decisions"]] == [
            (1, "accepted"),
            (2, "rejected"),
        ]
        assert review.read_bytes() == accepted
        # The dataset must follow the selected older snapshot, not the latest one.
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
        assert len(previous_results) == 8
        assert previous_results <= {row["id"] for row in second.snapshot["results"]}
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
                "review_dataset": "passed",
                "pdf_report": "passed",
                "comparison_results": 2,
                "ensemble_support_statistics": "passed",
                "batch_results": len(batch),
            }
        )
    )
    return 0
