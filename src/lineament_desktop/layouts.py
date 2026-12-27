"""User-local window layouts. Never read state from project documents."""

from PySide6.QtCore import QByteArray, QObject, QSettings, QTimer, Slot
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from . import preferences


class DockLayouts(QObject):
    VERSION = 1
    SESSION = "layout/last"
    PROFILES = "layout/profiles"

    def __init__(self, window, menu, docks):
        super().__init__(window)
        self.window = window
        self.docks = docks
        self.ru = window.language == "ru"
        self.standard = window.saveState(self.VERSION)
        self.previous = None
        self.persist = False
        menu.addSeparator()
        self.map_only = menu.addAction("Только карта" if self.ru else "Map focus")
        self.map_only.setCheckable(True)
        self.map_only.setShortcut("F11")
        self.map_only.toggled.connect(self._focus_map)
        for dock in docks:
            dock.toggleViewAction().triggered.connect(self._toggle_dock)
        menu.addAction(
            "Сохранить как…" if self.ru else "Save layout as…"
        ).triggered.connect(self._save_as)
        self.profiles = menu.addMenu("Компоновки" if self.ru else "Layouts")
        self.profiles.aboutToShow.connect(self._list_profiles)
        menu.addAction(
            "Стандартная компоновка" if self.ru else "Reset layout"
        ).triggered.connect(self.reset)
        QApplication.instance().screenRemoved.connect(self._screen_removed)

    def _focus_map(self, enabled):
        if enabled:
            self.previous = self.window.saveState(self.VERSION)
            for dock in self.docks:
                dock.hide()
        elif self.previous is not None:
            state, self.previous = self.previous, None
            self._restore(state)

    def _toggle_dock(self, visible):
        if self.previous is not None:
            dock = next(d for d in self.docks if d.toggleViewAction() == self.sender())
            self.leave_map()
            dock.setVisible(visible)

    def leave_map(self):
        self.map_only.setChecked(False)

    def _snapshot(self):
        if self.previous is not None:
            return self.previous
        return self.window.saveState(self.VERSION)

    def _write(self, key):
        prefs = preferences._store()
        prefs.setValue(key, self._snapshot())
        prefs.sync()
        if prefs.status() != QSettings.Status.NoError:
            self.window.statusBar().showMessage(
                "Ошибка записи компоновки" if self.ru else "Cannot save layout"
            )
            return False
        return True

    def _save_as(self):
        name, ok = QInputDialog.getText(
            self.window, self.profiles.title(), "Название" if self.ru else "Name"
        )
        if not ok:
            return
        name = name.strip()
        if not name or len(name) > 64 or not name.isprintable():
            self.window.statusBar().showMessage(
                "Введите от 1 до 64 печатных символов"
                if self.ru
                else "Enter 1–64 printable characters"
            )
            return
        key = self.PROFILES + "/" + name.encode().hex()
        if preferences._store().contains(key):
            if (
                QMessageBox.question(
                    self.window,
                    self.profiles.title(),
                    "Заменить компоновку?" if self.ru else "Replace existing layout?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
        self._write(key)

    def _list_profiles(self):
        self.profiles.clear()
        prefs = preferences._store()
        prefs.beginGroup(self.PROFILES)
        for key in prefs.childKeys():
            if not 2 <= len(key) <= 512:
                continue
            try:
                name = bytes.fromhex(key).decode()
            except ValueError:
                continue
            if name.strip() and name.isprintable() and len(name) <= 64:
                action = self.profiles.addAction(name.replace("&", "&&"))
                action.triggered.connect(lambda checked=False, k=key: self._load(k))
        if not self.profiles.actions():
            self.profiles.addAction(
                "Нет компоновок" if self.ru else "No saved layouts"
            ).setEnabled(False)

    def _load(self, key):
        self.leave_map()
        self._restore(preferences._store().value(self.PROFILES + "/" + key))

    def reset(self):
        self.leave_map()
        self._default_layout()
        self.recover()

    def _default_layout(self):
        self.window.restoreState(self.standard, self.VERSION)
        # Do not change workspace or reload unsaved startup preferences.
        self.window.review_dock.setVisible(
            self.window.actions["review_snapshot"] in self.window.toolbar.actions()
        )

    def _restore(self, state):
        if not (
            isinstance(state, QByteArray)
            and 0 < state.size() <= 1048576
            and self.window.restoreState(state, self.VERSION)
        ):
            self._default_layout()
            self.window.statusBar().showMessage(
                "Восстановлена стандартная компоновка"
                if self.ru
                else "Restored the default layout"
            )
        self.recover()

    @Slot()
    def _screen_removed(self):
        # Let Qt complete its own window relocation before inspecting coordinates.
        QTimer.singleShot(0, self, self.recover)

    def recover(self):
        """Redock floating panes whose title area is outside every remaining screen."""
        screens = [s.availableGeometry() for s in QApplication.screens()]
        if not screens:
            return
        for dock in self.docks:
            if not dock.isFloating():
                continue
            title = dock.frameGeometry()
            title.setHeight(32)
            if not any(
                title.intersected(area).width() >= 48
                and title.intersected(area).height() >= 12
                for area in screens
            ):
                dock.setFloating(False)

    def start_session(self):
        prefs = preferences._store()
        self.persist = True
        if prefs.contains(self.SESSION):
            self._restore(prefs.value(self.SESSION))

    def save_session(self):
        if self.persist:
            self._write(self.SESSION)
