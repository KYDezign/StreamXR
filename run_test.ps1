# Запуск StreamXR в тестовом профиле: отдельные ключи, журнал, доступ к папкам и данные окна.
# Установленное приложение при этом не затрагивается.
#   .\run_test.ps1            запустить собранный exe (frontend\src-tauri\target\release\streamxr.exe)
#   .\run_test.ps1 -Dev       запустить tauri dev
#   .\run_test.ps1 -Reset     сначала стереть тестовый профиль (ключи нужно будет ввести заново)
param([switch]$Dev, [switch]$Reset, [string]$Exe)

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$profileDir = Join-Path $root '.test-profile'

if ($Reset) {
    if (Test-Path $profileDir) { Remove-Item -Recurse -Force $profileDir }
    cmdkey /delete:"gigachat.StreamXR-test" 2>$null | Out-Null
    cmdkey /delete:"routerapi.StreamXR-test" 2>$null | Out-Null
    Write-Host 'Тестовый профиль сброшен.'
}

$data = Join-Path $profileDir 'data'
$web = Join-Path $profileDir 'webview'
New-Item -ItemType Directory -Force -Path $data, $web | Out-Null

# Переменные действуют только в этом окне PowerShell и у запущенного из него приложения.
$env:STREAMXR_PROFILE = '-test'
$env:STREAMXR_DATA_DIR = $data
$env:WEBVIEW2_USER_DATA_FOLDER = $web

Write-Host "Тестовый профиль: $profileDir"
if ($Dev) {
    Set-Location (Join-Path $root 'frontend')
    npm run tauri -- dev
} else {
    if (-not $Exe) { $Exe = Join-Path $root 'frontend\src-tauri\target\release\streamxr.exe' }
    if (-not (Test-Path $Exe)) {
        Write-Host "Не найден $Exe. Сначала соберите приложение: python auto_builder.py"
        exit 1
    }
    Start-Process -FilePath $Exe
}
