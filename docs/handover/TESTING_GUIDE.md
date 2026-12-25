# Тесты и доказательства

Сначала обновите окружение по [инструкции](ENVIRONMENT_SETUP.md) для текущего кода, включая изменения в src. Тестовый pythonpath может скрыть отсутствие установленного пакета. Затем тест изменения и отрицательный случай. Например,

```powershell
uv run --no-sync pytest -q tests/test_portable_package.py -k installed_payload
uv run --no-sync pytest -q tests/desktop/test_app.py tests/gis/test_runtime.py
uv run --no-sync pytest -q tests/integration/test_worker.py tests/data/test_project.py
uv run --no-sync pytest -q tests/science/test_slope.py tests/science/test_global_hough.py
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
git diff --check
```

Для полной приёмки исполнить [core.yml](../../.github/workflows/core.yml) на Ubuntu и Windows CPython 3.11, включая wheel isolation, все шесть наборов и реальный исторический reader 5bfe3b31a7f389402fac210abd564ee6d5287099. Группы uv отличаются, не складывать повторные локальные прогоны. Linux без экрана требует libegl1 и QT_QPA_PLATFORM=offscreen. Для GUI ещё нужен интерактивный тест Windows.

Сохранить run ID, head, фактический checkout, event, jobs и архивы. gh run view RUN_ID и gh run download RUN_ID -D ПУСТАЯ_ПАПКА. Считать каждый testcase ровно один раз в каждом наборе, требовать все ожидаемые файлы обеих ОС, отсутствие failure/error/skipped, не пустой набор и проверенные исторические состояния. При дублирующихся именах сверить suite и параметры. После merge отдельная exact-SHA проверка. Если dispatch недоступен, только разрешённая новая проверочная feature-ссылка на точный SHA после сверки отсутствия дубля. Не заменять результат синтетическим merge PR.

Научная приёмка отдельно по [плану](../../09_SCIENCE_AND_QA/TESTING_STRATEGY.md). Сохранять SHA входов, параметры, контрольную геометрию, количественные допуски, независимую выборку и версию. Измерять память GUI и дочерних процессов, время, временный диск и отмену. Геологическую достоверность оценивает эксперт.
