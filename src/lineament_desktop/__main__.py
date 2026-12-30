"""Run Lineament Studio or its bundled single-job Worker process."""

import argparse
import os
import sys
from pathlib import Path


def _restrict_gdal_drivers():
    # Set before either private GDAL runtime is imported, including in child jobs.
    # GDAL accepts comma lists (including names with spaces) or space lists.
    value = os.environ.get("GDAL_SKIP", "")
    names = value.split(",") if "," in value else value.split()
    existing = [name.strip() for name in names if name.strip()]
    excluded = ("netCDF", "HDF4", "HDF4Image")
    os.environ["GDAL_SKIP"] = ",".join(dict.fromkeys([*existing, *excluded]))


def main(argv=None):
    _restrict_gdal_drivers()
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments and arguments[0] == "--worker":
        from lineament_core.worker import main as worker_main

        from .report_pdf import write_pdf

        previous = sys.argv
        try:
            sys.argv = [previous[0], *arguments[1:]]
            return int(worker_main(pdf_writer=write_pdf))
        finally:
            sys.argv = previous

    if arguments and arguments[0] == "--qgis-process":
        from lineament_core.qgis_bridge import main as qgis_main

        return int(qgis_main(arguments[1:]))

    if arguments and arguments[0] == "--smoke-desktop":
        from ._smoke import main as smoke_main

        return smoke_main(arguments[1:])

    parser = argparse.ArgumentParser(prog="lineament-studio")
    parser.add_argument("project", nargs="?", type=Path)
    parser.add_argument("--lang", choices=("ru", "en"))
    options = parser.parse_args(arguments)

    from PySide6.QtWidgets import QApplication

    from .preferences import startup_preferences
    from .shell_language import RussianControls

    application = QApplication.instance() or QApplication([sys.argv[0]])
    language, start = startup_preferences()
    language = options.lang or language
    translator = RussianControls() if language == "ru" else None
    if translator is not None:
        application.installTranslator(translator)
    try:
        return _run_desktop(application, language, start, options.project)
    finally:
        if translator is not None:
            application.removeTranslator(translator)


def _run_desktop(application, language, start, path):
    from PySide6.QtCore import QCoreApplication, QEvent

    from .controller import ProjectController
    from .workspace import ProjectWindow

    window = ProjectWindow(language)
    window.workspace.setCurrentIndex(max(0, window.preferences.start.findData(start)))
    worker_command = (
        (sys.executable, "--worker")
        if getattr(sys, "frozen", False)
        else (sys.executable, "-m", "lineament_desktop", "--worker")
    )
    controller = ProjectController(window, worker_command=worker_command)
    if path is not None:
        controller.open_project(path.parent if path.suffix == ".lspx" else path)
    window.show()
    try:
        window.layouts.start_session()
        return application.exec()
    finally:
        controller.shutdown()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(window, QEvent.Type.DeferredDelete)


if __name__ == "__main__":
    raise SystemExit(main())
