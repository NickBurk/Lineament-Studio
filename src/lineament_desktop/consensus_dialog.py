"""Desktop confirmation of explicit choices in an independent review comparison."""

from uuid import UUID

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLineEdit,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)
from PySide6.QtCore import Qt

from lineament_core.infrastructure.data.consensus import Adjudication


def _show_geometry(parent, title, vertices):
    window = QDialog(parent)
    window.setWindowTitle(title)
    window.resize(650, 400)
    layout = QVBoxLayout(window)
    points = QPlainTextEdit()
    points.setReadOnly(True)
    points.setPlainText(
        "\n".join(f"{i}. {x!r}, {y!r}" for i, (x, y) in enumerate(vertices, 1))
    )
    layout.addWidget(points)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(window.reject)
    layout.addWidget(buttons)
    window.exec()


def consensus_choices(window, comparison, paths):
    text = window.text
    dialog = QDialog(window)
    dialog.setWindowTitle(text["consensus_preview"])
    dialog.resize(1040, 620)
    layout = QVBoxLayout(dialog)
    form = QFormLayout()
    adjudicator = QLineEdit()
    adjudicator.setMaxLength(36)
    form.addRow(text["consensus_adjudicator"], adjudicator)
    layout.addLayout(form)

    names = [
        f"{path.name} · {source['reviewer_id'][:8]}"
        for path, source in zip(paths, comparison["sources"], strict=True)
    ]
    rows = comparison["rows"]
    table = QTableWidget(len(rows), len(names) + 3, dialog)
    table.setHorizontalHeaderLabels(
        [
            text["review_fid"],
            *names,
            text["consensus_choice"],
            text["consensus_reason"],
        ]
    )
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    layout.addWidget(table)
    widgets = {}
    geometry_details = {}
    for index, row in enumerate(rows):
        candidate = row["candidate_id"]
        table.setItem(index, 0, QTableWidgetItem(str(candidate)))
        available = []
        for source_index, alternative in enumerate(row["alternatives"], 1):
            if alternative is None:
                title = text["consensus_absent"]
                tooltip = ""
            else:
                status = text[f"review_{alternative['status']}"]
                title = (
                    f"{status} · {alternative['feature_type'] or text['missing']}"
                    f" · v{alternative['geometry_version']}"
                )
                if alternative["field_check"]:
                    title += f" · {text['review_field']}"
                points = alternative["geometry"]
                tooltip = text["consensus_show_geometry"]
                if (order := alternative.get("geological_order")) is not None:
                    title += f" · {text['geology_order']}: {order['order']['label']}"
                    tooltip += (
                        f"\n{order['scheme']} · {order['evidence_source']}"
                        f"\n{order['assigned_by']} · {order['assigned_at']}"
                    )
                geometry_details[(index, source_index)] = points
                available.append((names[source_index - 1], alternative["set_id"]))
            item = QTableWidgetItem(title)
            if row.get("geological_order_status") == "unresolved":
                tooltip += f"\n{text['geology_order']}: {text['consensus_unresolved']}"
            item.setData(Qt.ItemDataRole.ToolTipRole, tooltip)
            table.setItem(index, source_index, item)
        if not row["disputed"]:
            table.setItem(
                index, len(names) + 1, QTableWidgetItem(text["consensus_agreed"])
            )
            continue
        select = QComboBox()
        select.addItem(text["consensus_select"], "")
        for name, set_id in available:
            select.addItem(name, set_id)
        select.addItem(text["consensus_unresolved"], None)
        reason = QLineEdit()
        reason.setMaxLength(96)
        table.setCellWidget(index, len(names) + 1, select)
        table.setCellWidget(index, len(names) + 2, reason)
        widgets[candidate] = select, reason

    def open_geometry(row, column):
        vertices = geometry_details.get((row, column))
        if vertices is not None:
            _show_geometry(dialog, text["consensus_vertices"], vertices)

    table.cellDoubleClicked.connect(open_geometry)
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    reviewer = UUID(adjudicator.text().strip())
    choices = {}
    for candidate, (select, reason) in widgets.items():
        if select.currentIndex() == 0:
            raise ValueError(text["consensus_required"])
        value = select.currentData()
        choices[candidate] = Adjudication(
            UUID(value) if value else None, reason.text().strip()
        )
    return reviewer, choices
