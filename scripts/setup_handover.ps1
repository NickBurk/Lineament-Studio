# Development only. Does not install OpenCode, change policy or fetch private wheels.
[CmdletBinding()]
param([switch]$Smoke)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    if (-not [Environment]::Is64BitOperatingSystem) { throw 'Windows x64 required' }
    $version = & uv --version
    if ($LASTEXITCODE -ne 0 -or $version -notmatch '^uv 0\.13\.9( |$)') { throw 'Install uv 0.13.9 first' }
    & uv sync --locked --group desktop --python 3.11.18 --no-editable --reinstall-package lineament-core
    if ($LASTEXITCODE -ne 0) { throw 'Dependency setup failed' }
    $python = '.\.venv\Scripts\python.exe'
    & $python scripts/check_handover.py
    if ($LASTEXITCODE -ne 0) { throw 'Handover validation failed' }
    # Check installed modules without pytest source paths or PYTHONPATH.
    & $python -I -c "import lineament_core, lineament_desktop; import sys; from pathlib import Path; assert all(Path(m.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()) for m in (lineament_core, lineament_desktop))"
    if ($LASTEXITCODE -ne 0) { throw 'Installed Core or Desktop unavailable' }
    & $python -I -c "import platform, rasterio, pyogrio, cv2, PySide6; print(platform.python_version(), rasterio.__gdal_version__, pyogrio.__gdal_version__, cv2.__version__, PySide6.__version__)"
    if ($LASTEXITCODE -ne 0) { throw 'Runtime import failed' }
    if ($Smoke) {
        & $python -m pytest -q tests/desktop/test_app.py tests/test_portable_package.py
        if ($LASTEXITCODE -ne 0) { throw 'Targeted tests failed' }
    }
} finally {
    Pop-Location
}
