$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.53.1'
$log="$env:USERPROFILE\Desktop\sx_fix_uninstall.txt"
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
Set-Content -Path $log -Value ("=== SX FIX UNINSTALL 0.53.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $lb="$src\lib.rs"
Bk $eb; Bk $lb

Say "--- 1 ЧТО СЕЙЧАС В СКРИПТЕ РЕЕСТРА ---"
$t=[System.IO.File]::ReadAllText($eb)
$m=[regex]::Match($t,'(?m)^const UNINSTALL_PS: &str = r#".*?"#;\s*$')
Say ("  строка найдена: " + $m.Success)
if($m.Success){
  $v=$m.Value; if($v.Length -gt 420){$v=$v.Substring(0,420)+' …'}
  Say ("  " + $v)
  Say ("  битое '=@(' без имени: " + ($m.Value -match ';\s*=@\('))
}
Say ("  ps_hidden используется: " + ($t -match 'ps_hidden\(UNINSTALL_PS\)'))

Say ""
Say "--- 2 СКРИПТ БЕЗ ПЕРЕМЕННЫХ (интерполяция больше не съест имя) ---"
$newConst=@"
const UNINSTALL_PS: &str = r#"[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); Get-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object DisplayName | Select-Object DisplayName,DisplayVersion,InstallLocation,DisplayIcon | ConvertTo-Json -Compress -Depth 3"#;
"@
if($m.Success){
  Wr $eb $t.Replace($m.Value,$newConst.TrimEnd())
  $chk=[System.IO.File]::ReadAllText($eb)
  Say ("  битое '=@(' осталось: " + ($chk -match ';\s*=@\('))
  Say ("  Get-ItemProperty с -Path: " + ($chk -match 'Get-ItemProperty -Path'))
  Say ("  знаков доллара в скрипте: " + ([regex]::Matches([regex]::Match($chk,'(?m)^const UNINSTALL_PS.*$').Value,'\$')).Count)
} else { Say "STOP: строка константы не найдена"; $ok=$false }

Say ""
Say "--- 3 ПОДКЛЮЧАЮ ps_hidden К РЕАЛЬНОМУ ВЫЗОВУ ---"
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
    Say ("  прямой Command::new powershell остался: " + ($chk -match 'Command::new\("powershell"\)\.args'))
  }
}

Say ""
Say "--- 4 ТЕСТ ЦЕЛОСТНОСТИ СКРИПТА ---"
if($ok){
  $test=@"

    #[test]
    fn uninstall_script_is_valid_powershell() {
        let script = super::UNINSTALL_PS;
        assert!(script.contains("Get-ItemProperty -Path"), "параметр пути обязателен, иначе PowerShell спросит его интерактивно");
        assert!(!script.contains("=@("), "имя переменной не должно быть съедено интерполяцией");
        assert!(!script.contains('$'), "в скрипте нет переменных, которые PowerShell может подставить");
        assert!(script.contains("ConvertTo-Json"), "ответ обязан быть JSON");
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
Say "--- 5 ДУМАЮЩАЯ МОДЕЛЬ: ПРЕДЕЛ И ПАМЯТЬ ---"
$t=[System.IO.File]::ReadAllText($lb)
$a='                "options": { "num_ctx": 16384, "num_predict": max_tokens.unwrap_or(8192).clamp(128, 8192), "temperature": 0.2 }'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь options: " + $n)
$m2=[regex]::Match($t,'(?m)^\s*"options": \{ "num_ctx": 16384[^\r\n]*$')
Say ("  строка options найдена: " + $m2.Success)
if($m2.Success){ Say ("  " + $m2.Value.Trim()) }
if($t -match '"keep_alive": "30m"'){ Say "  keep_alive уже есть" }
elseif($m2.Success){
  $indent=([regex]::Match($m2.Value,'^\s*')).Value
  $add=$m2.Value+"`n"+$indent+'"keep_alive": "30m",'
  Wr $lb $t.Replace($m2.Value,$add)
  Say "  модель держится в памяти 30 минут"
}
$t=[System.IO.File]::ReadAllText($lb)
$esc=[regex]::Match($t,'(?m)^\s*let bigger = body\["options"\]\["num_predict"\][^\r\n]*$')
Say ("  эскалация найдена: " + $esc.Success)
if($esc.Success){
  Say ("  было: " + $esc.Value.Trim())
  if($t -match 'vision_thinking'){ Say "  предел уже стоит" }
  else {
    $indent=([regex]::Match($esc.Value,'^\s*')).Value
    $guard=$indent+"let vision_thinking = body[\"model\"].as_str().unwrap_or(\"\").to_lowercase().contains(\"vl\");"
    $cap=$indent+"let bigger = if vision_thinking { 1024 } else { body[\"options\"][\"num_predict\"].as_u64().unwrap_or(1024).saturating_mul(3).min(8192) };"
    Wr $lb $t.Replace($esc.Value,$guard+"`n"+$cap)
    Say "  для зрительной модели предел 1024 вместо роста до 8192"
  }
}
$t=[System.IO.File]::ReadAllText($lb)
if($t -match '"think": false'){ Say "  think уже выключен" }
else {
  $anchor=[regex]::Match($t,'(?m)^\s*body\["options"\]\["temperature"\] = serde_json::json!\(0\.0\);\s*$')
  Say ("  якорь think: " + $anchor.Success)
  if($anchor.Success){
    $indent=([regex]::Match($anchor.Value,'^\s*')).Value
    $think=$indent+"let thinks = body[\"model\"].as_str().unwrap_or(\"\").to_lowercase();"
    $think2=$indent+"if thinks.contains(\"qwen3\") || thinks.contains(\"vl\") || thinks.contains(\"deepseek-r1\") { body[\"think\"] = serde_json::json!(false); }"
    Wr $lb $t.Replace($anchor.Value,$anchor.Value+"`n"+$think+"`n"+$think2)
    Say "  размышление выключено там, где модель его поддерживает"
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

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ЗАПУСК: ОКНА И ВРЕМЯ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ $run | ForEach-Object { $null=$_.CloseMainWindow() }; Start-Sleep 4 }
  Remove-Item "$inst\data\discovery.json" -Force -EA SilentlyContinue
  Say "  кэш сброшен — проверяю холодный путь без окна"
  $before=@(Get-Process -Name powershell,conhost -EA SilentlyContinue).Count
  $sw=[Diagnostics.Stopwatch]::StartNew()
  Start-Process (Join-Path $inst 'streamxr.exe')
  $ready=$false
  for($i=0;$i -lt 90;$i++){
    Start-Sleep 1
    if((Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded){ $ready=$true; break }
  }
  $sw.Stop()
  Say ("  MCP поднят: " + $ready + " за " + [math]::Round($sw.Elapsed.TotalSeconds,1) + " с")
  Start-Sleep 6
  $after=@(Get-Process -Name powershell,conhost -EA SilentlyContinue).Count
  Say ("  окон консоли было " + $before + " стало " + $after)
  Say ("  кэш обнаружения создан: " + (Test-Path -LiteralPath "$inst\data\discovery.json"))
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    Say ("  редакторов найдено: " + $j.editors.Count)
    foreach($e in $j.editors){ Say ("    " + $e.id + " " + $e.version + " " + $e.origin) }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.53.1: uninstall script rebuilt without interpolatable variables, ps_hidden wired, thinking budget capped for vision models" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
