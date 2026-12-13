"""Desktop can write and revise the same profiles consumed by Core statistics."""

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QLineEdit,
    QPushButton,
    QSpinBox,
)

from lineament_core.science.user_ranking import Criterion, load_profile
from lineament_desktop.controller import ProjectController
from lineament_desktop.workspace import ProjectWindow


def test_desktop_ranking_profiles_preserve_identity_precision_and_prior_file(
    tmp_path, monkeypatch
):
    app = QApplication.instance() or QApplication([])
    first = tmp_path / "профиль 1.json"
    second = tmp_path / "профиль 2.json"
    window = ProjectWindow("ru")
    controller = ProjectController(window)
    choices = iter((first, second, first))
    monkeypatch.setattr(
        QFileDialog, "getSaveFileName", lambda *_, **__: (str(next(choices)), "")
    )
    monkeypatch.setattr(
        QFileDialog, "getOpenFileName", lambda *_, **__: (str(first), "")
    )

    def save(dialog):
        buttons = dialog.findChild(QDialogButtonBox)
        buttons.button(QDialogButtonBox.StandardButton.Save).click()

    def create(dialog):
        dialog.findChild(QLineEdit, "rankTitle").setText("Уступы")
        norm = dialog.findChild(QComboBox, "length_m_3")
        norm.setCurrentIndex(norm.findData("fixed"))
        dialog.findChild(QSpinBox, "length_m_2").setValue(8)
        dialog.findChild(QLineEdit, "length_m_4").setText("1,234567890123456")
        dialog.findChild(QLineEdit, "length_m_5").setText("100")
        middle = dialog.findChild(QLineEdit, "rankMiddleThreshold")
        middle.setText("0.8")
        save(dialog)
        assert dialog.result() != QDialog.DialogCode.Accepted
        middle.setText("0.35")
        save(dialog)
        return dialog.result()

    def revise(dialog):
        dialog.findChild(QPushButton, "rankLoad").click()
        dialog.findChild(QSpinBox, "length_m_2").setValue(5)
        save(dialog)
        return dialog.result()

    def await_save():
        for _ in range(250):
            if not window._busy:
                return
            QTest.qWait(20)
        raise AssertionError(window.statusBar().currentMessage())

    try:
        monkeypatch.setattr(QDialog, "exec", create)
        window.actions["rank_profile_editor"].trigger()
        await_save()
        original = first.read_bytes()
        profile = load_profile(first)
        assert profile.revision == 1
        assert profile.title == "Уступы"
        assert profile.criteria == (
            Criterion("length_m", "benefit", 8, "fixed", (1.234567890123456, 100)),
        )
        monkeypatch.setattr(QDialog, "exec", revise)
        window.actions["rank_profile_editor"].trigger()
        await_save()
        revision = load_profile(second)
        assert revision.id == profile.id and revision.revision == 2
        assert revision.criteria == (
            Criterion("length_m", "benefit", 5, "fixed", (1.234567890123456, 100)),
        )
        window.actions["rank_profile_editor"].trigger()
        await_save()
        assert window.statusBar().currentMessage().startswith("Ошибка")
        assert first.read_bytes() == original
    finally:
        controller.shutdown()
        window.close()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert app
