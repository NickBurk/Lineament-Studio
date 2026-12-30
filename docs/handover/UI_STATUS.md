# Дизайн отдельно от приложения

[PR #120](https://github.com/NickBurk/Lineament-Studio/pull/120) срез ba98ca789174022d612f21c35a81f82f3de0c4b1 после интеграции #100, #118 и #119. Метаданные сохранённой ЦМР показаны также при потере внешнего файла (#120). Сверять изменения по актуальному HEAD.

```powershell
git fetch origin integration/phase-2-3-baseline design/ui-prototypes
git worktree add --detach ../ls-ui ba98ca789174022d612f21c35a81f82f3de0c4b1
git worktree add --detach ../ls-design 27189bc36ddbb3f6b14d4a0f5ec8b72e3135e3c7
```

В [docs/ui](https://github.com/NickBurk/Lineament-Studio/tree/ba98ca789174022d612f21c35a81f82f3de0c4b1/docs/ui) читать DESIGNER_FEEDBACK.md, UI_CORE_COMPATIBILITY.md, UI_PARAMETER_CATALOG.json. Детали в UI_IMPLEMENTATION_AUDIT.md, UI_CONTRACT_GAPS.md, UI_INTEGRATION_PLAN.md и STATUS.md. В архиве передачи копия документов находится в PR-100/docs/ui/. Образцы дизайна не включать в поставку приложения.

## Активный кандидат 0.11.1 · REVIEW

[Оригинал](https://github.com/NickBurk/Lineament-Studio/blob/529553982d0465d0a3a9d950410b3556150a3787/ui-design/0.11.1/Lineament_UI_0.11.1.zip) · [проверка UI](https://github.com/NickBurk/Lineament-Studio/actions/runs/52669556896) · [план A–M](https://github.com/NickBurk/Lineament-Studio/blob/ba98ca789174022d612f21c35a81f82f3de0c4b1/docs/ui/UI_INTEGRATION_PLAN.md).

```powershell
$z = "../ls-design/ui-design/0.11.1/Lineament_UI_0.11.1.zip"
$expected = "e7ff13ffafc08d747856e9121272a14eec23466b8a0559db65099160d61dd558"
if ((Get-FileHash -LiteralPath $z -Algorithm SHA256 -ErrorAction Stop).Hash -ne $expected) { throw "UI archive mismatch" }
```

Сверить версию и SHA каждого полученного ZIP по ui-design/VERSION_MANIFEST.json. Архив передачи включает также 0.10.0 и 0.11.0. Отдельных 0.10.1, 0.9 и аудита 0.9 нет. Внутренние UI Design, Help Library и UI Contract 0.11.1 DRAFT, Design System 0.11.0 DRAFT. Product V1.0 цель, Core 0.1.0, Desktop UI по SHA. Первичен текущий PR-100/docs/ui/UI_PARAMETER_CATALOG.json. Вложенный design/review внутри ZIP — снимок предыдущей сверки 940b8b9.

## Частичная фиксация · 35 ID

[ui-design/v0.11.1-shell.1](https://github.com/NickBurk/Lineament-Studio/blob/24aa6cad1fa194458d013acea341548ea8608d85/ui-design/baselines/0.11.1-shell.1.json) · SHA-256 файла `f7ebae3f2f77476c3c7a7675563cbe3dd2867322c4bbe90582ae55404cb274c7`. Получить отдельно через git fetch origin tag ui-design/v0.11.1-shell.1 и проверить git rev-parse 'ui-design/v0.11.1-shell.1^{commit}'. Исходный реестр выше фиксирует состояние до решения Owner. FROZEN относится только к перечисленным аспектам, приоритет имеет JSON по тегу. G–M, ws.final, ws.transform, ws.extensions и все научные параметры исключены.

В #117 объединены #108–114. Проверять следующие функции регрессионно.

1. UI-INT-01 [#108](https://github.com/NickBurk/Lineament-Studio/pull/108) — заголовок win.main. Затем 02 меню существующих QAction, 03 навигация по реализованным областям, 04 «Окна» и четыре реальные QDockWidget для трёх контейнеров. Закрытие, восстановление, размер, закрепление, профили и сброс, режим карты, проверка отключения монитора. Хранить локально между запусками, вне проекта.
2. 05 две темы, 06 RU/EN, 07 локальная оболочка F1 с возвратом фокуса. 08 показывает применимые поля обработки вне редактора, в поле сохраняет контекст и ввод. Полная библиотека ожидает CCR-UI-02. Для каждой фазы отдельный малый PR, GUI-тест, diff против тега, трассировка, независимая проверка и откат revert. При обновлении базы проверить probe.py, выбор источника и активный canvas. Проверенные элементы оболочки не утверждают содержимое методик.
3. Подтверждены 145 уникальных ID, у 134 есть хотя бы одна прямая предметная связь по аудиту, 10 точных пар операция/версия. Не считать refs разрешением на вызов. В первую очередь проверить фактор 3 и fitWindow (дробная ширина), дубль ID при restore, tile и открытые границы. LoG и mixed global исправлены в демо. T01–07 относятся к HTML с ограничениями, T08 открыт. Использовать STATUS и DESIGNER_FEEDBACK в PR-100/docs/ui/.

## CCR-UI · рекомендации до решения Owner

| Запрос | Что можно сейчас | Предлагаемый вариант и риск |
|---|---|---|
| 01, итоговый анализ | Анализ выбранной детекции с явным источником | Один неизменяемый снимок выборки в Core для статистики, плотности, узлов, отчётов и экспорта. Связать ID набора, ревизию, фильтр, AOI, маску покрытия, результат и версию геометрии. Прямое чтение текущей таблицы Qt сделает результаты невоспроизводимыми. Высокая трудоёмкость. |
| 02, параметры и Help | Локальный F1 без исполнения HTML | Генерировать RU/EN карточки из версионных дескрипторов и валидаторов Core. Проверять единицы, ноль и границы, упаковывать статический текст без сети. Ручная копия диапазонов устаревает. Средняя трудоёмкость. |
| 03, экспертиза | Существующие ревизии и снимки | Сохранять checksum, автора, исходный ID и версию геометрии, отдельную отмену и явное согласование перед Dataset. Запретить молчаливую перезапись и импорт LS-DEMO-0111. Версионирование геометрии и согласование требуют нового решения. Высокая трудоёмкость. |

Wire, форматы и вычислительные контракты не менять до утверждения применимых CCR.

Аудит [фактических экранов Qt](https://github.com/NickBurk/Lineament-Studio/blob/ba98ca789174022d612f21c35a81f82f3de0c4b1/docs/ui/qt/README.md) после #117 включает 32 общих действия, 24 поля и 43 карточки. Обновлённый каталог отражает реализацию. Ссылка audit_ref и хеш исторического каталога в неизменяемом shell.1 относятся к прежнему аудиту b3468b6. Проверять оба по своим SHA.
