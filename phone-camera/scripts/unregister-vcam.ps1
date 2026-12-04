#Requires -Version 5.1
param(
    [string]$DllPath = ""
)

$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($DllPath)) {
    $BundledDll = Join-Path "$PSScriptRoot\.." "phone_camera_vcam.dll"
    $CargoDll   = Join-Path "$PSScriptRoot\.." "target\release\phone_camera_vcam.dll"
    if (Test-Path $BundledDll) {
        $DllPath = $BundledDll
    } else {
        $DllPath = $CargoDll
    }
}

$ResolvedDll = Resolve-Path -Path $DllPath

$IsAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)

if (-not $IsAdmin) {
    Start-Process powershell.exe -Verb RunAs -Wait -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -DllPath `"$($ResolvedDll.Path)`""
    exit 0
}

Write-Host "[Phone camera] Снятие регистрации '$($ResolvedDll.Path)'..." -ForegroundColor Cyan
$proc = Start-Process -FilePath "$env:SystemRoot\System32\regsvr32.exe" -ArgumentList "/u /s `"$($ResolvedDll.Path)`"" -Wait -PassThru
if ($proc.ExitCode -ne 0) {
    throw "regsvr32 /u завершился с кодом $($proc.ExitCode)"
}
Write-Host "[OK] Виртуальная камера 'Phone camera' удалена из реестра." -ForegroundColor Green
