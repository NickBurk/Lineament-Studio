param(
    [Parameter(Mandatory = $true)][string]$WheelDirectory,
    [Parameter(Mandatory = $true)][string]$RuntimeDirectory
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$manifest = Get-Content -Raw (Join-Path $PSScriptRoot '../packaging/windows-qualified-runtime.json') | ConvertFrom-Json
if ($manifest.schema_version -ne 1 -or $manifest.architecture -ne 'windows-x64') {
    throw 'Unsupported qualified runtime manifest.'
}

$wheels = @($manifest.wheels.PSObject.Properties | ForEach-Object {
    $path = Join-Path $WheelDirectory $_.Name
    if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or
        (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -ne $_.Value) {
        throw "Missing or changed qualified wheel: $($_.Name)"
    }
    (Resolve-Path -LiteralPath $path).Path
})

New-Item -ItemType Directory -Path $RuntimeDirectory | Out-Null
$archive = Join-Path $RuntimeDirectory 'cpython-standalone.tar.gz'
curl.exe --fail --location --retry 2 --max-time 120 --output $archive $manifest.python.artifact_url
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $manifest.python.sha256) {
    throw 'Qualified CPython archive checksum mismatch.'
}
tar.exe -xf $archive -C $RuntimeDirectory
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$runtime = (Resolve-Path -LiteralPath (Join-Path $RuntimeDirectory 'python')).Path
$python = Join-Path $runtime 'python.exe'

# Explicit interpreter path takes precedence over the runner's default.
$env:UV_MANAGED_PYTHON = 'false'
uv sync --locked --group desktop --group build --python $python
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$venv = (Resolve-Path -LiteralPath '.venv/Scripts/python.exe').Path
uv pip install --python $venv --reinstall --no-deps @wheels
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $venv -c "import platform,ssl; assert platform.python_version()=='$($manifest.python.version)'; assert ssl.OPENSSL_VERSION.split()[1]=='$($manifest.openssl_version)'"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# Supply the pinned DLL directories to PyInstaller before dependency analysis.
(Join-Path $runtime 'DLLs') >> $env:GITHUB_PATH
$runtime >> $env:GITHUB_PATH
