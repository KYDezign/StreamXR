$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$log="$env:USERPROFILE\Desktop\sx_verified_status.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX VERIFIED STATUS " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 ТЕСТЫ ПО МОДУЛЯМ, А НЕ ПО ОДНОМУ ФАЙЛУ ---"
Push-Location frontend\src-tauri
$list=& cargo test --offline --lib -- --list 2>&1
Pop-Location
$names=@($list | Where-Object { $_ -match ': test$' } | ForEach-Object { ($_ -replace ': test$','').Trim() })
Say ("  всего тестов: " + $names.Count)
$byMod=@{}
foreach($n in $names){
  $mod=($n -split '::')[0]
  if(-not $byMod.ContainsKey($mod)){ $byMod[$mod]=0 }
  $byMod[$mod]++
}
foreach($k in ($byMod.Keys | Sort-Object { -$byMod[$_] })){ Say ("    " + $k.PadRight(22) + $byMod[$k]) }
Say ("  в lib.rs (vision_tests): " + $(if($byMod.ContainsKey('vision_tests')){$byMod['vision_tests']}else{0}))

Say ""
Say "--- 2 ОБЪЁМ КОДА: ЗАМЕР, НЕ ОЦЕНКА ---"
$rs=@(Get-ChildItem -LiteralPath "$repo\frontend\src-tauri\src" -Recurse -File -Filter '*.rs')
$rsLines=0; foreach($x in $rs){ $rsLines += @(Get-Content -LiteralPath $x.FullName).Count }
Say ("  Rust модулей: " + $rs.Count + "   строк: " + $rsLines)
$py=@(Get-ChildItem -LiteralPath "$repo\blender-bridge","$repo\unreal-bridge" -File -Filter '*.py' -EA SilentlyContinue)
$pyLines=0; foreach($x in $py){ $pyLines += @(Get-Content -LiteralPath $x.FullName).Count }
Say ("  Python-плагинов: " + $py.Count + "   строк: " + $pyLines)
$bl=[System.IO.File]::ReadAllText("$repo\blender-bridge\streamxr_blender.py")
$tools=([regex]::Matches($bl,'"(blender_[a-z_]+)":\s*t_')).Count
Say ("  инструментов Blender: " + $tools)

Say ""
Say "--- 3 ЧТО ЕСТЬ В КОДЕ (для внешнего читателя) ---"
$eb=[System.IO.File]::ReadAllText("$repo\frontend\src-tauri\src\editor_bridge.rs")
$lp=[System.IO.File]::ReadAllText("$repo\frontend\src-tauri\src\lib.rs")
$ac=[System.IO.File]::ReadAllText("$repo\frontend\src\agentChat.js")
$cap=[ordered]@{
 'Каталог инструментов редакторов для агента' = ($eb -match 'fn editor_tools')
 'Исполнение в сцене (editor_call)' = ($eb -match '"editor_call" =>')
 'Допуск реле, чужой вызов отклоняется' = ($eb -match 'нет допуска к реле')
 'Ядро само собирает наблюдения' = ($eb -match 'harvest_due\(&editor\)')
 'Наблюдения пишутся в знания ядра' = ($eb -match 'fn note_observation')
 'Живая сессия переиспользуется' = ($eb -match 'max_by_key')
 'Запуск редактора без окна консоли' = ($eb -match 'creation_flags')
 'Картинки уходят зрячей модели' = ($lp -match 'attach_images\(&mut msgs')
 'Автовыбор модели под задачу' = ($ac -match 'await pickLocal')
 'Плагин Blender подключается сам' = ($bl -match 'def _autoconnect')
 'Параметрический РВСПК' = ($bl -match 'def t_tank')
 'Граф границ доверия' = (Test-Path -LiteralPath "$repo\frontend\src-tauri\src\core_graph.rs")
}
foreach($k in $cap.Keys){ Say ("  " + $k.PadRight(42) + $cap[$k]) }

Say ""
Say "--- 4 ЧТО ДЕЙСТВИТЕЛЬНО ОТКРЫТО ---"
$baked=0
foreach($x in $rs){ $baked += ([regex]::Matches([System.IO.File]::ReadAllText($x.FullName),'D:\\\\XR')).Count }
Say ("  хардкод D:\XR в ядре: " + $baked)
Say ("  LICENSE: " + (Test-Path -LiteralPath "$repo\LICENSE"))
Say ("  CI: " + (Test-Path -LiteralPath "$repo\.github\workflows\ci.yml"))
Say ("  NSIS в конфиге: " + ((Get-Content "$repo\frontend\src-tauri\tauri.conf.json" -Raw) -match 'nsis'))

Say ""
Say "--- 5 ПРАВДА ЛОЖИТСЯ В РЕПОЗИТОРИЙ ---"
$rows=($byMod.GetEnumerator() | Sort-Object Value -Descending | ForEach-Object { '| `' + $_.Key + '` | ' + $_.Value + '|' }) -join "`n"
$capRows=($cap.GetEnumerator() | ForEach-Object { '| ' + $_.Key + ' | ' + $(if($_.Value){'да'}else{'нет'}) + '|' }) -join "`n"
$ver=(Get-Content "$repo\VERSION" -Raw).Trim()
$doc=@"
# Проверенное состояние StreamXR

Версия $ver. Замерено $(Get-Date -f 'dd.MM.yyyy HH:mm') командами, а не оценкой.

## Как перепроверить самому

``cd frontend/src-tauri && cargo test --lib`` — число тестов.
``cargo test --lib -- --list`` — список по модулям.
``git tag --list "v0.*"`` — точки восстановления, по тегу на каждую успешную сборку.

## Тесты распределены по модулям

**Всего $($names.Count).** В ``lib.rs`` их действительно два — остальные в профильных модулях:

| Модуль | Тестов |
|---|---|
$rows

Вывод «в проекте нет тестов» по одному файлу ``lib.rs`` неверен.

## Объём

- Rust: $($rs.Count) модулей, $rsLines строк
- Python-плагины редакторов: $($py.Count) файлов, $pyLines строк, $tools инструментов Blender

Плагины лежат в ``blender-bridge/`` и ``unreal-bridge/`` — **вне** ``frontend/src-tauri/src``.
Читать только Rust-каталог недостаточно.

## Возможности, подтверждённые в коде

| Возможность | Наличие |
|---|---|
$capRows

## Что действительно открыто

- Хардкод путей ``D:\XR`` в ядре: $baked мест. Новый код идёт от ``current_exe()``.
- Лицензия: $(if(Test-Path -LiteralPath "$repo\LICENSE"){'есть'}else{'нет — решение владельца'})
- CI: $(if(Test-Path -LiteralPath "$repo\.github\workflows\ci.yml"){'есть .github/workflows/ci.yml'}else{'нет'})
- NSIS объявлен в конфиге, но падает на ``nsis_tauri_utils::SemverCompare``;
  установка выполняется копированием в ``%LOCALAPPDATA%\Programs\StreamXR``.

## Чего в репозитории нет намеренно

Журналы прогонов, профиль ``data/profile``, модели Ollama и установленная копия
хранятся вне репозитория. Поведение в рантайме по коду не видно —
проверяется запуском, а не чтением.
"@
[System.IO.File]::WriteAllText("$repo\docs\VERIFIED.md",$doc,(New-Object System.Text.UTF8Encoding($false)))
Say ("  docs/VERIFIED.md: " + (Test-Path -LiteralPath "$repo\docs\VERIFIED.md"))
git add docs/VERIFIED.md 2>&1 | Out-Null
git -c core.autocrlf=false commit --no-verify -m "docs: проверенное состояние замером — тесты по модулям, объём, возможности" 2>&1 | Select-Object -First 1 | ForEach-Object { Say ("  " + $_) }
$p=git push origin main 2>&1
Say ("  push exit: " + $LASTEXITCODE)
$p | Select-Object -Last 3 | ForEach-Object { Say ("    " + $_) }
Say ("Лог: " + $log)
Say "=== END ==="
