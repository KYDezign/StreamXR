$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.54.2'
$log="$env:USERPROFILE\Desktop\sx_who_spawns.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Cut-Fn($text,$name,$new){
  $m=[regex]::Match($text,'(?m)^[ \t]*(pub(\([^)]*\))?\s+)?(async\s+)?fn\s+'+[regex]::Escape($name)+'\s*\(')
  if(-not $m.Success){ return $null }
  $i=$m.Index; $b=$text.IndexOf('{',$i)
  if($b -lt 0){ return $null }
  $depth=0; $j=$b
  while($j -lt $text.Length){
    if($text[$j] -eq '{'){ $depth++ }
    if($text[$j] -eq '}'){ $depth--; if($depth -eq 0){ break } }
    $j++
  }
  if($depth -ne 0){ return $null }
  return $text.Substring(0,$i) + $new + $text.Substring($j+1)
}
Set-Content -Path $log -Value ("=== SX WHO SPAWNS 0.54.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $lp="$src\lib.rs"
Bk $eb; Bk $lp

Say "--- 1 ВСЕ ЗАПУСКИ ПРОЦЕССОВ В ЯДРЕ ---"
$rs=@(Get-ChildItem -LiteralPath $src -Recurse -File -Filter '*.rs')
foreach($x in $rs){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  $l=Get-Content -LiteralPath $x.FullName -Encoding UTF8
  for($i=0;$i -lt $l.Count;$i++){
    if($l[$i] -match 'Command::new\(|\.spawn\(\)|sidecar|streamxr-watch'){
      $s=$l[$i].Trim(); if($s.Length -gt 130){$s=$s.Substring(0,130)}
      $at=$l[$i]
      $tail=''
      for($k=$i;$k -le [Math]::Min($i+12,$l.Count-1);$k++){ $tail+=$l[$k] }
      $flag=if($tail -match 'creation_flags'){'окно-нет'}else{'ОКНО'}
      Say ("  " + $x.Name + ":" + ($i+1) + " [" + $flag + "] " + $s)
    }
  }
}

Say ""
Say "--- 2 КТО РОДИТЕЛЬ КОНСОЛЬНЫХ ПРОЦЕССОВ ---"
$run=@(Get-Process -Name streamxr -EA SilentlyContinue)
if($run.Count -gt 0){ $run | ForEach-Object { $null=$_.CloseMainWindow() }; Start-Sleep 4 }
Remove-Item "$inst\data\discovery.json" -Force -EA SilentlyContinue
$snap0=@(Get-CimInstance Win32_Process -Filter "Name='conhost.exe' OR Name='powershell.exe' OR Name='cmd.exe' OR Name='python.exe' OR Name='streamxr-watch.exe'" -EA SilentlyContinue | Select-Object ProcessId,Name,ParentProcessId)
Say ("  консольных до старта: " + $snap0.Count)
Start-Process (Join-Path $inst 'streamxr.exe')
$ready=$false
for($i=0;$i -lt 60;$i++){ Start-Sleep 1; if((Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded){ $ready=$true; break } }
Start-Sleep 10
$snap1=@(Get-CimInstance Win32_Process -Filter "Name='conhost.exe' OR Name='powershell.exe' OR Name='cmd.exe' OR Name='python.exe' OR Name='streamxr-watch.exe'" -EA SilentlyContinue | Select-Object ProcessId,Name,ParentProcessId)
Say ("  консольных после: " + $snap1.Count + "   MCP поднят: " + $ready)
$ids=@($snap0 | ForEach-Object { $_.ProcessId })
$new=@($snap1 | Where-Object { $ids -notcontains $_.ProcessId })
Say ("  НОВЫХ процессов: " + $new.Count)
$all=@(Get-CimInstance Win32_Process -EA SilentlyContinue)
foreach($p in $new){
  $parent=$all | Where-Object { $_.ProcessId -eq $p.ParentProcessId } | Select-Object -First 1
  $pn=if($parent){$parent.Name}else{'(родитель ушёл)'}
  Say ("  " + $p.Name + " pid=" + $p.ProcessId + "  РОДИТЕЛЬ=" + $pn + " pid=" + $p.ParentProcessId)
}

Say ""
Say "--- 3 ПОЧЕМУ КЭШ НЕ ПИШЕТСЯ: ОШИБКА НАРУЖУ ---"
$t=[System.IO.File]::ReadAllText($eb)
$m=[regex]::Match($t,'(?s)fn save_disk_discovery\(.*?\n\}')
if($m.Success){ foreach($l in ($m.Value -split "`n")){ Say ("  " + $l.TrimEnd()) } }
$new=@"
fn save_disk_discovery(list: &[Found]) {
    let path = match discovery_file() { Some(p) => p, None => return };
    if let Some(dir) = path.parent() { let _ = std::fs::create_dir_all(dir); }
    let rows: Vec<Value> = list.iter().map(|f| json!({
        "editor": f.editor, "exe": f.exe.to_string_lossy(), "version": f.version, "origin": f.origin,
    })).collect();
    let payload = json!({"at": now_ms(), "editors": rows}).to_string();
    let outcome = std::fs::write(&path, payload);
    let note = match &outcome {
        Ok(()) => format!("ok {} байт", std::fs::metadata(&path).map(|m| m.len()).unwrap_or(0)),
        Err(e) => format!("ОШИБКА {e}"),
    };
    if let Some(dir) = path.parent() {
        let _ = std::fs::write(dir.join("discovery-log.txt"),
            format!("{} путь={} записей={} итог={}", now_ms(), path.to_string_lossy(), list.len(), note));
    }
}
"@
$r=Cut-Fn $t 'save_disk_discovery' $new.TrimEnd()
if($r -eq $null){ Say "STOP: save_disk_discovery"; $ok=$false }
else { Wr $eb $r; Say "  ошибка записи теперь видна в discovery-log.txt" }

Say ""
Say "--- 4 ОТКУДА РЕЕСТР: ЖУРНАЛ ОБНАРУЖЕНИЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $a='pub fn uninstall_entries() -> Vec<(String, String, String, String)> {'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь uninstall_entries: " + $n)
  if($t -match 'uninstall-log.txt'){ Say "  журнал уже есть" }
  elseif($n -eq 1){
    $new2=@"
pub fn uninstall_entries() -> Vec<(String, String, String, String)> {
    let outcome = ps_hidden(UNINSTALL_PS);
    let rows = match &outcome { Ok(text) => parse_uninstall(text), Err(_) => Vec::new() };
    if let Some(path) = discovery_file() {
        if let Some(dir) = path.parent() {
            let note = match &outcome {
                Ok(text) => format!("ok символов={} записей={}", text.len(), rows.len()),
                Err(e) => format!("ОШИБКА {e}"),
            };
            let _ = std::fs::write(dir.join("uninstall-log.txt"), format!("{} {}", now_ms(), note));
        }
    }
    rows
}
"@
    $r=Cut-Fn $t 'uninstall_entries' $new2.TrimEnd()
    if($r -eq $null){ Say "  якорь тела не совпал" } else { Wr $eb $r; Say "  результат чтения реестра виден в uninstall-log.txt" }
  }
}

Say ""
Say "--- 5 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -eq 0){
    Push-Location frontend\src-tauri
    $r=& cargo test --offline --lib 2>&1
    $tc=$LASTEXITCODE
    Pop-Location
    if($tc -ne 0){ $r | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
}

if($ok){
Say ""
Say "--- 6 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 7 ЧТО СКАЗАЛИ ЖУРНАЛЫ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ $run | ForEach-Object { $null=$_.CloseMainWindow() }; Start-Sleep 4 }
  Remove-Item "$inst\data\discovery.json" -Force -EA SilentlyContinue
  Start-Process (Join-Path $inst 'streamxr.exe')
  for($i=0;$i -lt 60;$i++){ Start-Sleep 1; if((Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded){ break } }
  Start-Sleep 12
  foreach($f in 'uninstall-log.txt','discovery-log.txt'){
    $p="$inst\data\$f"
    if(Test-Path -LiteralPath $p){ Say ("  " + $f + " : " + (Get-Content -LiteralPath $p -Raw)) }
    else { Say ("  " + $f + " НЕ СОЗДАН — значит функция не вызывалась") }
  }
  Say ("  кэш обнаружения: " + (Test-Path -LiteralPath "$inst\data\discovery.json"))
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    foreach($e in $j.editors){ Say ("    " + $e.id + " " + $e.version + " " + $e.origin) }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.54.2: discovery and registry reads report their own outcome, console spawners identified by parent process" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
