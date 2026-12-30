# Настройка нового аккаунта

1. Войдите в новый аккаунт ChatGPT/Codex. В настройках приложений или подключения GitHub выберите свой GitHub-аккаунт с доступом к NickBurk/Lineament-Studio. Для Codex Cloud отдельно проверьте доступ GitHub App к выбранному репозиторию и создайте окружение из него. Выберите ветку `docs/account-migration-handover`. Если ветка не видна, проверьте установку приложения и выбор репозитория в GitHub.
2. Начните в режиме чтения. Нужны исходники, PR, комментарии, проверки и Actions. Для закрытых сборок и GIS отдельно нужен разрешённый доступ к NickBurk/Lineament-Studio-Dependencies. Draft может требовать прав сопровождающего. Не копируйте сеансы, ключи или чаты. Секреты сборки остаются в доверенном окружении GitHub. Не добавляйте их в агентскую среду.
3. Откройте [START_HERE](START_HERE.md). Сверьте SHA документации с PR и родителя с baseline. После передачи записи нужны права на рабочие ветки и PR в рамках защиты веток. Управление правами, биллинг и публикация не нужны.

## Локальная копия на Windows x64

Установите Git for Windows, GitHub CLI и Python 3.11 x64 с launcher. Откройте PowerShell в новой папке. Для GitHub CLI используйте вход в браузере.

```powershell
gh auth login --web --hostname github.com
git clone --branch docs/account-migration-handover https://github.com/NickBurk/Lineament-Studio.git Lineament-Studio
Set-Location Lineament-Studio
git fetch origin
git status -sb
git log -1 --format="%H %P"
git rev-parse origin/integration/phase-2-3-baseline
gh pr view 121 --json state,headRefOid,baseRefName,mergeable,mergeStateStatus
```

Для разработки, когда потребуется проверить среду, установите uv. Если команду не видно, добавьте папку Scripts пользовательского Python в PATH и перезапустите PowerShell. Первый запуск требует сети для загрузки интерпретатора и пакетов.

```powershell
py -3.11 -m pip install --user uv==0.13.9
uv sync --locked --group desktop --python 3.11.18 --no-editable --reinstall-package lineament-core
uv run --no-sync pytest -q tests/test_portable_package.py
uv run --no-sync python -m lineament_desktop --lang ru
```

После правок src повторите установку локального пакета. Используйте копии проектов. Это проверка среды разработки. Для поставки следуйте [инструкции Windows](../../10_DELIVERY/WINDOWS_DEVELOPMENT_BUILD.md) и [workflow](../../.github/workflows/windows-dev-build.yml), включая проверку происхождения закрытых wheels. Не подменяйте их публичными пакетами при квалификации. Отдельно проверяйте QGIS в его среде. На новом аккаунте и чистой Windows эти шаги ещё не выполнены.
