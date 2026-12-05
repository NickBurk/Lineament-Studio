"""Input forms for detached expert review and spatial dataset export."""

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
)

from lineament_core.review import ReviewStatus


@dataclass(frozen=True, slots=True)
class ReviewEntry:
    candidate_id: int
    title: str
    reviewer_id: str
    status: ReviewStatus
    notes: str
    field_check: bool
    previous: Path | None


@dataclass(frozen=True, slots=True)
class DatasetSnapshot:
    filename: str
    title: str
    revision: int
    statuses: dict[ReviewStatus, int]
    field_check_count: int


def _buttons(dialog):
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    return buttons


def review_entry(window):
    text = window.text
    dialog = QDialog(window)
    dialog.setWindowTitle(text["review_snapshot"])
    form = QFormLayout(dialog)
    previous = None
    load = QPushButton(text["review_previous"])
    load.setObjectName("reviewPrevious")
    title = QLineEdit()
    title.setObjectName("reviewTitle")
    title.setMaxLength(200)
    reviewer = QLineEdit()
    reviewer.setObjectName("reviewAuthor")
    reviewer.setMaxLength(36)

    def choose_previous():
        nonlocal previous
        path, _ = QFileDialog.getOpenFileName(
            dialog, text["review_previous"], "", "JSON (*.json)"
        )
        if path:
            previous = Path(path)
            load.setText(previous.name)
            title.clear()
            reviewer.clear()
            title.setEnabled(False)
            reviewer.setEnabled(False)

    load.clicked.connect(choose_previous)
    fid = QSpinBox()
    fid.setRange(1, 100_000)
    if window.review_candidate_fid is not None:
        fid.setValue(window.review_candidate_fid)
    status = QComboBox()
    for item in ReviewStatus:
        status.addItem(text[f"review_{item.value}"], item.value)
    notes = QLineEdit()
    notes.setMaxLength(2000)
    field = QCheckBox(text["review_field"])
    form.addRow(load)
    form.addRow(text["review_title"], title)
    form.addRow(text["review_author"], reviewer)
    form.addRow(text["review_fid"], fid)
    form.addRow(text["review_status"], status)
    form.addRow(text["review_notes"], notes)
    form.addRow(field)
    form.addRow(_buttons(dialog))
    if dialog.exec() == QDialog.DialogCode.Accepted:
        return ReviewEntry(
            fid.value(),
            title.text().strip(),
            reviewer.text().strip(),
            ReviewStatus(status.currentData()),
            notes.text(),
            field.isChecked(),
            previous,
        )
    return None


def chip_settings(window, summary: DatasetSnapshot):
    text = window.text
    dialog = QDialog(window)
    dialog.setWindowTitle(text["dataset_export"])
    form = QFormLayout(dialog)
    identity = QLabel(
        text["dataset_snapshot"].format(
            title=summary.title, filename=summary.filename, revision=summary.revision
        )
    )
    identity.setTextFormat(Qt.TextFormat.PlainText)
    identity.setWordWrap(True)
    form.addRow(identity)
    for status in ReviewStatus:
        form.addRow(
            text[f"review_{status.value}"], QLabel(str(summary.statuses[status]))
        )
    form.addRow(text["review_field"], QLabel(str(summary.field_check_count)))
    size, stride = QSpinBox(), QSpinBox()
    size.setRange(1, 1024)
    stride.setRange(1, 256)
    size.setValue(256)
    stride.setValue(128)
    size.valueChanged.connect(stride.setMaximum)
    form.addRow(text["dataset_size"], size)
    form.addRow(text["dataset_stride"], stride)
    form.addRow(_buttons(dialog))
    if dialog.exec() == QDialog.DialogCode.Accepted:
        return size.value(), stride.value()
    return None
