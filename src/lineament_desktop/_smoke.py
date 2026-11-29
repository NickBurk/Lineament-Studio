"""Internal bundle acceptance path through the real Qt controller."""

import json
import sys
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication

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
    controller = ProjectController(view, worker_command=worker_command)
    try:
        controller.new_project(root)
        _until(application, lambda: not view._busy, "project create")
        assert (root / "project.lspx").is_file()
        controller.import_dem(source, "copy")
        _until(
            application, lambda: not view._busy and view.dem.count() == 1, "DEM import"
        )
        for algorithm in ("hillshade", "slope"):
            view.algorithm.setCurrentIndex(0 if algorithm == "hillshade" else 1)
            view.tile.setValue(3)
            controller.run_selected()
            expected = 1 if algorithm == "hillshade" else 2
            _until(
                application,
                lambda: (
                    not view._busy and len(controller.snapshot["results"]) == expected
                ),
                algorithm,
            )
        _until(
            application,
            lambda: (
                len(controller.map._items) == 3
                and all(not item.pixmap().isNull() for item in controller.map._items)
            ),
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
        assert reopened.layers.topLevelItemCount() == 3
        assert len(second.snapshot["results"]) == 2
        _until(
            application,
            lambda: (
                len(second.map._items) == 3
                and all(not item.pixmap().isNull() for item in second.map._items)
            ),
            "reopened map preview",
        )
        assert reopened.close()
    finally:
        second.shutdown()
    print(json.dumps({"project": str(root), "results": 2, "preview": "passed"}))
    return 0
