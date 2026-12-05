"""Edit the existing versioned ranking profile contract in Desktop."""

from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
)

from lineament_core.science.user_ranking import (
    METRICS,
    Criterion,
    UserRankProfile,
    load_profile,
)


def _number(field: QLineEdit) -> float:
    return float(field.text().replace(",", "."))


def edit_rank_profile(window):
    text = window.text
    dialog = QDialog(window)
    dialog.setWindowTitle(text["rank_profile_editor"])
    form = QFormLayout(dialog)
    previous = None
    selected = None
    title = QLineEdit()
    title.setObjectName("rankTitle")
    form.addRow(text["rank_title"], title)
    identity = QLabel(text["rank_new_revision"])
    identity.setTextFormat(Qt.TextFormat.PlainText)
    form.addRow(identity)
    load = QPushButton(text["rank_load"])
    load.setObjectName("rankLoad")
    form.addRow(load)
    settings = QGridLayout()
    for col, key in enumerate(
        (
            "rank_feature",
            "rank_direction",
            "rank_weight",
            "rank_normalization",
            "rank_min",
            "rank_max",
        )
    ):
        settings.addWidget(QLabel(text[key]), 0, col)
    widgets = {}
    for row, feature in enumerate(sorted(METRICS), 1):
        enabled = QCheckBox(text[f"rank_{feature}"])
        enabled.setChecked(feature == "length_m")
        direction, normalization = QComboBox(), QComboBox()
        for option in ("benefit", "cost"):
            direction.addItem(text[f"rank_{option}"], option)
        for option in ("cohort", "fixed"):
            normalization.addItem(text[f"rank_{option}"], option)
        weight = QSpinBox()
        weight.setRange(1, 1_000_000)
        low, high = QLineEdit("0"), QLineEdit("1")

        def refresh(
            *_,
            enabled=enabled,
            direction=direction,
            normalization=normalization,
            weight=weight,
            low=low,
            high=high,
        ):
            used = enabled.isChecked()
            for field in (direction, normalization, weight):
                field.setEnabled(used)
            fixed = used and normalization.currentData() == "fixed"
            low.setEnabled(fixed)
            high.setEnabled(fixed)

        enabled.toggled.connect(refresh)
        normalization.currentIndexChanged.connect(refresh)
        refresh()
        widgets[feature] = enabled, direction, weight, normalization, low, high
        for col, widget in enumerate(widgets[feature]):
            widget.setAccessibleName(text[f"rank_{feature}"])
            widget.setObjectName(f"{feature}_{col}")
            settings.addWidget(widget, row, col)
    form.addRow(settings)

    minimum, maximum = QLineEdit("0.35"), QLineEdit("0.7")
    minimum.setObjectName("rankMiddleThreshold")
    maximum.setObjectName("rankHighThreshold")
    form.addRow(text["rank_middle_threshold"], minimum)
    form.addRow(text["rank_high_threshold"], maximum)
    error = QLabel()
    error.setTextFormat(Qt.TextFormat.PlainText)
    error.setWordWrap(True)
    form.addRow(error)

    def use_existing():
        nonlocal previous
        source, _ = QFileDialog.getOpenFileName(
            dialog, text["rank_load"], "", "JSON (*.json)"
        )
        if not source:
            return
        try:
            profile = load_profile(Path(source))
        except (OSError, ValueError) as exc:
            error.setText(str(exc))
            return
        previous = profile
        title.setText(profile.title)
        identity.setText(
            text["rank_edit_revision"].format(
                id=profile.id, revision=profile.revision + 1
            )
        )
        minimum.setText(str(profile.thresholds[0]))
        maximum.setText(str(profile.thresholds[1]))
        criteria = {item.feature: item for item in profile.criteria}
        for feature, (
            enabled,
            direction,
            weight,
            normalization,
            low,
            high,
        ) in widgets.items():
            rule = criteria.get(feature)
            enabled.setChecked(rule is not None)
            if rule is not None:
                direction.setCurrentIndex(direction.findData(rule.direction))
                normalization.setCurrentIndex(
                    normalization.findData(rule.normalization)
                )
                weight.setValue(rule.weight)
                if rule.bounds is not None:
                    low.setText(str(rule.bounds[0]))
                    high.setText(str(rule.bounds[1]))
        error.clear()

    def accept():
        nonlocal selected
        try:
            criteria = tuple(
                Criterion(
                    feature,
                    direction.currentData(),
                    weight.value(),
                    normalization.currentData(),
                    (_number(low), _number(high))
                    if normalization.currentData() == "fixed"
                    else None,
                )
                for feature, (
                    enabled,
                    direction,
                    weight,
                    normalization,
                    low,
                    high,
                ) in widgets.items()
                if enabled.isChecked()
            )
            selected = UserRankProfile(
                previous.id if previous else uuid4(),
                previous.revision + 1 if previous else 1,
                title.text().strip(),
                criteria,
                (_number(minimum), _number(maximum)),
            )
        except ValueError as exc:
            error.setText(str(exc))
        else:
            dialog.accept()

    load.clicked.connect(use_existing)
    buttons = QDialogButtonBox(
        QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
    )
    buttons.accepted.connect(accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    dialog.exec()
    return selected
