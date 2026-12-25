# Windows x64 · из исходников

Первичен [windows-dev-build.yml](../../.github/workflows/windows-dev-build.yml). Изучить также [development build](../../10_DELIVERY/WINDOWS_DEVELOPMENT_BUILD.md). Используйте отдельную чистую копию на нужном SHA с PowerShell 7, Inno Setup 6.3–6.x и свободными путями вывода. Следующие команды — локальная development-сборка для испытаний. Проверять $LASTEXITCODE после каждой внешней команды и прекращать при ошибке. Не устанавливать поверх рабочего приложения.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if (git status --porcelain) { throw 'Dirty checkout' }
$sha = git rev-parse HEAD
$qa = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
New-Item -ItemType Directory $qa
uv sync --locked --group desktop --python 3.11.18 --no-editable --reinstall-package lineament-core --group build
$py = (Resolve-Path .venv/Scripts/python.exe).Path
& $py -m pytest tests/desktop tests/integration/test_worker.py
& $py -m PyInstaller --noconfirm --clean --onedir --console --name LineamentStudio --collect-all rasterio --collect-all pyogrio packaging/launch.py
& $py -I scripts/check_qt_scope.py
Copy-Item dist/LineamentStudio "$qa/Программа" -Recurse
& $py scripts/smoke_windows_bundle.py "$qa/Программа/LineamentStudio.exe" "$qa/проект"
& $py scripts/collect_runtime_licenses.py --notices dist/LineamentStudio/THIRD_PARTY_NOTICES | Out-File -Encoding utf8 "$qa/licenses.json"
$bundle = (Resolve-Path dist/LineamentStudio).Path
$versions = @{}
Get-ChildItem $bundle -Recurse -File | Where-Object { $_.Extension -in @('.dll','.exe','.pyd') -or $_.Name -eq 'proj.db' } | ForEach-Object {
  $versions[$_.FullName.Substring($bundle.Length + 1).Replace('\','/')] = [string]$_.VersionInfo.FileVersion
}
ConvertTo-Json -InputObject $versions | Set-Content -Encoding utf8 "$qa/native.json"
$v = & $py -c "from importlib.metadata import version;print(version('lineament-core'))"
& $py scripts/package_portable.py --bundle $bundle --destination "$qa/portable" --licenses "$qa/licenses.json" --lockfile uv.lock --commit $sha --version $v --native-versions "$qa/native.json"
$zip = Get-ChildItem "$qa/portable" -Filter *.zip -File
if (@($zip).Count -ne 1) { throw 'ZIP count' }
Expand-Archive -LiteralPath $zip.FullName -DestinationPath "$qa/unpacked"
& "$qa/unpacked/LineamentStudio/LineamentStudio.exe" --worker --probe
Get-FileHash $zip.FullName -Algorithm SHA256
```

Установщик проверяет реальную тихую установку и удаление. Выполнять только в одноразовой Windows VM без существующих проектов и установленной Lineament Studio. Оставить тот же контекст PowerShell. Проверьте наличие ISCC.exe.

```powershell
./scripts/build_windows_installer.ps1 -Bundle "$qa/unpacked/LineamentStudio" -Destination "$qa/installer" -ProbeDirectory "$qa/probe" -Commit $sha
Get-ChildItem "$qa/installer" -Filter *.exe | Get-FileHash -Algorithm SHA256
```

**Квалификация.** Только одобренный закрытый caller передаёт application_sha и забирает [закреплённые входы](DEPENDENCIES.md). Проверить чистую базу, SHA приложения, staged hashes, scripts/install_windows_qualified_runtime.ps1 (использует GITHUB_PATH, не автономный инсталлятор), PATH DLL, check_windows_qualified_tls.ps1, notices с --gis-evidence и --openssl-license, QUALIFIED_RUNTIME.json и состав SBOM. Не выполнять обычный uv sync поверх заменённых wheels. По завершении скачать ZIP и Installer в другое место, пересчитать SHA-256 и сравнить portable с installed. EXE переносить только вместе с Onedir. Пропущенный шаг workflow не равен успешной квалификации.
