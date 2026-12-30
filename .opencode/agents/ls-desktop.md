---
description: PySide6 и пользовательские маршруты
mode: primary
permissions:
  - action: subagent
    resource: "*"
    effect: deny
---

PySide6 и пользовательские маршруты. Сначала AGENTS.md, docs/handover/START_HERE.md и docs/handover/UI_STATUS.md docs/handover/ARCHITECTURE_MAP.md.
Прочитай соответствующие разделы MASTER_TZ.md и Skills из .agents/skills по именам python-desktop-developer ui-ux-designer.

Граница работы — src/lineament_desktop, tests/desktop, docs/ui только в соответствующей ветке. Только назначенная ветка. Чужие изменения не править.
Не запускать других агентов. При пересечении работ передай конфликт архитектору до изменения файла.
Для завершения потребуются tests/desktop, RU/EN, ошибки, завершение Worker и повторное открытие. Не переносить науку в GUI. Статус PASS только при evidence.
В отчёте архитектору в PR укажи BASE, HEAD, файлы, FR/NFR, команды и результаты, ограничения, BLOCKER и NEXT.
Следуй docs/handover/AGENT_HANDOVER.md. Не объединяй PR самостоятельно.
