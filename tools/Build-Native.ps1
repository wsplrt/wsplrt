[CmdletBinding()]
param(
  [string]$OutputPath = (Join-Path (Join-Path $PSScriptRoot '..') 'dist\wotgp_x64.dll')
)

$ErrorActionPreference = 'Stop'
$repository = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not [Environment]::Is64BitOperatingSystem) {
  throw 'WOTGP requires a 64-bit Windows target.'
}
if (-not [IO.Path]::IsPathRooted($OutputPath)) {
  $OutputPath = Join-Path $repository $OutputPath
}
$OutputPath = [IO.Path]::GetFullPath($OutputPath)
$outputDirectory = Split-Path -Parent $OutputPath
if (-not (Test-Path -LiteralPath $outputDirectory -PathType Container)) {
  New-Item -ItemType Directory -Path $outputDirectory -Force | Out-Null
}

$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (-not (Test-Path -LiteralPath $vswhere -PathType Leaf)) {
  throw 'vswhere.exe was not found. Install Visual Studio 2022 with Desktop development with C++.'
}
$installation = & $vswhere -latest -products * `
  -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 `
  -property installationPath | Select-Object -First 1
if ([string]::IsNullOrWhiteSpace($installation)) {
  throw 'No Visual Studio installation with the x64 C++ tools was found.'
}
$vcvars = Join-Path $installation 'VC\Auxiliary\Build\vcvars64.bat'
if (-not (Test-Path -LiteralPath $vcvars -PathType Leaf)) {
  throw "vcvars64.bat was not found under $installation"
}

$buildDirectory = Join-Path $repository 'build\windows'
$objectDirectory = Join-Path $buildDirectory 'obj'
New-Item -ItemType Directory -Path $objectDirectory -Force | Out-Null
$commandPath = Join-Path $buildDirectory 'build-native.cmd'
$exportsPath = Join-Path $buildDirectory 'exports.txt'
$include = Join-Path $repository 'native\include'
$sources = @(
  (Join-Path $repository 'native\src\gamepad.cpp'),
  (Join-Path $repository 'native\src\c_api.cpp'),
  (Join-Path $repository 'native\src\client_api.cpp'),
  (Join-Path $repository 'native\windows\xinput_backend.cpp')
)
$sourceArguments = ($sources | ForEach-Object { '"{0}"' -f $_ }) -join ' '
$importLibrary = Join-Path $buildDirectory 'wotgp_x64.lib'
$pdbPath = Join-Path $buildDirectory 'wotgp_x64.pdb'

# pushd avoids the MSVC /Fo trailing-backslash quoting trap. dumpbin checks
# the actual linked exports rather than assuming that the source declarations
# produced a usable cdecl C ABI. User32 resolves the foreground-window APIs
# used by client_api.cpp; do not rely on a source-level pragma for this link.
$command = @"
@echo off
chcp 65001 >nul
setlocal
call "$vcvars" >nul
if errorlevel 1 exit /b 10
pushd "$objectDirectory"
if errorlevel 1 exit /b 11
cl /nologo /std:c++17 /EHsc /W4 /O2 /MT /Brepro /DNDEBUG /DWOTGP_BUILD_DLL /I"$include" $sourceArguments /LD /link user32.lib /INCREMENTAL:NO /OUT:"$OutputPath" /IMPLIB:"$importLibrary" /PDB:"$pdbPath"
set "build_status=%errorlevel%"
popd
if not "%build_status%"=="0" exit /b %build_status%
dumpbin /exports "$OutputPath" > "$exportsPath"
if errorlevel 1 exit /b 12
exit /b 0
"@
[IO.File]::WriteAllText($commandPath, $command, [Text.UTF8Encoding]::new($false))
& cmd.exe /d /c "`"$commandPath`""
if ($LASTEXITCODE -ne 0) {
  throw "Native build failed with exit code $LASTEXITCODE. See the MSVC output above."
}
if (-not (Test-Path -LiteralPath $OutputPath -PathType Leaf)) {
  throw 'The linker reported success but wotgp_x64.dll is missing.'
}
$exportsText = Get-Content -LiteralPath $exportsPath -Raw
$requiredExports = @(
  'wotgp_abi_version', 'wotgp_default_config',
  'wotgp_processor_create', 'wotgp_processor_destroy',
  'wotgp_processor_reset', 'wotgp_processor_set_config',
  'wotgp_processor_process', 'wotgp_xinput_poll', 'wotgp_xinput_library_name',
  'wotgp_client_has_focus'
)
foreach ($name in $requiredExports) {
  if (-not ($exportsText -match '(?m)\b' + [regex]::Escape($name) + '\b')) {
    throw "Required export $name is missing from $OutputPath"
  }
}

$bytes = [IO.File]::ReadAllBytes($OutputPath)
if ($bytes.Length -lt 256 -or $bytes[0] -ne 0x4D -or $bytes[1] -ne 0x5A) {
  throw 'Native output has no valid MZ header.'
}
$pe = [BitConverter]::ToInt32($bytes, 0x3C)
if ([BitConverter]::ToUInt32($bytes, $pe) -ne 0x00004550 -or
    [BitConverter]::ToUInt16($bytes, $pe + 4) -ne 0x8664 -or
    [BitConverter]::ToUInt16($bytes, $pe + 24) -ne 0x020B) {
  throw 'Native output is not an x64 PE32+ DLL.'
}
$hash = (Get-FileHash -LiteralPath $OutputPath -Algorithm SHA256).Hash
Write-Host "Built and validated x64 DLL: $OutputPath"
Write-Host "SHA-256: $hash"
