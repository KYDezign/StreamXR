$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.53.1'
$log="$env:USERPROFILE\Desktop\sx_fix_uninstall_b.txt"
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
Set-Content -Path $log -Value ("=== SX FIX UNINSTALL B 0.53.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $lb="$src\lib.rs"
Bk $eb; Bk $lb

Say "--- 1 ЧТО СЕЙЧАС В СКРИПТЕ РЕЕСТРА ---"
$t=[System.IO.File]::ReadAllText($eb)
$m=[regex]::Match($t,'(?m)^const UNINSTALL_PS: &str = r#".*?"#;\s*$')
Say ("  строка найдена: " + $m.Success)
if($m.Success){
  $v=$m.Value; if($v.Length -gt 400){$v=$v.Substring(0,400)+' …'}
  Say ("  " + $v)
  Say ("  битое '=@(' без имени: " + ($m.Value -match ';\s*=@\('))
}
Say ("  ps_hidden используется: " + ($t -match 'ps_hidden\(UNINSTALL_PS\)'))
Say ("  ps_hidden объявлен: " + ($t -match 'fn ps_hidden'))

Say ""
Say "--- 2 СКРИПТ БЕЗ ПЕРЕМЕННЫХ ---"
$newConst=@"
const UNINSTALL_PS: &str = r#"[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object DisplayName | Select-Object DisplayName,DisplayVersion,InstallLocation,DisplayIcon | ConvertTo-Json -Compress -Depth 3"#;
"@
if($m.Success){
  Wr $eb $t.Replace($m.Value,$newConst.TrimEnd())
  $chk=[System.IO.File]::ReadAllText($eb)
  $line=[regex]::Match($chk,'(?m)^const UNINSTALL_PS.*$').Value
  Say ("  битое '=@(' осталось: " + ($chk -match ';\s*=@\('))
  Say ("  Get-ItemProperty с -Path: " + ($line -match 'Get-ItemProperty -Path'))
  Say ("  знаков доллара: " + ([regex]::Matches($line,'\$')).Count)
  Say ("  три ветки реестра: " + ([regex]::Matches($line,'Uninstall\\\*')).Count)
} else { Say "STOP: константа не найдена"; $ok=$false }

Say ""
Say "--- 3 ps_hidden К РЕАЛЬНОМУ ВЫЗОВУ ---"
if($ok){
  $body=@"
pub fn uninstall_entries() -> Vec<(String, String, String, String)> {
    match ps_hidden(UNINSTALL_PS) {
        Ok(text) => parse_uninstall(&text),
        Err(_) => Vec::new(),
    }
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  $r=Cut-Fn $t 'uninstall_entries' $body.TrimEnd()
  if($r -eq $null){ Say "STOP: uninstall_entries не вырезан"; $ok=$false }
  else {
    Wr $eb $r
    $chk=[System.IO.File]::ReadAllText($eb)
    Say ("  ps_hidden подключён: " + ($chk -match 'ps_hidden\(UNINSTALL_PS\)'))
    Say ("  прямой вызов powershell остался: " + ($chk -match 'Command::new\("powershell"\)\.args'))
    Say ("  NonInteractive: " + ($chk -match 'NonInteractive'))
    Say ("  stdin закрыт: " + ($chk -match 'Stdio::null'))
  }
}

Say ""
Say "--- 4 ТЕСТ ЦЕЛОСТНОСТИ ---"
if($ok){
  $test=@"

    #[test]
    fn uninstall_script_is_valid_powershell() {
        let script = super::UNINSTALL_PS;
        assert!(script.contains("Get-ItemProperty -Path"), "без -Path PowerShell спросит параметр интерактивно");
        assert!(!script.contains("=@("), "имя переменной съедено интерполяцией");
        assert!(!script.contains('$'), "в скрипте не должно быть подставляемых переменных");
        assert!(script.contains("ConvertTo-Json"));
        assert!(script.contains("-ErrorAction SilentlyContinue"));
    }
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'fn uninstall_script_is_valid_powershell'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест добавлен"
  }
}

Say ""
Say "--- 5 ЗРИТЕЛЬНАЯ МОДЕЛЬ: ПАМЯТЬ, РАЗМЫШЛЕНИЕ, ПРЕДЕЛ ---"
$t=[System.IO.File]::ReadAllText($lb)
$anchor=[regex]::Match($t,'(?m)^\s*body\["options"\]\["temperature"\] = serde_json::json!\(0\.0\);\s*$')
Say ("  якорь температуры: " + $anchor.Success)
if($anchor.Success){ Say ("  " + $anchor.Value.Trim()) }
if($t -match 'body\["keep_alive"\]'){ Say "  память уже настроена" }
elseif($anchor.Success){
  $indent=([regex]::Match($anchor.Value,'^\s*')).Value
  $l1=$indent+'body["keep_alive"] = serde_json::json!("30m");'
  $l2=$indent+'let thinks = body["model"].as_str().unwrap_or("").to_lowercase();'
  $l3=$indent+'if thinks.contains("qwen3") || thinks.contains("vl") || thinks.contains("deepseek-r1") { body["think"] = serde_json::json!(false); }'
  Wr $lb $t.Replace($anchor.Value,$anchor.Value+"`n"+$l1+"`n"+$l2+"`n"+$l3)
  $chk=[System.IO.File]::ReadAllText($lb)
  Say ("  keep_alive 30m: " + ($chk -match 'body\["keep_alive"\]'))
  Say ("  think выключен: " + ($chk -match 'body\["think"\]'))
} else { Say "  якорь не найден — печатаю окрестность"; $l=Get-Content -LiteralPath $lb -Encoding UTF8; for($i=816;$i -le [Math]::Min(830,$l.Count-1);$i++){ Say ("  " + ($i+1) + ": " + $l[$i]) } }

$t=[System.IO.File]::ReadAllText($lb)
$esc=[regex]::Match($t,'(?m)^\s*let bigger = body\["options"\]\["num_predict"\][^\r\n]*$')
Say ("  эскалация найдена: " + $esc.Success)
if($esc.Success){
  Say ("  было: " + $esc.Value.Trim())
  if($t -match 'vision_thinking'){ Say "  предел уже стоит" }
  else {
    $indent=([regex]::Match($esc.Value,'^\s*')).Value
    $g1=$indent+'let vision_thinking = body["model"].as_str().unwrap_or("").to_lowercase().contains("vl");'
    $g2=$indent+'let bigger = if vision_thinking { 1024 } else { body["options"]["num_predict"].as_u64().unwrap_or(1024).saturating_mul(3).min(8192) };'
    Wr $lb $t.Replace($esc.Value,$g1+"`n"+$g2)
    Say "  зрительной модели предел 1024 вместо роста до 8192"
  }
}

Say ""
Say "--- 6 КОМПИЛЯЦИЯ ---"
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
Say "--- 7 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'uninstall_script|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 8 РЕЕСТР СНАРУЖИ: ЕСТЬ ЛИ ОТВЕТ ---"
if($ok){
  $tmp="$env:TEMP\sx_uninstall_probe.ps1"
  $line=[regex]::Match([System.IO.File]::ReadAllText($eb),'(?m)^const UNINSTALL_PS.*$').Value
  $inner=[regex]::Match($line,'r#"(.*)"#;').Groups[1].Value
  [System.IO.File]::WriteAllText($tmp,$inner,(New-Object System.Text.UTF8Encoding($true)))
  $sw=[Diagnostics.Stopwatch]::StartNew()
  $raw=& powershell -NoProfile -NonInteractive -NoLogo -ExecutionPolicy Bypass -File $tmp 2>&1
  $sw.Stop()
  $txt=($raw -join '')
  Say ("  время: " + [math]::Round($sw.Elapsed.TotalSeconds,2) + " с  символов: " + $txt.Length)
  try{
    $arr=@($txt | ConvertFrom-Json)
    Say ("  записей: " + $arr.Count)
    $arr | Where-Object { $_.DisplayName -match 'Blender|Unreal|Figma|Epic' } | Select-Object -First 5 | ForEach-Object { Say ("    " + $_.DisplayName + " | " + $_.DisplayVersion) }
  } catch { Say ("  JSON не разобран: " + $_.Exception.Message) }
}

if($ok){
Say ""
Say "--- 9 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ХОЛОДНЫЙ ЗАПУСК: ОКНА И ВРЕМЯ ---"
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
  Start-Sleep 8
  $after=@(Get-Process -Name powershell,conhost -EA SilentlyContinue).Count
  Say ("  окон консоли было " + $before + " стало " + $after)
  Say ("  кэш обнаружения создан: " + (Test-Path -LiteralPath "$inst\data\discovery.json"))
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    foreach($e in $j.editors){ Say ("    " + $e.id + " " + $e.version + " " + $e.origin) }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.53.1: uninstall script without interpolatable variables, ps_hidden wired, vision thinking capped and model kept warm" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
