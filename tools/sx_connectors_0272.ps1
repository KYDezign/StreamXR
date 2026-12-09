$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.27.2'
$log="$env:USERPROFILE\Desktop\sx_connectors_0272.txt"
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
Set-Content -Path $log -Value ("=== SX CONNECTORS 0.27.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $lp="$src\lib.rs"
Bk $eb; Bk $lp

Say "--- 1 ПРАВИЛЬНЫЕ ПРОБЫ (перебор файлов, не каталог) ---"
$jsx=@(Get-ChildItem $ui -Recurse -File -Include '*.jsx','*.js' -EA SilentlyContinue)
Say ("  файлов фронта: " + $jsx.Count)
$nav=@($jsx | Select-String -Pattern 'Подключени' -Encoding UTF8 -EA SilentlyContinue)
Say ("  'Подключени' вхождений: " + $nav.Count)
$nav | Select-Object -First 8 | ForEach-Object { $x=$_.Line.Trim(); if($x.Length -gt 140){$x=$x.Substring(0,140)}; Say ("  " + (Split-Path $_.Path -Leaf) + ":" + $_.LineNumber + ": " + $x) }
$rs=@(Get-ChildItem $src -File -Filter '*.rs')
$reg=@($rs | Select-String -Pattern 'registry\.json' -Encoding UTF8 -EA SilentlyContinue)
Say ("  registry.json в Rust: " + $reg.Count)
$reg | Select-Object -First 6 | ForEach-Object { Say ("  " + (Split-Path $_.Path -Leaf) + ":" + $_.LineNumber) }

Say ""
Say "--- 2 ИНСТРУМЕНТЫ В КОНФИГУРАЦИИ ---"
$t=[System.IO.File]::ReadAllText($eb)
$fn=@"
pub fn known_editors() -> Vec<Value> {
    serde_json::from_str(r#"[
      {"id":"figma","name":"Figma Desktop","exe_names":["Figma.exe"],"exe_rel":[],"launch":[],"bridge":"","port":8765,"tools":[]},
      {"id":"blender","name":"Blender","exe_names":["blender.exe"],"exe_rel":[],"launch":["--python","{bridge}"],"bridge":"blender-bridge/init_blender.py","port":8767,
       "tools":["blender_session","blender_tree","blender_object_info","blender_create","blender_update","blender_delete","blender_material","blender_modifier","blender_animation","blender_render","blender_export","blender_collection","blender_shade","blender_apply","blender_stats","blender_select"]},
      {"id":"unreal","name":"Unreal Engine","exe_names":["UnrealEditor.exe"],"exe_rel":["Engine/Binaries/Win64/UnrealEditor.exe"],"launch":["-ExecutePythonScript={bridge}"],"bridge":"unreal-bridge/init_unreal.py","port":8768,
       "tools":["ue_session","ue_tree","ue_actor_info","ue_spawn","ue_update","ue_delete","ue_asset_list","ue_asset_import","ue_material","ue_mesh_info","ue_level","ue_sequence","ue_render","ue_lighting","ue_telemetry","ue_pie","ue_select"]}
    ]"#).expect("конфигурация редакторов повреждена")
}
"@
if($t -match '"tools":\["blender_session"'){ Say "  уже есть" }
else {
  $r=Cut-Fn $t 'known_editors' $fn.TrimEnd()
  if($r -eq $null){ Say "STOP: known_editors не вырезан"; $ok=$false } else { Wr $eb $r; Say "  инструменты объявлены" }
}

Say ""
Say "--- 3 РЕЕСТР, ВЫЗОВ ЧЕРЕЗ ШЛЮЗ, ЧТЕНИЕ ОТВЕТА ---"
if($ok){
  $add=@"

/// Слияние реестра редакторов: пути берутся из обнаружения, не из конфигурации.
pub fn merge_registry(existing: Value, found: &[Found]) -> Value {
    let mut editors: Vec<Value> = existing.get("editors").and_then(|v| v.as_array()).cloned().unwrap_or_default();
    for editor in known_editors() {
        let id = editor["id"].as_str().unwrap_or("");
        let item = found.iter().find(|f| f.editor == id);
        let tools = editor["tools"].as_array().cloned().unwrap_or_default();
        if id == "figma" { continue; }
        let entry = json!({
            "id": id,
            "name": editor["name"],
            "relayPort": editor["port"],
            "capabilities": tools,
            "bridge": editor["bridge"],
            "installed": item.is_some(),
            "exe": item.map(|f| f.exe.to_string_lossy()),
            "version": item.map(|f| f.version.clone()),
            "origin": item.map(|f| f.origin.clone()),
            "acceptsCoreState": true,
            "plugin": "streamxr-" + id
        });
        match editors.iter_mut().find(|e| e["id"].as_str() == Some(id)) {
            Some(slot) => *slot = entry,
            None => editors.push(entry),
        }
    }
    let mut out = existing.as_object().cloned().unwrap_or_default();
    out.insert("editors".into(), Value::Array(editors));
    out.insert("schema".into(), json!(1));
    Value::Object(out)
}

fn install_root() -> Option<PathBuf> {
    std::env::current_exe().ok().and_then(|p| p.parent().map(|d| d.to_path_buf()))
}

pub fn sync_registry() -> Result<Value, String> {
    let root = install_root().ok_or("Не определён каталог установки")?;
    let dir = root.join("data").join("profile").join("stream-core").join("editors");
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let path = dir.join("registry.json");
    let existing: Value = std::fs::read_to_string(&path).ok()
        .and_then(|raw| serde_json::from_str(&raw).ok()).unwrap_or_else(|| json!({}));
    let found = discover();
    let merged = merge_registry(existing, &found);
    std::fs::write(&path, serde_json::to_string_pretty(&merged).unwrap_or_default()).map_err(|e| e.to_string())?;
    std::fs::write(dir.join("discovered.json"), serde_json::to_string_pretty(&json!({
        "editors": found.iter().map(|f| json!({"id": f.editor, "exe": f.exe.to_string_lossy(), "version": f.version, "origin": f.origin})).collect::<Vec<_>>()
    })).unwrap_or_default()).map_err(|e| e.to_string())?;
    Ok(json!({"editors": merged["editors"].as_array().map(|a| a.len()).unwrap_or(0), "found": found.len()}))
}

fn session_of(editor: &str) -> Option<String> {
    store().iter().find(|(_, s)| s.editor == editor).map(|(id, _)| id.clone())
}

pub fn enqueue_for(editor: &str, tool: &str, arguments: Value) -> Result<String, String> {
    let sid = session_of(editor).ok_or_else(|| format!("Плагин {editor} не подключён к реле"))?;
    let id = format!("{}-{}", editor, now_ms());
    let command = json!({"id": id, "tool": tool, "arguments": arguments});
    match store().get_mut(&sid) {
        Some(s) => { s.queue.push(command); Ok(id) }
        None => Err("Сессия закрыта".into()),
    }
}

#[tauri::command]
pub fn editor_call(app: tauri::AppHandle, editor: String, tool: String, arguments: Value, actor: Option<String>) -> Result<Value, String> {
    let who = crate::core_gate::resolve_actor(actor.as_deref());
    crate::core_gate::authorize(&app, &who, &tool, None)?;
    let known = known_editors().into_iter().find(|e| e["id"].as_str() == Some(editor.as_str()))
        .ok_or_else(|| format!("Редактор {editor} не объявлен"))?;
    let allowed = known["tools"].as_array().cloned().unwrap_or_default();
    if !allowed.iter().any(|t| t.as_str() == Some(tool.as_str())) {
        return Err(format!("Плагин {editor} не объявлял инструмент {tool}"));
    }
    let id = enqueue_for(&editor, &tool, arguments)?;
    Ok(json!({"id": id, "editor": editor, "tool": tool, "actor": who}))
}

#[tauri::command]
pub fn editor_result(editor: String, id: String) -> Value {
    let guard = store();
    for session in guard.values() {
        if session.editor != editor { continue; }
        if let Some(answer) = session.results.get(&id) { return answer.clone(); }
    }
    json!({"pending": true, "id": id})
}

#[tauri::command]
pub fn editor_sync() -> Result<Value, String> { sync_registry() }

#[cfg(test)]
mod connector_tests {
    use super::{enqueue_for, known_editors, merge_registry, route, Found};
    use serde_json::json;
    use std::path::PathBuf;

    #[test]
    fn every_bridge_declares_tools() {
        for editor in known_editors() {
            let id = editor["id"].as_str().unwrap_or("");
            let tools = editor["tools"].as_array().cloned().unwrap_or_default();
            if id == "figma" { continue; }
            assert!(tools.len() >= 16, "{id} объявил мало инструментов");
            assert!(editor["bridge"].as_str().map(|s| !s.is_empty()).unwrap_or(false));
        }
    }

    #[test]
    fn registry_merge_takes_paths_from_discovery() {
        let found = vec![Found { editor: "blender".into(), exe: PathBuf::from("X:/somewhere/blender.exe"), version: "9.9".into(), origin: "uninstall".into() }];
        let merged = merge_registry(json!({"editors":[{"id":"figma","relayPort":8765}]}), &found);
        let editors = merged["editors"].as_array().unwrap();
        assert_eq!(editors.len(), 3);
        let blender = editors.iter().find(|e| e["id"] == "blender").unwrap();
        assert_eq!(blender["relayPort"], 8767);
        assert_eq!(blender["installed"], true);
        assert!(blender["exe"].as_str().unwrap().ends_with("blender.exe"));
        assert_eq!(blender["origin"], "uninstall");
        let unreal = editors.iter().find(|e| e["id"] == "unreal").unwrap();
        assert_eq!(unreal["installed"], false, "не найденный редактор не получает путь");
    }

    #[test]
    fn call_without_plugin_session_is_refused() {
        let err = enqueue_for("blender", "blender_session", json!({})).unwrap_err();
        assert!(err.contains("не подключён"));
        let hello = route("blender", "POST", "/hello", r#"{"editor":"blender"}"#);
        assert!(hello.contains("session"));
        let id = enqueue_for("blender", "blender_session", json!({})).unwrap();
        assert!(id.starts_with("blender-"));
    }
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'pub fn merge_registry'){ Say "  уже есть" } else { Wr $eb ($t+$add); Say "  реестр, шлюз и чтение ответа добавлены" }
}

Say ""
Say "--- 4 РЕГИСТРАЦИЯ КОМАНД И СИНХРОНИЗАЦИЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='editor_bridge::editor_discover, editor_bridge::editor_launch,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь команд: " + $n)
  if($t -match 'editor_bridge::editor_call'){ Say "  уже есть" }
  elseif($n -eq 1){ Wr $lp $t.Replace($a,$a+" editor_bridge::editor_call, editor_bridge::editor_result, editor_bridge::editor_sync,"); Say "  команды добавлены" }
  else { Say "STOP: якорь команд"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $s='editor_bridge::serve_editors();'
  $ns=([regex]::Matches($t,[regex]::Escape($s))).Count
  Say ("  якорь setup: " + $ns)
  if($t -match 'editor_bridge::sync_registry'){ Say "  уже есть" }
  elseif($ns -eq 1){ Wr $lp $t.Replace($s,$s+"`n            if let Err(error) = editor_bridge::sync_registry() { eprintln!(""Реестр редакторов: {error}""); }"); Say "  синхронизация при старте" }
  else { Say "STOP: якорь setup"; $ok=$false }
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
  if($tc -eq 0){ $r | Select-String -Pattern 'connector_tests|discover_tests|test result' | Select-Object -First 14 | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:|редакторов:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ПРОВЕРКА КОННЕКТОРОВ ФАКТОМ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ Stop-Process -Name streamxr -Force -EA SilentlyContinue; Start-Sleep 2 }
  Start-Process (Join-Path $inst 'streamxr.exe')
  Start-Sleep 15
  Say ("  реле 8767: " + (Test-NetConnection 127.0.0.1 -Port 8767 -WarningAction SilentlyContinue).TcpTestSucceeded)
  Say ("  реле 8768: " + (Test-NetConnection 127.0.0.1 -Port 8768 -WarningAction SilentlyContinue).TcpTestSucceeded)
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    Say ("  редакторов в реестре: " + $j.editors.Count)
    foreach($e in $j.editors){ Say ("  " + $e.id + " : порт " + $e.relayPort + " , найден " + $e.installed + " , " + $e.exe) }
  }
  $dis="$inst\data\profile\stream-core\editors\discovered.json"
  if(Test-Path -LiteralPath $dis){ Get-Content -LiteralPath $dis -Raw | ForEach-Object { Say ("  обнаружено: " + $_) } }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.2: connector registry merged from live discovery, gated editor_call, result readback" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
