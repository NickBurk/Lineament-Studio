"""Offline context panel. Reuse Qt's current field help without leaving the editor."""

from PySide6.QtCore import Qt, Slot
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QFormLayout,
    QLabel,
    QPlainTextEdit,
    QScrollArea,
    QStackedLayout,
    QWidget,
)


class FieldAssistant(QDockWidget):
    def __init__(self, window):
        ru = window.language == "ru"
        super().__init__("Помощник" if ru else "Assistant", window)
        self.setObjectName("panel.assistant")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.form = window.algorithm_options
        self.intro = (
            "Выберите параметр обработки, чтобы увидеть его описание. F1 открывает и закрывает эту панель."
            if ru
            else "Focus a processing parameter to read its description. F1 opens and closes this panel."
        )
        self.body = QLabel()
        self.body.setWordWrap(True)
        self.body.setMargin(10)
        self.body.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self.body.setTextFormat(Qt.TextFormat.PlainText)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.body)
        scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        # Keep the field view separate from the keyboard-scrollable index.
        # Reading the index must never send focus to an editor or parse HTML.
        self.guide = QPlainTextEdit()
        self.guide.setReadOnly(True)
        self.guide.setTabChangesFocus(True)
        self.guide.setAccessibleName(
            "Доступные параметры" if ru else "Available parameters"
        )
        content = QWidget()
        self.pages = QStackedLayout(content)
        self.pages.addWidget(scroll)
        self.pages.addWidget(self.guide)
        self.setWidget(content)
        self.field_scroll = scroll
        window.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self)
        self.hide()
        self.command = toggle = QAction(self.windowTitle(), window)
        toggle.setCheckable(True)
        self.toggleViewAction().toggled.connect(toggle.setChecked)
        toggle.triggered.connect(self._toggle_help)
        toggle.setObjectName("cmd.help.open")
        toggle.setShortcut("F1")
        toggle.setAutoRepeat(False)
        window.addAction(toggle)
        self.visibilityChanged.connect(self.refresh)
        QApplication.instance().focusChanged.connect(self._focus_changed)

    @Slot()
    def _toggle_help(self):
        window = self.parentWidget()
        if not self.visibleRegion().isEmpty():
            self.hide()
            return
        window.layouts.leave_map()
        focus = QApplication.focusWidget()
        if focus is not None and self.form.isAncestorOf(focus):
            # Activating a floating dock or covering the form can commit a
            # partial spinbox edit. Keep the two panes visible side by side.
            if self.isFloating():
                self.setFloating(False)
            if window.processing_dock in window.tabifiedDockWidgets(self):
                window.removeDockWidget(self)
                window.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self)
        self.show()
        self.raise_()
        self.command.setChecked(True)
        self.refresh()

    @Slot(QWidget, QWidget)
    def _focus_changed(self, old, current):
        if current is not None and self.isVisible() and not self.isAncestorOf(current):
            self.refresh()

    @Slot()
    def refresh(self):
        if not self.isVisible():
            return
        control = QApplication.focusWidget()
        text = self.intro
        while control is not None and self.form.isAncestorOf(control):
            if control.whatsThis():
                text = control.accessibleName() + "\n\n" + control.whatsThis()
                break
            control = control.parentWidget()
        if self.body.text() != text:
            self.body.setText(text)
            self.field_scroll.verticalScrollBar().setValue(0)
        browsing = text == self.intro
        self.pages.setCurrentWidget(self.guide if browsing else self.field_scroll)
        if browsing:
            self._show_guide()

    def _show_guide(self):
        # The form owns the current method, units, defaults and enablement.
        # Some rows are live examples, not input fields.
        form = self.form.layout()
        cards = [self.intro, self.guide.accessibleName()]
        for row in range(form.rowCount()):
            item = form.itemAt(row, QFormLayout.ItemRole.FieldRole)
            field = item.widget() if item is not None else None
            if field is not None and field.isEnabled() and field.whatsThis():
                cards.append(field.accessibleName() + "\n" + field.whatsThis())
        content = "\n\n".join(cards)
        if self.guide.toPlainText() != content:
            self.guide.setPlainText(content)
