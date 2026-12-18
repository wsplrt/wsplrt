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

# Installations can contain both a small root executable and a large versioned
# game binary in win64. Prefer the versioned game binary, but retain root/win32
# fallbacks for other layouts. The selected path is relative so the report need
# not contain the user's full local path.
$candidates = @(
  "win64\Tanki.exe",
  "win64\WorldOfTanks.exe",
  "win32\Tanki.exe",
  "win32\WorldOfTanks.exe",
  "Tanki.exe",
  "WorldOfTanks.exe"
)

$exe = $null
$gameExe = ""
foreach ($relativePath in $candidates) {
  $candidatePath = Join-Path $resolvedRoot $relativePath
  if (Test-Path -LiteralPath $candidatePath -PathType Leaf) {
    $exe = Get-Item -LiteralPath $candidatePath
    $gameExe = $relativePath
    break
  }
}

if ($null -eq $exe) {
  throw "No supported Tanki.exe or WorldOfTanks.exe was found under $resolvedRoot"
}

function Read-XmlValue {
  param(
    $Parent,
    [string]$Name
  )

  if ($null -eq $Parent) {
    return ""
  }
  $node = $Parent.SelectSingleNode($Name)
  if ($null -eq $node) {
    return ""
  }
  return $node.InnerText.Trim()
}

$versionReport = [ordered]@{
  available = $false
  version = ""
  client = ""
  overrides = ""
  localization = ""
  target_region = ""
  realm = ""
  build_profile = ""
  branch = ""
  build_scripts_revision = ""
  error = ""
}

$versionPath = Join-Path $resolvedRoot "version.xml"
if (Test-Path -LiteralPath $versionPath -PathType Leaf) {
  try {
    [xml]$versionDocument = Get-Content -LiteralPath $versionPath -Raw
    $versionRoot = $versionDocument.DocumentElement
    $meta = $versionRoot.SelectSingleNode("meta")

    $versionReport["available"] = $true
    $versionReport["version"] = Read-XmlValue $versionRoot "version"
    $versionReport["client"] = Read-XmlValue $meta "client"
    $versionReport["overrides"] = Read-XmlValue $meta "overrides"
    $versionReport["localization"] = Read-XmlValue $meta "localization"
    $versionReport["target_region"] = Read-XmlValue $meta "target_region"
    $versionReport["realm"] = Read-XmlValue $meta "realm"
    $versionReport["build_profile"] = Read-XmlValue $meta "build_profile"
    $versionReport["branch"] = Read-XmlValue $meta "branch"
    $versionReport["build_scripts_revision"] = Read-XmlValue $meta "buildScriptsRevision"
  } catch {
    # Keep the EXE report usable even if version.xml is malformed.
    $versionReport["error"] = $_.Exception.Message
  }
}

$packageRoot = Join-Path $resolvedRoot "res\packages"
$packages = @()
if (Test-Path -LiteralPath $packageRoot -PathType Container) {
  $packages = @(Get-ChildItem -LiteralPath $packageRoot -File -Filter "*.pkg" |
    Select-Object -ExpandProperty Name)
}

$mods = @()
$modRootsScanned = @()
foreach ($relativeModRoot in @("mods", "res_mods")) {
  $modRoot = Join-Path $resolvedRoot $relativeModRoot
  if (Test-Path -LiteralPath $modRoot -PathType Container) {
    $modRootsScanned += $relativeModRoot
    $mods += @(Get-ChildItem -LiteralPath $modRoot -File -Filter "*.mtmod" -Recurse |
      Select-Object -ExpandProperty Name)
  }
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
  schema_version = 2
  game_exe = $gameExe
  file_version = [string]$exe.VersionInfo.FileVersion
  product_version = [string]$exe.VersionInfo.ProductVersion
  size_bytes = [int64]$exe.Length
  sha256 = (Get-FileHash -LiteralPath $exe.FullName -Algorithm SHA256).Hash
  version_xml = $versionReport
  os_is_64_bit = [Environment]::Is64BitOperatingSystem
  process_is_64_bit = [Environment]::Is64BitProcess
  powershell_version = $PSVersionTable.PSVersion.ToString()
  build_log_line = [string]$buildLine
  res_packages = $packages
  mod_roots_scanned = $modRootsScanned
  installed_mtmods = $mods
}

$report | ConvertTo-Json -Depth 4 | Out-File -LiteralPath $OutputPath -Encoding UTF8
Write-Host "Selected game EXE: $gameExe"
Write-Host "Report written to: $OutputPath"
Write-Host "No upload was performed. Review the JSON before sending it."
