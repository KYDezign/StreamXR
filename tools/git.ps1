# Инструменты git для проекта.
# Запуск (PowerShell или cmd):  tools\git.bat <команда> [аргументы]
param(
    [Parameter(Position = 0)][string]$Cmd = "help",
    [Parameter(Position = 1, ValueFromRemainingArguments = $true)][string[]]$Rest
)
$ErrorActionPreference = "Continue"
Set-Location (Split-Path -Parent $PSScriptRoot)

function Has-Tool([string]$n) { return [bool](Get-Command $n -ErrorAction SilentlyContinue) }
function Has-Commits { git rev-parse --verify -q HEAD *> $null; return ($LASTEXITCODE -eq 0) }

switch ($Cmd.ToLower()) {
    "status" {
        git status -sb
        if (Has-Commits) { git log --oneline -5 }
        git remote -v
    }
    "whoami" {
        Write-Host ("Имя:   " + (git config user.name))
        Write-Host ("Почта: " + (git config user.email))
        if (Has-Tool "gh") { gh auth status } else { Write-Host "GitHub CLI (gh) не установлен, см. tools\git.bat login" }
    }
    "setup" {
        if ($Rest.Count -lt 2) { Write-Host 'Использование: tools\git.bat setup "Имя" "почта@пример.ru"'; break }
        git config user.name $Rest[0]
        git config user.email $Rest[1]
        git branch -M main
        Write-Host "Готово: автор коммитов задан для этого репозитория."
    }
    "login" {
        if (Has-Tool "gh") {
            gh auth login --hostname github.com --git-protocol https --web
            gh auth setup-git
        } else {
            Write-Host "Вход в GitHub:"
            Write-Host "1) Установите GitHub CLI:  winget install --id GitHub.cli   (потом откройте новое окно PowerShell)"
            Write-Host "2) Выполните:  tools\git.bat login   (GitHub.com, HTTPS, вход через браузер)"
            Write-Host "Без gh тоже сработает: при первом 'tools\git.bat push' Git Credential Manager откроет окно входа."
        }
    }
    "remote" {
        if ($Rest.Count -lt 1) { Write-Host "Использование: tools\git.bat remote https://github.com/ИМЯ/РЕПО.git"; break }
        git remote get-url origin *> $null
        if ($LASTEXITCODE -eq 0) { git remote set-url origin $Rest[0] } else { git remote add origin $Rest[0] }
        git remote -v
    }
    "save" {
        $msg = ($Rest -join " ").Trim()
        if (-not $msg) { Write-Host 'Использование: tools\git.bat save "что изменено"'; break }
        git add -A
        $staged = git diff --cached --name-status
        if (-not $staged) { Write-Host "Нечего коммитить."; break }
        $staged
        git commit -m $msg
    }
    "push" { git push -u origin HEAD }
    "pull" { git pull --ff-only }
    "log" { git log --oneline --graph -20 }
    "undo" {
        $a = Read-Host "Отменить последний коммит (изменения останутся в папке)? y/n"
        if ($a -eq "y") { git reset --soft HEAD~1; git status -sb }
    }
    "check" {
        $dir = if ($env:XR_CREATER) { $env:XR_CREATER } else { "D:\XR\Creater" }
        python (Join-Path $dir "make_handoff.py") --check
    }
    default {
        Write-Host "Команды: tools\git.bat <команда>"
        Write-Host "  status   состояние и последние коммиты"
        Write-Host "  whoami   автор коммитов и вход в GitHub"
        Write-Host '  setup    задать имя и почту:  setup "Имя" "почта"'
        Write-Host "  login    вход в GitHub"
        Write-Host "  remote   адрес репозитория:  remote <url>"
        Write-Host '  save     добавить всё и закоммитить:  save "сообщение"'
        Write-Host "  push     отправить на сервер"
        Write-Host "  pull     получить изменения"
        Write-Host "  log      история"
        Write-Host "  undo     отменить последний коммит"
        Write-Host "  check    проверка проекта на служебные следы"
    }
}
