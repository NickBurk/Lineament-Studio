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


def test_local_startup_preferences_and_cli_override(tmp_path, monkeypatch):
    from PySide6.QtCore import QSettings

    from lineament_desktop import preferences

    app = QApplication.instance() or QApplication([])
    path = tmp_path / "настройки.ini"

    def isolated():
        return QSettings(str(path), QSettings.Format.IniFormat)

    monkeypatch.setattr(preferences, "_store", isolated)
    assert preferences.startup_preferences() == ("ru", "")
    window = ProjectWindow("ru")
    try:
        window.show()
        window.workspace.setCurrentIndex(window.workspace.count() - 1)
        assert window.preferences.isVisible() and window.layers.isHidden()
        settings = window.preferences
        settings.language.setCurrentIndex(settings.language.findData("en"))
        settings.start.setCurrentIndex(settings.start.findData("Detection Studio"))
        assert not path.exists()
        settings.save.click()
        assert "следующем запуске" in settings.feedback.text()
        assert preferences.startup_preferences() == ("en", "Detection Studio")
        assert window.language == "ru"
        window.workspace.setCurrentIndex(0)
        assert window.layers.isVisible() and settings.isHidden()
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()
    seen = []

    def inspect(self):
        for view in self.topLevelWidgets():
            if isinstance(view, ProjectWindow) and view.isVisible():
                seen.append((view.language, view.workspace.currentText()))
        return 0

    monkeypatch.setattr(QApplication, "exec", inspect)
    assert main(["--lang", "ru"]) == 0
    assert main([]) == 0
    assert seen == [("ru", "Детекция"), ("en", "Detection Studio")]
    assert preferences.startup_preferences() == ("en", "Detection Studio")
    config = isolated()
    config.setValue("workspace", "removed")
    config.setValue("language", "unknown")
    config.sync()
    assert main([]) == 0
    assert seen[-1] == ("ru", "Обзор проекта")
