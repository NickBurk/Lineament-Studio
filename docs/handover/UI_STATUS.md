# Дизайн отдельно от приложения

[PR #100](https://github.com/NickBurk/Lineament-Studio/pull/100) HEAD 940b8b9a91768d76490125966709795932c96974 от #99. Сверить новые проверки по HEAD. Не сливать без применимого ревью. При новой базе сверить delta.

```powershell
git fetch origin feature/ui-design-governance design/ui-prototypes
git worktree add --detach ../ls-ui 940b8b9a91768d76490125966709795932c96974
git worktree add --detach ../ls-design f4a491c69c0046ed0a43de008660284bdf13fcce
```

В [docs/ui](https://github.com/NickBurk/Lineament-Studio/tree/940b8b9a91768d76490125966709795932c96974/docs/ui) читать DESIGNER_FEEDBACK.md, UI_CORE_COMPATIBILITY.md, UI_PARAMETER_CATALOG.json. Детали в UI_IMPLEMENTATION_AUDIT.md, UI_CONTRACT_GAPS.md, UI_INTEGRATION_PLAN.md и STATUS.md. В архиве передачи копия документов находится в PR-100/docs/ui/. Образцы дизайна не включать в поставку приложения.

## Активный кандидат 0.11.0 · REVIEW

[Оригинал](https://github.com/NickBurk/Lineament-Studio/blob/919ba86efc6a40d7c27d3072c8b215b018148f79/ui-design/0.11.0/Lineament_UI_0.11.0.zip) неизменён. В пакете передачи путь от корня совпадает с веткой хранения. Из каталога проекта после команд выше проверить оригинал следующим образом.

```powershell
$z = "../ls-design/ui-design/0.11.0/Lineament_UI_0.11.0.zip"
$expected = "49a42cab2c2899afa45aaa827013dd0a4e0c9a640e90ffca196ead8f240818a2"
if ((Get-FileHash -LiteralPath $z -Algorithm SHA256 -ErrorAction Stop).Hash -ne $expected) { throw "UI archive mismatch" }
```

Внешний REVIEW разрешает аудит. В ZIP дизайн, Design System, Help Library и UI Contract каждый 0.11.0 DRAFT. Product V1.0 цель, Core 0.1.0, Desktop UI версионируется SHA. Сравнение с 0.10.0 прямое. Нет отдельных оригиналов 0.10.1, 0.9 и аудита 0.9.

137 ID, 106 без прямых refs, 10 совпадений operation/version. В Qt 32 действия, 4 панели. T01–07 в объёме демо, T08 открыт. Сначала воспроизвести на новом дизайнерском кандидате граничные примеры LoG и global с маской по DESIGNER_FEEDBACK. Сверить единицы TPI и LSM, выключение scale и пределы. Не изменять Core под макет. Сохранить исходные ID, сверить геометрию, область, справку и ревизии по CCR-UI-01…03. Не импортировать LS-DEMO-011 в .lspx. Не активировать UI-INT до отдельного решения Owner. При интеграции #105 обновить координаты привязок, сохранив строгие проверки.
