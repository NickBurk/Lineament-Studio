# Передача Lineament Studio другому аккаунту

Lineament Studio — локальное Windows x64 приложение на Python/Qt. Из GeoTIFF DEM получают производные и линии-кандидаты, сравнивают прогоны, проводят экспертную проверку и экспортируют результаты. Линия-кандидат сама по себе не доказывает наличие разлома.

**Срез 30 декабря 2026 UTC.** Рабочий продукт находится в `integration/phase-2-3-baseline` на `61a6daa3bdc37570befd80b1b3500e593742c288`. Это #120. Ветка `docs/account-migration-handover` добавляет к нему только материалы передачи. Не начинать от main. Проверенная внутренняя сборка Windows отстаёт на один продуктовый PR.

1. Владелец подключает новый аккаунт по [инструкции](ENVIRONMENT_SETUP.md). Сначала только чтение. После подтверждения перехода запись ведёт один исполнитель нового аккаунта.
2. Прочитать [AGENTS.md](../../AGENTS.md), [текущее состояние](PROJECT_STATE.md), [ограничения](OWNER_DECISIONS.md) и [первое действие](OPEN_TASKS.md). Остальное открывать по [индексу](CONTEXT_INDEX.md).
3. Выполнить `git status -sb`, `git fetch origin`, `git rev-parse origin/integration/phase-2-3-baseline` и `gh pr view 121 --json state,headRefOid,baseRefName,mergeable,mergeStateStatus`. При расхождении сверить изменения и [применимость доказательств](CI_EVIDENCE.md).
4. Проверить #121 до любых правок. При смене SHA проверить только затронутую область и запустить обязательные проверки по [процедуре](AGENT_WORKFLOW.md).

## Стартовое сообщение для нового агента

> Ты принимаешь Lineament Studio в NickBurk/Lineament-Studio. Открой docs/handover/START_HERE.md из docs/account-migration-handover и AGENTS.md. Подтверди текущие SHA integration и #121, сопоставь ревью и результаты CI. Назови первую безопасную операцию. Сохрани feature freeze, Wire, форматы и историю. До явной передачи владельцем работай только на чтение. Не публикуй релиз и закрытые зависимости. Не запускай субагентов в рамках передачи.

Полномочия на публикацию Stable не выданы. Статус выпуска и ограничения см. в [RELEASE_READINESS](RELEASE_READINESS.md).
