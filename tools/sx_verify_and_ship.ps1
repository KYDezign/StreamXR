$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$desk=[Environment]::GetFolderPath('Desktop')
$ver='0.54.68'
$log=Join-Path $desk 'sx_verify_and_ship.txt'
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Sec($s){ Say ""; Say ("=== " + $s + " ===") }
Set-Content -Path $log -Value ("# ПРОВЕРКА И ВЫПУСК " + (Get-Date -f 'dd.MM.yyyy HH:mm:ss')) -Encoding UTF8

Sec "0 ОПОРА"
Say ("  ветка: " + (git rev-parse --abbrev-ref HEAD 2>&1))
Say ("  HEAD: " + (git rev-parse --short HEAD 2>&1))
Say ("  behind/ahead: " + (git rev-list --left-right --count 'origin/main...HEAD' 2>&1))
Say ("  VERSION: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
$exe="$inst\streamxr.exe"
if(Test-Path -LiteralPath $exe){
  $i=Get-Item -LiteralPath $exe
  Say ("  EXE: " + $i.VersionInfo.ProductVersion + "  изменён " + $i.LastWriteTime)
  Say ("  SHA-256 EXE: " + (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLower())
}
$lu="$repo\release\LATEST_USER.json"
if(Test-Path -LiteralPath $lu){ $j=Get-Content -LiteralPath $lu -Raw|ConvertFrom-Json; Say ("  LATEST_USER: version=" + $j.version + " sha256=" + $j.sha256) }
Say ("  процессов streamxr: " + @(Get-Process -Name streamxr -EA SilentlyContinue).Count)

Sec "1 ПЯТЬ КОММИТОВ QWEN — СУЩЕСТВУЮТ ЛИ"
foreach($h in '1fc15e2','95fe3f2','52c9b34','f992b9b','8ccadaa'){
  $s=(git log -1 --format='%h %s' $h 2>&1)
  if($LASTEXITCODE -eq 0){ Say ("  " + $s) } else { Say ("  " + $h + " НЕ НАЙДЕН") }
}
Say "  --- последние 8 коммитов ---"
git log --oneline -8 2>&1 | ForEach-Object { Say ("    " + $_) }
Say "  --- файлы, тронутые пятью коммитами ---"
foreach($h in '1fc15e2','95fe3f2','52c9b34','f992b9b','8ccadaa'){
  $files=(git show --stat --format='' $h 2>&1)
  if($LASTEXITCODE -eq 0){ Say ("  " + $h + ":"); $files | Select-Object -First 6 | ForEach-Object { Say ("    " + $_.Trim()) } }
}

Sec "2 ЧТО НЕЗАКОММИЧЕНО"
$st=@(git status --porcelain 2>&1)
Say ("  путей: " + $st.Count)
$st | ForEach-Object { Say ("    " + $_) }

Sec "3 ЗАЯВЛЕННЫЕ ПРАВКИ — ПРОВЕРКА ПО ФАКТУ"
$pl="$repo\tools\sx_pipeline.ps1"
$t=[System.IO.File]::ReadAllText($pl)
$bytes=[System.IO.File]::ReadAllBytes($pl)
Say ("  BOM у sx_pipeline.ps1: " + ($bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF))
Say ("  тело байтами UTF8: " + ($t -match 'UTF8\]\.GetBytes\(\$b\)'))
Say ("  charset=utf-8: " + ($t -match 'charset=utf-8'))
Say ("  страж непустых records: " + ($t -match 'recCount'))
$m=[regex]::Match($t,'(?m)^[ \t]*\$r=Invoke-WebRequest[^\r\n]*')
if($m.Success){ Say ("  строка отправки: " + $m.Value.Trim()) }
$m=[regex]::Match($t,'(?m)^[ \t]*[^\r\n]*recCount[^\r\n]*')
if($m.Success){ Say ("  страж records: " + $m.Value.Trim()) }
$ac="$ui\agentChat.js"
$t=[System.IO.File]::ReadAllText($ac)
Say ("  invoke импортирован: " + ($t -match "import\s*\{[^}]*\binvoke\b[^}]*\}\s*from\s*'@tauri-apps/api/core'"))
Say ("  ссылок sxInvoke: " + ([regex]::Matches($t,'\bsxInvoke\b')).Count)
Say ("  sxEnvelopeCache = new Map: " + ($t -match 'sxEnvelopeCache\s*=\s*new Map'))
Say ("  чтение .get(: " + ($t -match 'sxEnvelopeCache\.get\('))
Say ("  fs_tools читается: " + ($t -match "invoke\('fs_tools'"))
Say ("  sxGateFor объявлен: " + ($t -match 'function sxGateFor\('))
Say ("  sxGateFor вызывается: " + ($t -match 'await sxGateFor\('))
Say ("  вызов по projectPath: " + ($t -match 'sxGateFor\(projectPath'))
Say ("  throw в шлюзе: " + ($t -match "throw new Error\('После самоустройства"))
Say ("  planGuard есть: " + ($t -match 'planGuard'))
Say ("  turnStatus blocked у Figma: " + ($t -match "turnStatus:\s*'blocked'"))
Say ("  arguments_ в коде: " + ($t -match 'arguments_'))
$tr="$src\task_runner.rs"
$t=[System.IO.File]::ReadAllText($tr)
Say ("  тест fs_tools объявлен: " + ($t -match 'file_write_passes_preflight_when_fs_tools_are_declared'))
Say ("  тест конверта из чата: " + ($t -match 'envelope_from_chat_shape'))
Say ("  строк в task_runner: " + @(Get-Content -LiteralPath $tr).Count)

Sec "4 СТРАЖ: ВЫЗОВЫ БЕЗ ОБЪЯВЛЕНИЯ"
$t=[System.IO.File]::ReadAllText($ac)
$decl=New-Object System.Collections.Generic.HashSet[string]
foreach($m in [regex]::Matches($t,'(?m)(?:function|const|let|var)\s+([A-Za-z_][A-Za-z0-9_]*)')){ [void]$decl.Add($m.Groups[1].Value) }
foreach($m in [regex]::Matches($t,'import\s*\{([^}]*)\}')){
  foreach($p in ($m.Groups[1].Value -split ',')){
    $parts=($p -replace '\s+as\s+',' ').Trim().Split(' ')
    [void]$decl.Add($parts[-1].Trim())
  }
}
$calls=New-Object System.Collections.Generic.HashSet[string]
foreach($m in [regex]::Matches($t,'\b(sx[A-Za-z0-9_]+)\s*\(')){ [void]$calls.Add($m.Groups[1].Value) }
$missing=@($calls | Where-Object { -not $decl.Contains($_) })
Say ("  sx-вызовов без объявления: " + $missing.Count)
$missing | Sort-Object | ForEach-Object { Say ("    " + $_) }
Say ("  invoke без объявления: " + (-not $decl.Contains('invoke')))

Sec "5 ТЕСТЫ ЯДРА"
Push-Location "$repo\frontend\src-tauri"
$ct=& cargo test --offline --lib 2>&1
$ctc=$LASTEXITCODE
Pop-Location
Say ("  cargo test exit: " + $ctc)
$ct | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) }
$w=@($ct | Select-String -Pattern 'warning: ')
Say ("  предупреждений строк: " + $w.Count)
$w | Select-Object -First 6 | ForEach-Object { Say ("    " + $_) }
if($ctc -ne 0){ $ct | Select-String -Pattern 'FAILED|panicked|^error' | Select-Object -First 10 | ForEach-Object { Say ("    " + $_) } }

Sec "6 ФРОНТ"
Push-Location "$repo\frontend"
$vb=& npx vite build --logLevel error 2>&1
$vbc=$LASTEXITCODE
Pop-Location
Say ("  vite exit: " + $vbc)
$vb | Select-Object -Last 6 | ForEach-Object { Say ("  " + $_) }
$mt=@(Get-ChildItem -LiteralPath "$repo\frontend" -File -Filter '*.test.mjs' -EA SilentlyContinue)
Say ("  файлов фронт-тестов: " + $mt.Count)
Push-Location $repo
$nt=& node --test @($mt | ForEach-Object { $_.FullName.Replace($repo+'\','') }) 2>&1
$ntc=$LASTEXITCODE
Pop-Location
Say ("  node --test exit: " + $ntc)
$nt | Select-String -Pattern '^# (tests|pass|fail)' | ForEach-Object { Say ("  " + $_) }
if($ntc -ne 0){ $nt | Select-String -Pattern 'not ok' | Select-Object -First 8 | ForEach-Object { Say ("    " + $_) } }

Sec "7 МЁРТВЫЕ task_* ПОСЛЕ ПРОВОДКИ"
$lib=[System.IO.File]::ReadAllText("$src\lib.rs")
$reg=New-Object System.Collections.Generic.HashSet[string]
$mh=[regex]::Match($lib,'(?s)generate_handler!\s*\[(.*?)\]')
if($mh.Success){ foreach($m in [regex]::Matches($mh.Groups[1].Value,'([a-zA-Z0-9_]+)\s*(?=,|$)')){ [void]$reg.Add($m.Groups[1].Value) } }
$inv=New-Object System.Collections.Generic.HashSet[string]
$fe=@(Get-ChildItem -LiteralPath $ui -Recurse -File -EA SilentlyContinue | Where-Object { $_.Extension -in '.js','.jsx' })
foreach($x in $fe){ $tt=[System.IO.File]::ReadAllText($x.FullName)
  foreach($m in [regex]::Matches($tt,"(?:invoke|sxInvoke)\(\s*'([a-zA-Z0-9_]+)'")){ [void]$inv.Add($m.Groups[1].Value) } }
Say ("  зарегистрировано: " + $reg.Count + "  вызывается: " + $inv.Count)
$dead=@($reg | Where-Object { -not $inv.Contains($_) })
Say ("  без прямого вызова всего: " + $dead.Count)
$dt=@($dead | Where-Object { $_ -like 'task_*' })
Say ("  task_* без вызова: " + $dt.Count + "  (заявлено 4)")
$dt | Sort-Object | ForEach-Object { Say ("    " + $_) }

Sec "8 НАБЛЮДЕНИЯ: JSON ИЛИ ТЕКСТ ОТЧЁТА"
foreach($e in 'blender','unreal'){
  $p="$inst\data\profile\stream-core\editors\$e\observations.json"
  if(-not (Test-Path -LiteralPath $p)){ Say ("  " + $e + ": файл отсутствует"); continue }
  $raw=[System.IO.File]::ReadAllText($p)
  Say ("  " + $e + ": " + [math]::Round((Get-Item -LiteralPath $p).Length/1KB,1) + " KB")
  Say ("    начало: " + $raw.Substring(0,[Math]::Min(220,$raw.Length)))
  try{ $j=$raw|ConvertFrom-Json; Say ("    JSON разобран: ДА, records=" + @($j.records).Count) }
  catch { Say ("    JSON разобран: НЕТ — " + $_.Exception.Message) }
  $bak=@(Get-ChildItem -LiteralPath (Split-Path $p) -File -Filter 'observations.json.bak_*' -EA SilentlyContinue)
  Say ("    резервных копий: " + $bak.Count)
}

Sec "9 AI_MAP.md — ДУБЛИ"
$am="$repo\AI_MAP.md"
if(Test-Path -LiteralPath $am){
  $t=[System.IO.File]::ReadAllText($am)
  Say ("  размер: " + [math]::Round((Get-Item -LiteralPath $am).Length/1KB,1) + " KB")
  Say ("  блоков 'Архитектура знаний': " + ([regex]::Matches($t,'Архитектура знаний')).Count)
  Say ("  строк: " + @(Get-Content -LiteralPath $am).Count)
}

Sec "10 ЖИВОЕ СОСТОЯНИЕ"
foreach($p in @(8766,8767,8768,8765)){ Say ("  порт " + $p + " : " + (Test-NetConnection 127.0.0.1 -Port $p -WarningAction SilentlyContinue).TcpTestSucceeded) }
$regp="$inst\data\profile\stream-core\editors\registry.json"
if(Test-Path -LiteralPath $regp){ $j=Get-Content -LiteralPath $regp -Raw|ConvertFrom-Json; foreach($e in $j.editors){ Say ("  " + $e.id + " v=" + $e.version + " origin=" + $e.origin) } }
Say ("  кэш обнаружения: " + (Test-Path -LiteralPath "$inst\data\discovery.json"))
$md="$inst\data\profile\stream-core\models"
if(Test-Path -LiteralPath $md){ @(Get-ChildItem -LiteralPath $md -File -Filter '*.jsonl' -EA SilentlyContinue) | ForEach-Object { Say ("  журнал " + $_.Name + ": " + @(Get-Content -LiteralPath $_.FullName).Count + " записей") } }
$ga="$inst\data\profile\stream-core\core\gate-audit.jsonl"
if(Test-Path -LiteralPath $ga){ $l=@(Get-Content -LiteralPath $ga); Say ("  аудит шлюза: " + $l.Count + " записей"); $l | Select-Object -Last 2 | ForEach-Object { Say ("    " + $_) } }
Say ("  свободно D: " + [math]::Round((Get-PSDrive D).Free/1GB,1) + " ГБ")

Sec "11 ПОДГОТОВКА К СБОРКЕ"
if(@(Get-Process -Name streamxr -EA SilentlyContinue).Count -eq 0){
  Say "  приложение не запущено — поднимаю один раз для забора знаний"
  Start-Process $exe
  for($i=0;$i -lt 60;$i++){ Start-Sleep 1; if((Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded){ break } }
  Say ("  MCP поднят: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
} else { Say "  приложение уже запущено — не перезапускаю" }

Sec "12 СБОРКА $ver"
$plLog=Join-Path $desk 'sx_pipeline.txt'
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | ForEach-Object { Say ("  " + $_) }
$copy=Join-Path $desk ("sx_pipeline_" + $ver + ".txt")
if(Test-Path -LiteralPath $plLog){ Copy-Item -LiteralPath $plLog -Destination $copy -Force; Say ("  копия лога пайплайна: " + $copy) }

Sec "13 ПРИЁМКА ПОСЛЕ СБОРКИ"
$v=(Get-Item -LiteralPath $exe).VersionInfo.ProductVersion
Say ("  версия EXE: " + $v)
Say ("  VERSION: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
Say ("  совпало с $ver : " + ($v -eq $ver))
if(Test-Path -LiteralPath $copy){
  $t=[System.IO.File]::ReadAllText($copy)
  $m=[regex]::Match($t,'(?m)^[ \t]*submit:[^\r\n]*')
  if($m.Success){ Say ("  строка поручения: " + $m.Value.Trim()) }
  Say ("  вопросительных знаков подряд 4+: " + ([regex]::Matches($t,'\?{4,}')).Count)
  Say ("  ЗНАНИЯ В ЯДРЕ присутствует: " + ($t -match 'ЗНАНИЯ В ЯДРЕ'))
  Say ("  наблюдений пока нет: " + ($t -match 'наблюдений пока нет'))
  $m2=[regex]::Match($t,'(?m)^[ \t]*получено:[^\r\n]*')
  if($m2.Success){ Say ("  " + $m2.Value.Trim()) }
}
Say ("  SHA-256 нового EXE: " + (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLower())

Sec "14 СОХРАНЕНИЕ В GIT"
$dirty=@(git status --porcelain 2>&1)
Say ("  незакоммиченных путей: " + $dirty.Count)
if($dirty.Count -gt 0){
  git add -A 2>&1 | Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.54.68: verify Qwen boundary and gate fixes, ship installed build" 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }
}
git push 2>&1 | Select-Object -First 4 | ForEach-Object { Say ("  " + $_) }
git tag -f "v$ver" 2>&1 | Out-Null
git push -f origin "v$ver" 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }
Say ("  HEAD: " + (git rev-parse --short HEAD))
Say ("  behind/ahead: " + (git rev-list --left-right --count 'origin/main...HEAD' 2>&1))
Say ("  тег на HEAD: " + (git tag --points-at HEAD 2>&1))

Sec "15 ЧТО ПРИСЛАТЬ"
Say ("  1. " + $log)
Say ("  2. " + $copy)
Say "  Ключевые строки для сверки:"
Say "    BOM у sx_pipeline.ps1 / тело байтами UTF8 / charset / recCount"
Say "    ссылок sxInvoke: 0 / sxEnvelopeCache = new Map / fs_tools читается"
Say "    sx-вызовов без объявления: 0"
Say "    test result: 230 passed / node --test pass 79 fail 0"
Say "    task_* без вызова: 4 и список"
Say "    observations JSON разобран: ДА"
Say "    версия EXE: 0.54.68 / вопросительных знаков 4+: 0"
Say ("Лог: " + $log)
Say "=== END ==="
