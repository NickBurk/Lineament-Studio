# Skills, совместимость и границы

Использовать существующий [маршрутизатор](../SKILL_ROUTING.md). Проверены 11 отдельных SKILL.md, frontmatter name и description, уникальность и имена каталогов. В этих файлах нет обязательных вызовов Codex, ChatGPT или OpenAI. Роли не создают отдельных исполнителей. Пересечение GIS/Science покрывает одновременно систему координат и физический смысл, QA и Code Reviewer разделяют проверку результатов и ревью diff. Дублирование исходных файлов в .opencode не требуется. [OpenCode 2.6.7](https://github.com/anomalyco/opencode/blob/v2.6.7/services/site/src/docs/content/skills.mdx) читает .agents/skills. При отсутствии автоматического обнаружения открыть соответствующий файл вручную. Исторический 11_DEVELOPMENT/AGENT_SKILLS не заменяет .agents/skills.

## .agents/skills

- [code-reviewer](../../.agents/skills/code-reviewer/SKILL.md) — Проводит независимое ревью изменений Lineament Studio: корректность, архитектура, безопасность пользовательских данных, производительность, тесты и регрессии.
- [data-architecture-engineer](../../.agents/skills/data-architecture-engineer/SKILL.md) — Проектирует хранение, версионирование, целостность и обмен данными Lineament Studio: `.lspx`, SQLite, GeoPackage, GeoTIFF, импорт/экспорт и независимые экспертные датасеты.
- [geomorphology-structural-geology-expert](../../.agents/skills/geomorphology-structural-geology-expert/SKILL.md) — Проверяет геоморфологическую и структурно-геологическую интерпретацию линейных форм рельефа, разделяя измеренную геометрию и экспертный геологический вывод.
- [gis-geospatial-engineer](../../.agents/skills/gis-geospatial-engineer/SKILL.md) — Отвечает за геопространственную корректность Lineament Studio: DEM, GeoTIFF, CRS, GDAL, Rasterio, векторные данные и QGIS-совместимость.
- [python-desktop-developer](../../.agents/skills/python-desktop-developer/SKILL.md) — Реализует Lineament Studio на Python 3.11 и PySide6, соблюдая архитектурные границы, надёжность GUI, тестируемость и совместимость с Windows.
- [qa-test-engineer](../../.agents/skills/qa-test-engineer/SKILL.md) — Независимо проверяет Lineament Studio на уровнях unit, integration, GUI, end-to-end, regression и release acceptance.
- [release-engineer](../../.agents/skills/release-engineer/SKILL.md) — Готовит воспроизводимые сборки и выпуски Lineament Studio для Windows: PyInstaller, GDAL/PROJ runtime, зависимости, installer и release verification.
- [requirements-engineer](../../.agents/skills/requirements-engineer/SKILL.md) — Преобразует цели Lineament Studio в проверяемые требования, технические спецификации, сценарии и критерии приёмки. Используй до реализации функций и фаз.
- [scientific-computing-engineer](../../.agents/skills/scientific-computing-engineer/SKILL.md) — Разрабатывает и проверяет численные алгоритмы Lineament Studio, обработку массивов, фильтрацию, метрики, оптимизацию и воспроизводимость научных вычислений.
- [software-architect](../../.agents/skills/software-architect/SKILL.md) — Проектирует и проверяет архитектуру Lineament Studio, границы модулей, интерфейсы, зависимости и ADR. Используй для новых подсистем, крупных изменений, рефакторинга и архитектурных конфликтов.
- [ui-ux-designer](../../.agents/skills/ui-ux-designer/SKILL.md) — Проектирует понятный, последовательный и доступный интерфейс Lineament Studio на PySide6: навигацию, сценарии, формы, карты и состояния операций.
## .opencode/skills

- [ls-checkpoint](../../.opencode/skills/ls-checkpoint/SKILL.md) — Экономный Git workflow и передача контекста
- [ls-release-assurance](../../.opencode/skills/ls-release-assurance/SKILL.md) — Проверка безопасности, воспроизводимости и производительности перед Windows RC
- [ls-review-data](../../.opencode/skills/ls-review-data/SKILL.md) — Независимая экспертиза, качество разметки и Dataset
- [ls-ui-governance](../../.opencode/skills/ls-ui-governance/SKILL.md) — Сверка версий макета и технических контрактов Desktop
