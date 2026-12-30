# Lineament Studio · начать здесь

Windows x64 GIS для исследователя. Из высот GeoTIFF строим производные, ищем линии, измеряем их и сохраняем независимые экспертные решения. Кандидат не означает тектонический разлом. Цель V1.0, Core 0.1.0, релиз не принят.

**Проверенная основа** — integration/phase-2-3-baseline, `61a6daa3bdc37570befd80b1b3500e593742c288`, [Core CI](https://github.com/NickBurk/Lineament-Studio/actions/runs/52768666961). Эта передача на feature/opencode-migration-handover. До её слияния документацию держать отдельной копией. Для исправлений ответвляться от актуальной integration, не от старой main или ветки документов.

1. Прочти [AGENTS](../../AGENTS.md), эту страницу, [состояние](CURRENT_STATUS.md) и [первое действие](NEXT_ACTIONS.md). Проверь git status -sb, git rev-parse HEAD, git fetch origin, git log -1 origin/integration/phase-2-3-baseline. Проверь gh pr list и gh run list --limit 5. При расхождении обнови только delta.
2. Найди ID в [матрице](REQUIREMENTS_STATUS.md), открой целевой раздел [MASTER_TZ](../../MASTER_TZ.md), [решения](OWNER_DECISIONS.md), [Skills](SKILLS_INDEX.md) и связанные тесты. До смены архитектуры прочти [карту](ARCHITECTURE_MAP.md). Не исследовать старый продукт.
3. Для чистого компьютера см. [инструкцию](ENVIRONMENT_SETUP.md). Из корня с uv 0.13.9:

```powershell
uv sync --locked --group desktop --python 3.11.18 --no-editable --reinstall-package lineament-core
uv run --no-sync python -m lineament_desktop --lang ru
uv run --no-sync pytest -q tests/test_portable_package.py
.\.venv\Scripts\python.exe scripts/check_handover.py
```

После изменений в src или смены ветки повтори установку обычного wheel первой командой. Закрой окно перед тестами. Приложение не требует AI. При отсутствии python в PATH используй .venv\Scripts\python.exe. Инструменты сборки подключаются отдельно.

**Первое действие:** проверить актуальную очередь в NEXT_ACTIONS и применимость ревью к первой открытой ветке. Не повторять подтверждённый CI. При блокировке продолжить анализ нативного состава LS-AUD-008, затем целостность проектов и тесты реальных ЦМР. Аудит #100 вошёл в integration.

Core независим от Qt и QGIS. CPU и offline-first. Не менять Wire 1.0, форматы и семантику вычислений без CCR/ADR. Никакой миграции при открытии. Не перезаписывать историю и не отменять публикацию после commit. Не расширять P2/P3. Только главный исполнитель интегрирует изменения. Независимые проверки разрешены по AGENT_HANDOVER.

Один логический diff на feature-ветке. Перед правкой назвать файлы, добавить тест, проверить ошибки и границы. Не ослаблять CI, не force push, не писать в main. До merge нужны независимое одобрение конкретного HEAD в PR и применимые проверки. После — новый точный SHA. Отчёт Owner по [формату](AGENT_HANDOVER.md). [Указатель передачи](../../OPENCODE_MIGRATION_READY.md).

Полный дизайн 0.11.1 в REVIEW. Заморожены только перечисленные в shell.1 элементы A–F. Перед UI-задачей сверить ZIP по [UI_STATUS](UI_STATUS.md). Не изменять Desktop по учебному примеру.

Действует заморозка функций. [Критерии M1–M7 и пробелы P0/P1](../../V1_RELEASE_COMPLETION.md). Внутренняя Beta не разрешает публикацию Stable.
