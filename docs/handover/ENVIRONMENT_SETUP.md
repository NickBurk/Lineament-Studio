# Windows 10 x64 · начать с чистого компьютера

Это среда разработки. Для запуска готового Portable Python не нужен. Нужен свободный диск для двух копий проекта, виртуальной среды и временных растров. Не используйте единственную копию пользовательских данных для испытаний.

1. В «Параметры → Система → О системе» убедитесь в 64-разрядной Windows. Установите [Git for Windows](https://git-scm.com/download/win), [PowerShell 7](https://github.com/PowerShell/PowerShell/releases), [Python 3.11 x64](https://www.python.org/downloads/windows/) с launcher py. Для автоматической выдачи uv подходящего интерпретатора также достаточно отдельного Python с pip. Не отключайте проверку подписей или системные ограничения. Откройте новое окно PowerShell 7 без прав администратора.
2. Установите инструмент зависимостей. Если uv не найден, добавьте папку Scripts из сообщения pip в пользовательский PATH и переоткройте окно. GitHub CLI (gh) нужен только для работы с PR и Actions.

```powershell
git --version
py -3.11 -m pip install --user uv==0.13.9
uv --version
Set-Location $HOME
git clone --branch feature/opencode-migration-handover https://github.com/NickBurk/Lineament-Studio.git Lineament-Dev
Set-Location Lineament-Dev
git status -sb
git rev-parse HEAD
Get-Content -Encoding utf8 docs/handover/START_HERE.md
```

3. Сверьте SHA с PR. После merge используйте актуальную интеграционную ветку вместо ветки передачи. Не переключайте грязную рабочую копию. Сначала сохраните собственные изменения в отдельной ветке. Перед запуском прочитайте scripts/setup_handover.ps1. Он проверяет версию uv, синхронизирует .venv по uv.lock, проверяет каталог и импорты GIS.

```powershell
./scripts/setup_handover.ps1 -Smoke
```

Если сценарии запрещены политикой, используйте команды вручную, не ослабляйте политику:

```powershell
uv sync --locked --group desktop --python 3.11.18 --no-editable --reinstall-package lineament-core
.\.venv\Scripts\python.exe scripts/check_handover.py
.\.venv\Scripts\python.exe -I -c "import lineament_core, lineament_desktop; import rasterio, pyogrio, cv2, PySide6; print(rasterio.__gdal_version__,pyogrio.__gdal_version__)"
.\.venv\Scripts\python.exe -m pytest -q tests/desktop/test_app.py tests/test_portable_package.py
```

При первой установке нужен интернет для загрузки CPython 3.11.18 и пакетов. В рабочем каталоге с кириллицей editable-установка на Windows 3.11.9 завершалась без ошибки, но модуль Desktop не находился ([испытание](https://github.com/NickBurk/Lineament-Studio/actions/runs/51701604012)). Скрипт устанавливает обычный wheel в .venv и проверяет импорт в изолированном режиме. После изменения исходников или переключения ветки снова выполните setup_handover.ps1 перед запуском. Обычный uv run с синхронизацией может вернуть editable. Для уже подготовленного окружения используйте uv run --no-sync или прямой вызов интерпретатора.

4. Запускайте из обычного PowerShell, без OSGeo4W и посторонних GDAL_DATA, PROJ_LIB или Qt plugin paths. GIS-библиотеки приходят с зависимостями. Не копируйте DLL из QGIS. При ошибке импорта запишите версии и первую ошибку, проверьте x64 и Microsoft Visual C++ Redistributable. Окно запускается командой:

```powershell
.\.venv\Scripts\python.exe -m lineament_desktop --lang ru
```

5. Выберите новый пустой каталог, импортируйте копию тестовой GeoTIFF с проекцией в метрах. Проверьте Hillshade и Slope, закройте и повторно откройте проект. Дальше [тесты](TESTING_GUIDE.md) и [EXE, ZIP и Installer](BUILD_GUIDE.md). Обычная .venv не является квалифицированным release runtime.
6. По завершении передачи Owner может поставить [OpenCode CLI 2.6.7 x64](https://github.com/anomalyco/opencode/releases/download/v2.6.7/opencode-windows-x64.zip). Сверьте Get-FileHash -Algorithm SHA256 скачанного ZIP с digest из GitHub Release (для этой версии f0714eb89b2dc8390b75f1a739f7ac6bd1a873b046db6673672dd9d8d939f1c2). Распакуйте отдельно, добавьте каталог с opencode.exe в пользовательский PATH, откройте PowerShell заново и перейдите в Lineament-Dev. Поддержка конкретной Windows 10 подлежит проверке.

```powershell
opencode --version
opencode debug config
opencode debug agents
```

7. Не пересылайте необработанный вывод глобальной конфигурации. Должны появиться opencode.json и семь ls-ролей. Если версия CLI другая, проверьте схему до запуска. Только после решения Owner о передаче введите opencode. В интерфейсе /connect выбирает разрешённого провайдера, /models — доступную модель. Авторизацию храните вне Git. Без согласия на отправку кода внешней стороне используйте локальную модель или обычные инструменты без AI. В новой сессии проверьте выбор ls-architect, введите /ls-start-project. Если список команд пуст, проверьте корень проекта, проектное доверие, разрешения и глобальные настройки. Не запускайте несколько исполнителей.
8. Восстановление — закройте процессы, сохраните проект и незакоммиченные правки отдельно, клонируйте проверенный SHA в новую папку. Повторите uv sync в ней. Не удаляйте старый checkout, не открывайте новый формат старой программой. Для возврата к предыдущему формату используйте проверенную резервную копию в отдельной папке.
