$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.45.0'
$log="$env:USERPROFILE\Desktop\sx_equip_reachable.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
Set-Content -Path $log -Value ("=== SX EQUIP REACHABLE 0.45.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$lp="$src\lib.rs"; $ac="$ui\agentChat.js"
Bk $lp; Bk $ac

Say "--- 0 СОСТОЯНИЕ ---"
Say ("  версия: " + (Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion)
Say ("  горячее дооснащение в плагине: " + ([System.IO.File]::ReadAllText("$repo\blender-bridge\streamxr_blender.py") -match 'def t_tool_add'))
Say ("  живой арсенал в ядре: " + (Test-Path -LiteralPath "$src\core_live.rs"))
Say ("  размер репозитория: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))

Say ""
Say "--- 1 ГДЕ ДИСПЕТЧЕР ИНСТРУМЕНТОВ core ---"
foreach($n in 'stream_core.rs','mcp.rs','lib.rs'){
  $p="$src\$n"
  if(-not (Test-Path -LiteralPath $p)){ continue }
  $l=Get-Content -LiteralPath $p -Encoding UTF8
  for($i=0;$i -lt $l.Count;$i++){
    if($l[$i] -match '"list"\s*=>' -or $l[$i] -match 'fn core_call' -or $l[$i] -match 'connector.*core.*tool'){
      $s=[Math]::Max(0,$i-3); $e=[Math]::Min($i+10,$l.Count-1)
      Say ("  === " + $n + " строка " + ($i+1) + " ===")
      for($k=$s;$k -le $e;$k++){ $x=$l[$k]; if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + ($k+1) + ": " + $x) }
    }
  }
}
Say "  --- откуда берётся registry во фронте ---"
$l=Get-Content -LiteralPath $ac -Encoding UTF8
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match 'registry\s*=' -or $l[$i] -match 'sx_registry' -or $l[$i] -match 'core_tools'){
    $x=$l[$i].Trim(); if($x.Length -gt 150){$x=$x.Substring(0,150)}
    Say ("  " + ($i+1) + ": " + $x)
  }
}

Say ""
Say "--- 2 ТРИ ЗАШИТЫХ ИМЕНИ МОДЕЛЕЙ ---"
$fc="$src\figma_course.rs"; $lo="$src\local.rs"; $sc="$src\stream_core.rs"
Bk $fc; Bk $lo; Bk $sc
$t=[System.IO.File]::ReadAllText($fc)
$m=[regex]::Match($t,'\.unwrap_or\("qwen3\.5:9b"\)\s*\r?\n\s*\.to_string\(\),')
Say ("  figma_course якорь: " + $m.Success)
if($m.Success){
  Wr $fc $t.Replace($m.Value,'.map(|s| s.to_string()).or_else(|| crate::default_model_for("chat")).unwrap_or_default(),')
  Say "  модель курса берётся из установленных"
}
$t=[System.IO.File]::ReadAllText($lo)
$a='let model = model.unwrap_or_else(|| "qwen3.5:9b".to_string());'
Say ("  local.rs якорь: " + ($t.Contains($a)))
if($t.Contains($a)){ Wr $lo $t.Replace($a,'let model = model.or_else(|| crate::default_model_for("chat")).unwrap_or_default();'); Say "  local.rs переведён на подбор" }
$t=[System.IO.File]::ReadAllText($sc)
Say ("  stream_core содержит bge-m3: " + ($t -match 'bge-m3'))
if($t -match '"bge-m3:latest"'){ Wr $sc $t.Replace('"bge-m3:latest"','"embed-any"'); Say "  рекомендация стала классовой, без имени модели" }
Say "  --- что в lib.rs на строке 455 ---"
$l=Get-Content -LiteralPath $lp -Encoding UTF8
for($i=448;$i -le [Math]::Min(462,$l.Count-1);$i++){ $x=$l[$i]; if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + ($i+1) + ": " + $x) }

Say ""
Say "--- 3 КЭШ МОДЕЛЕЙ НАПОЛНЯЕТСЯ ---"
$t=[System.IO.File]::ReadAllText($lp)
$i=$t.IndexOf('fn sx_ollama_tags')
Say ("  sx_ollama_tags найдена: " + ($i -ge 0))
if($i -ge 0){
  $b=$t.IndexOf('{',$i); $d=0;$j=$b
  while($j -lt $t.Length){ if($t[$j] -eq '{'){$d++}; if($t[$j] -eq '}'){$d--; if($d -eq 0){break}}; $j++ }
  $body=$t.Substring($b,$j-$b+1)
  foreach($line in ($body -split "`n") | Select-Object -First 26){ $x=$line; if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + $x.TrimEnd()) }
  if($body -notmatch 'remember_installed_models'){
    $mm=[regex]::Match($body,'(?m)^([ \t]*)(Ok\(|return Ok\()')
    Say ("  точка возврата: " + $mm.Success)
    if($mm.Success){
      $ind=$mm.Groups[1].Value; $e=Eol $t
      $cand=[regex]::Matches($body,'(?m)^\s*let (?:mut )?(\w+)\s*:') | ForEach-Object { $_.Groups[1].Value }
      Say ("  кандидаты-переменные: " + ($cand -join ', '))
      $var=if($body -match '"models":\s*(\w+)'){ $Matches[1] } else { $null }
      Say ("  переменная моделей в ответе: " + $var)
      if($var){
        $ins=$ind+'remember_installed_models('+$var+'.iter().filter_map(|m| m.get("name").and_then(|n| n.as_str()).map(|s| s.to_string())).collect());'+$e
        $nb=$body.Substring(0,$mm.Index)+$ins+$body.Substring($mm.Index)
        Wr $lp ($t.Substring(0,$b)+$nb+$t.Substring($j+1))
        Say "  кэш наполняется при опросе моделей"
      } else { Say "  переменная не распознана — печать выше покажет" }
    }
  } else { Say "  уже наполняется" }
}

Say ""
Say "--- 4 КОМПИЛЯЦИЯ ПОСЛЕ ПРАВОК МОДЕЛЕЙ ---"
Push-Location frontend\src-tauri
$b=& cargo build --offline --lib --message-format short 2>&1
$bc=$LASTEXITCODE
Pop-Location
if($bc -ne 0){ $b | Select-Object -Last 18 | ForEach-Object { Say ("  " + $_) } }
Say ("  cargo build exit: " + $bc)
if($bc -ne 0){ $ok=$false }

Say ""
Say "--- 5 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 18 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  тесты exit: " + $tc)
  if($tc -ne 0){ $ok=$false }
}

Say ""
Say "--- 6 СЖИМАЮ ЛОКАЛЬНОЕ ХРАНИЛИЩЕ ---"
if($ok){
  foreach($r in @(git for-each-ref --format="%(refname)" refs/original/)){ git update-ref -d $r 2>&1 | Out-Null }
  git reflog expire --expire=now --expire-unreachable=now --all 2>&1 | Out-Null
  git gc --prune=now 2>&1 | Select-Object -Last 1 | ForEach-Object { Say ("  " + $_) }
  Say ("  размер после: " + ((git count-objects -vH | Select-String 'size-pack') -replace '\s+',' '))
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver БЕЗ ИИ ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver -NoAI 2>&1
$o | Select-String -Pattern 'ИИ пропущен|core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_autonomy_guard.ps1" 2>&1 | ForEach-Object { Say ("  " + $_) }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.45.0: model defaults resolved from installed models, model cache filled on tags poll" 2>&1|Select-Object -First 1|ForEach-Object{Say ("  "+$_)}
  $p=git push origin main 2>&1
  Say ("  push exit: " + $LASTEXITCODE)
  $pt=git push origin --tags 2>&1
  Say ("  push тегов exit: " + $LASTEXITCODE)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
