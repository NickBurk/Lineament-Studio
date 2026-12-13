"""Choose an explicit bounded detection window in pixel coordinates."""

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLabel, QSpinBox

from lineament_core.science.detection import MAX_WINDOW_PIXELS


def detection_window(window, width: int, height: int, factor: int):
    text = window.text
    dialog = QDialog(window)
    dialog.setWindowTitle(text["detection_window"])
    form = QFormLayout(dialog)
    label = QLabel(text["detection_coordinates"].format(factor=factor or 1))
    label.setWordWrap(True)
    form.addRow(label)
    left, top, cols, rows = (QSpinBox() for _ in range(4))
    left.setRange(0, width - 1)
    top.setRange(0, height - 1)

    def update_limits():
        cols.setRange(1, min(width - left.value(), MAX_WINDOW_PIXELS))
        rows.setRange(1, min(height - top.value(), MAX_WINDOW_PIXELS // cols.value()))

    update_limits()
    cols.setValue(min(1024, width))
    update_limits()
    rows.setValue(rows.maximum())
    for name, widget in (
        ("detection_column", left),
        ("detection_row", top),
        ("detection_width", cols),
        ("detection_height", rows),
    ):
        widget.setObjectName(name)
        form.addRow(text[name], widget)
    for widget in (left, top, cols):
        widget.valueChanged.connect(update_limits)
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        return [left.value(), top.value(), cols.value(), rows.value()]
    return None
