"""Show the LSM distance response for one fixed illustrative segment."""

import numpy as np
from affine import Affine
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QGridLayout, QLabel

from lineament_core.science.support_map import line_component


def _sample(sigma, cutoff):
    scores = line_component(
        np.ones((101, 180), dtype=bool),
        Affine.identity(),
        1,
        [("demo", [((45.5, 50.5), (134.5, 50.5))])],
        sigma_m=sigma,
        cutoff_m=cutoff,
    )
    pixels = np.rint(scores.data * 255).astype(np.uint8)
    return QImage(pixels.data, 180, 101, 180, QImage.Format.Format_Grayscale8).copy()


def show_support_example(parent, language, sigma, cutoff):
    ru = language == "ru"
    dialog = QDialog(parent)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setWindowTitle("Поддержка LSM" if ru else "LSM support")
    layout = QGridLayout(dialog)
    description = QLabel(
        "Пример без данных проекта. Один отрезок, 1 м/пиксель. "
        "Чёрный означает 0, белый 1. Сравните спад при разной сигме "
        "и границу зоны при разной отсечке. Показан один компонент LSM."
        if ru
        else "Illustration without project data. One segment at 1 m/pixel. "
        "Black is 0 and white is 1. Compare decay as sigma changes and "
        "the boundary as cutoff changes. Only one LSM component is shown."
    )
    description.setWordWrap(True)
    layout.addWidget(description, 0, 0, 1, 2)
    settings = ((5, 12), (20, 12), (20, 35), (sigma, cutoff))
    for index, (spread, radius) in enumerate(settings):
        row, col = divmod(index, 2)
        label = QLabel()
        if spread and radius:
            units = "м" if ru else "m"
            name = "отсечка" if ru else "cutoff"
            title = f"σ {spread} {units} · {name} {radius} {units}"
            label.setPixmap(QPixmap.fromImage(_sample(spread, radius)))
        else:
            title = "Не задано" if ru else "Unset"
            label.setText(
                "Укажите два расстояния больше нуля."
                if ru
                else "Enter two positive distances."
            )
            label.setWordWrap(True)
        if index == 3:
            title = ("Выбрано" if ru else "Selected") + f" · {title}"
        label.setAccessibleName(title)
        caption = QLabel(title)
        caption.setWordWrap(True)
        layout.addWidget(label, 1 + row * 2, col)
        layout.addWidget(caption, 2 + row * 2, col)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons, 5, 0, 1, 2)
    dialog.open()
