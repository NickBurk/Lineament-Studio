# Передача Lineament Studio · подготовлена к пробному запуску

**Статус PARTIAL. Фактическая передача управления не состоялась.** Ветка feature/opencode-migration-handover от integration/phase-2-3-baseline. Проверенный продукт 61a6daa3bdc37570befd80b1b3500e593742c288, Core CI 52768666961 и проверка JUnit 52770529150. SHA пакета и SHA кандидата PR сверять отдельно. Для текущей копии выполнить git rev-parse HEAD, для архива см. HANDOVER_SHA.txt.

**Начните с [START_HERE](docs/handover/START_HERE.md) и [Windows-инструкции](docs/handover/ENVIRONMENT_SETUP.md).** Не требуется история диалогов. [Обзор](docs/handover/PROJECT_OVERVIEW.md), [карта проекта](docs/handover/REPOSITORY_MAP.md), [машинный индекс](docs/handover/HANDOVER_MANIFEST.json).

| Тема | Где продолжить |
|---|---|
| Открытые PR, Core, Desktop, установка | [Состояние](docs/handover/CURRENT_STATUS.md) и [первая задача](docs/handover/NEXT_ACTIONS.md) |
| 62 FR и 16 NFR | [Матрица](docs/handover/REQUIREMENTS_STATUS.md), 59 ограниченных профилей, 18 в работе, один не начат. [Порядок завершения](docs/handover/DEVELOPMENT_ROADMAP.md) |
| Ошибки и ограничения | [Дефекты](docs/handover/KNOWN_ISSUES.md), [долг](docs/handover/TECHNICAL_DEBT.md) |
| Архитектурные решения и вопросы | [Карта](docs/handover/ARCHITECTURE_MAP.md), [ADR, CCR, OQ и решения Owner](docs/handover/OWNER_DECISIONS.md) |
| Научная и UI-передача | [Методы](docs/handover/ALGORITHM_STATUS.md), [дизайн](docs/handover/UI_STATUS.md) |
| Права и воспроизведение | [Зависимости](docs/handover/DEPENDENCIES.md), [QA](docs/handover/TESTING_GUIDE.md), [сборка](docs/handover/BUILD_GUIDE.md), [релиз](docs/handover/RELEASE_CHECKLIST.md) |
| Конфигурация | [opencode.json](opencode.json), [.opencode/agents](.opencode/agents), [.opencode/commands](.opencode/commands), [15 Skills](docs/handover/SKILLS_INDEX.md), [проверка миграции](docs/handover/MIGRATION_CHECKLIST.md) |

Подготовлены Architect, Core, GIS, Science, Desktop, QA и Release. [Ответственность и лимиты](docs/handover/AGENT_HANDOVER.md). Независимое AI-ревью разрешено. Смена основного исполнителя ожидает Owner. Провайдер не назначен. Пока не приняты Windows и выбранная модель, сохранить прежнее окружение. Перед переходом проверить приватный доступ, обе ветки UI, свежий PR и точный SHA. Архив документов не содержит бинарных зависимостей.

## Первое сообщение после переключения

> Ты главный архитектор Lineament Studio. Работай один, не вызывай subagent. Открой AGENTS.md и docs/handover/START_HERE.md. Сверь Git, текущие PR и SHA. Найди первый открытый PR по NEXT_ACTIONS, сверь интеграционный SHA, JUnit и независимое ревью. При блокировке продолжи LS-AUD-008 по NEXT_ACTIONS.md. Не повторяй действующие проверки. Перед изменением назови файлы, затем выполни минимальную правку и тесты. Не изменяй договорённости, не публикуй и не выполняй merge без gates. Дай короткий checkpoint с evidence.

## Откат

Сохранить diff и SHA новой работы в своей ветке, закрыть OpenCode. Открыть прежний worktree, сверить origin и продолжить с последнего проверенного SHA. Не выполнять reset, downgrade, удаление данных или принудительную синхронизацию. Локальные настройки провайдера не копировать. Переход не меняет ни формат проекта, ни запуск программы.

## Зафиксированная проверка

Исходный срез передачи `a620383a6985d238cad70dfc96195ed9e6cd9beb`. Содержимое инструкций и проверок на нём испытано через отдельный git clone --no-local с пустой .venv, Linux, CPython 3.11.18, uv 0.13.9. Проверяющий скрипт нашёл 78 требований, 27 профилей, 15 Skills. Проверены импорты GIS, Qt, OpenCV, Worker hello 1.0, видимое окно ProjectWindow RU offscreen с 32 действиями и штатным закрытием через Qt event loop. 26 тестов (handover, portable, Desktop entry point, GIS runtime и private pins) прошли без ошибок и пропусков. Ruff check и format для новых Python-файлов прошли.

OpenCode CLI 2.6.7 debug config и debug agents прочитали проект, 7 primary с запретом subagent. Проверен YAML frontmatter. Агентские сессии, провайдер и действия slash-команд не запускались. Не подтверждены чистая Windows, PowerShell-автоматизация и полная RC-сборка. Коммит записи результата следует за проверенным срезом. Точный HEAD выдачи — HANDOVER_SHA.txt внутри архива и страница PR.

## UI 0.11.1 · REVIEW

[Хеши и порядок проверки](docs/handover/UI_STATUS.md). Оригиналы 0.10.0, 0.11.0 и 0.11.1, реестр, проверка и план групп A–M приложены к архиву отдельно от приложения. Проверить SHA256SUMS и HANDOVER_SHA.txt. Указатели закреплены в docs/handover/HANDOVER_MANIFEST.json. Owner утвердил оболочку A–F только в пределах ui-design/v0.11.1-shell.1. Остальной дизайн в REVIEW.
