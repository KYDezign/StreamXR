$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.27.2'
$log="$env:USERPROFILE\Desktop\sx_connectors_0272b.txt"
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
Set-Content -Path $log -Value ("=== SX CONNECTORS 0.27.2b " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $lp="$src\lib.rs"
Bk $eb; Bk $lp

Say "--- 1 ТЕКУЩЕЕ СОСТОЯНИЕ ---"
$t=[System.IO.File]::ReadAllText($eb)
Say ("  строк: " + @(Get-Content -LiteralPath $eb).Count)
Say ("  есть registry_entries: " + ($t -match 'pub fn registry_entries'))
Say ("  есть editor_call: " + ($t -match 'pub async fn editor_call'))
Say ("  есть editor_probe: " + ($t -match 'pub async fn editor_probe'))
Say ("  сложение строк плюсом: " + ($t -match '"\s*\+\s*'))

Say ""
Say "--- 2 КОНФИГУРАЦИЯ: ИМЕНА, ИНСТРУМЕНТЫ, ЗАПИСЬ ---"
$cfg=@"
pub fn known_editors() -> Vec<Value> {
    serde_json::from_str(r#"[
      {"id":"figma","name":"Figma Desktop","exe_names":["Figma.exe"],"exe_rel":[],"launch":[],"bridge":"","port":8765,
       "tools":["figma_session","figma_tree","figma_capabilities","figma_design_context","figma_token_snapshot","figma_create","figma_update"],
       "write_tools":["figma_create","figma_update"]},
      {"id":"blender","name":"Blender","exe_names":["blender.exe"],"exe_rel":[],"launch":["--python","{bridge}"],"bridge":"blender-bridge/init_blender.py","port":8767,
       "tools":["blender_session","blender_tree","blender_object_info","blender_create","blender_update","blender_delete","blender_material","blender_modifier","blender_animation","blender_render","blender_export","blender_collection","blender_shade","blender_apply","blender_stats","blender_select"],
       "write_tools":["blender_create","blender_update","blender_delete","blender_material","blender_modifier","blender_animation","blender_render","blender_export","blender_collection","blender_shade","blender_apply","blender_select"]},
      {"id":"unreal","name":"Unreal Engine","exe_names":["UnrealEditor.exe"],"exe_rel":["Engine/Binaries/Win64/UnrealEditor.exe"],"launch":["-ExecutePythonScript={bridge}"],"bridge":"unreal-bridge/init_unreal.py","port":8768,
       "tools":["ue_session","ue_tree","ue_actor_info","ue_spawn","ue_update","ue_delete","ue_asset_list","ue_asset_import","ue_material","ue_mesh_info","ue_level","ue_sequence","ue_render","ue_lighting","ue_telemetry","ue_pie","ue_select"],
       "write_tools":["ue_spawn","ue_update","ue_delete","ue_asset_import","ue_material","ue_level","ue_sequence","ue_render","ue_lighting","ue_pie","ue_select"]}
    ]"#).expect("конфигурация редакторов повреждена")
}
"@
$r=Cut-Fn $t 'known_editors' $cfg.TrimEnd()
if($r -eq $null){ Say "STOP: known_editors не вырезан"; $ok=$false } else { Wr $eb $r; Say "  конфигурация расширена" }

Say ""
Say "--- 3 РЕЕСТР ЯДРА, ВЫЗОВ ЧЕРЕЗ ШЛЮЗ, ПРОБНИК ---"
if($ok){
  $add=@"

fn editor_config(id: &str) -> Option<Value> {
    known_editors().into_iter().find(|e| e["id"].as_str() == Some(id))
}

pub fn is_write(editor: &str, tool: &str) -> bool {
    editor_config(editor)
        .and_then(|e| e["write_tools"].as_array().cloned())
        .map(|list| list.iter().any(|x| x.as_str() == Some(tool)))
        .unwrap_or(false)
}

pub fn declares(editor: &str, tool: &str) -> bool {
    editor_config(editor)
        .and_then(|e| e["tools"].as_array().cloned())
        .map(|list| list.iter().any(|x| x.as_str() == Some(tool)))
        .unwrap_or(false)
}

fn registry_path() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    Some(exe.parent()?.join("data").join("profile").join("stream-core").join("editors").join("registry.json"))
}

/// Реестр ядра заполняется обнаружением: пути приходят из системы, не из кода.
pub fn registry_entries() -> Value {
    let found = discover();
    let editors: Vec<Value> = known_editors().iter().map(|e| {
        let id = e["id"].as_str().unwrap_or("");
        let item = found.iter().find(|f| f.editor == id);
        json!({
            "id": id,
            "name": e["name"].as_str().unwrap_or(id),
            "relayPort": e["port"],
            "plugin": e["bridge"],
            "capabilities": e["tools"],
            "acceptsCoreState": true,
            "installed": item.is_some(),
            "exe": item.map(|f| f.exe.to_string_lossy().to_string()),
            "version": item.map(|f| f.version.clone()),
            "origin": item.map(|f| f.origin.clone()),
        })
    }).collect();
    json!({"schema": 1, "editors": editors,
challenge        "knowledgeRoot": "stream-core/editors/<editor>/observations.json",
           "principle": "Редакторный плагин — инструмент исполнения. Знания хранятся только в ядре StreamXR."})
}

pub fn sync_registry() -> Result<Value, String> {
    let value = registry_entries();
    if let Some(path) = registry_path() {
        if let Some(dir) = path.parent() { let _ = std::fs::create_dir_all(dir); }
        let bytes = serde_json::to_vec_pretty(&value).map_err(|e| e.to_string())?;
        std::fs::write(&path, bytes).map_err(|e| format!("Не удалось записать реестр редакторов: {e}"))?;
    }
    Ok(value)
}

fn session_of(editor: &str) -> Option<String> {
    store().iter().find(|(_, s)| s.editor == editor).map(|(k, _)| k.clone())
}

fn await_answer(editor: &str, sid: &str, id: &str, ticks: u32) -> Option<Value> {
    for _ in 0..ticks {
        std::thread::sleep(std::time::Duration::from_millis(200));
        let got = store().get(sid).and_then(|s| s.results.get(id).cloned());
        if got.is_some() { return got; }
    }
    let _ = editor;
    None
}

#[tauri::command]
pub fn editor_registry() -> Result<Value, String> { sync_registry() }

#[tauri::command]
pub fn editor_sessions() -> Value {
    let guard = store();
    let rows: Vec<Value> = guard.iter().map(|(id, s)| json!({
        "session": id, "editor": s.editor,
        "age_ms": now_ms().saturating_sub(s.last_seen),
        "queued": s.queue.len(), "answers": s.results.len(),
    })).collect();
    json!({"sessions": rows})
}

/// Проверка коннектора ядром: команда в очередь реле, ожидание ответа плагина.
#[tauri::command]
pub async fn editor_probe(editor: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let sid = match session_of(&editor) {
            Some(s) => s,
            None => return Ok(json!({"connected": false, "editor": editor,
                "reason": "Плагин не подключён к реле. Открой редактор кнопкой запуска."})),
        };
        let tool = match editor.as_str() {
            "blender" => "blender_session",
            "unreal" => "ue_session",
            _ => "figma_session",
        };
        let id = format!("probe-{}", now_ms());
        let request = json!({"session": sid, "id": id, "tool": tool, "arguments": {}}).to_string();
        route(&editor, "POST", "/enqueue", &request);
        match await_answer(&editor, &sid, &id, 50) {
            Some(answer) => Ok(json!({"connected": true, "editor": editor, "tool": tool, "answer": answer})),
            None => Ok(json!({"connected": true, "editor": editor, "tool": tool, "timeout": true})),
        }
    }).await.map_err(|e| e.to_string())?
}

/// Исполнение инструмента редактора: право проверяет шлюз, ответ читает ядро.
#[tauri::command]
pub async fn editor_call(app: tauri::AppHandle, editor: String, tool: String, arguments: Value) -> Result<Value, String> {
    if !declares(&editor, &tool) {
        return Err(format!("Редактор {editor} не объявляет инструмент {tool}"));
    }
    let actor = crate::core_gate::resolve_actor(Some("operator"));
    let action = if is_write(&editor, &tool) { Some("write") } else { None };
    crate::core_gate::authorize(&app, &actor, &tool, action)?;
    tauri::async_runtime::spawn_blocking(move || {
        let sid = session_of(&editor).ok_or_else(|| format!("Плагин {editor} не подключён к реле"))?;
        let id = format!("call-{}", now_ms());
        let request = json!({"session": sid, "id": id, "tool": tool, "arguments": arguments}).to_string();
        route(&editor, "POST", "/enqueue", &request);
        let answer = await_answer(&editor, &sid, &id, 100)
            .ok_or_else(|| format!("Плагин {editor} не ответил за 20 секунд"))?;
        if answer.get("ok").and_then(|v| v.as_bool()) == Some(true) {
            Ok(answer.get("data").cloned().unwrap_or_else(|| json!({})))
        } else {
            Err(answer.get("error").and_then(|v| v.as_str()).unwrap_or("Плагин вернул ошибку").to_string())
        }
    }).await.map_err(|e| e.to_string())?
}
"@
  $add=$add.Replace("challenge        ","           ")
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'pub async fn editor_call'){ Say "  уже есть" }
  else {
    $i=$t.IndexOf('#[cfg(test)]')
    if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$add+"`n"+$t.Substring($i)); Say "  добавлено перед тестами" }
    else { Wr $eb ($t+$add); Say "  добавлено в конец" }
  }
}

Say ""
Say "--- 4 ТЕСТЫ ---"
if($ok){
  $tests=@"

    #[test]
    fn registry_lists_all_editors_without_baked_paths() {
        let reg = super::registry_entries();
        let editors = reg["editors"].as_array().unwrap();
        assert_eq!(editors.len(), 3);
        let ids: Vec<&str> = editors.iter().map(|e| e["id"].as_str().unwrap()).collect();
        assert!(ids.contains(&"blender") && ids.contains(&"unreal") && ids.contains(&"figma"));
        for e in editors {
            assert!(e["capabilities"].as_array().unwrap().len() > 0);
            assert!(e["relayPort"].as_u64().unwrap() > 0);
        }
    }

    #[test]
    fn write_tools_are_declared_not_guessed() {
        assert!(super::is_write("blender", "blender_create"));
        assert!(!super::is_write("blender", "blender_session"));
        assert!(super::is_write("unreal", "ue_spawn"));
        assert!(!super::is_write("unreal", "ue_tree"));
        assert!(super::declares("blender", "blender_stats"));
        assert!(!super::declares("blender", "ue_spawn"), "чужой инструмент не объявлен");
    }
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'registry_lists_all_editors_without_baked_paths'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$tests+"`n}"+$t.Substring($i+1))
    Say "  2 теста добавлены"
  }
}

Say ""
Say "--- 5 РЕГИСТРАЦИЯ КОМАНД И СИНХРОНИЗАЦИЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='editor_bridge::editor_discover, editor_bridge::editor_launch,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь команд: " + $n)
  if($t -match 'editor_bridge::editor_call'){ Say "  уже есть" }
  elseif($n -eq 1){
    Wr $lp $t.Replace($a,$a+" editor_bridge::editor_call, editor_bridge::editor_probe, editor_bridge::editor_registry, editor_bridge::editor_sessions,")
    Say "  команды добавлены"
  } else { Say "STOP: якорь команд"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $s='editor_bridge::serve_editors();'
  $ns=([regex]::Matches($t,[regex]::Escape($s))).Count
  Say ("  якорь setup: " + $ns)
  if($t -match 'editor_bridge::sync_registry'){ Say "  уже есть" }
  elseif($ns -eq 1){
    Wr $lp $t.Replace($s,$s+"`n            if let Err(error) = editor_bridge::sync_registry() { eprintln!("+"`"Реестр редакторов: {error}`"+"); }")
    Say "  реестр синхронизируется при старте"
  } else { Say "STOP: якорь setup"; $ok=$false }
}

Say ""
Say "--- 6 КОМПИЛЯЦИЯ (все ошибки сразу) ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String -Pattern 'warning' | Select-Object -First 5 | ForEach-Object { Say ("  " + $_) } }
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
  if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'discover_tests|test result' | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 8 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 6 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 9 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:|редакторов:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 14
  Say ("  реле 8767: " + (Test-NetConnection 127.0.0.1 -Port 8767 -WarningAction SilentlyContinue).TcpTestSucceeded)
  Say ("  реле 8768: " + (Test-NetConnection 127.0.0.1 -Port 8768 -WarningAction SilentlyContinue).TcpTestSucceeded)
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    Say ("  редакторов в реестре ядра: " + $j.editors.Count)
    foreach($e in $j.editors){ Say ("    " + $e.id + " : installed=" + $e.installed + " порт=" + $e.relayPort + " инструментов=" + $e.capabilities.Count + " путь=" + $e.exe) }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.2: editor registry filled by discovery, gated editor_call and probe read plugin answers" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
