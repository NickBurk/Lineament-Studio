# Проверки на дату передачи

[Архивные ID, контрольные суммы и сроки хранения](HANDOVER_MANIFEST.json) · [история PR и точные refs](GIT_INVENTORY.json). Для событий pull_request различать HEAD и дерево тестового merge. Исполнения в пересекающихся наборах не суммировать. Ниже указаны исполнения и различные JUnit ID на каждую ОС, без failures, errors или skipped.

| Срез | Доказательства | Область |
|---|---|---|
| #120 merge 61a6daa | [Core](https://github.com/NickBurk/Lineament-Studio/actions/runs/52768666961) · [JUnit](https://github.com/NickBurk/Lineament-Studio/actions/runs/52770529150) · [ревью кандидата](https://github.com/NickBurk/Lineament-Studio/pull/120#issuecomment-8208404607) | Ubuntu и Windows 1095 / 650, четыре исторических состояния |
| #121 714031f | [Push](https://github.com/NickBurk/Lineament-Studio/actions/runs/52771080385) · [PR](https://github.com/NickBurk/Lineament-Studio/actions/runs/52771092497) · [UI](https://github.com/NickBurk/Lineament-Studio/actions/runs/52771092509) · [Onedir](https://github.com/NickBurk/Lineament-Studio/actions/runs/52771092400) | Оба Core 1098 / 653, Windows перед упаковкой 127 / 127. Это не новый Installer |
| #122 431acb5 | [Push](https://github.com/NickBurk/Lineament-Studio/actions/runs/52771515109) · [PR](https://github.com/NickBurk/Lineament-Studio/actions/runs/52771549374) | Оба Core 1095 / 650. Изменён тест истории |
| #102 c2dd9ac | [Push](https://github.com/NickBurk/Lineament-Studio/actions/runs/52666096622) · [PR](https://github.com/NickBurk/Lineament-Studio/actions/runs/52666102109) · [JUnit](https://github.com/NickBurk/Lineament-Studio/actions/runs/52667976795) | 1096 / 651 на прежней базе. Не покрывает архивный черновик или текущую интеграцию |

При передаче локальный доступ к архивам Actions не дал байты. [Один проверяющий прогон](https://github.com/NickBurk/Lineament-Studio/actions/runs/52824010807) успешно сверил девять сохранённых архивов #121 и #122 по SHA-256, XML и четырём историческим состояниям Core. Продукт повторно не собирался. Предшествующие #119 и #120 имеют отдельное доказательство.

## Внутренние AI-ревью, полученные до передачи

- #121. [Первоначальный отказ](https://github.com/NickBurk/Lineament-Studio/pull/121#issuecomment-8224093043) из-за утраты сообщения об отсутствии CRS. [Исправление](https://github.com/NickBurk/Lineament-Studio/pull/121#issuecomment-8224136976) на ebcaa4c проверено на реальном GeoTIFF, локально 79 тестов, 8 предупреждений GIS. [Итог APPROVE](https://github.com/NickBurk/Lineament-Studio/pull/121#issuecomment-8224191381) на 714031f после обновления номеров строк и хешей.
- #122. [APPROVE_WITH_NOTES](https://github.com/NickBurk/Lineament-Studio/pull/122#issuecomment-8224264751). Дополнительные сценарии обычной правки после сброса и экспорта третьей ревизии не проверены.
- #102. [APPROVE_WITH_NOTES](https://github.com/NickBurk/Lineament-Studio/pull/102#issuecomment-8207887755) на c2dd9ac. Для новой базы нужна оценка применимости.

Это комментарии AI, не формальные одобрения GitHub и не подпись человека. У #121 и #122 общая база 61a6daa. Совместное дерево ещё не проверено. После любого merge отдельно подтвердить итоговый SHA.
