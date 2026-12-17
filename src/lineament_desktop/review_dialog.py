"""Input forms for detached expert review and spatial dataset export."""

from collections import Counter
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

from lineament_core.infrastructure.data.dataset_export import plan_dataset_export
from lineament_core.review import GeologicalAction, ReviewStatus


@dataclass(frozen=True, slots=True)
class ReviewEntry:
    candidate_id: int
    title: str
    reviewer_id: str
    status: ReviewStatus
    notes: str
    field_check: bool
    previous: Path | None
    geology_mode: GeologicalAction = GeologicalAction.KEEP
    geology_label: str = ""
    geology_scheme: str = ""
    geology_evidence: str = ""
    geology_confidence: int = 0
    geology_notes: str = ""


@dataclass(frozen=True, slots=True)
class DatasetSnapshot:
    filename: str
    title: str
    revision: int
    statuses: dict[ReviewStatus, int]
    field_check_count: int
    width: int
    height: int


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
    geology = QComboBox()
    for item in GeologicalAction:
        geology.addItem(text[f"geology_{item.value}"], item.value)
    label, scheme, evidence, geology_notes = (QLineEdit() for _ in range(4))
    confidence = QSpinBox()
    confidence.setRange(0, 5)
    confidence.setSpecialValueText(text["missing"])
    geology_fields = (label, scheme, evidence, confidence, geology_notes)
    for control in (label, scheme, evidence, geology_notes):
        control.setMaxLength(1000)

    def toggle_geology():
        for control in geology_fields:
            control.setEnabled(geology.currentData() == GeologicalAction.ASSIGN.value)

    geology.currentIndexChanged.connect(toggle_geology)
    toggle_geology()
    form.addRow(load)
    form.addRow(text["review_title"], title)
    form.addRow(text["review_author"], reviewer)
    form.addRow(text["review_fid"], fid)
    form.addRow(text["review_status"], status)
    form.addRow(text["review_notes"], notes)
    form.addRow(field)
    form.addRow(text["geology_order"], geology)
    for key, control in zip(
        ("label", "scheme", "evidence", "confidence", "notes"),
        geology_fields,
        strict=True,
    ):
        form.addRow(text[f"geology_{key}"], control)
    form.addRow(_buttons(dialog))
    if dialog.exec() == QDialog.DialogCode.Accepted:
        mode = GeologicalAction(geology.currentData())
        details = (
            (
                label.text().strip(),
                scheme.text().strip(),
                evidence.text().strip(),
                confidence.value(),
                geology_notes.text(),
            )
            if mode is GeologicalAction.ASSIGN
            else ("", "", "", 0, "")
        )
        return ReviewEntry(
            fid.value(),
            title.text().strip(),
            reviewer.text().strip(),
            ReviewStatus(status.currentData()),
            notes.text(),
            field.isChecked(),
            previous,
            mode,
            *details,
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
    preview = QLabel()
    preview.setWordWrap(True)
    preview.setObjectName("chipPlan")
    form.addRow(preview)
    buttons = _buttons(dialog)
    form.addRow(buttons)
    ok = buttons.button(QDialogButtonBox.StandardButton.Ok)

    def update_plan():
        try:
            plan = plan_dataset_export(
                summary.width, summary.height, size=size.value(), stride=stride.value()
            )
        except ValueError:
            ok.setEnabled(False)
            message = text["chip_invalid"].format(
                width=summary.width, height=summary.height
            )
        else:
            counts = Counter(chip.split for chip in plan)
            ok.setEnabled(True)
            message = text["chip_plan"].format(
                width=summary.width, height=summary.height, **counts
            )
        preview.setText(message)

    size.valueChanged.connect(update_plan)
    stride.valueChanged.connect(update_plan)
    update_plan()
    if dialog.exec() == QDialog.DialogCode.Accepted and ok.isEnabled():
        return size.value(), stride.value()
    return None
