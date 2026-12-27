"""UI-C user profiles never enter the scientific project or worker state."""

import pytest
from PySide6.QtCore import QByteArray, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from lineament_desktop import preferences
from lineament_desktop.workspace import ProjectWindow


@pytest.fixture
def windows(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    settings = tmp_path / "Панели.ini"
    monkeypatch.setattr(
        preferences,
        "_store",
        lambda: QSettings(str(settings), QSettings.Format.IniFormat),
    )
    opened = []

    def create(language="ru"):
        view = ProjectWindow(language)
        opened.append(view)
        view.show()
        view.activateWindow()
        app.processEvents()
        view.layouts.start_session()
        return view

    yield create
    for view in opened:
        view.finish_busy()
        view.close()
        view.deleteLater()
    app.processEvents()


def test_session_and_named_layout_across_languages(windows, monkeypatch):
    view = windows()
    layout = view.layouts
    view.processing_dock.hide()
    view.review_dock.show()
    view.properties_dock.setFloating(True)
    monkeypatch.setattr(
        QInputDialog, "getText", lambda *args: ("Карты / DEM & GPS", True)
    )
    layout._save_as()
    layout.reset()
    assert view.processing_dock.isVisible()
    assert not view.review_dock.isVisible()
    assert not view.properties_dock.isFloating()
    monkeypatch.setattr(
        QMessageBox, "question", lambda *args: QMessageBox.StandardButton.No
    )
    layout._save_as()
    view.navigation_dock.hide()
    view.close()
    other = windows("en")
    assert other.navigation_dock.isHidden()
    assert other.processing_dock.isVisible()
    other.layouts._list_profiles()
    (profile,) = other.layouts.profiles.actions()
    assert profile.text() == "Карты / DEM && GPS"
    profile.trigger()
    assert other.navigation_dock.isVisible()
    assert other.processing_dock.isHidden()
    assert other.review_dock.isVisible()
    assert other.properties_dock.isFloating()
    assert other.project is None
    assert all(key.startswith("layout/") for key in preferences._store().allKeys())


def test_focus_exit_busy_and_restore(windows):
    view = windows()
    view.set_controller_ready(True)
    view.show_busy("Worker", can_cancel=True)
    layout = view.layouts
    view.properties_dock.hide()
    QTest.keyClick(view, Qt.Key.Key_F11)
    assert layout.map_only.isChecked()
    assert all(d.isHidden() for d in layout.docks)
    assert view.actions["cancel"].isEnabled()
    assert not view.close()
    assert not preferences._store().contains(layout.SESSION)
    view.properties_dock.toggleViewAction().trigger()
    assert not layout.map_only.isChecked()
    assert view.properties_dock.isVisible() and view.processing_dock.isVisible()
    layout.map_only.trigger()
    view.settings_link.trigger()
    assert view.preferences.isVisible() and view.navigation_dock.isVisible()
    assert not layout.map_only.isChecked()
    view.finish_busy()
    view.processing_dock.hide()
    layout.map_only.trigger()
    view.close()
    other = windows()
    assert other.navigation_dock.isVisible() and other.processing_dock.isHidden()


def test_invalid_local_state_and_lost_monitor(windows):
    preferences._store().setValue("layout/last", QByteArray(b"broken"))
    view = windows()
    assert view.navigation_dock.isVisible() and view.processing_dock.isVisible()
    dock = view.processing_dock
    dock.setFloating(True)
    dock.move(60000, 60000)
    view.layouts._screen_removed()
    QApplication.processEvents()
    assert not dock.isFloating() and dock.isVisible()


def test_reset_uses_active_workspace_without_reloading_settings(windows):
    view = windows()
    review = view.workspace_menu.findChild(type(view.settings_link), "ws.review")
    review.trigger()
    view.review_dock.close()
    view.layouts.reset()
    assert view.review_dock.isVisible() and review.isChecked()
    view.settings_link.trigger()
    view.preferences.start.setCurrentIndex(2)
    view.layouts.reset()
    assert not view.review_dock.isVisible()
    assert view.preferences.start.currentIndex() == 2
