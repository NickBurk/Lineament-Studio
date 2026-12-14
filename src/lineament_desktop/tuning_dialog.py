"""Compare projected detector traces on the same local preview grid."""

from pathlib import Path
import json

from affine import Affine
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainterPath, QPen
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QGraphicsScene,
    QGraphicsView,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
)


from lineament_core.infrastructure.data.tuning_export import MAX_PREVIEW_BYTES


def show_tuning_preview(window, report_path):
    with Path(report_path).open("rb") as stream:
        raw = stream.read(MAX_PREVIEW_BYTES + 1)
    if len(raw) > MAX_PREVIEW_BYTES:
        raise ValueError("Tuning preview exceeds the display budget")
    report = json.loads(raw)
    _, _, width, height = report["window"]
    if (
        not 16 <= width <= 256
        or not 16 <= height <= 256
        or len(report["suggestions"]) != 3
    ):
        raise ValueError("Invalid tuning preview grid")
    inverse = ~Affine(*report["transform"])
    dialog = QDialog(window)
    dialog.setWindowTitle(window.text["tuning_preview"])
    dialog.resize(1010, 420)
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(window.text["tuning_advisory"]))
    comparison = QHBoxLayout()
    layout.addLayout(comparison)
    for result in report["suggestions"]:
        group = QGroupBox(window.text[f"tuning_{result['preset']}"])
        details = QVBoxLayout(group)
        metrics = window.text["tuning_metrics"].format(
            count=result["line_count"],
            length=result["total_length_m"],
            density=result["length_m_per_km2"],
        )
        details.addWidget(QLabel(metrics))
        view = QGraphicsView(group)
        scene = QGraphicsScene(view)
        bounds = QRectF(0, 0, width, height)
        scene.setSceneRect(bounds)
        path = QPainterPath()
        for start, end in result["projected_lines"]:
            a = inverse @ tuple(start)
            b = inverse @ tuple(end)
            path.moveTo(*a)
            path.lineTo(*b)
        pen = QPen(view.palette().highlight().color())
        pen.setCosmetic(True)
        scene.addPath(path, pen)
        view.setScene(scene)
        view.setMinimumSize(250, 240)
        view.fitInView(bounds, Qt.AspectRatioMode.KeepAspectRatio)
        details.addWidget(view)
        comparison.addWidget(group)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.exec()
