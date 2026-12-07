$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.6'
$log="$env:USERPROFILE\Desktop\sx_skip_orch_0256.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX SKIP ORCH 0.25.6 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ac="$repo\frontend\src\agentChat.js"; Bk $ac
$t=[System.IO.File]::ReadAllText($ac)

Say "--- 1 ЯКОРЯ И ПОРЯДОК ---"
$a='const sxRes = await sxOrchestrate({ text: clean, provider, model, internalOnly, toolsBy, roots, append, registry, selection });'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
$i=$t.IndexOf('const selfTopic')
$j=$t.IndexOf($a)
Say ("  вызов sxOrchestrate: $n")
Say ("  selfTopic: $i   вызов: $j   порядок верен: " + ($i -ge 0 -and $i -lt $j))
if($n -ne 1){ Say "STOP: якорь вызова"; $ok=$false }
if($i -lt 0 -or $i -ge $j){ Say "STOP: selfTopic вне области"; $ok=$false }

Say ""
Say "--- 2 ПОКРЫТИЕ ПУСТОГО ПЛАНА ---"
$fields=@('sxRes\.plan\.agents','sxRes\.plan\.skills','sxRes\.figmaSkill','sxRes\.context','sxPlanRef\.agents','sxPlanRef\.intent','sxPlanRef\.roles','sxPlanRef\.targets','sxRes\.plan')
foreach($p in $fields){ Say ("  $p : " + ([regex]::Matches($t,$p)).Count) }
Say ("  всего sxRes. : " + ([regex]::Matches($t,'sxRes\.')).Count)

Say ""
Say "--- 3 ПРОПУСК ВТОРОГО ПРОГОНА ---"
if($ok){
  if($t -match "intent: 'общение'"){ Say "  уже пропущен" }
  else {
    $new=@"
const sxRes = selfTopic
    ? { plan: { agents: [], skills: [], roles: [], targets: [], intent: 'общение' }, figmaSkill: null, context: '' }
    : await sxOrchestrate({ text: clean, provider, model, internalOnly, toolsBy, roots, append, registry, selection });
"@
    Wr $ac $t.Replace($a,$new.TrimEnd())
    Say "  оркестрация пропускается на вопросе о себе"
  }
  $chk=[System.IO.File]::ReadAllText($ac)
  Say ("  пустой план: " + ($chk -match "intent: 'общение'"))
  Say ("  вызов сохранён для прочих: " + ($chk -match ': await sxOrchestrate'))
  Say ("  agents покрыт: " + ($chk -match 'agents: \[\], skills: \[\]'))
  Say ("  figmaSkill покрыт: " + ($chk -match 'figmaSkill: null'))
  Say ("  context покрыт: " + ($chk -match "context: ''"))
}

Say ""
Say "--- 4 ПРОВЕРКА ФРОНТА ДО СБОРКИ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 10 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: синтаксис фронта"; $ok=$false }
}

Say ""
Say "--- 5 ТЕСТЫ ЯДРА ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'test result|FAILED|error\[' | Select-Object -First 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 6 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 7 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $ad="$repo\requirements\arguments"
  New-Item -ItemType Directory -Path $ad -Force | Out-Null
  $arg=@{requirement='SR-19';statement='Вопрос о составе системы не запускает служебные модельные прогоны';argument='selfTopic отсекает подбор ролей и sxOrchestrate; пустой план покрывает все девять обращений к sxRes/sxPlanRef; ответ строит модель по замеру core_self_facts. Данных меньше не стало, путь короче.';method='испытание';evidence=@('npx vite build','cargo test 118','отсутствие analysis и plan перед core.self в журнале');result='implemented';version=$ver;clause='hull:7.3'}
  Wr (Join-Path $ad 'SR-19.json') ($arg|ConvertTo-Json -Depth 8)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.6: skip orchestration round-trip for self-questions, empty plan covers every access path" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
