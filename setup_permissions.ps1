# Скрипт настройки разрешений для StreamXR в Windows PowerShell

# Проверка разрешённых корней
$roots = $(fs_roots)

# Функция для настройки разрешений
function SetupPermissions {
    param([string]$root)
    
    Write-Host "Настройка разрешений для $root"
    
    # Устанавливаем права на чтение и запись
    icacls "$root" /grant:r Everyone:(OI)(CI)F /T
    
    # Устанавливаем права на выполнение для скриптов
    Get-ChildItem "$root" -Recurse -Include *.ps1,*.bat |
    ForEach-Object {icacls $_.FullName /grant:r Everyone:R}
}

# Настройка разрешений для каждого разрешённого корня
foreach($root in $roots) {
    SetupPermissions $root
}

Write-Host "Настройка разрешений завершена"