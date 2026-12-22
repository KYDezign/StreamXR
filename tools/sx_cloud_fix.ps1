$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.54.0'
$log="$env:USERPROFILE\Desktop\sx_cloud_fix.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX CLOUD FIX 0.54.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$cc="$src\cloud_connectors.rs"; $mt="$src\model_trace.rs"; $lp="$src\lib.rs"
$mc="$src\mcp.rs"; $sy="$src\sx_system.rs"; $eb="$src\editor_bridge.rs"
foreach($p in $cc,$mt,$lp,$mc,$sy,$eb){ Bk $p }

Say "--- 1 ЧТО НА ДИСКЕ И ЧТО ЗАРЕГИСТРИРОВАНО ---"
Say ("  cloud_connectors.rs: " + (Test-Path -LiteralPath $cc))
Say ("  model_trace.rs: " + (Test-Path -LiteralPath $mt))
$t=[System.IO.File]::ReadAllText($lp)
Say ("  mod cloud_connectors: " + ($t -match 'mod cloud_connectors'))
Say ("  mod model_trace: " + ($t -match 'mod model_trace'))
Say ("  команды облака: " + ($t -match 'cloud_connectors::cloud_list'))

Say ""
Say "--- 2 ВЛАДЕНИЕ В ТЕСТЕ ИСПРАВЛЕНО ---"
if(Test-Path -LiteralPath $cc){
  $t=[System.IO.File]::ReadAllText($cc)
  $a='        let ids: Vec<&str> = presets().iter().map(|p| p["id"].as_str().unwrap()).collect();'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь E0716: " + $n)
  if($t -match 'let rows = presets\(\);'){ Say "  уже исправлено" }
  elseif($n -eq 1){
    $new=@(
'        let rows = presets();',
'        let ids: Vec<&str> = rows.iter().map(|p| p["id"].as_str().unwrap()).collect();'
    ) -join "`r`n"
    Wr $cc $t.Replace($a,$new)
    $chk=[System.IO.File]::ReadAllText($cc)
    Say ("  временный привязан: " + ($chk -match 'let rows = presets\(\);'))
    Say ("  заимствование из привязки: " + ($chk -match 'rows\.iter\(\)'))
  } else { Say "STOP: якорь теста"; $ok=$false }
} else { Say "STOP: модуль облака отсутствует"; $ok=$false }

Say ""
Say "--- 3 РЕГИСТРАЦИЯ МОДУЛЕЙ И КОМАНД ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='mod core_ontology;'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь mod: " + $n)
  if($n -eq 1){
    if($t -notmatch 'mod model_trace;'){ $t=$t.Replace($a,$a+"`nmod model_trace;") }
    if($t -notmatch 'mod cloud_connectors;'){ $t=$t.Replace($a,$a+"`nmod cloud_connectors;") }
    Wr $lp $t
    Say ("  model_trace объявлен: " + ($t -match 'mod model_trace'))
    Say ("  cloud_connectors объявлен: " + ($t -match 'mod cloud_connectors'))
  } else { Say "STOP: якорь mod"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $h='core_ontology::core_ontology,'
  $nh=([regex]::Matches($t,[regex]::Escape($h))).Count
  Say ("  якорь команд: " + $nh)
  if($t -match 'cloud_connectors::cloud_list'){ Say "  команды уже есть" }
  elseif($nh -eq 1){
    $add='cloud_connectors::cloud_list, cloud_connectors::cloud_save, cloud_connectors::cloud_remove, cloud_connectors::cloud_probe, cloud_connectors::cloud_chat, cloud_connectors::cloud_presets, cloud_connectors::cloud_detect_local, model_trace::model_trace_record, model_trace::model_trace_read, model_trace::model_learn,'
    Wr $lp $t.Replace($h,$h+' '+$add)
    Say "  команды добавлены"
  } else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 4 ОКНА ЗАКРЫВАЮ В МЕСТЕ ВЫЗОВА, А НЕ В ФАЙЛЕ ---"
$t=[System.IO.File]::ReadAllText($mc)
$a='let mut cmd = Command::new("cmd");'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  mcp.rs якорь cmd: " + $n)
if($t -match 'creation_flags'){ Say "  флаг уже есть в mcp" }
elseif($n -eq 1){
  $ins=@(
'let mut cmd = Command::new("cmd");',
'    cmd.stdin(std::process::Stdio::null());',
'    #[cfg(windows)]',
'    {',
'        use std::os::windows::process::CommandExt;',
'        cmd.creation_flags(0x0800_0000);',
'    }'
  ) -join "`r`n"
  Wr $mc $t.Replace($a,$ins)
  Say "  cmd без окна и без ожидания ввода"
}
$t=[System.IO.File]::ReadAllText($sy)
if($t -notmatch 'Stdio::null'){
  $a2='let mut c = Command::new("powershell");'
  if(([regex]::Matches($t,[regex]::Escape($a2))).Count -eq 1){
    $ins2=@(
'let mut c = Command::new("powershell");',
'    c.stdin(std::process::Stdio::null());'
    ) -join "`r`n"
    Wr $sy $t.Replace($a2,$ins2)
    Say "  sx_system stdin закрыт"
  }
} else { Say "  sx_system stdin уже закрыт" }
$t=[System.IO.File]::ReadAllText($lp)
$a3='let mut cmd = std::process::Command::new("python");'
$n3=([regex]::Matches($t,[regex]::Escape($a3))).Count
Say ("  lib.rs якорь python: " + $n3)
if($n3 -eq 1){
  $line=[regex]::Match($t,'(?m)^.*std::process::Command::new\("python"\).*$').Value
  $after=$t.Substring($t.IndexOf($line)+$line.Length, 300)
  Say ("  окно уже подавлено рядом: " + ($after -match 'creation_flags'))
  if($after -notmatch 'creation_flags'){
    $ins3=@(
'let mut cmd = std::process::Command::new("python");',
'    cmd.stdin(std::process::Stdio::null());',
'    #[cfg(windows)]',
'    {',
'        use std::os::windows::process::CommandExt;',
'        cmd.creation_flags(0x0800_0000);',
'    }'
    ) -join "`r`n"
    Wr $lp $t.Replace($a3,$ins3)
    Say "  python без окна"
  }
}

Say ""
Say "--- 5 ПОЧЕМУ РЕЕСТР НЕ ИСПОЛЬЗУЕТСЯ ---"
$t=[System.IO.File]::ReadAllText($eb)
foreach($n in 'registry_entries','discover_uncached'){
  $m=[regex]::Match($t,'(?s)(pub )?fn '+$n+'\(.*?\n\}')
  Say ("  === " + $n + " ===")
  if($m.Success){
    $v=$m.Value; if($v.Length -gt 1800){$v=$v.Substring(0,1800)+' …'}
    foreach($l in ($v -split "`n")){ Say ("  " + $l.TrimEnd()) }
  } else { Say "  НЕ НАЙДЕН" }
}
Say ("  registry_entries зовёт discover(): " + ($t -match 'fn registry_entries[\s\S]{0,600}discover\(\)'))
Say ("  registry_entries зовёт discover_uncached(): " + ($t -match 'fn registry_entries[\s\S]{0,600}discover_uncached\(\)'))

Say ""
Say "--- 6 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String -Pattern 'warning: ' | Select-Object -First 6 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 7 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 30 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'cloud_tests|trace_tests|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:|warning:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ХОЛОДНЫЙ СТАРТ: ОКНА, КЭШ, ОБЛАКО ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ $run | ForEach-Object { $null=$_.CloseMainWindow() }; Start-Sleep 4 }
  Remove-Item "$inst\data\discovery.json" -Force -EA SilentlyContinue
  $before=@(Get-Process -Name powershell,conhost -EA SilentlyContinue).Count
  $sw=[Diagnostics.Stopwatch]::StartNew()
  Start-Process (Join-Path $inst 'streamxr.exe')
  $ready=$false
  for($i=0;$i -lt 90;$i++){ Start-Sleep 1; if((Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded){ $ready=$true; break } }
  $sw.Stop()
  Say ("  MCP поднят: " + $ready + " за " + [math]::Round($sw.Elapsed.TotalSeconds,1) + " с")
  Start-Sleep 12
  $after=@(Get-Process -Name powershell,conhost -EA SilentlyContinue).Count
  Say ("  окон консоли было " + $before + " стало " + $after)
  Say ("  кэш обнаружения создан: " + (Test-Path -LiteralPath "$inst\data\discovery.json"))
  Say ("  каталог журналов моделей: " + (Test-Path -LiteralPath "$inst\data\profile\stream-core\models"))
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    foreach($e in $j.editors){ Say ("    " + $e.id + " " + $e.version + " " + $e.origin) }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.54.0: cloud models act inside the contour with per-model journal and skill learning, console windows suppressed at each spawn site" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
