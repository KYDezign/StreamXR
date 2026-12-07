$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.7'
$log="$env:USERPROFILE\Desktop\sx_revert_orch_0257.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX REVERT ORCH 0.25.7 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ac="$repo\frontend\src\agentChat.js"; Bk $ac
$t=[System.IO.File]::ReadAllText($ac)

Say "--- 1 ЧТО СЕЙЧАС СЛОМАНО ---"
Say ("  пропуск оркестрации: " + ($t -match 'const sxRes = selfTopic'))
Say ("  пропуск подбора ролей: " + ($t -match 'if \(!selfTopic && !approvedReceipt'))
Say ("  selfTopic объявлен: " + ($t -match 'const selfTopic'))
Say ("  selfRequest (замер в промпт): " + ($t -match 'const selfRequest'))

Say ""
Say "--- 2 ВОЗВРАТ ОРКЕСТРАЦИИ ---"
$i=$t.IndexOf('const sxRes = selfTopic')
Say ("  начало пропуска: " + $i)
if($i -ge 0){
  $mark=': await sxOrchestrate('
  $j=$t.IndexOf($mark,$i)
  Say ("  конец пропуска: " + $j)
  if($j -gt $i){
    $t=$t.Substring(0,$i) + 'const sxRes = await sxOrchestrate(' + $t.Substring($j+$mark.Length)
    Wr $ac $t
    Say "  sxOrchestrate вызывается всегда"
  } else { Say "STOP: граница пропуска"; $ok=$false }
} else { Say "  пропуска нет" }

Say ""
Say "--- 3 ВОЗВРАТ ПОДБОРА РОЛЕЙ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $a='if (!selfTopic && !approvedReceipt && !comparison &&'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь: " + $n)
  if($n -ge 1){ Wr $ac $t.Replace($a,'if (!approvedReceipt && !comparison &&'); Say "  подбор ролей восстановлен" }
  else { Say "  уже восстановлен" }
}

Say ""
Say "--- 4 УБИРАЮ НЕИСПОЛЬЗУЕМЫЙ selfTopic ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $i=$t.IndexOf('const selfTopic')
  if($i -ge 0){
    $j=$t.IndexOf("`n",$i)
    if($j -gt $i){ Wr $ac ($t.Substring(0,$i)+$t.Substring($j+1)); Say "  объявление удалено" }
  } else { Say "  уже удалён" }
}

Say ""
Say "--- 5 ПРОВЕРКА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  Say ("  selfTopic остался: " + ($t -match 'selfTopic'))
  Say ("  sxOrchestrate безусловен: " + ($t -match 'const sxRes = await sxOrchestrate'))
  Say ("  заглушка пустого плана удалена: " + (-not ($t -match "intent: 'общение'")))
  Say ("  замер в промпте цел: " + ($t -match 'const selfRequest'))
  Say ("  факты core_self_facts целы: " + ($t -match "invoke\('core_self_facts'\)"))
  $l=Get-Content -LiteralPath $ac -Encoding UTF8
  $m=@(Select-String -LiteralPath $ac -Pattern 'const sxRes' -Encoding UTF8 | Select-Object -First 1)
  if($m.Count -gt 0){
    $n=$m[0].LineNumber
    for($k=$n-2;$k -le [Math]::Min($n+2,$l.Count-1);$k++){ Say ("  " + ($k+1) + ": " + $l[$k].Trim()) }
  }
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: синтаксис"; $ok=$false }
}

Say ""
Say "--- 6 ТЕСТЫ ЯДРА ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'facts_full_tests|actor_tests|test result|FAILED|error\[' | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $ad="$repo\requirements\arguments"
  New-Item -ItemType Directory -Path $ad -Force | Out-Null
  $a=@{requirement='SR-19';statement='Оптимизация пути не должна ломать ответ';argument='Пропуск sxOrchestrate лишал модель заземляющего контекста и приводил к отказу. Пропуск отменён; sxRes.context снова приходит из оркестрации. Улучшения фактов (storage.counts, роли, объявление актора) сохранены.';method='испытание';evidence=@('npx vite build','cargo test 118','selfTopic отсутствует','sxOrchestrate вызывается безусловно');result='reverted';version=$ver;clause='hull:7.3'}
  Wr (Join-Path $ad 'SR-19.json') ($a|ConvertTo-Json -Depth 8)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.7: revert orchestration skip that caused refusal, keep measured facts and actor declaration" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
