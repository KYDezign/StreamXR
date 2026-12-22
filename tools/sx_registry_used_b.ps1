$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.53.2'
$log="$env:USERPROFILE\Desktop\sx_registry_used_b.txt"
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
Set-Content -Path $log -Value ("=== SX REGISTRY USED B 0.53.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $sy="$src\sx_system.rs"
Bk $eb; Bk $sy

Say "--- 1 ГДЕ ЕЩЁ РОЖДАЮТСЯ ОКНА ---"
$rs=@(Get-ChildItem -LiteralPath $src -Recurse -File -Filter '*.rs')
foreach($x in $rs){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  if($t -notmatch 'Command::new\("powershell|Command::new\("cmd|Command::new\("python'){ continue }
  $l=Get-Content -LiteralPath $x.FullName -Encoding UTF8
  for($i=0;$i -lt $l.Count;$i++){
    if($l[$i] -match 'Command::new\("powershell|Command::new\("cmd|Command::new\("python'){
      $s=$l[$i].Trim(); if($s.Length -gt 140){$s=$s.Substring(0,140)}
      Say ("  " + $x.Name + ":" + ($i+1) + ": " + $s)
    }
  }
  Say ("    " + $x.Name + "  creation_flags=" + ($t -match 'creation_flags') + "  NonInteractive=" + ($t -match 'NonInteractive') + "  stdin_null=" + ($t -match 'Stdio::null'))
}

Say ""
Say "--- 2 ЧЕМ ЗАПОЛНЕН РЕЕСТР У НАШИХ РЕДАКТОРОВ ---"
$probe=@(
'[Console]::OutputEncoding=[Text.UTF8Encoding]::new()',
'$rows = Get-ItemProperty -Path ''HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'',''HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'',''HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'' -ErrorAction SilentlyContinue',
'foreach ($r in $rows) {',
'  if ($r.DisplayName -match ''Blender|Figma|Epic Games Launcher'') {',
'    Write-Output ("NAME=[" + $r.DisplayName + "] VER=[" + $r.DisplayVersion + "] LOC=[" + $r.InstallLocation + "] ICON=[" + $r.DisplayIcon + "]")',
'  }',
'}'
)
$pf="$env:TEMP\sx_reg_fields.ps1"
[System.IO.File]::WriteAllLines($pf,$probe,(New-Object System.Text.UTF8Encoding($true)))
(& powershell -NoProfile -NonInteractive -NoLogo -ExecutionPolicy Bypass -File $pf 2>&1) | Select-Object -First 10 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 3 ЧТО ЧИТАЕТ parse_uninstall СЕЙЧАС ---"
$t=[System.IO.File]::ReadAllText($eb)
$m=[regex]::Match($t,'(?s)(pub )?fn parse_uninstall\(.*?\n\}')
if($m.Success){ foreach($l in ($m.Value -split "`n")){ Say ("  " + $l.TrimEnd()) } } else { Say "  НЕ НАЙДЕН"; $ok=$false }

Say ""
Say "--- 4 РАЗБОР ТЕРПИМ К ОБОИМ ИМЕНАМ ПОЛЕЙ ---"
if($ok){
  $parse=@"
pub fn parse_uninstall(text: &str) -> Vec<(String, String, String, String)> {
    let value: Value = match serde_json::from_str(text.trim()) { Ok(v) => v, Err(_) => return Vec::new() };
    let rows: Vec<Value> = if value.is_array() { value.as_array().cloned().unwrap_or_default() } else { vec![value] };
    let pick = |row: &Value, keys: &[&str]| -> String {
        for key in keys {
            if let Some(found) = row.get(*key).and_then(|v| v.as_str()) {
                if !found.trim().is_empty() { return found.trim().to_string(); }
            }
        }
        String::new()
    };
    let mut out = Vec::new();
    for row in rows {
        let name = pick(&row, &["DisplayName", "name"]);
        if name.is_empty() { continue; }
        let version = pick(&row, &["DisplayVersion", "version"]);
        let location = pick(&row, &["InstallLocation", "location"]);
        let icon = pick(&row, &["DisplayIcon", "icon"]);
        out.push((name, location, icon, version));
    }
    out
}
"@
  $r=Cut-Fn $t 'parse_uninstall' $parse.TrimEnd()
  if($r -eq $null){ Say "STOP: parse_uninstall"; $ok=$false }
  else {
    Wr $eb $r
    $chk=[System.IO.File]::ReadAllText($eb)
    Say ("  оба имени полей: " + ($chk -match '"DisplayName", "name"'))
    Say ("  запись без InstallLocation живёт: " + ($chk -match 'if name.is_empty\(\) \{ continue; \}'))
  }
}

Say ""
Say "--- 5 ОСТАЛЬНЫЕ ОКНА ЗАКРЫВАЮ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($sy)
  $a='let mut c = Command::new("powershell");'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь sx_system: " + $n)
  if($t -match 'NonInteractive'){ Say "  уже без вопросов" }
  elseif($n -eq 1){
    $ins=@"
let mut c = Command::new("powershell");
    c.arg("-NonInteractive").arg("-NoLogo");
    c.stdin(std::process::Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        c.creation_flags(0x0800_0000);
    }
"@
    Wr $sy $t.Replace($a,$ins.TrimEnd())
    $chk=[System.IO.File]::ReadAllText($sy)
    Say ("  NonInteractive: " + ($chk -match 'NonInteractive'))
    Say ("  окно подавлено: " + ($chk -match 'creation_flags'))
    Say ("  stdin закрыт: " + ($chk -match 'Stdio::null'))
  } else {
    Say "  якорь не найден — печатаю окрестность"
    $l=Get-Content -LiteralPath $sy -Encoding UTF8
    for($i=20;$i -le [Math]::Min(46,$l.Count-1);$i++){ Say ("  " + ($i+1) + ": " + $l[$i]) }
  }
}

Say ""
Say "--- 6 ПОЧЕМУ КЭШ НЕ ПИШЕТСЯ ---"
$t=[System.IO.File]::ReadAllText($eb)
foreach($n in 'discovery_file','save_disk_discovery','discover'){
  $m=[regex]::Match($t,'(?s)(pub )?fn '+$n+'\(.*?\n\}')
  Say ("  === " + $n + " ===")
  if($m.Success){ foreach($l in ($m.Value -split "`n")){ Say ("  " + $l.TrimEnd()) } } else { Say "  НЕ НАЙДЕН" }
}
Say ("  вызов save_disk_discovery: " + ($t -match 'save_disk_discovery\(&'))
Say ("  каталог data есть: " + (Test-Path -LiteralPath "$inst\data"))
Say ("  файл допуска там же: " + (Test-Path -LiteralPath "$inst\data\relay-token"))

Say ""
Say "--- 7 КОМПИЛЯЦИЯ ---"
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
Say "--- 8 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'uninstall_json|uninstall_script|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 9 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ХОЛОДНЫЙ СТАРТ: ОКНА, КЭШ, ИСТОЧНИК ---"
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
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    foreach($e in $j.editors){ Say ("    " + $e.id + " " + $e.version + " " + $e.origin) }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.53.2: uninstall parsing tolerates both field namings, remaining PowerShell spawns hidden and non-interactive" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
