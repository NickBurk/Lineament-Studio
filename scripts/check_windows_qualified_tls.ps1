param(
    [Parameter(Mandatory = $true)][string]$Bundle,
    [Parameter(Mandatory = $true)][string]$Evidence
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$manifest = Get-Content -Raw (Join-Path $PSScriptRoot '../packaging/windows-qualified-runtime.json') | ConvertFrom-Json
$version = '^' + [regex]::Escape($manifest.openssl_version) + '(\.|$)'
$root = (Resolve-Path -LiteralPath $Bundle).Path
$inventory = @(Get-ChildItem -LiteralPath $root -Recurse -File |
    Where-Object { $_.Name -match '^lib(ssl|crypto)-.*\.dll$' } |
    ForEach-Object {
        [ordered]@{
            path = [IO.Path]::GetRelativePath($root, $_.FullName).Replace('\', '/')
            version = $_.VersionInfo.FileVersion
            sha256 = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
        }
    })
ConvertTo-Json -InputObject $inventory | Set-Content -LiteralPath $Evidence -Encoding utf8
$expected = '_internal', '_internal/pyogrio.libs', '_internal/rasterio.libs'
foreach ($folder in $expected) {
    foreach ($kind in 'ssl', 'crypto') {
        $pattern = '^' + [regex]::Escape($folder) + '/lib' + $kind + '-[^/]+\.dll$'
        $matched = @($inventory | Where-Object { $_.path -match $pattern })
        if ($matched.Count -ne 1 -or $matched[0].version -notmatch $version) {
            throw "Unexpected qualified TLS library in $folder for $kind."
        }
    }
}
if ($inventory.Count -ne 6) { throw 'Unexpected additional TLS libraries.' }

# Check the Rasterio copy measured by the Windows compatibility run.
# Pyogrio has a separate, independently pinned native runtime.
$png = @(Get-ChildItem -LiteralPath (Join-Path $root '_internal/rasterio.libs') -File -Filter 'libpng16*.dll')
if ($png.Count -ne 1) { throw 'Expected one Rasterio libpng DLL.' }
$pngDigest = (Get-FileHash -LiteralPath $png[0].FullName -Algorithm SHA256).Hash
if ($pngDigest -ne 'BB4E19D9593F7D1B1BEE3900FD974A1BD39C1981DF731B92F2111B29D8390208') {
    throw 'Frozen Rasterio libpng differs from the verified 1.6.59 build.'
}
