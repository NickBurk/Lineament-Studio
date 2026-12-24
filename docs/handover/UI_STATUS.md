# Дизайн отдельно от приложения

[PR #100](https://github.com/NickBurk/Lineament-Studio/pull/100) HEAD a0fa04edb97060417f4507fe176f26e607d2dc05 от #99. Core push 51507960066, PR 51507967032 и UI governance 51507967035 SUCCESS. Не сливать без применимого ревью. При новой базе сверить delta.

```powershell
git fetch origin feature/ui-design-governance design/ui-prototypes
git worktree add --detach ../ls-ui a0fa04edb97060417f4507fe176f26e607d2dc05
git worktree add --detach ../ls-design 1432da6103c988effc32904e19c9542f7520f271
```

В [docs/ui](https://github.com/NickBurk/Lineament-Studio/tree/a0fa04edb97060417f4507fe176f26e607d2dc05/docs/ui) читать DESIGNER_FEEDBACK.md, UI_CORE_COMPATIBILITY.md, UI_PARAMETER_CATALOG.json. Детали в UI_IMPLEMENTATION_AUDIT.md, UI_CONTRACT_GAPS.md, UI_INTEGRATION_PLAN.md и STATUS.md. Единый оригинал ui-design/0.10.0/Lineament_UI_0.10.0.zip в design/ui-prototypes, SHA-256 685558f01b2a998cc991e991134405739f30c69a5a757a69bfd51eb9c6c6bef4. Версии 0.9, аудит 0.9, 0.10.1 и 0.11.0 заявлены, оригиналы не подтверждены. При поступлении регистрировать в этой ветке отдельно с digest, не исправлять пакет на месте.

Дизайн, Design System, Help Library и UI Contract каждый 0.10.0 DRAFT, схема Help 2.0.0. Product V1.0 цель, Core 0.1.0, отдельный Desktop UI номер не подтверждён. 125 ID макета, 94 без прямых refs, 10 совпадений operation/version. В Qt 32 действия, 4 панели. Не считать демо контрактом. Исправить диапазоны LoG, mixed NoData в global, единицы TPI и LSM. Не активировать UI-INT до решения Owner. Контракты CCR-UI-01 (отчёт по снимку), 02 (справка), 03 (ревизии и undo) на обсуждении.
