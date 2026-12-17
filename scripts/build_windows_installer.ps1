param(
    [Parameter(Mandatory = $true)][string]$Bundle,
    [Parameter(Mandatory = $true)][string]$Destination,
    [Parameter(Mandatory = $true)][string]$ProbeDirectory,
    [Parameter(Mandatory = $true)][string]$Commit
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
if ($Commit -cnotmatch '^[a-f0-9]{40}$') { throw 'Expected an exact Git SHA.' }

$bundlePath = (Resolve-Path -LiteralPath $Bundle).Path
$bundleMetadata = Get-Content -Raw -LiteralPath (Join-Path $bundlePath 'BUILD.json') | ConvertFrom-Json
if ($bundleMetadata.commit -cne $Commit -or $bundleMetadata.version -notmatch '^\d+\.\d+\.\d+$' -or
    $bundleMetadata.profile -ne 'development' -or $bundleMetadata.architecture -ne 'windows-x64') {
    throw 'Extracted bundle metadata does not match the installer candidate.'
}

$installedCompiler = Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'
if (Test-Path -LiteralPath $installedCompiler -PathType Leaf) {
    $compilerPath = $installedCompiler
} else {
    $compiler = Get-Command ISCC.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($null -eq $compiler) {
        throw 'Inno Setup compiler ISCC.exe is unavailable on this Windows runner.'
    }
    $compilerPath = $compiler.Source
}
$compilerInfo = (Get-Item -LiteralPath $compilerPath).VersionInfo
$displayVersion = [string]$compilerInfo.ProductVersion
if ($displayVersion -match 'Chocolatey Shim') {
    throw "ISCC on PATH points to a Chocolatey shim and the installed compiler was not found at '$installedCompiler'."
}
$destinationPath = [IO.Path]::GetFullPath($Destination)
$probePath = [IO.Path]::GetFullPath($ProbeDirectory)
foreach ($new in @($destinationPath, $probePath)) {
    if (Test-Path -LiteralPath $new) { throw "Expected a new candidate directory: $new" }
    New-Item -ItemType Directory -Path $new | Out-Null
}
# ISCC's PE version can be 0.0.0.0. Use the actual compiler engine banner,
# captured from a small compile that suppresses output before packaging the bundle.
$probeScript = Join-Path $probePath 'version-check.iss'
@'
[Setup]
AppName=Lineament Studio Compiler Probe
AppVersion=1.0
DefaultDirName={tmp}\LineamentCompilerProbe
Uninstallable=no
Output=no
'@ | Set-Content -LiteralPath $probeScript -Encoding ascii
$probeOutput = & $compilerPath $probeScript
if ($LASTEXITCODE -ne 0) { throw "Inno compiler probe failed ($LASTEXITCODE): $($probeOutput -join ' ')" }
$versionMatch = [regex]::Match(
    ($probeOutput -join "`n"), '(?im)^Compiler engine version:\s+.*?\b(\d+\.\d+(?:\.\d+)?)\b'
)
if (-not $versionMatch.Success) {
    throw "Inno Setup did not identify its engine. Product '$displayVersion', file '$($compilerInfo.FileVersion)'."
}
$numericVersion = [version]$versionMatch.Groups[1].Value
if ($numericVersion.Build -eq -1) {
    $numericVersion = [version]::new($numericVersion.Major, $numericVersion.Minor, 0)
}
if ($numericVersion -lt [version]'6.3.0' -or $numericVersion.Major -ne 6) {
    throw "Inno Setup 6.3 or later within major version 6 is required. Engine '$numericVersion'."
}
$definition = Join-Path (Split-Path -Parent $PSScriptRoot) 'packaging\LineamentStudio.iss'
& $compilerPath "/DBundleDirectory=$bundlePath" "/DInstallerDirectory=$destinationPath" "/DBundleVersion=$($bundleMetadata.version)" $definition
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compiler failed ($LASTEXITCODE)." }

$installer = Join-Path $destinationPath 'LineamentStudio-Windows-x64-Setup-development.exe'
if (-not (Test-Path -LiteralPath $installer -PathType Leaf)) { throw 'Installer is missing.' }

$installPath = Join-Path $probePath 'Установленная программа'
$projectPath = Join-Path $probePath 'Пользовательские проекты'
New-Item -ItemType Directory -Path $projectPath | Out-Null
$marker = Join-Path $projectPath 'keep.txt'
Set-Content -LiteralPath $marker -Value 'Preserve user files' -Encoding utf8
$before = (Get-FileHash -LiteralPath $marker -Algorithm SHA256).Hash

$setup = Start-Process -FilePath $installer -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/MERGETASKS="!desktopicon"', "/DIR=""$installPath""") -PassThru -Wait
if ($setup.ExitCode -ne 0) { throw "Installer smoke setup failed ($($setup.ExitCode))." }
$installedExe = Join-Path $installPath 'LineamentStudio.exe'
$installedManifest = Get-Content -Raw -LiteralPath (Join-Path $installPath 'BUILD.json') | ConvertFrom-Json
if ($installedManifest.commit -cne $Commit) { throw 'Installed file SHA provenance differs.' }
$python = Join-Path (Split-Path -Parent $PSScriptRoot) '.venv/Scripts/python.exe'
$check = Join-Path $PSScriptRoot 'check_installed_payload.py'
$verified = & $python -I $check $bundlePath $installPath
if ($LASTEXITCODE -ne 0 -or [int]$verified -le 0) { throw 'Installed payload verification failed.' }
$hello = & $installedExe --worker --probe | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $hello.supported_versions -notcontains '1.0') { throw 'Installed Worker handshake failed.' }

$uninstallers = @(Get-ChildItem -LiteralPath $installPath -Filter 'unins*.exe' -File)
if ($uninstallers.Count -ne 1) { throw 'Expected exactly one registered uninstaller.' }
$untracked = Join-Path $installPath 'user-owned.txt'
Set-Content -LiteralPath $untracked -Value 'User-owned file' -Encoding utf8
$userHash = (Get-FileHash -LiteralPath $untracked -Algorithm SHA256).Hash
$uninstall = Start-Process -FilePath $uninstallers[0].FullName -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART') -PassThru -Wait
if ($uninstall.ExitCode -ne 0 -or (Test-Path -LiteralPath $installedExe)) { throw 'Silent uninstall failed.' }
if ((Get-FileHash -LiteralPath $untracked -Algorithm SHA256).Hash -cne $userHash -or
    (Get-FileHash -LiteralPath $marker -Algorithm SHA256).Hash -cne $before) {
    throw 'Uninstall changed user-owned files.'
}

$installerInfo = Get-Item -LiteralPath $installer
$hash = (Get-FileHash -LiteralPath $installer -Algorithm SHA256).Hash.ToLowerInvariant()
"$hash  $($installerInfo.Name)" | Set-Content -LiteralPath "$installer.sha256" -Encoding ascii
[ordered]@{
    commit = $Commit
    compiler = $versionMatch.Value.Trim()
    compiler_product_version = $displayVersion
    compiler_numeric_version = $numericVersion.ToString()
    compiler_file_version = $compilerInfo.FileVersion
    compiler_sha256 = (Get-FileHash -LiteralPath $compilerPath -Algorithm SHA256).Hash.ToLowerInvariant()
    installer_sha256 = $hash
    installer_bytes = $installerInfo.Length
    verified_payload_files = [int]$verified
    checks = @('silent_install', 'installed_worker_probe', 'silent_uninstall', 'user_file_preservation')
    profile = 'development'
} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $destinationPath 'installer-evidence.json') -Encoding utf8
