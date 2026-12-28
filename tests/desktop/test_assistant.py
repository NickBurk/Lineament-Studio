"""F1 uses the existing field help and must not commit an in-progress edit."""

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QLineEdit, QMenu

from lineament_desktop.workspace import ProjectWindow


@pytest.mark.parametrize("language", ["ru", "en"])
@pytest.mark.parametrize("floating", [False, True])
def test_f1_preserves_edit_and_tracks_real_controls(language, floating):
    app = QApplication.instance() or QApplication([])
    view = ProjectWindow(language)
    view.show()
    view.activateWindow()
    app.processEvents()
    try:
        panel = view.assistant
        assert panel.isHidden()
        assert panel.command in view.menuBar().findChild(QMenu, "windowsMenu").actions()
        assert panel.objectName() == "panel.assistant"
        assert view.findChild(QAction, "cmd.help.open").shortcut().toString() == "F1"
        if floating:
            panel.setFloating(True)
            panel.hide()
            view.activateWindow()
            app.processEvents()
        target = view.z_factor
        target.setFocus()
        editor = target.findChild(QLineEdit)
        target.selectAll()
        QTest.keyClicks(target, "0")
        before = (editor.text(), editor.cursorPosition(), target.value())
        assert before[0] == "0"
        changed = QSignalSpy(target.editingFinished)
        jobs = QSignalSpy(view.run_requested)
        for visible in (True, False, True):
            QTest.keyClick(target, Qt.Key.Key_F1)
            app.processEvents()
            assert panel.isVisible() == visible
            assert panel.command.isChecked() == visible
            assert target.hasFocus()
            assert (editor.text(), editor.cursorPosition(), target.value()) == before
            assert changed.count() == 0
        assert target.whatsThis() and target.whatsThis() in panel.body.text()
        view.algorithm.setCurrentIndex(view.algorithm.findData("canny_global"))
        view.hough_length.setFocus()
        assert panel.body.text().endswith(view.hough_length.whatsThis())
        previous = panel.body.text()
        view.algorithm.setCurrentIndex(view.algorithm.findData("canny_hough"))
        assert panel.body.text().endswith(view.hough_length.whatsThis())
        assert previous != panel.body.text()
        view.workspace.setFocus()
        assert panel.body.text() == panel.intro
        view.layouts.map_only.trigger()
        assert not panel.isVisible()
        QTest.keyClick(view, Qt.Key.Key_F1)
        app.processEvents()
        assert panel.isVisible() and not view.layouts.map_only.isChecked()
        assert jobs.count() == 0 and len(view.actions) == 32
    finally:
        view.close()
        view.deleteLater()
        app.processEvents()
