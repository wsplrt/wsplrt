[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)]
  [string]$GameRoot,
  [string]$ModsVersionDirectory = '',
  [switch]$RemoveSettings
)

$ErrorActionPreference = 'Stop'
$root = (Resolve-Path -LiteralPath $GameRoot).Path
$versionPath = Join-Path $root 'version.xml'
$exePath = Join-Path $root 'win64\Tanki.exe'
if (-not (Test-Path -LiteralPath $versionPath -PathType Leaf) -or
    -not (Test-Path -LiteralPath $exePath -PathType Leaf)) {
  throw 'GameRoot must contain version.xml and win64\Tanki.exe; refusing to uninstall from an unidentified directory.'
}
$running = @(Get-Process -Name 'Tanki', 'WorldOfTanks' -ErrorAction SilentlyContinue)
if ($running.Count -gt 0) {
  throw 'Close the game before uninstalling WOTGP.'
}
if ([string]::IsNullOrWhiteSpace($ModsVersionDirectory)) {
  [xml]$versionDocument = Get-Content -LiteralPath $versionPath -Raw
  $gameVersion = ([string]$versionDocument.DocumentElement.version).Trim()
  if ($gameVersion -notmatch '^v\.(\d+\.\d+\.\d+\.\d+)(?:\s|#|$)') {
    throw "Could not derive the full mods version directory from '$gameVersion'."
  }
  $ModsVersionDirectory = $matches[1]
}
if ($ModsVersionDirectory -notmatch '^\d+\.\d+\.\d+\.\d+$') {
  throw 'ModsVersionDirectory must contain the full game version, for example 1.47.0.0.'
}

$modsDirectory = Join-Path $root ("mods\" + $ModsVersionDirectory)
$removed = @()
if (Test-Path -LiteralPath $modsDirectory -PathType Container) {
  $packages = @(Get-ChildItem -LiteralPath $modsDirectory -File -Filter 'wsplrt.wotgp_*.mtmod')
  foreach ($package in $packages) {
    Remove-Item -LiteralPath $package.FullName -Force
    $removed += $package.FullName
  }
}
$native = Join-Path $root 'mods\wotgp\native\wotgp_x64.dll'
if (Test-Path -LiteralPath $native -PathType Leaf) {
  Remove-Item -LiteralPath $native -Force
  $removed += $native
}
if ($RemoveSettings) {
  $config = Join-Path $root 'mods\configs\wotgp'
  foreach ($name in @('settings.json', 'settings.json.bak', 'wotgp.log')) {
    $path = Join-Path $config $name
    if (Test-Path -LiteralPath $path -PathType Leaf) {
      Remove-Item -LiteralPath $path -Force
      $removed += $path
    }
  }
}

Write-Host "Removed $($removed.Count) WOTGP file(s)."
Write-Host 'Backups and install logs were retained under mods\configs\wotgp\backups and mods\configs\wotgp.'
Write-Host 'No EXE or PKG file was modified. To restore an older mod file, use its timestamped backup-manifest.json.'
