import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel

from lineament_desktop import preferences
from lineament_desktop.workspace import ProjectWindow
from lineament_core.domain import ProjectRef
from uuid import uuid4


@pytest.mark.parametrize('method,count', [('canny_global',2), ('canny_hough',3), ('log_hough',3)])
@pytest.mark.parametrize('language',['en','ru'])
def test_defaults(method,count,language):
    app=QApplication.instance() or QApplication([])
    view=ProjectWindow(language)
    try:
        view.show()
        view.set_controller_ready(True)
        view.algorithm.setCurrentIndex(view.algorithm.findData(method))
        view.hough_length.setValue(0)
        view.length_example.click()
        dialog=view.findChild(QDialog)
        assert dialog.isVisible()
        panels=[item for item in dialog.findChildren(QLabel) if item.accessibleName()]
        assert len(panels)==3 and panels[-1].accessibleName().endswith(f"{count}/3")
        if count==2:
            assert '20' in panels[-1].accessibleName()
        dialog.reject()
        assert view.hough_length.value()==0
    finally:
        view.close()
        view.deleteLater()
        app.processEvents()


def test_save_failure(tmp_path,monkeypatch):
    app=QApplication.instance() or QApplication([])
    file=tmp_path/'not-a-dir'
    file.write_bytes(b'original')
    monkeypatch.setattr(preferences,'_store',lambda:QSettings(str(file/'prefs.ini'),QSettings.Format.IniFormat))
    view=ProjectWindow("en")
    try:
        view.show()
        view.activateWindow()
        view.set_controller_ready(True)
        view.show_project(ProjectRef(uuid4()), 'project', ())
        view.workspace.setCurrentIndex(view.workspace.count()-1)
        app.processEvents()
        view.preferences.save.click()
        assert "Cannot save" in view.preferences.feedback.text()
        assert file.read_bytes()==b'original'
        spy=QSignalSpy(view.import_requested)
        assert view.actions['import'].isEnabled()
        QTest.keyClick(view,Qt.Key.Key_I,Qt.KeyboardModifier.ControlModifier)
        assert spy.count()==1
        view.show_busy("Processing")
        QTest.keyClick(view,Qt.Key.Key_I,Qt.KeyboardModifier.ControlModifier)
        assert spy.count()==1
    finally:
        view.finish_busy()
        view.close()
        view.deleteLater()
        app.processEvents()
