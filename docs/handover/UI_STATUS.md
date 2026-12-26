# Дизайн отдельно от приложения

[PR #100](https://github.com/NickBurk/Lineament-Studio/pull/100) HEAD b3468b64f694333d9b972e4a9f9ee076553875c6 от #99. Сверить новые проверки по HEAD. Не сливать без применимого ревью. При новой базе сверить delta.

```powershell
git fetch origin feature/ui-design-governance design/ui-prototypes
git worktree add --detach ../ls-ui b3468b64f694333d9b972e4a9f9ee076553875c6
git worktree add --detach ../ls-design 27189bc36ddbb3f6b14d4a0f5ec8b72e3135e3c7
```

В [docs/ui](https://github.com/NickBurk/Lineament-Studio/tree/b3468b64f694333d9b972e4a9f9ee076553875c6/docs/ui) читать DESIGNER_FEEDBACK.md, UI_CORE_COMPATIBILITY.md, UI_PARAMETER_CATALOG.json. Детали в UI_IMPLEMENTATION_AUDIT.md, UI_CONTRACT_GAPS.md, UI_INTEGRATION_PLAN.md и STATUS.md. В архиве передачи копия документов находится в PR-100/docs/ui/. Образцы дизайна не включать в поставку приложения.

## Активный кандидат 0.11.1 · REVIEW

[Оригинал](https://github.com/NickBurk/Lineament-Studio/blob/529553982d0465d0a3a9d950410b3556150a3787/ui-design/0.11.1/Lineament_UI_0.11.1.zip) · [проверка UI](https://github.com/NickBurk/Lineament-Studio/actions/runs/51969176162) · [план A–M](https://github.com/NickBurk/Lineament-Studio/blob/b3468b64f694333d9b972e4a9f9ee076553875c6/docs/ui/UI_INTEGRATION_PLAN.md).

```powershell
$z = "../ls-design/ui-design/0.11.1/Lineament_UI_0.11.1.zip"
$expected = "e7ff13ffafc08d747856e9121272a14eec23466b8a0559db65099160d61dd558"
if ((Get-FileHash -LiteralPath $z -Algorithm SHA256 -ErrorAction Stop).Hash -ne $expected) { throw "UI archive mismatch" }
```

Сверить версию и SHA каждого полученного ZIP по ui-design/VERSION_MANIFEST.json. Архив передачи включает также 0.10.0 и 0.11.0. Отдельных 0.10.1, 0.9 и аудита 0.9 нет. Внутренние UI Design, Help Library и UI Contract 0.11.1 DRAFT, Design System 0.11.0 DRAFT. Product V1.0 цель, Core 0.1.0, Desktop UI по SHA. Первичен текущий PR-100/docs/ui/UI_PARAMETER_CATALOG.json. Вложенный design/review внутри ZIP — снимок предыдущей сверки 940b8b9.

## Первая задача Desktop Developer

1. Сверить исходники с базой ad6370b и проверить delta #105–107. Для #100 запустить probe.py по инструкции workflow UI governance. Сверить сигналы, QAction и четыре dock, не копировать прежние номера строк. Конфигурация агента не даёт разрешения на изменение приложения.
2. Передать Owner решение по A/B (каркас), D/E (темы и словарь) и локальному F1 без схемы F. Для C сначала сопоставить четыре реальные панели трём ID. До отдельного утверждения конкретных частей в Qt ничего из макета не заменять. Ни одна часть не FROZEN.
3. Подтверждены 145 уникальных ID, у 134 есть хотя бы одна прямая предметная связь по аудиту, 10 точных пар операция/версия. Не считать refs разрешением на вызов. В первую очередь проверить фактор 3 и fitWindow (дробная ширина), дубль ID при restore, tile и открытые границы. LoG и mixed global исправлены в демо. T01–07 относятся к HTML с ограничениями, T08 открыт. Использовать STATUS и DESIGNER_FEEDBACK в PR-100/docs/ui/.
4. CCR-UI-01 — один снимок принятой выборки для восьми потребителей. 02 — семантика диапазонов и автономная справка. 03 — версии геометрии, участники, история и Consensus. Это предложения. Сохранить Wire, форматы и алгоритмы. Не импортировать LS-DEMO-0111 в проект. Не запускать файлы из оригинала без проверки.
