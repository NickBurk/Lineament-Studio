import sys
from PySide6.QtWidgets import QApplication, QScrollArea, QWhatsThis
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from lineament_desktop.workspace import ProjectWindow

app = QApplication([])
for locale in ("en", "ru"):
    view = ProjectWindow(locale)
    view.set_controller_ready(True)
    view.resize(1100, 570)
    view.show()
    view.activateWindow()
    app.processEvents()
    view.algorithm.setCurrentIndex(view.algorithm.findData("local_relief"))
    view.algorithm.setFocus()
    app.processEvents()
    panel, = (w for w in view.findChildren(QScrollArea) if w.widget() is view.algorithm_options)
    print(sys.platform, locale, "size", view.size(), "panel", panel.size())
    assert panel.verticalScrollBar().maximum() > 0
    reached = set()
    for _ in range(32):
        current = app.focusWidget()
        assert current is not None
        if current in (view.vertical_factor, view.vertical_unit, view.tpi_radius):
            reached.add(current)
            point = current.mapTo(panel.viewport(), current.rect().center())
            print("focus", current.accessibleName(), point, "scroll", panel.verticalScrollBar().value())
            assert current.accessibleName() and panel.viewport().rect().contains(point)
            if current is view.vertical_factor:
                assert current.whatsThis()
                QTest.keyClick(current, Qt.Key_F1, Qt.ShiftModifier)
                app.processEvents()
                print("help", QWhatsThis.inWhatsThisMode())
                assert QWhatsThis.inWhatsThisMode()
                QWhatsThis.leaveWhatsThisMode()
                app.processEvents()
            if current is view.tpi_radius:
                break
        QTest.keyClick(current, Qt.Key_Tab)
        app.processEvents()
    assert reached == {view.vertical_factor, view.vertical_unit, view.tpi_radius}
    assert panel.verticalScrollBar().value() > 0
    assert view.close()
    view.deleteLater()
    app.processEvents()
