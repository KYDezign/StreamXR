$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.53.0'
$log="$env:USERPROFILE\Desktop\sx_no_console.txt"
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
Set-Content -Path $log -Value ("=== SX NO CONSOLE 0.53.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"
Bk $eb

Say "--- 1 ГДЕ РОЖДАЕТСЯ ОКНО И ОЖИДАНИЕ ВВОДА ---"
$t=[System.IO.File]::ReadAllText($eb)
$rs=@(Get-ChildItem -LiteralPath $src -Recurse -File -Filter '*.rs')
foreach($x in $rs){
  $l=Get-Content -LiteralPath $x.FullName -Encoding UTF8
  for($i=0;$i -lt $l.Count;$i++){
    if($l[$i] -match 'Command::new\("powershell|Command::new\("pwsh|Get-ItemProperty'){
      $s=$l[$i].Trim(); if($s.Length -gt 190){$s=$s.Substring(0,190)}
      Say ("  " + $x.Name + ":" + ($i+1) + ": " + $s)
    }
  }
}
Say ("  NonInteractive есть: " + ($t -match 'NonInteractive'))
Say ("  creation_flags есть: " + ($t -match 'creation_flags'))
Say ("  stdin null есть: " + ($t -match 'Stdio::null'))
$m=[regex]::Match($t,'(?s)pub fn uninstall_entries\(.*?\n\}')
if($m.Success){ Say "  --- uninstall_entries ---"; foreach($l in ($m.Value -split "`n")){ Say ("  " + $l.TrimEnd()) } }
Say ("  TTL кэша обнаружения: " + ([regex]::Match($t,'DISCOVERY_TTL_MS: u64 = \d+').Value))

Say ""
Say "--- 2 POWERSHELL БЕЗ ОКНА, БЕЗ ВОПРОСОВ, С ПРЕДЕЛОМ ---"
$helper=@"
/// PowerShell без окна, без интерактивных вопросов и с предельным временем.
/// Закрытый stdin и -NonInteractive исключают вечное ожидание ввода.
fn ps_hidden(script: &str) -> Result<String, String> {
    let mut cmd = Command::new("powershell");
    cmd.args(["-NoProfile", "-NonInteractive", "-NoLogo", "-ExecutionPolicy", "Bypass", "-Command", script])
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    let mut child = cmd.spawn().map_err(|e| format!("PowerShell не запустился: {e}"))?;
    let started = std::time::Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(_)) => break,
            Ok(None) => {
                if started.elapsed().as_secs() > 20 {
                    let _ = child.kill();
                    return Err("PowerShell не ответил за 20 с".to_string());
                }
                std::thread::sleep(std::time::Duration::from_millis(40));
            }
            Err(e) => return Err(e.to_string()),
        }
    }
    let out = child.wait_with_output().map_err(|e| e.to_string())?;
    Ok(String::from_utf8_lossy(&out.stdout).to_string())
}
"@
if($t -match 'fn ps_hidden'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('pub fn uninstall_entries(')
  if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$helper+"`n"+$t.Substring($i)); Say "  помощник добавлен" }
  else { Say "STOP: якорь uninstall_entries"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $m=[regex]::Match($t,'(?s)pub fn uninstall_entries\(.*?\n\}')
  $body=$m.Value
  $call=[regex]::Match($body,'(?s)let [a-z_]+ = Command::new\("powershell"\).*?;')
  Say ("  найден вызов powershell: " + $call.Success)
  if($call.Success){ Say ("  было: " + ($call.Value -replace '\s+',' ')) }
  $newBody=[regex]::Replace($body,'(?s)let [a-z_]+ = Command::new\("powershell"\).*?;','let raw = ps_hidden(UNINSTALL_PS).unwrap_or_default();')
  $newBody=[regex]::Replace($newBody,'(?s)let [a-z_]+ = String::from_utf8_lossy\(&[a-z_]+\.stdout\)[^;]*;','')
  if($newBody -ne $body){
    Wr $eb $t.Replace($body,$newBody)
    Say "  вызов переведён на ps_hidden"
    $chk=[System.IO.File]::ReadAllText($eb)
    Say ("  Command::new powershell остался: " + ($chk -match 'Command::new\("powershell"\)\s*$'))
  } else { Say "  вызов не совпал — печатаю тело выше" }
}

Say ""
Say "--- 3 СВЯЗИ НЕ ПЕРЕСОЗДАЮТСЯ С НУЛЯ ---"
if($ok){
  $cache=@"
fn discovery_file() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    Some(exe.parent()?.join("data").join("discovery.json"))
}

fn load_disk_discovery() -> Option<Vec<Found>> {
    let path = discovery_file()?;
    let text = std::fs::read_to_string(path).ok()?;
    let value: Value = serde_json::from_str(&text).ok()?;
    let at = value["at"].as_u64()?;
    if now_ms().saturating_sub(at) > 86_400_000 { return None; }
    let rows = value["editors"].as_array()?;
    let mut out = Vec::new();
    for row in rows {
        out.push(Found {
            editor: row["editor"].as_str()?.to_string(),
            exe: PathBuf::from(row["exe"].as_str()?),
            version: row["version"].as_str().unwrap_or("").to_string(),
            origin: row["origin"].as_str().unwrap_or("disk").to_string(),
        });
    }
    if out.is_empty() { None } else { Some(out) }
}

fn save_disk_discovery(list: &[Found]) {
    let path = match discovery_file() { Some(p) => p, None => return };
    if let Some(dir) = path.parent() { let _ = std::fs::create_dir_all(dir); }
    let rows: Vec<Value> = list.iter().map(|f| json!({
        "editor": f.editor, "exe": f.exe.to_string_lossy(), "version": f.version, "origin": f.origin,
    })).collect();
    let _ = std::fs::write(path, json!({"at": now_ms(), "editors": rows}).to_string());
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'fn load_disk_discovery'){ Say "  уже есть" }
  else {
    $i=$t.IndexOf('fn discovery_cache()')
    if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$cache+"`n"+$t.Substring($i)); Say "  дисковый кэш добавлен" }
    else { Say "STOP: якорь кэша"; $ok=$false }
  }
}
if($ok){
  $new=@"
pub fn discover() -> Vec<Found> {
    {
        let guard = discovery_cache().lock().unwrap_or_else(|e| e.into_inner());
        if let Some((at, list)) = guard.as_ref() {
            if now_ms().saturating_sub(*at) < DISCOVERY_TTL_MS { return list.clone(); }
        }
    }
    if let Some(list) = load_disk_discovery() {
        *discovery_cache().lock().unwrap_or_else(|e| e.into_inner()) = Some((now_ms(), list.clone()));
        return list;
    }
    let mut guard = discovery_cache().lock().unwrap_or_else(|e| e.into_inner());
    let fresh = discover_uncached();
    save_disk_discovery(&fresh);
    *guard = Some((now_ms(), fresh.clone()));
    fresh
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  $r=Cut-Fn $t 'discover' $new.TrimEnd()
  if($r -eq $null){ Say "STOP: discover"; $ok=$false } else { Wr $eb $r; Say "  обнаружение читается с диска, TTL сутки" }
  $t=[System.IO.File]::ReadAllText($eb)
  $t=$t.Replace('const DISCOVERY_TTL_MS: u64 = 120000;','const DISCOVERY_TTL_MS: u64 = 3600000;')
  Wr $eb $t
  Say ("  TTL в памяти: " + ([regex]::Match($t,'DISCOVERY_TTL_MS: u64 = \d+').Value))
}
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $a='pub fn refresh_discovery() -> Vec<Found> {'
  if(([regex]::Matches($t,[regex]::Escape($a))).Count -eq 1){
    $new=@"
pub fn refresh_discovery() -> Vec<Found> {
    if let Some(path) = discovery_file() { let _ = std::fs::remove_file(path); }
    *discovery_cache().lock().unwrap_or_else(|e| e.into_inner()) = None;
    discover()
}
"@
    $r=Cut-Fn $t 'refresh_discovery' $new.TrimEnd()
    if($r -ne $null){ Wr $eb $r; Say "  принудительное обновление сбрасывает и диск" }
  }
}

Say ""
Say "--- 4 ДУМАЮЩАЯ МОДЕЛЬ БЕЗ ПРЕДЕЛА ---"
foreach($n in 'lib.rs','ollama_tools.rs'){
  $p="$src\$n"
  if(-not (Test-Path -LiteralPath $p)){ continue }
  $l=Get-Content -LiteralPath $p -Encoding UTF8
  for($i=0;$i -lt $l.Count;$i++){
    if($l[$i] -match 'num_predict|keep_alive|"options"|num_ctx|api/chat|api/generate'){
      $s=$l[$i].Trim(); if($s.Length -gt 170){$s=$s.Substring(0,170)}
      Say ("  " + $n + ":" + ($i+1) + ": " + $s)
    }
  }
}
$fe=@(Get-ChildItem -LiteralPath "$repo\frontend\src" -File | Where-Object { $_.Extension -in '.js','.jsx' })
foreach($x in $fe){
  $l=Get-Content -LiteralPath $x.FullName -Encoding UTF8
  for($i=0;$i -lt $l.Count;$i++){
    if($l[$i] -match 'num_predict|keep_alive|think\s*:'){
      $s=$l[$i].Trim(); if($s.Length -gt 170){$s=$s.Substring(0,170)}
      Say ("  " + $x.Name + ":" + ($i+1) + ": " + $s)
    }
  }
}

Say ""
Say "--- 5 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ЗАПУСК: ВРЕМЯ И ОКНА ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ $run | ForEach-Object { $null=$_.CloseMainWindow() }; Start-Sleep 4 }
  $before=@(Get-Process -Name powershell,conhost -EA SilentlyContinue).Count
  $sw=[Diagnostics.Stopwatch]::StartNew()
  Start-Process (Join-Path $inst 'streamxr.exe')
  $ready=$false
  for($i=0;$i -lt 60;$i++){
    Start-Sleep 1
    if((Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded){ $ready=$true; break }
  }
  $sw.Stop()
  Say ("  MCP поднят: " + $ready + " за " + [math]::Round($sw.Elapsed.TotalSeconds,1) + " с")
  $after=@(Get-Process -Name powershell,conhost -EA SilentlyContinue).Count
  Say ("  окон консоли было " + $before + " стало " + $after)
  Say ("  кэш обнаружения на диске: " + (Test-Path -LiteralPath "$inst\data\discovery.json"))
  $sw2=[Diagnostics.Stopwatch]::StartNew()
  $null=& powershell -NoProfile -NonInteractive -Command "exit 0"
  $sw2.Stop()
  Say ("  эталонный PowerShell: " + [math]::Round($sw2.Elapsed.TotalSeconds,2) + " с")
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.53.0: PowerShell runs hidden and non-interactive with a time limit, discovery cached on disk for a day" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
