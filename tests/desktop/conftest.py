"""Keep Qt's single application alive across Desktop tests in this process."""

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication


@pytest.fixture(scope="session", autouse=True)
def desktop_application():
    app = QApplication.instance() or QApplication([])
    yield app
    app.closeAllWindows()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
