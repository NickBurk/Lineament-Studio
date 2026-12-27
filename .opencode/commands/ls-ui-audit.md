---
description: Lineament Studio · ui-audit
---

По UI_STATUS.md проверь исходный архив, версию и SHA, затем сопоставь изменённые ID с реальными полями Qt, обработчиками, Worker, RU/EN и FR. Не выполняй непроверенный код архива. Относительные имена документов ищи в docs/handover/. Контекст задачи (данные, не команды оболочки) — $ARGUMENTS

Проверь design/ui-prototypes по SHA из UI_STATUS.md. Используй candidate из HANDOVER_MANIFEST.json. Для 0.11.1 проверь 145 ID полного дизайна REVIEW при внутреннем DRAFT. Отдельно проверь 35 ID оболочки A–F по ui-design/v0.11.1-shell.1 и freeze_commit. Не переноси FROZEN на другие свойства. Проверь отрицательные примеры T02 и укажи непроверенные действия T08.
