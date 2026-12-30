"""Window colours are local preferences, independent of raster/vector symbology."""

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication

from lineament_desktop import preferences
from lineament_desktop.map_canvas import MapCanvas
from lineament_desktop.workspace import ProjectWindow


@pytest.mark.parametrize("language", ["en", "ru"])
def test_themes_preserve_canvas_and_global_palette(tmp_path, monkeypatch, language):
    app = QApplication.instance() or QApplication([])
    path = tmp_path / "Локальные настройки.ini"
    monkeypatch.setattr(
        preferences, "_store", lambda: QSettings(str(path), QSettings.Format.IniFormat)
    )
    preferences._store().setValue("theme", "unknown")
    original = app.palette()
    view = ProjectWindow(language)
    canvas = MapCanvas()
    view.set_map_canvas(canvas)
    brush = canvas.backgroundBrush()
    view.show()
    try:
        view.settings_link.trigger()
        settings = view.preferences
        assert settings.theme.currentData() == "system"
        # Windows can resolve QMenu against a different native palette than
        # QApplication. Require every widget to recover its own complete palette.
        app.processEvents()
        native = {
            w: w.palette()
            for w in (
                view,
                view.workspace_menu,
                view.navigation_dock,
                settings.theme,
                view.job_error,
            )
        }
        role = QPalette.ColorRole
        for key, bg, ink in [
            ("dark", "#0e1921", "#edf5f8"),
            ("light", "#eef4f7", "#142c39"),
        ]:
            settings.theme.setCurrentIndex(settings.theme.findData(key))
            settings.save.click()
            app.processEvents()
            assert preferences.startup_theme() == key
            for widget in (
                view,
                view.workspace_menu,
                view.navigation_dock,
                settings.theme,
            ):
                assert widget.palette().color(role.Window).name() == bg
                assert widget.palette().color(role.Text).name() == ink
            assert view.job_error.palette().color(role.ButtonText).name() == (
                "#ffd08c" if key == "dark" else "#904011"
            )
            assert view.palette().color(role.Highlight).name() == (
                "#77ddff" if key == "dark" else "#005695"
            )
            assert settings.theme.palette().color(
                QPalette.ColorGroup.Disabled, role.Text
            ).name() == ("#a9bfce" if key == "dark" else "#486173")
            assert view.central.currentWidget() is canvas
            assert canvas.backgroundBrush() == brush
            assert app.palette() == original
            reopened = ProjectWindow(language)
            try:
                assert reopened.palette().color(role.Window).name() == bg
            finally:
                reopened.close()
                reopened.deleteLater()
        settings.theme.setCurrentIndex(0)
        settings.save.click()
        assert view.palette().color(role.Window) == original.color(role.Window)
        assert preferences.startup_theme() == "system"
        app.processEvents()
        for widget, before in native.items():
            assert widget.palette() == before, type(widget).__name__
            assert widget.palette().resolveMask() == before.resolveMask()
        assert app.palette() == original
    finally:
        canvas.shutdown()
        view.close()
        view.deleteLater()
        app.processEvents()
