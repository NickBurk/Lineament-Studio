"""Internal bundle acceptance path through the real Qt controller."""

import json
import sys
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication, QGraphicsPathItem

from .controller import ProjectController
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
    source, root = map(Path, arguments)
    application = QApplication.instance() or QApplication([sys.argv[0]])
    view = ProjectWindow("ru")
    view.show()
    worker_command = (
        (sys.executable, "--worker")
        if getattr(sys, "frozen", False)
        else (sys.executable, "-m", "lineament_core.worker")
    )

    def ready(canvas):
        items = canvas._items
        return len(items) == 4 and all(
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
        for expected, algorithm in enumerate(("hillshade", "slope", "canny_hough"), 1):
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
        assert reopened.layers.topLevelItemCount() == 4
        assert len(second.snapshot["results"]) == 3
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
            if item["provenance"]["algorithm"] == "canny_hough"
        )
        reopened.layers.setCurrentItem(reopened.layers.topLevelItem(index))
        destination = root.parent / "smoke-lines.geojson"
        second.export_selected(destination)
        _until(application, lambda: not reopened._busy, "GeoJSON export")
        assert json.loads(destination.read_text(encoding="utf-8"))["features"]
        assert reopened.close()
    finally:
        second.shutdown()
    print(json.dumps({"project": str(root), "results": 3, "preview": "passed"}))
    return 0
