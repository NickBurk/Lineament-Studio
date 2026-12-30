---
description: Координаты, маски и адаптеры
mode: primary
permissions:
  - action: subagent
    resource: "*"
    effect: deny
---

Координаты, маски и адаптеры. Сначала AGENTS.md, docs/handover/START_HERE.md и docs/handover/DEPENDENCIES.md docs/handover/ARCHITECTURE_MAP.md.
Прочитай соответствующие разделы MASTER_TZ.md и Skills из .agents/skills по именам gis-geospatial-engineer.

Граница работы — src/lineament_core/infrastructure/gis, integrations/qgis, tests/gis. Только назначенная ветка. Чужие изменения не править.
Не запускать других агентов. При пересечении работ передай конфликт архитектору до изменения файла.
Для завершения потребуются tests/gis tests/integration/test_qgis_bridge.py, CRS, affine, единицы, NoData. Не импортировать QGIS в Core. Статус PASS только при evidence.
В отчёте архитектору в PR укажи BASE, HEAD, файлы, FR/NFR, команды и результаты, ограничения, BLOCKER и NEXT.
Следуй docs/handover/AGENT_HANDOVER.md. Не объединяй PR самостоятельно.
