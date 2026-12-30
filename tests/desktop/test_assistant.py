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


@pytest.mark.parametrize("peer_name", ["navigation_dock", "processing_dock"])
@pytest.mark.parametrize("closed", [True, False])
def test_f1_reveals_background_tab_without_losing_form_input(peer_name, closed):
    app = QApplication.instance() or QApplication([])
    view = ProjectWindow("en")
    view.show()
    view.activateWindow()
    app.processEvents()
    try:
        panel = view.assistant
        peer = getattr(view, peer_name)
        panel.show()
        view.tabifyDockWidget(peer, panel)
        peer.raise_()
        app.processEvents()
        state = view.saveState()
        assert view.restoreState(state)
        peer.raise_()
        app.processEvents()
        assert panel in view.tabifiedDockWidgets(peer)
        if closed:
            panel.hide()
            app.processEvents()
        assert panel.visibleRegion().isEmpty()
        target = view.z_factor
        target.setFocus()
        target.selectAll()
        QTest.keyClicks(target, "0")
        editor = target.findChild(QLineEdit)
        changed = QSignalSpy(target.editingFinished)
        QTest.keyClick(target, Qt.Key.Key_F1)
        app.processEvents()
        assert not panel.visibleRegion().isEmpty()
        assert panel.command.isChecked()
        assert target.hasFocus() and editor.text() == "0" and not changed.count()
        assert target.whatsThis() in panel.body.text()
        QTest.keyClick(target, Qt.Key.Key_F1)
        assert panel.isHidden()
        assert not panel.command.isChecked()
    finally:
        view.close()
        view.deleteLater()
        app.processEvents()


@pytest.mark.parametrize("language", ["ru", "en"])
def test_offline_guide_tracks_available_parameters_and_units(language):
    app = QApplication.instance() or QApplication([])
    view = ProjectWindow(language)
    view.show()
    view.activateWindow()
    app.processEvents()
    try:
        panel = view.assistant
        view.workspace.setFocus()
        jobs = QSignalSpy(view.run_requested)
        QTest.keyClick(view.workspace, Qt.Key.Key_F1)
        app.processEvents()
        guide = panel.guide
        assert guide.isVisible() and guide.isReadOnly() and guide.tabChangesFocus()
        assert view.workspace.hasFocus()
        assert view.tile.whatsThis() in guide.toPlainText()
        assert view.support_sigma.whatsThis() not in guide.toPlainText()
        view.ensemble_available = True
        view.set_controller_ready(True)
        assert view.support_sigma.whatsThis() in guide.toPlainText()
        view.show_busy("Processing", can_cancel=True)
        assert view.support_sigma.whatsThis() not in guide.toPlainText()
        view.finish_busy()
        assert view.support_sigma.whatsThis() in guide.toPlainText()
        for method, size in (("tpi", 256), ("slope", 1024), ("hillshade", 512)):
            view.algorithm.setCurrentIndex(view.algorithm.findData(method))
            assert view.text["tile_help"].format(size=size) in guide.toPlainText()
        view.algorithm.setCurrentIndex(view.algorithm.findData("canny_global"))
        whole = view.hough_length.whatsThis()
        assert whole in guide.toPlainText()
        assert view.global_min_votes.whatsThis() in guide.toPlainText()
        assert view.scale_factor.whatsThis() not in guide.toPlainText()
        view.algorithm.setCurrentIndex(view.algorithm.findData("canny_hough"))
        window = view.hough_length.whatsThis()
        assert window in guide.toPlainText() and whole not in guide.toPlainText()
        assert view.scale_factor.whatsThis() in guide.toPlainText()
        assert view.tile.whatsThis() not in guide.toPlainText()
        view.algorithm.setCurrentIndex(view.algorithm.findData("canny_guarded"))
        assert view.algorithm.currentData() == "canny_guarded"
        assert window not in guide.toPlainText()
        view.algorithm.setCurrentIndex(view.algorithm.findData("hillshade"))
        view.z_factor.setFocus()
        assert not guide.isVisible() and panel.body.text().endswith(
            view.z_factor.whatsThis()
        )
        view.workspace.setFocus()
        assert guide.isVisible()
        guide.setFocus()
        QTest.keyClick(guide, Qt.Key.Key_F1)
        assert not panel.isVisible() and jobs.count() == 0
    finally:
        view.close()
        view.deleteLater()
        app.processEvents()
