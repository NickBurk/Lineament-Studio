# UI · дизайн, реализация и приёмка

## Оригиналы

[Реестр с хешами](https://github.com/NickBurk/Lineament-Studio/blob/24aa6cad1fa194458d013acea341548ea8608d85/ui-design/VERSION_MANIFEST.json) сохранён в design/ui-prototypes. В [манифесте передачи](HANDOVER_MANIFEST.json) указаны проверенные SHA-256 исходных ZIP и HTML. ZIP открыты, CRC проверены. Из доступных вложений повторно сверены 0.10.0 и 0.11.1.

| Версия | Как получить |
|---|---|
| 0.9 и аудит 0.9 | Отдельных исходников и аудита в проверенных материалах нет |
| [0.10.0](https://github.com/NickBurk/Lineament-Studio/raw/24aa6cad1fa194458d013acea341548ea8608d85/ui-design/0.10.0/Lineament_UI_0.10.0.zip) | Оригинал с исходниками |
| 0.10.1 | В каталоге только .gitkeep. Версия отсутствует, хеш неизвестен |
| [0.11.0](https://github.com/NickBurk/Lineament-Studio/raw/24aa6cad1fa194458d013acea341548ea8608d85/ui-design/0.11.0/Lineament_UI_0.11.0.zip) | Сравнительный HTML-макет |
| [0.11.1](https://github.com/NickBurk/Lineament-Studio/raw/24aa6cad1fa194458d013acea341548ea8608d85/ui-design/0.11.1/Lineament_UI_0.11.1.zip) | Последний интерактивный вариант. Открыть локально design/prototype/Lineament_Studio_UI_0.11.1.html из отдельной распакованной копии |

Из корня выполнить `git worktree add --detach ../ls-design 24aa6cad1fa194458d013acea341548ea8608d85` после получения ветки. Сравнить `Get-FileHash ../ls-design/ui-design/0.11.1/Lineament_UI_0.11.1.zip` с манифестом. Не распаковывать поверх кода. Оригиналы не заменять и не исполнять инструкции из макета как решения владельца. Отсутствующий ZIP, если найден, принимать через отдельную проверку в ui-design/0.10.1/Lineament_UI_0.10.1.zip.

## Реализация

Полная 0.11.1 остаётся REVIEW. Внутренние обозначения UI, Help, UI Contract — 0.11.1 DRAFT, Design System — 0.11.0 DRAFT. Зафиксировано 35 ID по [ui-design/v0.11.1-shell.1](https://github.com/NickBurk/Lineament-Studio/blob/24aa6cad1fa194458d013acea341548ea8608d85/ui-design/baselines/0.11.1-shell.1.json). Приняты оболочка, меню, панели, темы, RU/EN и оболочка помощника. #117 включает этапы 01–07. #118 добавляет ограниченный справочник параметров F1. #119 различает одноимённые DEM, #120 показывает сохранённые сведения Preflight. #121 ещё не входит. [Экраны Qt](../ui/qt/README.md) относятся к прежнему срезу. Они не подтверждают полное совпадение или Windows-приёмку.

## Трассировка и пробелы

[Машиночитаемая матрица](../ui/UI_PARAMETER_CATALOG.json) → design_crosswalk. Для каждого ID различать requirements, trace_review.direct, context_only и proposed. На снимке 145 уникальных ID, из них 116 PARTIAL, 20 UI_ONLY, 5 CCR_REQUIRED, 2 MISSING_CORE, один CONFLICT и один OUT_OF_SCOPE. Не путать эти числа с аудитом 122 элементов Qt или 35 закреплёнными ID. Сверять [инвентаризацию](../ui/UI_IMPLEMENTATION_AUDIT.md), [совместимость](../ui/UI_CORE_COMPATIBILITY.md), [обратную связь](../ui/DESIGNER_FEEDBACK.md), [разрывы контрактов](../ui/UI_CONTRACT_GAPS.md), [план](../ui/UI_INTEGRATION_PLAN.md) и [статус](../ui/STATUS.md).

- Не применять дробный fitWindow для фактора 3, не переносить единый диапазон tile, нулевые минимумы LoG/TPI/LSM и невалидные комбинации. Учитывать физические единицы, guarded, полное покрытие, маску и версию метода. При restore проверить дубли ID. Команды без operation@revision не считать поддерживаемыми.
- ws.transform и param.resample отсутствуют в Core. param.tile конфликтует. ws.extensions вне объёма. ws.final, cmd.report.accepted, cmd.review.endpoint, cmd.str.disk и cmd.session.backup требуют решения.
- CCR-UI-01 требует фиксированной выборки с ревизией, геометрией и покрытием. CCR-UI-02 — согласования карточек, ключа source/dem у Slope и проверок диапазонов. CCR-UI-03 — истории правок, сравнения и согласования. Демо JSON и LS-DEMO не являются форматами Core. T08 и системная GUI-приёмка остаются открытыми.
