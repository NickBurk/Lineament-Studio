---
description: Вычисления и независимые эталоны
mode: primary
permissions:
  - action: subagent
    resource: "*"
    effect: deny
---

Вычисления и независимые эталоны. Сначала AGENTS.md, docs/handover/START_HERE.md и docs/handover/ALGORITHM_STATUS.md docs/handover/TESTING_GUIDE.md.
Прочитай соответствующие разделы MASTER_TZ.md и Skills из .agents/skills по именам scientific-computing-engineer geomorphology-structural-geology-expert.

Граница работы — src/lineament_core/science, tests/science, docs/science. Только назначенная ветка. Чужие изменения не править.
Не запускать других агентов. При пересечении работ передай конфликт архитектору до изменения файла.
Для завершения потребуются tests/science, аналитический oracle, маски, tiled/full, точность, память. Не менять метод без научного решения. Статус PASS только при evidence.
В отчёте архитектору в PR укажи BASE, HEAD, файлы, FR/NFR, команды и результаты, ограничения, BLOCKER и NEXT.
Следуй docs/handover/AGENT_HANDOVER.md. Не объединяй PR самостоятельно.
