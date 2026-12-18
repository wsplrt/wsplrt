[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)]
  [ValidateScript({ Test-Path -LiteralPath $_ -PathType Container })]
  [string]$GameRoot,

  [string]$OutputPath = (Join-Path (Get-Location) "wotgp-client-info.json")
)

$ErrorActionPreference = "Stop"

# Read-only collector: it does not change the game, inject code, access account
# credentials, or upload anything. The report is written to the current folder
# unless OutputPath says otherwise. Review it before sharing.
$resolvedRoot = (Resolve-Path -LiteralPath $GameRoot).Path
$exe = Get-ChildItem -LiteralPath $resolvedRoot -File |
  Where-Object { $_.Name -ieq "Tanki.exe" -or $_.Name -ieq "WorldOfTanks.exe" } |
  Select-Object -First 1

if ($null -eq $exe) {
  throw "Tanki.exe or WorldOfTanks.exe was not found directly inside $resolvedRoot"
}

$packageRoot = Join-Path $resolvedRoot "res\packages"
$packages = @()
if (Test-Path -LiteralPath $packageRoot -PathType Container) {
  $packages = @(Get-ChildItem -LiteralPath $packageRoot -File -Filter "*.pkg" |
    Select-Object -ExpandProperty Name)
}

$modRoot = Join-Path $resolvedRoot "mods"
$mods = @()
if (Test-Path -LiteralPath $modRoot -PathType Container) {
  $mods = @(Get-ChildItem -LiteralPath $modRoot -File -Filter "*.mtmod" -Recurse |
    Select-Object -ExpandProperty Name)
}

$buildLine = ""
$logPath = Join-Path $resolvedRoot "python.log"
if (Test-Path -LiteralPath $logPath -PathType Leaf) {
  # Keep only the build line, not the log (which can contain personal data).
  $buildLine = Get-Content -LiteralPath $logPath -TotalCount 100 |
    Where-Object { $_ -match "\bBuild:" } |
    Select-Object -First 1
  if ($null -eq $buildLine) { $buildLine = "" }
}

$report = [ordered]@{
  schema_version = 1
  game_exe = $exe.Name
  file_version = [string]$exe.VersionInfo.FileVersion
  product_version = [string]$exe.VersionInfo.ProductVersion
  size_bytes = [int64]$exe.Length
  sha256 = (Get-FileHash -LiteralPath $exe.FullName -Algorithm SHA256).Hash
  os_is_64_bit = [Environment]::Is64BitOperatingSystem
  process_is_64_bit = [Environment]::Is64BitProcess
  powershell_version = $PSVersionTable.PSVersion.ToString()
  build_log_line = [string]$buildLine
  res_packages = $packages
  installed_mtmods = $mods
}

$report | ConvertTo-Json -Depth 4 | Out-File -LiteralPath $OutputPath -Encoding UTF8
Write-Host "Report written to: $OutputPath"
Write-Host "No upload was performed. Review the JSON before sending it."
