"""Exercise the actual Qt translation lookup and the two shell dictionaries."""

from string import Formatter

from PySide6.QtWidgets import QApplication, QDialogButtonBox

from lineament_desktop import __main__ as desktop
from lineament_desktop.shell_language import ROUTES
from lineament_desktop.workspace import ProjectWindow, _TEXT


def test_shell_translation_scope_and_standard_buttons(monkeypatch):
    app = QApplication.instance() or QApplication([])
    button = QDialogButtonBox.StandardButton

    def inspect(application, language, start, path):
        box = QDialogButtonBox(button.Yes | button.No | button.Cancel)
        assert [
            box.button(b).text().replace("&", "")
            for b in (button.Yes, button.No, button.Cancel)
        ] == (["Да", "Нет", "Отмена"] if language == "ru" else ["Yes", "No", "Cancel"])
        assert application.translate("project", "Cancel") == "Cancel"
        window = ProjectWindow(language)
        try:
            routes = window.workspace_menu.actions()
            assert [a.objectName() for a in routes] == list(ROUTES)
            assert [a.text() for a in routes] == [
                pair[0 if language == "ru" else 1] for pair in ROUTES.values()
            ]
            assert window.preferences.start.findData("Detection Studio") >= 0
        finally:
            window.close()
            window.deleteLater()
            app.processEvents()
        return 0

    monkeypatch.setattr(desktop, "_run_desktop", inspect)
    for lang in ("ru", "en"):
        assert desktop.main(["--lang", lang]) == 0
        assert app.translate("QPlatformTheme", "Cancel") == "Cancel"


def test_shell_dictionaries_have_matching_substitutions():
    ru, en = _TEXT["ru"], _TEXT["en"]
    assert ru.keys() == en.keys()

    def placeholders(message):
        return sorted(
            (key, spec, conversion)
            for _, key, spec, conversion in Formatter().parse(message)
            if key is not None
        )

    for key in ru:
        assert ru[key].strip() and en[key].strip(), key
        assert placeholders(ru[key]) == placeholders(en[key]), key
