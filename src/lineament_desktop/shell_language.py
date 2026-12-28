"""Approved shell captions and a small offline translator for standard Qt controls."""

from PySide6.QtCore import QTranslator

# Only reachable routes from ui-design/v0.11.1-shell.1. Settings keys are separate.
ROUTES = {
    "ws.dashboard": ("Начало", "Dashboard"),
    "ws.data": ("Модель высот", "DEM"),
    "ws.detect": ("Детекция", "Detection"),
    "ws.lsm": ("Поддержка LSM", "DEM support"),
    "ws.overview": ("Обзор кандидатов", "Candidate overview"),
    "ws.review": ("Проверка линий", "Review"),
    "ws.dataset": ("Выборка", "Dataset"),
    "ws.smart": ("Подбор настроек", "Smart workflow"),
    "ws.report": ("Отчёт и экспорт", "Reports"),
    "ws.settings": ("Настройки", "Settings"),
}

_RU = {
    "QPlatformTheme": {
        "&Yes": "&Да",
        "&No": "&Нет",
        "Yes": "Да",
        "No": "Нет",
        "OK": "ОК",
        "Cancel": "Отмена",
        "Apply": "Применить",
        "Close": "Закрыть",
        "Save": "Сохранить",
        "Open": "Открыть",
        "Reset": "Сбросить",
        "Help": "Справка",
        "Retry": "Повторить",
        "Abort": "Прервать",
        "Discard": "Не сохранять",
    },
    "QDockWidget": {
        "Float": "Открепить",
        "Close": "Закрыть",
        "Closes the dock widget": "Закрывает панель",
        "Undocks and re-attaches the dock widget": "Открепляет и закрепляет панель",
    },
}


class RussianControls(QTranslator):
    """Translate only known Qt source strings. Defer other contexts to Qt."""

    def isEmpty(self):
        return False

    def translate(self, context, sourceText, disambiguation=None, n=-1):
        return _RU.get(context, {}).get(sourceText)
