"""Metadata and filter options for an OpenStreetMap snapshot."""

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QCheckBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
)

from lineament_core.infrastructure.gis.osm_context import CATEGORIES


def osm_settings(window, *, geopackage=False, online=False):
    text = window.text
    dialog = QDialog(window)
    dialog.setWindowTitle(text["osm_online" if online else "osm_import"])
    form = QFormLayout(dialog)
    source = QLineEdit()
    source.setMaxLength(400)
    date = QDateEdit(QDate.currentDate())
    date.setCalendarPopup(True)
    date.setMaximumDate(QDate.currentDate())
    bounds = QLineEdit()
    if online:
        bounds.setMaxLength(100)
        bounds.setPlaceholderText(text["osm_bounds_hint"])
        form.addRow(text["osm_bounds"], bounds)
    else:
        form.addRow(text["osm_source"], source)
        form.addRow(text["osm_date"], date)
    layer = QLineEdit()
    if geopackage:
        layer.setMaxLength(200)
        layer.setPlaceholderText(text["osm_layer_hint"])
        form.addRow(text["osm_layer"], layer)
    checkboxes = {}
    for category in CATEGORIES:
        selected = QCheckBox(text[f"osm_{category}"])
        selected.setChecked(True)
        checkboxes[category] = selected
        form.addRow(selected)
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        categories = [key for key, value in checkboxes.items() if value.isChecked()]
        if online:
            return {"bounds": bounds.text().split(), "categories": categories}
        return {
            "source_label": source.text().strip(),
            **({"source_layer": layer.text().strip()} if geopackage else {}),
            "acquisition_date": date.date().toString("yyyy-MM-dd"),
            "categories": categories,
        }
    return None
