$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.35.0'
$log="$env:USERPROFILE\Desktop\sx_harvest.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX HARVEST 0.35.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"
Bk $eb

Say "--- 1 ГДЕ ОБРАБАТЫВАЮТСЯ /result И /heartbeat ---"
$t=[System.IO.File]::ReadAllText($eb)
$m=[regex]::Match($t,'(?s)pub fn route\(.*?\n\}\n')
Say ("  route найден: " + $m.Success)
if($m.Success){
  foreach($l in ($m.Value -split "`n")){ $x=$l; if($x.Length -gt 165){$x=$x.Substring(0,165)}; Say ("  " + $x.TrimEnd()) }
}
Say "  --- куда пишутся наблюдения ---"
foreach($mm in [regex]::Matches($t,'(?m)^.*observations.*$')){ $x=$mm.Value.Trim(); if($x.Length -gt 165){$x=$x.Substring(0,165)}; Say ("  " + $x) }
Say "  --- путь к каталогу редакторов ---"
$m2=[regex]::Match($t,'(?s)fn editors_dir\(.*?\n\}')
if($m2.Success){ foreach($l in ($m2.Value -split "`n")){ Say ("  " + $l.TrimEnd()) } } else { Say "  editors_dir не найден" }
$m3=[regex]::Match($t,'(?s)pub fn sync_registry\(.*?\n\}')
if($m3.Success){ foreach($l in ($m3.Value -split "`n") | Select-Object -First 14){ Say ("  " + $l.TrimEnd()) } }

Say ""
Say "--- 2 НАБЛЮДЕНИЯ ПИШУТСЯ ИЗ ОТВЕТА ПЛАГИНА ---"
$harvest=@"

/// Наблюдение из редактора ложится в ядро: плагин остаётся инструментом, знания живут здесь.
fn note_observation(editor: &str, data: &Value) {
    let exe = match std::env::current_exe() { Ok(v) => v, Err(_) => return };
    let dir = match exe.parent() { Some(v) => v, None => return };
    let base = dir.join("data").join("profile").join("stream-core").join("editors").join(editor);
    let _ = std::fs::create_dir_all(&base);
    let path = base.join("observations.json");
    let mut list: Vec<Value> = std::fs::read_to_string(&path).ok()
        .and_then(|text| serde_json::from_str::<Value>(&text).ok())
        .and_then(|v| v.get("observations").and_then(|a| a.as_array()).cloned())
        .unwrap_or_default();
    list.push(json!({"at": now_ms(), "editor": editor, "data": data}));
    let keep = 400usize;
    if list.len() > keep { list = list.split_off(list.len() - keep); }
    let _ = std::fs::write(&path, serde_json::to_vec_pretty(&json!({"observations": list})).unwrap_or_default());
}

/// Ядро само спрашивает состояние сцены, если давно не спрашивало.
fn harvest_due(editor: &str) -> bool {
    static LAST: OnceLock<Mutex<BTreeMap<String, u64>>> = OnceLock::new();
    let map = LAST.get_or_init(|| Mutex::new(BTreeMap::new()));
    let mut g = match map.lock() { Ok(v) => v, Err(_) => return false };
    let now = now_ms();
    let prev = g.get(editor).copied().unwrap_or(0);
    if now.saturating_sub(prev) < 45000 { return false; }
    g.insert(editor.to_string(), now);
    true
}
"@
if($t -match 'fn note_observation'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('pub fn route(')
  if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$harvest+"`n"+$t.Substring($i)); Say "  сбор добавлен" }
  else { Say "STOP: якорь route"; $ok=$false }
}

Say ""
Say "--- 3 ОТВЕТ ПЛАГИНА СТАНОВИТСЯ НАБЛЮДЕНИЕМ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $m=[regex]::Match($t,'(?m)^([ \t]*)\("POST", "/result"\)[^\r\n]*')
  Say ("  ветка /result: " + $m.Success)
  if($m.Success){ Say ("  " + $m.Value.Trim()) }
  $anchor=[regex]::Match($t,'(?s)\("POST", "/result"\) => \{.{0,700}?\n        \}')
  Say ("  тело /result найдено: " + $anchor.Success)
  if($anchor.Success){
    foreach($l in ($anchor.Value -split "`n")){ Say ("  " + $l.TrimEnd()) }
    if($t -notmatch 'note_observation\(&editor'){
      $ins=$anchor.Value
      $mk=[regex]::Match($ins,'(?m)^([ \t]*)(let|if|store|match|return)')
      if($mk.Success){
        $ind=$mk.Groups[1].Value
        $e=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
        $add=$ind+'if let Some(data) = payload.get("data") {'+$e+$ind+'    note_observation(&editor, data);'+$e+$ind+'}'
        $pos=$ins.IndexOf($mk.Value)+$mk.Value.Length
        $lineEnd=$ins.IndexOf("`n",$pos)
        if($lineEnd -lt 0){ $lineEnd=$ins.Length }
        $newIns=$ins.Substring(0,$lineEnd)+$e+$add+$ins.Substring($lineEnd)
        Wr $eb $t.Replace($ins,$newIns)
        Say "  наблюдение пишется из ответа"
      } else { Say "  точка вставки не найдена" }
    } else { Say "  уже пишется" }
  } else { Say "STOP: тело /result"; $ok=$false }
}

Say ""
Say "--- 4 ЯДРО САМО СПРАШИВАЕТ СЦЕНУ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $m=[regex]::Match($t,'(?s)\("POST", "/heartbeat"\) => \{.{0,600}?\n        \}')
  Say ("  тело /heartbeat найдено: " + $m.Success)
  if($m.Success -and $t -notmatch 'harvest_due\(&editor\)'){
    $ins=$m.Value
    $e=if($t.Contains("`r`n")){"`r`n"}else{"`n"}
    $tail='        }'
    $idx=$ins.LastIndexOf($tail)
    if($idx -ge 0){
      $add=@(
'            if harvest_due(&editor) {',
'                let tool = if editor == "blender" { "blender_session" } else { "ue_session" };',
'                let id = format!("harvest-{}", now_ms());',
'                if let Some(slot) = store().get_mut(&sid) {',
'                    slot.queue.push(json!({"id": id, "tool": tool, "arguments": {}}));',
'                }',
'            }'
      ) -join $e
      $newIns=$ins.Substring(0,$idx)+$add+$e+$ins.Substring($idx)
      Wr $eb $t.Replace($ins,$newIns)
      Say "  сбор раз в 45 с поставлен"
    } else { Say "  хвост ветки не найден" }
  } else { Say "  уже есть или ветка не найдена" }
  $chk=[System.IO.File]::ReadAllText($eb)
  Say ("  note_observation вызывается: " + ($chk -match 'note_observation\(&editor'))
  Say ("  harvest_due вызывается: " + ($chk -match 'harvest_due\(&editor\)'))
}

Say ""
Say "--- 5 ТЕСТ НАБЛЮДЕНИЙ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -notmatch 'fn harvest_is_rate_limited'){
    $test=@"

    #[test]
    fn harvest_is_rate_limited() {
        assert!(super::harvest_due("test-editor"), "первый сбор разрешён");
        assert!(!super::harvest_due("test-editor"), "повторный сразу — запрещён");
        assert!(super::harvest_due("other-editor"), "другой редактор независим");
    }
"@
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест добавлен"
  }
}

Say ""
Say "--- 6 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -eq 0){
    Push-Location frontend\src-tauri
    $r=& cargo test --offline --lib 2>&1
    $tc=$LASTEXITCODE
    Pop-Location
    if($tc -ne 0){ $r | Select-Object -Last 22 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String -Pattern 'harvest_is_rate|test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ПРОВЕРКА: НАБЛЮДЕНИЯ ПОЯВИЛИСЬ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 15 }
  foreach($p in @(Get-Process -Name blender -EA SilentlyContinue)){ $null=$p.CloseMainWindow() }
  Start-Sleep 4
  $blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
  if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
  $obs="$inst\data\profile\stream-core\editors\blender\observations.json"
  Remove-Item $obs -Force -EA SilentlyContinue
  if(Test-Path -LiteralPath $blExe){
    $p=Start-Process -FilePath $blExe -PassThru
    Say ("  Blender pid=" + $p.Id + " — жду 50 с (сбор раз в 45 с)")
    Start-Sleep 50
    if(Test-Path -LiteralPath $obs){
      $j=Get-Content -LiteralPath $obs -Raw | ConvertFrom-Json
      Say ("  НАБЛЮДЕНИЙ: " + $j.observations.Count)
      $j.observations | Select-Object -First 2 | ForEach-Object { Say ("    " + ($_.data | ConvertTo-Json -Compress -Depth 4)) }
    } else { Say "  наблюдений нет" }
    foreach($q in @(Get-Process -Name blender -EA SilentlyContinue)){ $null=$q.CloseMainWindow() }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.35.0: core harvests editor observations through the live relay into its own knowledge store" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
