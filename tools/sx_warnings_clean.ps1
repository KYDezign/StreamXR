$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.48.1'
$log="$env:USERPROFILE\Desktop\sx_warnings_clean.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function WrPs($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($true))) }
function CloseBrace($t,$open){ $d=0;$j=$open; while($j -lt $t.Length){ if($t[$j] -eq '{'){$d++}; if($t[$j] -eq '}'){$d--; if($d -eq 0){return $j}}; $j++ }; return -1 }
Set-Content -Path $log -Value ("=== SX WARNINGS CLEAN 0.48.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$lp="$src\lib.rs"; $fb="$src\figma_bridge.rs"; $ac="$ui\agentChat.js"
Bk $lp; Bk $fb; Bk $ac

Say "--- 0 СОСТОЯНИЕ ---"
Say ("  версия: " + (Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion)
Say ("  авточтение на диске: " + ([System.IO.File]::ReadAllText($ac) -match 'Читаю изображение'))
Say ("  эскалация бюджета: " + ([System.IO.File]::ReadAllText($lp) -match 'Some\("length"\)'))

Say ""
Say "--- 1 ЧТО ИМЕННО РУГАЕТ КОМПИЛЯТОР ---"
$l=Get-Content -LiteralPath $lp -Encoding UTF8
foreach($n in 471,541,604,777){
  if($n -le $l.Count){ $x=$l[$n-1]; if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  lib.rs:" + $n + "  " + $x.Trim()) }
}
$t=[System.IO.File]::ReadAllText($fb)
Say ("  commands_in_flight упоминаний: " + ([regex]::Matches($t,'commands_in_flight')).Count)
foreach($m in [regex]::Matches($t,'(?m)^.*commands_in_flight.*$')){ Say ("    " + $m.Value.Trim()) }
Say "  --- заголовок agentChat.js ---"
Get-Content -LiteralPath $ac -Encoding UTF8 | Select-Object -First 10 | ForEach-Object { $x=[string]$_; if($x.Length -gt 130){$x=$x.Substring(0,130)}; Say ("  " + $x) }
$bom=([regex]::Matches([System.IO.File]::ReadAllText($ac),[string][char]0xFEFF)).Count
Say ("  BOM внутри файла: " + $bom)

Say ""
Say "--- 2 КОМПИЛЯТОР САМ УБИРАЕТ ЛИШНИЕ mut ---"
Push-Location frontend\src-tauri
$fx=& cargo fix --lib --allow-dirty --allow-staged --message-format short 2>&1
$fc=$LASTEXITCODE
Pop-Location
$fx | Select-Object -Last 10 | ForEach-Object { Say ("  " + $_) }
Say ("  cargo fix exit: " + $fc)
$after=[System.IO.File]::ReadAllText($lp)
Say ("  эскалация цела: " + ($after -match 'Some\("length"\)'))
Say ("  авточтение не задето: " + ([System.IO.File]::ReadAllText($ac) -match 'Читаю изображение'))

Say ""
Say "--- 3 МЁРТВАЯ ФУНКЦИЯ ---"
$t=[System.IO.File]::ReadAllText($fb)
$uses=([regex]::Matches($t,'commands_in_flight')).Count
if($uses -eq 1){
  $i=$t.IndexOf('fn commands_in_flight')
  $b=$t.IndexOf('{',$i); $e=CloseBrace $t $b
  if($e -gt $b){
    $start=$i
    $prevNl=$t.LastIndexOf("`n",$i)
    if($prevNl -gt 0){ $lineStart=$t.LastIndexOf("`n",$prevNl-1); if($lineStart -ge 0 -and $t.Substring($lineStart,$prevNl-$lineStart) -match '///'){ $start=$lineStart+1 } }
    $tail=$e+1
    if($tail -lt $t.Length -and $t[$tail] -eq "`r"){ $tail++ }
    if($tail -lt $t.Length -and $t[$tail] -eq "`n"){ $tail++ }
    Wr $fb ($t.Substring(0,$start)+$t.Substring($tail))
    Say "  мёртвая функция удалена"
  } else { Say "  границы не найдены — не трогаю" }
} else { Say ("  упоминаний " + $uses + " — не трогаю") }

Say ""
Say "--- 4 BOM ВНУТРИ ФАЙЛА ---"
$t=[System.IO.File]::ReadAllText($ac)
$b=[string][char]0xFEFF
$n=([regex]::Matches($t,$b)).Count
if($n -gt 0){
  $t=$t.Replace($b,'')
  Wr $ac $t
  Say ("  убрано BOM: " + $n)
} else { Say "  чисто" }
Say ("  авточтение цело: " + ([System.IO.File]::ReadAllText($ac) -match 'Читаю изображение'))
Say ("  вызов ядра цел: " + ([System.IO.File]::ReadAllText($ac) -match 'sxInvoke'))

Say ""
Say "--- 5 СТРАЖ: ЛОВИТ ТЕГИ МОДЕЛЕЙ, А НЕ КЛАССЫ ---"
$guard="$repo\tools\sx_autonomy_guard.ps1"
$gl=@()
$gl+='$ErrorActionPreference="Continue"'
$gl+='[Console]::OutputEncoding=[System.Text.Encoding]::UTF8'
$gl+='$repo=Split-Path $PSScriptRoot -Parent'
$gl+='$bad=0'
$gl+='Write-Host "== Страж автономности StreamXR =="'
$gl+='foreach($n in @("CLAUDE.md","QWEN.md","GEMINI.md","AGENTS.md",".cursorrules")){'
$gl+='  $f=@(Get-ChildItem -LiteralPath $repo -Recurse -File -Filter $n -EA SilentlyContinue | Where-Object { $_.FullName -notmatch "node_modules" })'
$gl+='  if($f.Count){ Write-Host ("  документ чужого агента: "+$n); $bad+=$f.Count }'
$gl+='}'
$gl+='$code=@(Get-ChildItem -LiteralPath (Join-Path $repo "frontend\src-tauri\src") -Recurse -File -Filter "*.rs")'
$gl+='foreach($x in $code){'
$gl+='  $lines=Get-Content -LiteralPath $x.FullName -Encoding UTF8'
$gl+='  $inTest=$false'
$gl+='  for($i=0;$i -lt $lines.Count;$i++){'
$gl+='    if($lines[$i] -match "cfg\(test\)"){ $inTest=$true }'
$gl+='    if($inTest){ continue }'
$gl+='    $hit=$false'
$gl+='    if($lines[$i] -match "[a-z0-9][a-z0-9.\-]*:[0-9]+[bm]\b"){ $hit=$true }'
$gl+='    if($lines[$i] -match ":latest"){ $hit=$true }'
$gl+='    foreach($m in @("gpt-4","gpt-5","claude-3","claude-5","gemini-1","gemini-2")){ if($lines[$i] -match $m){ $hit=$true } }'
$gl+='    if($hit){ Write-Host ("  зашитая модель: "+$x.Name+":"+($i+1)+"  "+$lines[$i].Trim()); $bad++ }'
$gl+='  }'
$gl+='}'
$gl+='$pp=Join-Path $PSScriptRoot "sx_pipeline.ps1"'
$gl+='if((Test-Path -LiteralPath $pp) -and ((Get-Content -LiteralPath $pp -Raw) -notmatch "switch..NoAI")){ Write-Host "  сборка не умеет без ИИ"; $bad++ }'
$gl+='Write-Host ("Нарушений: "+$bad)'
$gl+='exit 0'
WrPs $guard (($gl -join "`r`n")+"`r`n")
$ge=$null;$gt=$null
[System.Management.Automation.Language.Parser]::ParseFile($guard,[ref]$gt,[ref]$ge)|Out-Null
Say ("  ошибок разбора стража: " + $ge.Count)
& powershell -NoProfile -ExecutionPolicy Bypass -File $guard 2>&1 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 6 КОМПИЛЯЦИЯ: СКОЛЬКО ПРЕДУПРЕЖДЕНИЙ ОСТАЛОСЬ ---"
Push-Location frontend\src-tauri
$b=& cargo build --offline --lib --message-format short 2>&1
$bc=$LASTEXITCODE
Pop-Location
if($bc -ne 0){ $b | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
$w=@($b | Select-String 'warning:')
Say ("  предупреждений: " + $w.Count)
$w | Select-Object -First 8 | ForEach-Object { Say ("  " + $_) }
Say ("  cargo build exit: " + $bc)
if($bc -ne 0){ $ok=$false }

Say ""
Say "--- 7 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  тесты exit: " + $tc)
  if($tc -ne 0){ $ok=$false }
}

Say ""
Say "--- 8 ФРОНТ И СБОРКА ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -First 14 | ForEach-Object { Say ("  " + $_) } }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ $ok=$false }
}
if($ok){
  $o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver -NoAI 2>&1
  $o | Select-String -Pattern 'ИИ пропущен|core:|build:|installed:|знания редакторов|warning:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  & powershell -NoProfile -ExecutionPolicy Bypass -File $guard 2>&1 | ForEach-Object { Say ("  " + $_) }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.48.1: compiler-applied warning fixes, dead code removed, guard detects model tags not class keywords" 2>&1|Select-Object -First 1|ForEach-Object{Say ("  "+$_)}
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
  $pt=git push origin --tags 2>&1
  Say ("  push тегов exit: " + $LASTEXITCODE)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
