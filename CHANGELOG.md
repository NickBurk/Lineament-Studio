# Changelog

## Unreleased — Windows Beta

- Создание и повторное открытие проектов `.lspx`, импорт GeoTIFF DEM
  по ссылке или с копированием. Карта отображает производные рельефа
  и векторные линии в сетке проекта.
- Отмывка, разнонаправленная отмывка, уклон, кривизна, TPI и локальный
  рельеф. Пакетный запуск применяет выбранные настройки к DEM проекта.
- Полнорастровое выделение линий Canny/Hough. Проект сохраняет исходную
  проекцию в GeoPackage. Экспорт GeoJSON использует WGS 84.
- Отдельные экспертные снимки, сравнение и консенсус, экспорт обучающих
  чипов и масок. Доступны Random Forest, Extra Trees и Gradient Boosting
  для поддерживаемого табличного профиля.
- Геологические карты, внешние наборы OSM, научные отчёты HTML/PDF
  и отдельный адаптер QGIS Processing.

Для записи полнорастрового результата требуется явное обновление проекта
до формата 2.2. Перед обновлением сделайте полную копию папки проекта.
Старые проекты можно открыть в совместимом режиме и экспортировать линии
в отдельный GeoPackage. Внешние слои и отдельные экспертные снимки следует
сохранять вместе с проектом. Кандидатные линии требуют экспертной проверки.
Онлайн-запрос OSM требует сети.

## 0.2.1 — 2026-11-27
- Зафиксирован новый репозиторий `Lineament-Studio` как clean start.
- Исключены перенос и использование кода/Git history `linia-app`.
- Phase 0 заменена на Repository Bootstrap & Architecture Baseline.
- Удалён устаревший `LEGACY_BASELINE.md`; добавлен `NEW_REPOSITORY_BASELINE.md`.
- Обновлены AGENTS, agent instructions, Git workflow, roadmap, Decision Register и Open Questions.

## 0.2.0 — 2026-11-27
- Встроен исходный Engineering Skills Pack v1.0: 11 Skills, AGENTS.md, routing и 4 templates.
- Исправлено имя главного файла проекта на `project.lspx`; добавлен ADR-0001.
- Уточнены project manifest, SQLite catalog, Reference/Copy, relink, checksum и migrations.
- Усилены требования к DEM Preflight и геопространственной корректности.
- Добавлены атомарные требования, методы проверки, Given/When/Then и NFR verification.
- Усилены scientific computing, domain interpretation, QA, Code Review, UX accessibility и release gates.

## 0.1.0 — 2026-11-27
- Создан первый комплект Master Specification.
