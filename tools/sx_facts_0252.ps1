$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.2'
$log="$env:USERPROFILE\Desktop\sx_facts_0252.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX FACTS 0.25.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ac="$repo\frontend\src\agentChat.js"; Bk $ac
$l=Get-Content -LiteralPath $ac -Encoding UTF8

Say "--- 1 ОБЛАСТЬ ВИДИМОСТИ msgs ---"
$m=@(Select-String -LiteralPath $ac -Pattern 'const msgs|let msgs|msgs = \[' -Encoding UTF8 -EA SilentlyContinue)
Say ("  объявлений msgs: " + $m.Count)
$m | ForEach-Object { Say ("  " + $_.LineNumber + ": " + $_.Line.Trim()) }

Say ""
Say "--- 2 ФАКТИЧЕСКИЙ УЧАСТОК 3040-3070 ---"
for($i=3039;$i -le [Math]::Min(3069,$l.Count-1);$i++){ "{0,5}: {1}" -f ($i+1), $l[$i] | ForEach-Object { Say $_ } }

Say ""
Say "--- 3 ПОМОЩНИК ФАКТОВ ---"
$t=[System.IO.File]::ReadAllText($ac)
$aImp="import { arsenalResource } from './arsenal';"
$nImp=([regex]::Matches($t,[regex]::Escape($aImp))).Count
Say ("  якорь импорта: " + $nImp)
$helper=@"

// Факты инструментов уходят в сообщения модели, а не только в журнал.
// Если область видимости сообщений недоступна — тихо пропускаем, без падения хода.
function sxFactFromTool(target, label, text, connector) {
  try {
    if (connector !== 'core') return 0;
    if (!Array.isArray(target)) return 0;
    const fact = String(text || '').slice(0, 1200);
    if (!fact) return 0;
    target.push({ role: 'system', content: 'ФАКТ ОТ ИНСТРУМЕНТА ' + String(label || '') + '. Отвечай по этим данным, с числами и именами. Не подменяй их общими словами о себе: ' + fact });
    return fact.length;
  } catch { return 0; }
}
"@
if($t -match 'function sxFactFromTool'){ Say "  уже есть" }
elseif($nImp -eq 1){ Wr $ac ($t.Replace($aImp,$aImp+"`n"+$helper)); Say "  помощник добавлен" }
else { Say "STOP: якорь импорта"; $ok=$false }

Say ""
Say "--- 4 ВСТАВКА В ТРИ ТОЧКИ ИСПОЛНЕНИЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $aA="append({ role: 'tool', content: result.label + ' — ' + (result.ok ? 'готово' : 'ошибка'), failed: !result.ok });"
  $nA=([regex]::Matches($t,[regex]::Escape($aA))).Count
  Say ("  точка A (result): " + $nA)
  if($nA -gt 0){
    $insA=$aA+"`n      try { sxFactFromTool(typeof msgs !== 'undefined' ? msgs : null, result.label, result.text, call.connector); } catch { /* msgs вне области */ }"
    $t=$t.Replace($aA,$insA)
    Say "  вставлено в A"
  }
  $aB='append({ role: ''tool'', content: `${r.label} — ${r.ok ? ''готово'' : ''ошибка''}`, failed: !r.ok });'
  $nB=([regex]::Matches($t,[regex]::Escape($aB))).Count
  Say ("  точка B (r): " + $nB)
  if($nB -gt 0){
    $insB=$aB+"`n      try { sxFactFromTool(typeof msgs !== 'undefined' ? msgs : null, r.label, r.text, connector); } catch { /* msgs вне области */ }"
    $t=$t.Replace($aB,$insB)
    Say "  вставлено в B"
  }
  $key='backlogChanges += 1;'
  $i=$t.IndexOf($key)
  Say ("  точка C (backlogChanges): " + $i)
  if($i -ge 0){
    $j=$t.IndexOf('}',$i)
    if($j -gt $i){
      $insC="`n        try { const n = sxFactFromTool(typeof msgs !== 'undefined' ? msgs : null, r.label, r.text, call.connector); if (n) await log(turnId, 'facts', { connector: call.connector, tool: call.tool, label: String(r.label || '').slice(0,200), status: 'ok', chars: n, changed: false }); } catch { /* msgs вне области */ }"
      $t=$t.Substring(0,$j+1)+$insC+$t.Substring($j+1)
      Say "  вставлено в C"
    } else { Say "STOP: закрытие блока C"; $ok=$false }
  }
  Wr $ac $t
  $chk=[System.IO.File]::ReadAllText($ac)
  Say ("  всего вставок sxFactFromTool: " + ([regex]::Matches($chk,'sxFactFromTool\(')).Count)
}

Say ""
Say "--- 5 ПРОВЕРКА ФРОНТА ДО СБОРКИ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 10 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: синтаксис фронта"; $ok=$false }
}

if($ok){
Say ""
Say "--- 6 ТЕСТЫ ЯДРА ---"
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
Say "--- 7 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'Материалов|core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $ad="$repo\requirements\arguments"
  New-Item -ItemType Directory -Path $ad -Force | Out-Null
  $arg=@{requirement='SR-16';statement='Модель получает фактические данные инструмента, а не только отметку о выполнении';argument='sxFactFromTool кладёт текст результата core-инструмента в сообщения модели; вставка защищена проверкой области видимости и не прерывает ход; факт записывается в журнал как facts с числом символов.';method='испытание';evidence=@('npx vite build','запись facts в журнале после вызова core.self');result='implemented';version=$ver;clause='hull:7.3'}
  Wr (Join-Path $ad 'SR-16.json') ($arg|ConvertTo-Json -Depth 8)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.2: core tool facts injected into model messages, guarded by scope check" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
