# Продолжение с принятой базы #101

Получить git fetch origin, git log -1 origin/integration/phase-2-3-baseline и gh pr list. Пропустить уже объединённые PR только после проверки merge SHA. Для остальных сверить head, родителей проверенного дерева и применимость решения по [правилам ревью](AGENT_HANDOVER.md). Номера ведут к опубликованным техническим AI-заключениям без подмены человеческого согласования.

| Очередь | Проверенный HEAD и область | Действие |
|---|---|---|
| [#103](https://github.com/NickBurk/Lineament-Studio/pull/103#issuecomment-8118961567) | e846a5e771920169bb3f05e8aece127bc89499b5 миграция | Сверить JUnit push 52099908091, PR 52099913990, Windows 52099913974, затем интеграция и точный CI |
| [#104](https://github.com/NickBurk/Lineament-Studio/pull/104#issuecomment-8118931538) | 867ccb42c8ec330392b6f6fdbd36372d5ece194c staging | Синхронизировать с #103, проверить совместный recovery и владение staging. Сохранить ограничение одного писателя |
| [#105](https://github.com/NickBurk/Lineament-Studio/pull/105#issuecomment-8118953053) | fff24eb15637af6d707afe00248366a6602276bf результат детекции | Сохранить идентичность слоёв и пустой результат |
| [#106](https://github.com/NickBurk/Lineament-Studio/pull/106#issuecomment-8118985862) | 76375d792c519afa3ca012e846fdd5951ad07812 Relink | Не потерять запрет Support без DEM и восстановление после Relink |
| [#107](https://github.com/NickBurk/Lineament-Studio/pull/107#issuecomment-8118953645) | 2cff1aeec5aa5316f495870030bf53e28182c5d1 Worker | Сверить ошибку связи и завершение процесса на совместном дереве |
| [#100](https://github.com/NickBurk/Lineament-Studio/pull/100#issuecomment-8118961312) | b3468b64f694333d9b972e4a9f9ee076553875c6 UI-аудит | Сохранить исходный срез, заново проверить изменившиеся ссылки и биндинги после Desktop PR |
| [#108](https://github.com/NickBurk/Lineament-Studio/pull/108#issuecomment-8119065615) | 3e221524979ae66f3509e5bfcfedc1665627c035 оболочка | Проверить на новом Desktop, затем UI-INT-02 по [UI_STATUS](UI_STATUS.md) |

#102 — отдельно подтвердить HEAD передачи, проверку архива и ссылки. При блокировке рабочей очереди проверить LS-AUD-006/007/008 по применимости и зависимостям, доказательства по реальным ЦМР, затем [приёмку](RELEASE_CHECKLIST.md). Сверять временные результаты через актуальные PR и журнал #15. Не повторять подтверждённые испытания без изменения условий.
