"""Show a concise queue and QA flags from a completed Worker report."""

import json
from pathlib import Path

from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from lineament_core.infrastructure.data.review_advice_export import MAX_ADVICE_BYTES

_MAX_ROWS = 100


def show_review_advice(window, report_path):
    with Path(report_path).open("rb") as stream:
        raw = stream.read(MAX_ADVICE_BYTES + 1)
    if len(raw) > MAX_ADVICE_BYTES:
        raise ValueError("Review advice exceeds the display budget")
    report = json.loads(raw)
    if report["schema_version"] != 1:
        raise ValueError("Unsupported review advice report")
    candidates = {row["fid"]: row for row in report["candidates"]}
    pending = report["pending_order"]
    row_ids = dict.fromkeys(
        (*pending, *(fid for fid, row in candidates.items() if row["flags"]))
    )
    rows = [candidates[fid] for fid in list(row_ids)[:_MAX_ROWS]]
    text = window.text

    dialog = QDialog(window)
    dialog.setWindowTitle(text["review_advice"])
    dialog.resize(850, 420)
    layout = QVBoxLayout(dialog)
    label = QLabel(
        text["review_advice_summary"].format(
            pending=len(pending),
            flagged=sum(bool(row["flags"]) for row in candidates.values()),
            shown=len(rows),
        )
    )
    label.setWordWrap(True)
    layout.addWidget(label)
    table = QTableWidget(len(rows), 5, dialog)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setHorizontalHeaderLabels(
        [
            "FID",
            text["review_status"],
            text["review_advice_flags"],
            text["review_advice_stability"],
            text["review_advice_agreement"],
        ]
    )
    for index, row in enumerate(rows):
        flags = ", ".join(text[f"review_advice_{flag}"] for flag in row["flags"])
        values = (
            str(row["fid"]),
            text[f"review_{row['status'] or 'unreviewed'}"],
            flags or "—",
            *(
                f"{row[key]:.2f}" if row[key] is not None else "—"
                for key in ("stability", "family_agreement")
            ),
        )
        for column, value in enumerate(values):
            table.setItem(index, column, QTableWidgetItem(value))
    table.resizeColumnsToContents()
    layout.addWidget(table)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.exec()
