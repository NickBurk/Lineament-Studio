"""Application entry point composes Qt, controller and bundled Worker mode."""

import gc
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
    before = set(application.topLevelWidgets())
    seen = []

    def inspect_window(self):
        windows = [
            item
            for item in self.topLevelWidgets()
            if isinstance(item, ProjectWindow) and item not in before
        ]
        assert len(windows) == 1
        assert windows[0].actions["run"].text() == "Запустить алгоритм"
        seen.append(windows[0])
        return 0

    monkeypatch.setattr(QApplication, "exec", inspect_window)
    assert main(["--lang", "ru"]) == 0
    assert seen and seen[0] not in application.topLevelWidgets()
    seen.clear()
    gc.collect()
