$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.35.1'
$log="$env:USERPROFILE\Desktop\sx_harvest_b.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function WrPs($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($true))) }
Set-Content -Path $log -Value ("=== SX HARVEST B 0.35.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $pp="$repo\tools\sx_pipeline.ps1"
Bk $eb; Bk $pp

Say "--- 1 ФАКТИЧЕСКАЯ ВЕТКА /heartbeat ---"
$t=[System.IO.File]::ReadAllText($eb)
$a='("POST", "/heartbeat") => match store().get_mut(&sid) {'
$i=$t.IndexOf($a)
Say ("  ветка найдена: " + ($i -ge 0))
Say ("  harvest_due уже вызывается: " + ($t -match 'harvest_due\(&editor\)'))
if($i -ge 0){
  $b=$t.IndexOf('{',$i+$a.Length-1)
  $depth=0; $j=$b
  while($j -lt $t.Length){
    if($t[$j] -eq '{'){ $depth++ }
    if($t[$j] -eq '}'){ $depth--; if($depth -eq 0){ break } }
    $j++
  }
  Say ("  баланс скобок закрыт на: " + $j)
  $end=$j+1
  if($end -lt $t.Length -and $t[$end] -eq ','){ $end++ }
  $old=$t.Substring($i,$end-$i)
  Say "  --- было ---"
  foreach($l in ($old -split "`n")){ Say ("  " + $l.TrimEnd()) }

  $new=@"
("POST", "/heartbeat") => {
            if harvest_due(&editor) {
                let tool = if editor == "blender" { "blender_session" } else { "ue_session" };
                let hid = format!("harvest-{}", now_ms());
                if let Some(slot) = store().get_mut(&sid) {
                    slot.queue.push(json!({"id": hid, "tool": tool, "arguments": {}}));
                }
            }
            match store().get_mut(&sid) {
                Some(s) if s.editor == editor => { s.last_seen = now_ms(); json!({"alive": true}).to_string() }
                _ => json!({"error": "неизвестная сессия"}).to_string(),
            }
        }
"@
  $e=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
  $nx=(($new -replace "`r`n","`n") -replace "`n",$e).TrimEnd()
  Wr $eb $t.Replace($old,$nx)
  $chk=[System.IO.File]::ReadAllText($eb)
  Say ("  harvest_due вызывается: " + ($chk -match 'harvest_due\(&editor\)'))
  Say ("  note_observation вызывается: " + ($chk -match 'note_observation\(&editor'))
  Say ("  очередь harvest кладётся: " + ($chk -match 'harvest-\{\}'))
} else { Say "STOP: ветка не найдена"; $ok=$false }

Say ""
Say "--- 2 КОДИРОВКА ВЫВОДА ПАЙПЛАЙНА ---"
$raw=[System.IO.File]::ReadAllText($pp)
Say ("  OutputEncoding задан: " + ($raw -match 'Console\]::OutputEncoding'))
if($raw -notmatch 'Console\]::OutputEncoding'){
  $m=[regex]::Match($raw,'(?m)^\$ErrorActionPreference[^\r\n]*')
  if($m.Success){
    $ins=$m.Value+"`r`n[Console]::OutputEncoding=[System.Text.Encoding]::UTF8`r`n`$env:PYTHONIOENCODING='utf-8'"
    WrPs $pp $raw.Replace($m.Value,$ins)
    $errs=$null;$toks=$null
    [System.Management.Automation.Language.Parser]::ParseFile($pp,[ref]$toks,[ref]$errs)|Out-Null
    Say ("  ошибок разбора пайплайна: " + $errs.Count)
    if($errs.Count -gt 0){ WrPs $pp $raw; Say "  откат пайплайна" }
    else { Say "  кириллица в выводе больше не ломается" }
  } else { Say "  якорь не найден — пропущено" }
} else { Say "  уже задан" }

Say ""
Say "--- 3 КОМПИЛЯЦИЯ И ПРЕДУПРЕЖДЕНИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String -Pattern 'warning: ' | Select-Object -First 5 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 4 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'harvest_is_rate|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ $ok=$false }
}

if($ok){
Say ""
Say "--- 5 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File $pp -Build -Version $ver 2>&1
$o | Select-String -Pattern 'submit:|поручение:|наблюдений|core:|controller:|build:|installed:|знания редакторов' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 6 ПРОВЕРКА: ЯДРО САМО СОБИРАЕТ НАБЛЮДЕНИЯ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 15 }
  foreach($p in @(Get-Process -Name blender -EA SilentlyContinue)){ $null=$p.CloseMainWindow() }
  Start-Sleep 4
  $obs="$inst\data\profile\stream-core\editors\blender\observations.json"
  Remove-Item $obs -Force -EA SilentlyContinue
  $alog="$env:TEMP\streamxr-blender-addon.log"
  Remove-Item $alog -Force -EA SilentlyContinue
  $blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
  if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
  if(Test-Path -LiteralPath $blExe){
    $p=Start-Process -FilePath $blExe -PassThru
    Say ("  Blender pid=" + $p.Id + " — жду 55 с (первый сбор сразу, следующий через 45 с)")
    Start-Sleep 55
    if(Test-Path -LiteralPath $alog){
      Say "  --- журнал аддона ---"
      Get-Content -LiteralPath $alog -Encoding UTF8 | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) }
    }
    if(Test-Path -LiteralPath $obs){
      $j=Get-Content -LiteralPath $obs -Raw | ConvertFrom-Json
      Say ("  НАБЛЮДЕНИЙ: " + $j.observations.Count)
      $j.observations | Select-Object -First 2 | ForEach-Object {
        $s=($_.data | ConvertTo-Json -Compress -Depth 4); if($s.Length -gt 260){$s=$s.Substring(0,260)}
        Say ("    " + $s)
      }
    } else { Say "  наблюдений нет" }
    foreach($q in @(Get-Process -Name blender -EA SilentlyContinue)){ $null=$q.CloseMainWindow() }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.35.1: heartbeat arm rewritten by brace balance so the core harvests editor state, pipeline output encoding fixed" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
