from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import QApplication, QWhatsThis
from PySide6.QtTest import QTest
import pytest

from lineament_desktop.workspace import ProjectWindow
from lineament_core.science.slope import SlopeParameters


@pytest.mark.parametrize("language,locale,value",[("ru","ru_RU","0,3048006096012"),("en","en_US","0.3048006096012")])
def test_keyboard(language,locale,value):
    app=QApplication.instance() or QApplication([])
    view=ProjectWindow(language)
    view.show()
    try:
        view.algorithm.setCurrentIndex(view.algorithm.findData("slope"))
        widget=view.vertical_factor
        widget.setLocale(QLocale(locale))
        view.activateWindow()
        widget.setFocus()
        app.processEvents()
        widget.selectAll()
        QTest.keyClicks(widget,value)
        QTest.keyClick(widget,Qt.Key.Key_Return)
        assert widget.value()==pytest.approx(1200/3937,rel=1e-12,abs=0)
        assert SlopeParameters(widget.value()).resolve_unit("us survey foot")=="us survey foot"
        with pytest.raises(ValueError):
            SlopeParameters(widget.value()).resolve_unit("ft")
        assert widget.whatsThis()
        QTest.keyClick(widget,Qt.Key.Key_F1,Qt.KeyboardModifier.ShiftModifier)
        app.processEvents()
        assert QWhatsThis.inWhatsThisMode() or app.activePopupWidget() is not None
    finally:
        if QWhatsThis.inWhatsThisMode():
            QWhatsThis.leaveWhatsThisMode()
        QWhatsThis.hideText()
        view.close()
        view.deleteLater()
        app.processEvents()
