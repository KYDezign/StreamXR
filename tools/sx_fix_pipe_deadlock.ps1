$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.54.62'
$log="$env:USERPROFILE\Desktop\sx_fix_pipe_deadlock.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function GB($r){
  if(-not [System.IO.Directory]::Exists($r)){ return 0 }
  $s=0; $stack=New-Object System.Collections.Stack; $stack.Push($r); $n=0
  while($stack.Count -gt 0 -and $n -lt 400000){
    $d=$stack.Pop(); $es=@()
    try{ $es=@([System.IO.Directory]::EnumerateFileSystemEntries($d)) } catch { continue }
    foreach($e in $es){
      $n++
      try{
        if([System.IO.Directory]::Exists($e)){ $stack.Push($e) }
        else { $s+=(New-Object System.IO.FileInfo($e)).Length }
      } catch {}
    }
  }
  return [math]::Round($s/1GB,2)
}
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
Set-Content -Path $log -Value ("=== SX FIX PIPE DEADLOCK " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"
Bk $eb

Say "--- 1 ПОДТВЕРЖДЕНИЕ: КАНАЛ НЕ ВЫЧИТЫВАЕТСЯ ---"
$t=[System.IO.File]::ReadAllText($eb)
$m=[regex]::Match($t,'(?s)fn ps_hidden\(.*?\n\}')
if($m.Success){
  $v=$m.Value
  Say ("  stdout piped: " + ($v -match 'stdout\(std::process::Stdio::piped\(\)\)'))
  Say ("  stderr piped: " + ($v -match 'stderr\(std::process::Stdio::piped\(\)\)'))
  Say ("  есть read_to_end: " + ($v -match 'read_to_end'))
  Say ("  есть wait_with_output: " + ($v -match 'wait_with_output'))
  Say ("  есть .output(): " + ($v -match '\.output\(\)'))
  Say ("  крутит try_wait: " + ($v -match 'try_wait'))
  if(($v -match 'piped') -and ($v -match 'try_wait') -and ($v -notmatch 'read_to_end') -and ($v -notmatch 'wait_with_output')){
    Say "  ВЫВОД: каналы созданы, но не читаются до выхода — блокировка на 83 КБ"
  }
} else { Say "STOP: ps_hidden не найден"; $ok=$false }

Say ""
Say "--- 2 ДИСК: ОСВОБОЖДАЮ МЕСТО ДО СБОРКИ ---"
$tg="$repo\frontend\src-tauri\target"
foreach($d in @(Get-ChildItem -LiteralPath $tg -Directory -Force -EA SilentlyContinue)){
  Say ("  target\" + $d.Name.PadRight(18) + " " + (GB $d.FullName) + " ГБ")
}
Say ("  свободно D до: " + [math]::Round((Get-PSDrive D).Free/1GB,1) + " ГБ")
foreach($p in @("$tg\debug","$tg\incremental")){
  if(Test-Path -LiteralPath $p){
    $g=GB $p
    Say ("  удаляю " + (Split-Path $p -Leaf) + " (" + $g + " ГБ) — восстановимо сборкой")
    try{ Remove-Item -LiteralPath $p -Recurse -Force -EA Stop; Say "    удалено" }
    catch { Say ("    занято: " + $_.Exception.Message) }
  }
}
Say ("  свободно D после: " + [math]::Round((Get-PSDrive D).Free/1GB,1) + " ГБ")
Say "  --- data установки по компонентам ---"
foreach($d in @(Get-ChildItem -LiteralPath "$inst\data" -Directory -Force -EA SilentlyContinue)){
  $g=GB $d.FullName
  if($g -ge 0.05){ Say ("    " + $d.Name.PadRight(18) + " " + $g + " ГБ") }
}

Say ""
Say "--- 3 КАНАЛЫ ЧИТАЮТСЯ ПАРАЛЛЕЛЬНО, ПРЕДЕЛ 60 с ---"
if($ok){
  $new=@"
fn ps_hidden(script: &str) -> Result<String, String> {
    let path = std::env::temp_dir().join(format!("sx-ps-{}.ps1", now_ms()));
    let mut bytes: Vec<u8> = vec![0xEF, 0xBB, 0xBF];
    bytes.extend_from_slice(script.as_bytes());
    std::fs::write(&path, bytes).map_err(|e| format!("Не удалось записать скрипт: {e}"))?;
    let mut cmd = Command::new("powershell");
    cmd.args(["-NoProfile", "-NonInteractive", "-NoLogo", "-ExecutionPolicy", "Bypass", "-File"])
        .arg(&path)
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::piped())
        .stderr(std::process::Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    let mut child = cmd.spawn().map_err(|e| format!("PowerShell не запустился: {e}"))?;
    let mut out_pipe = child.stdout.take();
    let mut err_pipe = child.stderr.take();
    let out_reader = std::thread::spawn(move || {
        let mut buf: Vec<u8> = Vec::new();
        if let Some(p) = out_pipe.as_mut() { let _ = std::io::Read::read_to_end(p, &mut buf); }
        buf
    });
    let err_reader = std::thread::spawn(move || {
        let mut buf: Vec<u8> = Vec::new();
        if let Some(p) = err_pipe.as_mut() { let _ = std::io::Read::read_to_end(p, &mut buf); }
        buf
    });
    let started = std::time::Instant::now();
    let mut finished = false;
    loop {
        match child.try_wait() {
            Ok(Some(_)) => { finished = true; break; }
            Ok(None) => {
                if started.elapsed().as_secs() > 60 { let _ = child.kill(); break; }
                std::thread::sleep(std::time::Duration::from_millis(30));
            }
            Err(e) => {
                let _ = std::fs::remove_file(&path);
                return Err(format!("PowerShell не опросился: {e}"));
            }
        }
    }
    let out = out_reader.join().unwrap_or_default();
    let _ = err_reader.join();
    let _ = std::fs::remove_file(&path);
    if !finished { return Err("PowerShell не ответил за 60 с".to_string()); }
    Ok(String::from_utf8_lossy(&out).to_string())
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  $r=Cut-Fn $t 'ps_hidden' $new.TrimEnd()
  if($r -eq $null){ Say "STOP: ps_hidden не вырезан"; $ok=$false }
  else {
    Wr $eb $r
    $chk=[System.IO.File]::ReadAllText($eb)
    Say ("  read_to_end есть: " + ($chk -match 'read_to_end'))
    Say ("  потоков чтения: " + ([regex]::Matches($chk,'std::thread::spawn\(move \|\| \{')).Count)
    Say ("  предел 60 с: " + ($chk -match 'as_secs\(\) > 60'))
    Say ("  окно подавлено: " + ($chk -match 'creation_flags'))
    Say ("  скрипт из файла: " + ($chk -match '"-File"\]'))
  }
}

Say ""
Say "--- 4 РЕГРЕССИЯ: БОЛЬШОЙ ВЫВОД НЕ ВЕШАЕТ ---"
if($ok){
  $test=@"

    #[test]
    fn powershell_large_output_does_not_deadlock() {
        let script = "1..400 | ForEach-Object { Write-Output ('abcdefghij' * 20) }";
        let answer = super::ps_hidden(script).expect("большой вывод обязан вернуться, а не зависнуть");
        assert!(answer.len() > 60000, "ожидалось больше 60 КБ, получено {}", answer.len());
        assert_eq!(answer.lines().count(), 400);
    }
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'fn powershell_large_output_does_not_deadlock'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест добавлен: 400 строк по 200 символов = 80 КБ"
  }
}

Say ""
Say "--- 5 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location "$repo\frontend\src-tauri"
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  Push-Location "$repo\frontend\src-tauri"
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'large_output|uninstall|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  тесты exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver (VERSION догонит манифесты) ---"
Say ("  VERSION до: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:|warning:' | ForEach-Object { Say ("  " + $_) }
Say ("  VERSION после: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
}

Say ""
Say "--- 8 ХОЛОДНЫЙ СТАРТ: ИСТОЧНИК ОБНАРУЖЕНИЯ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ $run | ForEach-Object { $null=$_.CloseMainWindow() }; Start-Sleep 4 }
  Remove-Item "$inst\data\discovery.json" -Force -EA SilentlyContinue
  Remove-Item "$inst\data\uninstall-log.txt" -Force -EA SilentlyContinue
  $sw=[Diagnostics.Stopwatch]::StartNew()
  Start-Process (Join-Path $inst 'streamxr.exe')
  $ready=$false
  for($i=0;$i -lt 90;$i++){ Start-Sleep 1; if((Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded){ $ready=$true; break } }
  $sw.Stop()
  Say ("  MCP поднят: " + $ready + " за " + [math]::Round($sw.Elapsed.TotalSeconds,1) + " с")
  Start-Sleep 30
  foreach($f in 'uninstall-log.txt','discovery-log.txt'){
    $p="$inst\data\$f"
    if(Test-Path -LiteralPath $p){
      $bytes=[System.IO.File]::ReadAllBytes($p)
      Say ("  " + $f + " : " + [System.Text.Encoding]::UTF8.GetString($bytes))
    } else { Say ("  " + $f + " не создан") }
  }
  Say ("  кэш обнаружения: " + (Test-Path -LiteralPath "$inst\data\discovery.json"))
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    foreach($e in $j.editors){ Say ("    " + $e.id + " " + $e.version + " " + $e.origin) }
  }
  Say ("  свободно D: " + [math]::Round((Get-PSDrive D).Free/1GB,1) + " ГБ")
  git push 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  Say ("  behind/ahead: " + (git rev-list --left-right --count 'origin/main...HEAD' 2>&1))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
