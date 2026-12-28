"""Per-user startup preferences, independent of project storage and Worker state."""

import platform

from PySide6.QtCore import QSettings, Signal, qVersion
from PySide6.QtWidgets import QComboBox, QFormLayout, QLabel, QPushButton, QWidget


def _store():
    prefs = QSettings(
        QSettings.Format.IniFormat,
        QSettings.Scope.UserScope,
        "LineamentStudio",
        "Desktop",
    )
    prefs.setFallbacksEnabled(False)
    return prefs


def startup_preferences():
    prefs = _store()
    language = prefs.value("language")
    workspace = prefs.value("workspace")
    return (
        language if language in ("ru", "en") else "ru",
        workspace if isinstance(workspace, str) else "",
    )


def startup_theme():
    value = _store().value("theme")
    return value if value in ("dark", "light") else "system"


class Preferences(QWidget):
    theme_saved = Signal(str)

    def __init__(self, language, workspaces):
        super().__init__()
        self.ru = language == "ru"
        form = QFormLayout(self)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        self.language = QComboBox()
        self.language.addItem("Русский", "ru")
        self.language.addItem("English", "en")
        form.addRow("Язык" if self.ru else "Language", self.language)
        self.start = QComboBox()
        for title, key in workspaces:
            self.start.addItem(title, key)
        form.addRow("При запуске" if self.ru else "Start in", self.start)
        self.theme = QComboBox()
        for key, en, ru in (
            ("system", "System", "Системная"),
            ("dark", "Dark", "Тёмная"),
            ("light", "Light", "Светлая"),
        ):
            self.theme.addItem(ru if self.ru else en, key)
        label = "Тема" if self.ru else "Theme"
        self.theme.setAccessibleName(label)
        form.addRow(label, self.theme)
        self.save = QPushButton("Сохранить" if self.ru else "Save")
        form.addRow(self.save)
        self.feedback = QLabel()
        self.feedback.setWordWrap(True)
        form.addRow(self.feedback)
        form.addRow(QLabel(f"Python {platform.python_version()} · Qt {qVersion()}"))
        notices = QLabel(
            "Лицензии сборки находятся в папке THIRD_PARTY_NOTICES рядом с EXE."
            if self.ru
            else "Bundle licenses are in THIRD_PARTY_NOTICES next to the EXE."
        )
        notices.setWordWrap(True)
        form.addRow(notices)
        self.save.clicked.connect(self._save)
        self.theme.currentIndexChanged.connect(self.feedback.clear)
        self.start.currentIndexChanged.connect(self.feedback.clear)
        self.language.currentIndexChanged.connect(self.feedback.clear)

    def load(self):
        self.theme.setCurrentIndex(self.theme.findData(startup_theme()))
        language, workspace = startup_preferences()
        self.language.setCurrentIndex(self.language.findData(language))
        self.start.setCurrentIndex(max(0, self.start.findData(workspace)))

    def _save(self):
        prefs = _store()
        prefs.setValue("language", self.language.currentData())
        prefs.setValue("workspace", self.start.currentData())
        prefs.setValue("theme", self.theme.currentData())
        prefs.sync()
        if prefs.status() != QSettings.Status.NoError:
            self.feedback.setText(
                "Не удалось записать настройки." if self.ru else "Cannot save settings."
            )
            return
        self.theme_saved.emit(self.theme.currentData())
        self.feedback.setText(
            "Тема применена. Язык и рабочая область — при следующем запуске."
            if self.ru
            else "Theme applied. Language and workspace apply at next launch."
        )
