#Requires -Version 5.1
<#
.SYNOPSIS
    Регистрирует COM/DirectShow провайдер виртуальной камеры "Phone camera" (phone_camera_vcam.dll).
.DESCRIPTION
    Работает как из распакованного релизного архива (где phone_camera_vcam.dll лежит в корне рядом с phone-camera.exe),
    так и из дерева исходников (target\release\phone_camera_vcam.dll).
#>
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

$ResolvedDll = Resolve-Path -Path $DllPath -ErrorAction SilentlyContinue
if (-not $ResolvedDll) {
    Write-Host "[Phone camera] DLL не найдена по пути '$DllPath'. Запускаем сборку cargo build --release..." -ForegroundColor Cyan
    Push-Location "$PSScriptRoot\.."
    try {
        cargo build --release -p phonecam-vcam-driver
    } finally {
        Pop-Location
    }
    $ResolvedDll = Resolve-Path -Path $DllPath
}

$IsAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator
)

if (-not $IsAdmin) {
    Write-Warning "Запрос прав Администратора (UAC) для глобальной регистрации 'Phone camera' в HKLM..."
    Start-Process powershell.exe -Verb RunAs -Wait -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -DllPath `"$($ResolvedDll.Path)`""
    exit 0
}

Write-Host "[Phone camera] Регистрация '$($ResolvedDll.Path)' через regsvr32.exe..." -ForegroundColor Cyan
$proc = Start-Process -FilePath "$env:SystemRoot\System32\regsvr32.exe" -ArgumentList "/s `"$($ResolvedDll.Path)`"" -Wait -PassThru

if ($proc.ExitCode -ne 0) {
    throw "regsvr32 завершился с кодом ошибки $($proc.ExitCode)"
}

$Clsid = "{E47B9C31-8A4D-4F1E-9B62-7D31C5A80F19}"
$CatKey = "HKLM:\SOFTWARE\Classes\CLSID\{860BB310-5D01-11d0-BD3B-00A0C911CE86}\Instance\$Clsid"

if (Test-Path $CatKey) {
    $Friendly = (Get-ItemProperty -Path $CatKey -Name "FriendlyName").FriendlyName
    Write-Host "[OK] Виртуальная камера успешно зарегистрирована: '$Friendly' ($Clsid)" -ForegroundColor Green
} else {
    Write-Host "[OK] regsvr32 выполнен успешно ($Clsid)." -ForegroundColor Green
}
