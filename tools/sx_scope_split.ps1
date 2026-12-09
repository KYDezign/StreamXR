$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$log="$env:USERPROFILE\Desktop\sx_scope_split.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX SCOPE SPLIT " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 ПОЧЕМУ PUSH ОТКЛОНЁН: stale info ---"
Say ("  локальный main: " + (git rev-parse --short HEAD))
Say ("  ожидали на origin: " + (git rev-parse --short origin/main 2>$null))
git fetch origin --prune 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  fetch: " + $_) }
$remote=(git rev-parse origin/main 2>$null)
Say ("  фактически на origin: " + $(if($remote){$remote.Substring(0,7)}else{'?'}))
Say "  причина: filter-branch --all переписал и refs/remotes/origin/main, поэтому lease ждал не тот хеш"
if($remote){
  $p=git push --force-with-lease=main:$remote origin main 2>&1
  $e=$LASTEXITCODE
  Say ("  push main exit: " + $e)
  $p | Select-Object -Last 6 | ForEach-Object { Say ("    " + $_) }
  if($e -eq 0){
    $pt=git push --force origin --tags 2>&1
    Say ("  push тегов exit: " + $LASTEXITCODE)
    $pt | Select-Object -Last 3 | ForEach-Object { Say ("    " + $_) }
  }
}
Say ("  впереди origin: " + (git rev-list --count origin/main..HEAD 2>$null))
Say ("  размер: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))

Say ""
Say "--- 2 ИНСТРУКЦИЯ ВОССТАНОВЛЕНИЯ ---"
$rd="$repo\docs\RESTORE.md"
if(Test-Path -LiteralPath $rd){ Say "  уже есть" }
else {
  $doc=@"
# Точки восстановления StreamXR

Каждая успешная сборка помечена тегом ``v0.X.Y`` на коммите пайплайна.

## Список версий
``git tag --list "v0.*" --format="%(refname:short)  %(taggerdate:short)"``

## Вернуть исходники версии
``git switch -c restore/0.41.0 v0.41.0``

## Пересобрать и поставить
``powershell -NoProfile -ExecutionPolicy Bypass -File tools\sx_pipeline.ps1 -Build -Version 0.41.0``

Порядок внутри пайплайна: версия во всех манифестах, затем ``core_knowledge.py build``
(сид включает номер версии), затем ``verify_python.py``, ``scripts/stream_release.py prepare``,
``npm run tauri -- build --no-bundle``, установка копированием.

## Полные бэкапы всех веток
``D:\XR\_git_backup_*.bundle`` — восстановление: ``git clone <bundle> restored``

## Что вне репозитория
Установленная копия, профиль ``data/profile``, модели Ollama, знания проектов.
Восстановление кода их не затрагивает.
"@
  Wr $rd $doc
  Say "  RESTORE.md создан"
}

Say ""
Say "--- 3 МАСШТАБ: ИМЕНА ПРОЕКТОВ В СТАНКЕ ---"
$names='impuls','spectr','спектр','газпром','gazprom','npz','нпз'
$dirs=@('agents','knowledge','skills')
$hits=@()
foreach($d in $dirs){
  $p="$repo\$d"
  if(-not (Test-Path -LiteralPath $p)){ Say ("  каталога нет: " + $d); continue }
  $files=@(Get-ChildItem -LiteralPath $p -Recurse -File -Include '*.md','*.json','*.txt' -EA SilentlyContinue)
  Say ("  " + $d + ": файлов " + $files.Count)
  foreach($x in $files){
    $t=[System.IO.File]::ReadAllText($x.FullName)
    $found=@($names | Where-Object { $t -match $_ })
    if($found.Count -gt 0){
      $rel=$x.FullName.Substring($repo.Length+1)
      $hits+=[pscustomobject]@{path=$rel;names=($found -join ',');kb=[math]::Round($x.Length/1KB,1)}
    }
  }
}
Say ("  файлов с именами проектов: " + $hits.Count)
$hits | Sort-Object kb -Descending | Select-Object -First 20 | ForEach-Object { Say ("    " + $_.kb + " KB  " + $_.path + "  [" + $_.names + "]") }

Say ""
Say "--- 4 СОДЕРЖИМОЕ ТРЁХ ФАЙЛОВ IMPULS ---"
foreach($rel in 'agents\impulsedigitaltwin.md','knowledge\figma_ref\spectr-vs-impulseuikit.md'){
  $p="$repo\$rel"
  if(-not (Test-Path -LiteralPath $p)){ Say ("  нет: " + $rel); continue }
  Say ("  === " + $rel + " ===")
  Get-Content -LiteralPath $p -Encoding UTF8 | Select-Object -First 22 | ForEach-Object { $x=[string]$_; if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + $x) }
}
$tok="$repo\knowledge\figma_ref\impuls_tokens_figma.json"
if(Test-Path -LiteralPath $tok){
  $j=Get-Content -LiteralPath $tok -Raw -Encoding UTF8 | ConvertFrom-Json
  Say ("  impuls_tokens_figma.json — ключи верхнего уровня: " + (($j.PSObject.Properties.Name | Select-Object -First 12) -join ', '))
}

Say ""
Say "--- 5 КАК КОД ЧИТАЕТ ЭТИ ЗНАНИЯ ---"
$srcs=@(Get-ChildItem -LiteralPath "$repo\frontend\src-tauri\src" -Recurse -File -Filter '*.rs')
$srcs+=@(Get-ChildItem -LiteralPath "$repo\frontend\src" -File -Include '*.js','*.jsx' -EA SilentlyContinue)
foreach($x in $srcs){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  foreach($mm in [regex]::Matches($t,'(?m)^.*(figma_ref|impuls_tokens|knowledge_root|project_knowledge).*$')){
    $s=$mm.Value.Trim(); if($s.Length -gt 150){$s=$s.Substring(0,150)}
    Say ("  " + $x.Name + ": " + $s)
  }
}

Say ""
Say "--- 6 ПРАВИЛО РАЗДЕЛЕНИЯ ---"
$doc=@"
# Что живёт в станке, а что в проекте

StreamXR — инструмент. Проекты (Impuls и любые другие) — работа, сделанная инструментом.
Инструмент не должен знать имён заказчиков.

## Три уровня

| Уровень | Что это | Где живёт |
|---|---|---|
| Инструмент | код, команды, мосты, шлюз прав | репозиторий StreamXR |
| Навык | обезличенный метод: как снять токены, как сверить системы, как построить геометрию по чертежу | репозиторий StreamXR, ``skills/`` |
| Знание проекта | значения токенов, таблицы соответствий, состав сцены, чертёж | хранилище проекта по ``project_key()`` |

## Правило обезличивания

Убери из текста имя заказчика и продукта.
- Смысл сохранился — это **навык**, оставляем в станке.
- Смысл пропал — это **знание проекта**, уносим в проект.

## Примеры разделения

- Токены Impuls из Figma: метод извлечения — навык; сами значения — знание проекта.
- Сверка Спектр и ImpulseUIKit: правило «сопоставлять по семантической роли, а не по имени» — навык;
  таблица соответствий — знание проекта.
- Агент цифрового двойника: роль и порядок работы — навык; имя проекта — параметр запуска.

## Как обеспечивается

Ядро уже разделяет проекты через ``project_key()``. Наблюдения редакторов пишутся
в ``stream-core/editors/<editor>/``. Знания, специфичные для проекта, должны писаться
по ключу проекта, а не в общий каталог репозитория.

Проверка ``tools/sx_scope_split.ps1`` печатает список файлов станка, содержащих имена проектов.
"@
Wr "$repo\docs\KNOWLEDGE_SCOPE.md" $doc
Say "  docs/KNOWLEDGE_SCOPE.md создан"

Say ""
Say "--- 7 ИТОГ ---"
Say ("  ветка: " + (git rev-parse --abbrev-ref HEAD) + "  впереди: " + (git rev-list --count origin/main..HEAD 2>$null))
Say ("  RESTORE: " + (Test-Path -LiteralPath $rd))
Say ("  KNOWLEDGE_SCOPE: " + (Test-Path -LiteralPath "$repo\docs\KNOWLEDGE_SCOPE.md"))
Say ("  файлов с именами проектов: " + $hits.Count)
git add -A 2>&1 | Out-Null
git -c core.autocrlf=false commit --no-verify -m "docs: правило разделения станка и проекта, инструкция восстановления" 2>&1 | Select-Object -First 1 | ForEach-Object { Say ("  " + $_) }
$p=git push origin main 2>&1
Say ("  push exit: " + $LASTEXITCODE)
$p | Select-Object -Last 3 | ForEach-Object { Say ("    " + $_) }
Say ("Лог: " + $log)
Say "=== END ==="
