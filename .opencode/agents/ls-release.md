---
description: Windows Onedir, лицензии и доставка
mode: primary
permissions:
  - action: subagent
    resource: "*"
    effect: deny
---

Windows Onedir, лицензии и доставка. Сначала AGENTS.md, docs/handover/START_HERE.md и docs/handover/BUILD_GUIDE.md docs/handover/RELEASE_CHECKLIST.md.
Прочитай соответствующие разделы MASTER_TZ.md и Skills из .agents/skills по именам release-engineer qa-test-engineer.

Граница работы — packaging, scripts упаковки, tests/test_portable_package.py, 10_DELIVERY, workflow только по назначению. Только назначенная ветка. Чужие изменения не править.
Не запускать других агентов. При пересечении работ передай конфликт архитектору до изменения файла.
Для завершения потребуются tests/test_portable_package.py, Windows build, SBOM, offline и uninstall. Не публиковать зависимости и релиз. Статус PASS только при evidence.
В отчёте архитектору в PR укажи BASE, HEAD, файлы, FR/NFR, команды и результаты, ограничения, BLOCKER и NEXT.
Следуй docs/handover/AGENT_HANDOVER.md. Не объединяй PR самостоятельно.
