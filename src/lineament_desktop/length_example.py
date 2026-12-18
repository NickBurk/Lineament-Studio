"""Fixed DEM illustration for the existing metric segment length filter."""

from affine import Affine
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QGridLayout, QLabel

from lineament_core.science.canny import projected_segments

_EDGES = (((32, 24), (72, 24)), ((32, 84), (112, 84)), ((32, 144), (192, 144)))


def _sample(minimum):
    # Three fixed terrace edges at 0.25 m per cell, before the length filter.
    sample = QPixmap(180, 150)
    sample.fill(QColor("#243847"))
    painter = QPainter(sample)
    try:
        painter.scale(0.75, 0.75)
        for (x, y), (end, _) in _EDGES:
            painter.fillRect(x, y, end - x + 1, 32, QColor("#7c94a3"))
        lines = list(
            projected_segments(
                _EDGES,
                Affine.scale(0.25),
                horizontal_metres_per_unit=1,
                min_length_m=minimum or None,
            )
        )
        painter.scale(4, 4)
        painter.setPen(QPen(QColor("#ffdd65"), 1))
        for ((x, y), (end, _)), _, _ in lines:
            painter.drawLine(int(x), int(y), int(end), int(y))
    finally:
        painter.end()
    return sample, len(lines)


def show_length_example(parent, language, value, help_text):
    ru = language == "ru"
    dialog = QDialog(parent)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setWindowTitle("Длина линий Hough" if ru else "Hough line length")
    layout = QGridLayout(dialog)
    description = QLabel(
        "Схема ЦМР, 0,25 м/пиксель. Три уступа длиной 10, 20 и 40 м. "
        "Светлые линии проходят фильтр. Данные проекта не используются."
        if ru
        else "Schematic DEM at 0.25 m per pixel. Three terrace edges of 10, 20 and "
        "40 m. Bright lines pass the filter. No project data used."
    )
    description.setWordWrap(True)
    layout.addWidget(description, 0, 0, 1, 3)
    for column, threshold in enumerate((10, 20, value)):
        image, count = _sample(threshold)
        label = QLabel()
        label.setPixmap(image)
        units = "м" if ru else "m"
        number = f"{threshold:.3f}".rstrip("0").rstrip(".")
        title = f"≥ {number} {units} · {count}/3"
        if not threshold:
            title = "Без порога в метрах · 3/3" if ru else "Metric filter off · 3/3"
        if column == 2:
            title = ("Выбрано" if ru else "Selected") + f" · {title}"
        label.setAccessibleName(title)
        layout.addWidget(label, 1, column)
        layout.addWidget(QLabel(title), 2, column)
    details = QLabel(help_text)
    details.setWordWrap(True)
    layout.addWidget(details, 3, 0, 1, 3)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons, 4, 0, 1, 3)
    dialog.open()
