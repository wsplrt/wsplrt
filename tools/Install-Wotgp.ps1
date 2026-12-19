[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)]
  [string]$GameRoot,

  [string]$Package = (Join-Path (Join-Path $PSScriptRoot '..') 'dist\wsplrt.wotgp_0.1.0.mtmod'),
  [string]$NativeDll = (Join-Path (Join-Path $PSScriptRoot '..') 'dist\wotgp_x64.dll'),
  [string]$Manifest = (Join-Path (Join-Path $PSScriptRoot '..') 'dist\wsplrt.wotgp_0.1.0-manifest.json'),
  [switch]$AllowUntestedVersion,
  [string]$ModsVersionDirectory = ''
)

$ErrorActionPreference = 'Stop'

function Get-Sha256([string]$Path) {
  return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
}

function Test-X64Dll([string]$Path) {
  $bytes = [IO.File]::ReadAllBytes($Path)
  if ($bytes.Length -lt 256 -or $bytes[0] -ne 0x4D -or $bytes[1] -ne 0x5A) {
    return $false
  }
  $pe = [BitConverter]::ToInt32($bytes, 0x3C)
  if ($pe -lt 0 -or $pe + 26 -ge $bytes.Length) {
    return $false
  }
  return [BitConverter]::ToUInt32($bytes, $pe) -eq 0x00004550 -and
    [BitConverter]::ToUInt16($bytes, $pe + 4) -eq 0x8664 -and
    [BitConverter]::ToUInt16($bytes, $pe + 24) -eq 0x020B
}

function Get-PkgSnapshot([string]$Root) {
  $directory = Join-Path $Root 'res\packages'
  if (-not (Test-Path -LiteralPath $directory -PathType Container)) {
    return ''
  }
  $rows = Get-ChildItem -LiteralPath $directory -File -Filter '*.pkg' |
    Sort-Object FullName | ForEach-Object {
      '{0}|{1}|{2}' -f $_.FullName, $_.Length, $_.LastWriteTimeUtc.Ticks
    }
  return $rows -join "`n"
}

function Add-Transaction([string]$Destination, [string]$Operation) {
  $Destination = [IO.Path]::GetFullPath($Destination)
  $root = [IO.Path]::GetFullPath($script:GameRoot).TrimEnd('\', '/')
  $rootPrefix = $root + [IO.Path]::DirectorySeparatorChar
  if (-not $Destination.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to modify a path outside the game root: $Destination"
  }
  $relative = $Destination.Substring($rootPrefix.Length)
  if ([string]::IsNullOrWhiteSpace($relative) -or
      $relative.Split([IO.Path]::DirectorySeparatorChar) -contains '..') {
    throw "Unsafe installation path: $Destination"
  }
  $parent = Split-Path -Parent $Destination
  if (-not (Test-Path -LiteralPath $parent -PathType Container)) {
    New-Item -ItemType Directory -Path $parent -Force | Out-Null
  }
  $existed = Test-Path -LiteralPath $Destination -PathType Leaf
  $backupPath = $null
  $backupHash = $null
  if ($existed) {
    $backupPath = Join-Path $script:BackupDirectory $relative
    $backupParent = Split-Path -Parent $backupPath
    if (-not (Test-Path -LiteralPath $backupParent -PathType Container)) {
      New-Item -ItemType Directory -Path $backupParent -Force | Out-Null
    }
    $backupHash = Get-Sha256 $Destination
    Copy-Item -LiteralPath $Destination -Destination $backupPath -Force
    if ((Get-Sha256 $backupPath) -ne $backupHash) {
      throw "Backup hash mismatch for $relative"
    }
  }
  $transaction = [pscustomobject]@{
    Destination = $Destination
    Relative = $relative
    Operation = $Operation
    Existed = $existed
    BackupPath = $backupPath
    BackupSha256 = $backupHash
    Temporary = "$Destination.install-$PID.tmp"
    Source = $null
    Applied = $false
  }
  $script:Transactions.Add($transaction)
  return $transaction
}

$script:GameRoot = (Resolve-Path -LiteralPath $GameRoot).Path
$script:Transactions = New-Object 'System.Collections.Generic.List[object]'
$script:BackupDirectory = $null

if (-not [Environment]::Is64BitOperatingSystem) {
  throw 'The win64 client requires 64-bit Windows.'
}
$running = @(Get-Process -Name 'Tanki', 'WorldOfTanks' -ErrorAction SilentlyContinue)
if ($running.Count -gt 0) {
  throw 'Close Mirror of Tanks / World of Tanks before installing WOTGP.'
}
$versionPath = Join-Path $script:GameRoot 'version.xml'
$exePath = Join-Path $script:GameRoot 'win64\Tanki.exe'
if (-not (Test-Path -LiteralPath $versionPath -PathType Leaf) -or
    -not (Test-Path -LiteralPath $exePath -PathType Leaf)) {
  throw 'GameRoot must contain version.xml and win64\Tanki.exe.'
}
$identifiedExeSha256 = 'CEB41C011DFD3E67E3C47F63047DAD212357611AB27D57ACB6C346E1C435D0BD'
$exeHashBefore = Get-Sha256 $exePath
if ($exeHashBefore -ne $identifiedExeSha256 -and -not $AllowUntestedVersion) {
  throw "Game EXE SHA-256 does not match the identified RU 1.47 client. Expected $identifiedExeSha256, found $exeHashBefore. Use -AllowUntestedVersion only for an explicit experiment."
}
[xml]$versionDocument = Get-Content -LiteralPath $versionPath -Raw
$gameVersion = ([string]$versionDocument.DocumentElement.version).Trim()
if ($gameVersion -notmatch '^v\.1\.47\.' -and -not $AllowUntestedVersion) {
  throw "This alpha targets RU 1.47, found '$gameVersion'. Use -AllowUntestedVersion only for an explicit experiment."
}
if ([string]::IsNullOrWhiteSpace($ModsVersionDirectory)) {
  if ($gameVersion -match '^v\.(\d+\.\d+\.\d+\.\d+)(?:\s|#|$)') {
    $ModsVersionDirectory = $matches[1]
  } else {
    throw "Could not derive the full mods version directory from '$gameVersion'."
  }
}
if ($ModsVersionDirectory -notmatch '^\d+\.\d+\.\d+\.\d+$') {
  throw 'ModsVersionDirectory must contain the full game version, for example 1.47.0.0.'
}

$packagePath = (Resolve-Path -LiteralPath $Package).Path
$manifestPath = (Resolve-Path -LiteralPath $Manifest).Path
$manifestData = Get-Content -LiteralPath $manifestPath -Raw | ConvertFrom-Json
$packageLeaf = Split-Path -Leaf $packagePath
$schemaMismatch = $manifestData.schema -ne 2
$idMismatch = $manifestData.id -ne 'wsplrt.wotgp'
$packageMismatch = $manifestData.package -ne $packageLeaf
if ($schemaMismatch) {
  throw "Manifest schema mismatch: expected 2, found '$($manifestData.schema)'. Manifest: $manifestPath"
}
if ($idMismatch) {
  throw "Manifest id mismatch: expected 'wsplrt.wotgp', found '$($manifestData.id)'. Manifest: $manifestPath"
}
if ($packageMismatch) {
  throw "Manifest package mismatch: manifest '$($manifestData.package)', leaf '$packageLeaf', package '$packagePath', script root '$PSScriptRoot'."
}
if ($manifestData.PSObject.Properties.Name -notcontains 'native_abi' -or
    $manifestData.PSObject.Properties.Name -notcontains 'native_dll_sha256' -or
    [string]::IsNullOrWhiteSpace([string]$manifestData.native_dll_sha256)) {
  throw 'Manifest is not bound to a native DLL. Build dist\wotgp_x64.dll first, then rerun the release build; refusing an unbound package.'
}
$nativeAbi = [uint32]0
if (-not [uint32]::TryParse([string]$manifestData.native_abi, [ref]$nativeAbi) -or
    $nativeAbi -eq 0) {
  throw 'Manifest native_abi must be a positive 32-bit integer.'
}
$packageHash = Get-Sha256 $packagePath
if ($manifestData.package_sha256 -ne $packageHash) {
  throw 'Package SHA-256 does not match its manifest.'
}

Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [IO.Compression.ZipFile]::OpenRead($packagePath)
try {
  $names = @($archive.Entries | ForEach-Object { $_.FullName })
  $required = @(
    'meta.xml',
    'res/scripts/client/gui/mods/mod_wsplrt_wotgp.pyc',
    'res/scripts/client/wsplrt_wotgp/runtime.pyc',
    'res/system/fonts/wotgp/settings.font',
    'res/system/fonts/wotgp/settings.dds'
  )
  foreach ($name in $required) {
    if ($names -notcontains $name) {
      throw "Package entry is missing: $name"
    }
  }
  foreach ($entry in $archive.Entries) {
    $name = $entry.FullName
    if ($name.StartsWith('/') -or $name.Contains('\') -or
        $name.Split('/') -contains '..') {
      throw "Unsafe package path: $name"
    }
    if ($entry.CompressedLength -ne $entry.Length) {
      throw "Package must be uncompressed (ZIP_STORED): $name"
    }
    if ($name.EndsWith('.exe') -or $name.EndsWith('.pkg') -or
        $name.EndsWith('.dll') -or $name.EndsWith('.pyd')) {
      throw "Forbidden binary payload in package: $name"
    }
  }
} finally {
  $archive.Dispose()
}

if (-not (Test-Path -LiteralPath $NativeDll -PathType Leaf)) {
  throw "Native DLL is missing: $NativeDll. Build it and rebuild the release package first."
}
$nativePath = (Resolve-Path -LiteralPath $NativeDll).Path
if (-not (Test-X64Dll $nativePath)) {
  throw 'NativeDll is not a valid x64 PE32+ DLL.'
}
if ($manifestData.native_dll -ne (Split-Path -Leaf $nativePath) -or
    $manifestData.native_dll_sha256 -ne (Get-Sha256 $nativePath)) {
  throw 'Native DLL identity/SHA-256 does not match its manifest. Rebuild the DLL and package together.'
}
# Load and exercise the exact bound DLL in this standalone installer process
# before creating backups or changing any game/mod file.
& (Join-Path $PSScriptRoot 'Test-Native.ps1') -NativeDll $nativePath -ExpectedAbi $nativeAbi
if ((Get-Sha256 $packagePath) -ne $packageHash -or
    (Get-Sha256 $nativePath) -ne $manifestData.native_dll_sha256) {
  throw 'Package or DLL changed during native preflight; rerun the installer.'
}

$modsDirectory = Join-Path $script:GameRoot ("mods\" + $ModsVersionDirectory)
$packageDestination = Join-Path $modsDirectory (Split-Path -Leaf $packagePath)
$nativeDestination = Join-Path $script:GameRoot 'mods\wotgp\native\wotgp_x64.dll'
$configDirectory = Join-Path $script:GameRoot 'mods\configs\wotgp'
$configDestination = Join-Path $configDirectory 'settings.json'
$defaultSettings = Join-Path (Split-Path -Parent $packagePath) 'settings.default.json'
$settingsPreserved = Test-Path -LiteralPath $configDestination -PathType Leaf
$defaultSettingsHash = $null
if (-not $settingsPreserved) {
  if (-not (Test-Path -LiteralPath $defaultSettings -PathType Leaf)) {
    throw "Default settings file is missing: $defaultSettings"
  }
  $defaultSettingsHash = Get-Sha256 $defaultSettings
  $reviewedSettingsHash = 'efd652b7504993c1c1655fce545ddbb7be23629425dc6c9058afdef918ec970b'
  if ($defaultSettingsHash -ne $reviewedSettingsHash) {
    throw 'Default settings SHA-256 does not match the reviewed fail-closed defaults.'
  }
  $defaultConfig = Get-Content -LiteralPath $defaultSettings -Raw | ConvertFrom-Json
  if ($defaultConfig.PSObject.Properties.Name -notcontains 'enabled' -or $defaultConfig.enabled -isnot [bool] -or $defaultConfig.enabled) {
    throw 'Default settings must contain boolean enabled=false.'
  }
}
if ((Get-Sha256 $exePath) -ne $exeHashBefore) {
  throw 'Game EXE changed during installer preflight; rerun the installer.'
}
$pkgBefore = Get-PkgSnapshot $script:GameRoot
$timestamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$script:BackupDirectory = Join-Path $configDirectory "backups\$timestamp"
New-Item -ItemType Directory -Path $script:BackupDirectory -Force | Out-Null

$packageTransaction = $null
if (Test-Path -LiteralPath $modsDirectory -PathType Container) {
  $oldPackages = @(Get-ChildItem -LiteralPath $modsDirectory -File -Filter 'wsplrt.wotgp_*.mtmod')
  foreach ($oldPackage in $oldPackages) {
    if ($oldPackage.FullName -eq $packageDestination) {
      $packageTransaction = Add-Transaction $oldPackage.FullName 'Install'
    } else {
      Add-Transaction $oldPackage.FullName 'Remove' | Out-Null
    }
  }
}
if ($null -eq $packageTransaction) {
  $packageTransaction = Add-Transaction $packageDestination 'Install'
}
$packageTransaction.Source = $packagePath
$nativeTransaction = Add-Transaction $nativeDestination 'Install'
$nativeTransaction.Source = $nativePath
if (-not $settingsPreserved) {
  $settingsTransaction = Add-Transaction $configDestination 'Install'
  $settingsTransaction.Source = $defaultSettings
}

$backupRecord = [ordered]@{
  schema = 2
  mod_id = 'wsplrt.wotgp'
  mod_version = [string]$manifestData.version
  created_utc = (Get-Date).ToUniversalTime().ToString('o')
  game_version = $gameVersion
  game_exe_sha256 = $exeHashBefore
  package_sha256 = $packageHash
  native_abi = $nativeAbi
  native_dll_sha256 = (Get-Sha256 $nativePath)
  settings_preserved = $settingsPreserved
  default_settings_sha256 = $defaultSettingsHash
  files = @($script:Transactions | ForEach-Object {
    [ordered]@{
      path = $_.Relative
      operation = $_.Operation
      existed = $_.Existed
      backup_sha256 = $_.BackupSha256
    }
  })
}
$backupManifestPath = Join-Path $script:BackupDirectory 'backup-manifest.json'
$backupRecord | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $backupManifestPath -Encoding UTF8

try {
  foreach ($transaction in $script:Transactions) {
    if ($transaction.Operation -ne 'Install') {
      continue
    }
    Copy-Item -LiteralPath $transaction.Source -Destination $transaction.Temporary -Force
    Move-Item -LiteralPath $transaction.Temporary -Destination $transaction.Destination -Force
    $transaction.Applied = $true
  }
  foreach ($transaction in $script:Transactions) {
    if ($transaction.Operation -eq 'Remove') {
      Remove-Item -LiteralPath $transaction.Destination -Force
      $transaction.Applied = $true
    }
  }
  if ((Get-Sha256 $packageDestination) -ne $packageHash) {
    throw 'Installed package SHA-256 mismatch; rolling back.'
  }
  if ((Get-Sha256 $nativeDestination) -ne $manifestData.native_dll_sha256) {
    throw 'Installed native DLL SHA-256 mismatch; rolling back.'
  }
  if (-not $settingsPreserved -and (Get-Sha256 $configDestination) -ne $defaultSettingsHash) {
    throw 'Installed default settings SHA-256 mismatch; rolling back.'
  }
  if ((Get-Sha256 $exePath) -ne $exeHashBefore) {
    throw 'Game EXE hash changed during installation; WOTGP files will be rolled back.'
  }
  if ((Get-PkgSnapshot $script:GameRoot) -ne $pkgBefore) {
    throw 'Game PKG metadata changed during installation; WOTGP files will be rolled back.'
  }
} catch {
  $rollbackErrors = @()
  for ($index = $script:Transactions.Count - 1; $index -ge 0; $index--) {
    $transaction = $script:Transactions[$index]
    try {
      if ($transaction.Existed -and (Test-Path -LiteralPath $transaction.BackupPath -PathType Leaf)) {
        Copy-Item -LiteralPath $transaction.BackupPath -Destination $transaction.Destination -Force
      } elseif ($transaction.Applied -and (Test-Path -LiteralPath $transaction.Destination -PathType Leaf)) {
        Remove-Item -LiteralPath $transaction.Destination -Force
      }
      if (Test-Path -LiteralPath $transaction.Temporary -PathType Leaf) {
        Remove-Item -LiteralPath $transaction.Temporary -Force
      }
    } catch {
      $rollbackErrors += $_.Exception.Message
    }
  }
  if ($rollbackErrors.Count -gt 0) {
    Write-Warning ("Rollback errors: " + ($rollbackErrors -join '; '))
  }
  throw
}

Write-Host "WOTGP $($manifestData.version) installed for $gameVersion"
Write-Host "Package: $packageDestination"
Write-Host "Native DLL: $nativeDestination"
Write-Host "Backup manifest: $backupManifestPath"
if ($settingsPreserved) {
  Write-Host 'Existing settings.json was preserved.'
} else {
  Write-Host "Fail-closed default settings installed: $configDestination"
}
Write-Host 'Installed package/DLL hashes verified; EXE hash and PKG metadata are unchanged.'
Write-Host 'Start the client and check mods\configs\wotgp\wotgp.log.'
