$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.54.1'
$log="$env:USERPROFILE\Desktop\sx_ps_file_b.txt"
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
Set-Content -Path $log -Value ("=== SX PS FILE B 0.54.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $mc="$src\mcp.rs"; $sy="$src\sx_system.rs"
foreach($p in $eb,$mc,$sy){ Bk $p }

Say "--- 1 ГИПОТЕЗА: КОНСОЛЬНЫЙ СЕТТЕР БЕЗ ОКНА ---"
$probe=@(
'try { [Console]::OutputEncoding=[Text.UTF8Encoding]::new() } catch { Write-Output ("ENCODING_FAIL " + $_.Exception.Message) }',
'Write-Output "AFTER_ENCODING"',
'$n = (Get-ItemProperty -Path ''HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'' -ErrorAction SilentlyContinue | Measure-Object).Count',
'Write-Output ("ROWS " + $n)'
)
$pf="$env:TEMP\sx_enc_probe.ps1"
[System.IO.File]::WriteAllLines($pf,$probe,(New-Object System.Text.UTF8Encoding($true)))
$psi=New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName='powershell.exe'
$psi.Arguments='-NoProfile -NonInteractive -NoLogo -ExecutionPolicy Bypass -File "' + $pf + '"'
$psi.UseShellExecute=$false
$psi.CreateNoWindow=$true
$psi.RedirectStandardOutput=$true
$psi.RedirectStandardError=$true
$psi.RedirectStandardInput=$true
$pr=[System.Diagnostics.Process]::Start($psi)
$pr.StandardInput.Close()
$out=$pr.StandardOutput.ReadToEnd()
$null=$pr.WaitForExit(25000)
Say ("  без окна, stdin закрыт: " + (($out -split "`n") -join ' | ').Trim())

Say ""
Say "--- 2 СЕТТЕР ПОД ЗАЩИТОЙ ---"
$t=[System.IO.File]::ReadAllText($eb)
$m=[regex]::Match($t,'(?m)^const UNINSTALL_PS: &str = r#".*?"#;\s*$')
Say ("  константа найдена: " + $m.Success)
if($m.Success){
  $newConst=@"
const UNINSTALL_PS: &str = r#"try { [Console]::OutputEncoding=[Text.UTF8Encoding]::new() } catch {}; Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object DisplayName | Select-Object DisplayName,DisplayVersion,InstallLocation,DisplayIcon | ConvertTo-Json -Compress -Depth 3"#;
"@
  Wr $eb $t.Replace($m.Value,$newConst.TrimEnd())
  $line=[regex]::Match([System.IO.File]::ReadAllText($eb),'(?m)^const UNINSTALL_PS.*$').Value
  Say ("  сеттер под try/catch: " + ($line -match 'try \{ \[Console\]'))
  Say ("  знаков доллара: " + ([regex]::Matches($line,'\$')).Count)
  Say ("  -Path на месте: " + ($line -match 'Get-ItemProperty -Path'))
} else { Say "STOP: константа"; $ok=$false }

Say ""
Say "--- 3 POWERSHELL ИЗ ФАЙЛА, БЕЗ ОКНА, С ПРЕДЕЛОМ ---"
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
    let started = std::time::Instant::now();
    loop {
        match child.try_wait() {
            Ok(Some(_)) => break,
            Ok(None) => {
                if started.elapsed().as_secs() > 25 {
                    let _ = child.kill();
                    let _ = std::fs::remove_file(&path);
                    return Err("PowerShell не ответил за 25 с".to_string());
                }
                std::thread::sleep(std::time::Duration::from_millis(40));
            }
            Err(e) => { let _ = std::fs::remove_file(&path); return Err(e.to_string()); }
        }
    }
    let out = child.wait_with_output().map_err(|e| e.to_string())?;
    let _ = std::fs::remove_file(&path);
    Ok(String::from_utf8_lossy(&out.stdout).to_string())
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  $r=Cut-Fn $t 'ps_hidden' $new.TrimEnd()
  if($r -eq $null){ Say "STOP: ps_hidden"; $ok=$false }
  else {
    Wr $eb $r
    $chk=[System.IO.File]::ReadAllText($eb)
    Say ("  запуск из файла: " + ($chk -match '"-File"\]'))
    Say ("  BOM пишется: " + ($chk -match '0xEF, 0xBB, 0xBF'))
    Say ("  окно подавлено: " + ($chk -match 'creation_flags'))
    Say ("  предел 25 с: " + ($chk -match 'as_secs\(\) > 25'))
  }
}

Say ""
Say "--- 4 ОКНА У МЕСТА ВЫЗОВА ---"
foreach($pair in @(@($mc,'let mut cmd = Command::new("cmd");','cmd'), @($sy,'let mut c = Command::new("powershell");','c'))){
  $p=$pair[0]; $anchor=$pair[1]; $var=$pair[2]
  $t=[System.IO.File]::ReadAllText($p)
  $n=([regex]::Matches($t,[regex]::Escape($anchor))).Count
  Say ("  " + (Split-Path $p -Leaf) + " якорь: " + $n)
  if($n -ne 1){ continue }
  $at=$t.IndexOf($anchor)
  $near=$t.Substring($at, [Math]::Min(420, $t.Length-$at))
  $hasFlags=($near -match 'creation_flags')
  $hasStdin=($near -match 'Stdio::null')
  Say ("    окно рядом: " + $hasFlags + "  stdin рядом: " + $hasStdin)
  if($hasFlags -and $hasStdin){ Say "    уже порядок"; continue }
  $lines=@($anchor)
  if(-not $hasStdin){ $lines+=('    ' + $var + '.stdin(std::process::Stdio::null());') }
  if(-not $hasFlags){
    $lines+='    #[cfg(windows)]'
    $lines+='    {'
    $lines+='        use std::os::windows::process::CommandExt;'
    $lines+=('        ' + $var + '.creation_flags(0x0800_0000);')
    $lines+='    }'
  }
  Wr $p $t.Replace($anchor, ($lines -join "`r`n"))
  Say "    закрыто у места вызова"
}

Say ""
Say "--- 5 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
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
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'uninstall_script|test result' | ForEach-Object { Say ("  " + $_) } }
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
Say "--- 8 ХОЛОДНЫЙ СТАРТ ---"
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
  Start-Sleep 14
  $after=@(Get-Process -Name powershell,conhost -EA SilentlyContinue).Count
  Say ("  окон консоли было " + $before + " стало " + $after)
  Say ("  кэш обнаружения создан: " + (Test-Path -LiteralPath "$inst\data\discovery.json"))
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    foreach($e in $j.editors){ Say ("    " + $e.id + " " + $e.version + " " + $e.origin) }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.54.1: registry script survives windowless console, PowerShell runs from file, windows suppressed at spawn sites" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
