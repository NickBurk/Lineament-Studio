"""Application entry point composes Qt, controller and bundled Worker mode."""

import subprocess
import sys

from PySide6.QtWidgets import QApplication

from lineament_core.wire import decode_version_offer
from lineament_desktop.__main__ import main
from lineament_desktop.workspace import ProjectWindow


def test_worker_mode_exposes_existing_jsonl_probe():
    run = subprocess.run(
        [sys.executable, "-m", "lineament_desktop", "--worker", "--probe"],
        capture_output=True,
        check=True,
        timeout=10,
    )
    assert decode_version_offer(run.stdout) == ("1.0",)


def test_composed_qt_entry_point_exits_cleanly(monkeypatch):
    application = QApplication.instance() or QApplication([])
    monkeypatch.setattr(QApplication, "exec", lambda self: 0)
    assert main(["--lang", "ru"]) == 0
    windows = [
        item
        for item in application.topLevelWidgets()
        if isinstance(item, ProjectWindow)
    ]
    assert windows
    assert windows[-1].actions["run"].text() == "Запустить алгоритм"
    assert windows[-1].close()
