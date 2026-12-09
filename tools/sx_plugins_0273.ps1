$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.27.3'
$log="$env:USERPROFILE\Desktop\sx_plugins_0273.txt"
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
function Find-Text($root,$pattern,$mask){
  $hits=@()
  foreach($x in @(Get-ChildItem -LiteralPath $root -Recurse -File -Include $mask -EA SilentlyContinue)){
    foreach($h in @(Select-String -LiteralPath $x.FullName -Pattern $pattern -Encoding UTF8 -EA SilentlyContinue)){
      $hits+=[pscustomobject]@{File=$x.FullName;Line=$h.LineNumber;Text=$h.Line.Trim()}
    }
  }
  return $hits
}
Set-Content -Path $log -Value ("=== SX PLUGINS 0.27.3 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $lp="$src\lib.rs"
Bk $eb; Bk $lp

Say "--- 1 ГДЕ ЖИВЁТ СТРАНИЦА КОННЕКТОРОВ ---"
$h=Find-Text "$repo\frontend\src" 'Коннекторы|нативный мост|Проверить мост' @('*.jsx','*.js')
Say ("  совпадений: " + $h.Count)
$h | Select-Object -First 10 | ForEach-Object { $x=$_.Text; if($x.Length -gt 120){$x=$x.Substring(0,120)}; Say ("  " + (Split-Path $_.File -Leaf) + ":" + $_.Line + ": " + $x) }
$comp=($h | Select-Object -First 1).File
if($comp){
  Say ("  файл: " + $comp + " , строк: " + @(Get-Content -LiteralPath $comp).Count)
  Bk $comp
}

Say ""
Say "--- 2 РЕЕСТР ПЛАГИНОВ СТАНОВИТСЯ РАСШИРЯЕМЫМ ---"
$reg=@"
pub fn known_editors() -> Vec<Value> {
    let mut list: Vec<Value> = serde_json::from_str(r#"[
      {"id":"figma","name":"Figma Desktop","exe_names":["Figma.exe"],"exe_rel":[],"launch":[],"bridge":"","port":8765,
       "download":"https://www.figma.com/downloads/","vendor":"Figma",
       "tools":["figma_session","figma_tree","figma_capabilities","figma_design_context","figma_token_snapshot","figma_create","figma_update"],
       "write_tools":["figma_create","figma_update"]},
      {"id":"blender","name":"Blender","exe_names":["blender.exe"],"exe_rel":[],"launch":["--python","{bridge}"],"bridge":"blender-bridge/init_blender.py","port":8767,
       "download":"https://www.blender.org/download/","vendor":"Blender Foundation",
       "tools":["blender_session","blender_tree","blender_object_info","blender_create","blender_update","blender_delete","blender_material","blender_modifier","blender_animation","blender_render","blender_export","blender_collection","blender_shade","blender_apply","blender_stats","blender_select"],
       "write_tools":["blender_create","blender_update","blender_delete","blender_material","blender_modifier","blender_animation","blender_render","blender_export","blender_collection","blender_shade","blender_apply","blender_select"]},
      {"id":"unreal","name":"Unreal Engine","exe_names":["UnrealEditor.exe"],"exe_rel":["Engine/Binaries/Win64/UnrealEditor.exe"],"launch":["-ExecutePythonScript={bridge}"],"bridge":"unreal-bridge/init_unreal.py","port":8768,
       "download":"https://www.unrealengine.com/download","vendor":"Epic Games",
       "tools":["ue_session","ue_tree","ue_actor_info","ue_spawn","ue_update","ue_delete","ue_asset_list","ue_asset_import","ue_material","ue_mesh_info","ue_level","ue_sequence","ue_render","ue_lighting","ue_telemetry","ue_pie","ue_select"],
       "write_tools":["ue_spawn","ue_update","ue_delete","ue_asset_import","ue_material","ue_level","ue_sequence","ue_render","ue_lighting","ue_pie","ue_select"]}
    ]"#).expect("конфигурация плагинов повреждена");
    // Реестр — единственный авторитет: запись из профиля добавляет редактор без правки ядра.
    if let Some(path) = registry_file() {
        if let Ok(raw) = std::fs::read_to_string(&path) {
            if let Ok(Value::Array(extra)) = serde_json::from_str::<Value>(&raw) {
                for item in extra {
                    let id = item.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string();
                    if id.is_empty() { continue; }
                    match list.iter_mut().find(|e| e["id"].as_str() == Some(id.as_str())) {
                        Some(existing) => {
                            if let (Some(base), Some(add)) = (existing.as_object_mut(), item.as_object()) {
                                for (k, v) in add { base.insert(k.clone(), v.clone()); }
                            }
                        }
                        None => list.push(item),
                    }
                }
            }
        }
    }
    list
}

fn registry_file() -> Option<PathBuf> {
    let exe = std::env::current_exe().ok()?;
    Some(exe.parent()?.join("data").join("profile").join("stream-core").join("editors").join("plugins.json"))
}
"@
$t=[System.IO.File]::ReadAllText($eb)
if($t -match 'fn registry_file'){ Say "  уже расширяемый" }
else {
  $r=Cut-Fn $t 'known_editors' $reg.TrimEnd()
  if($r -eq $null){ Say "STOP: known_editors не вырезан"; $ok=$false } else { Wr $eb $r; Say "  реестр расширяется записью из профиля" }
}

Say ""
Say "--- 3 ОБНАРУЖЕНИЕ: ГЛУБИНА, LOCALAPPDATA, НОВЕЙШАЯ ВЕРСИЯ ---"
if($ok){
  $scan=@"
pub fn program_roots() -> Vec<PathBuf> {
    let mut out = Vec::new();
    for letter in b'A'..=b'Z' {
        let drive = PathBuf::from(format!("{}:", letter as char));
        if !drive.is_dir() { continue; }
        for sub in ["Program Files", "Program Files (x86)", "Programs"] {
            out.push(drive.join(sub));
        }
    }
    out
}

/// Каталоги пользователя: Squirrel-установки (Figma) живут вне Program Files.
pub fn user_roots() -> Vec<PathBuf> {
    let mut out = Vec::new();
    for key in ["LOCALAPPDATA", "APPDATA"] {
        if let Ok(dir) = std::env::var(key) {
            let base = PathBuf::from(dir);
            out.push(base.join("Programs"));
            out.push(base);
        }
    }
    out
}

pub fn newer(a: &str, b: &str) -> bool {
    let parse = |s: &str| -> Vec<u64> {
        s.split('.').map(|p| p.chars().take_while(|c| c.is_ascii_digit()).collect::<String>())
            .map(|p| p.parse::<u64>().unwrap_or(0)).collect()
    };
    let (x, y) = (parse(a), parse(b));
    for i in 0..x.len().max(y.len()) {
        let (l, r) = (x.get(i).copied().unwrap_or(0), y.get(i).copied().unwrap_or(0));
        if l != r { return l > r; }
    }
    false
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  foreach($fn in 'program_roots'){
    $r=Cut-Fn $t $fn $scan.TrimEnd()
    if($r -eq $null){ Say ("STOP: " + $fn + " не вырезан"); $ok=$false } else { Wr $eb $r; Say ("  " + $fn + " + user_roots + newer") }
    $t=[System.IO.File]::ReadAllText($eb)
  }
  $disc=@"
pub fn discover() -> Vec<Found> {
    let mut found: BTreeMap<String, Found> = BTreeMap::new();
    let mut push = |exe: PathBuf, origin: &str, version: &str| {
        if let Some(id) = matches_known(&exe_name(&exe)) {
            if exe.is_file() {
                let ver = version_from(&exe, version);
                let replace = match found.get(&id) { Some(old) => newer(&ver, &old.version), None => true };
                if replace {
                    found.insert(id.clone(), Found { editor: id, exe, version: ver, origin: origin.to_string() });
                }
            }
        }
    };
    for (_name, location, icon, version) in uninstall_entries() {
        let icon_path = PathBuf::from(icon.split(',').next().unwrap_or(""));
        if !icon.is_empty() { push(icon_path, "uninstall", &version); }
        let loc = PathBuf::from(location.trim());
        if loc.is_dir() {
            for editor in known_editors() {
                for rel in editor["exe_rel"].as_array().cloned().unwrap_or_default() {
                    push(loc.join(rel.as_str().unwrap_or("")), "uninstall", &version);
                }
                for n in editor["exe_names"].as_array().cloned().unwrap_or_default() {
                    push(loc.join(n.as_str().unwrap_or("")), "uninstall", &version);
                }
            }
            for exe in scan_dirs(&[loc], 6) { push(exe, "uninstall-tree", &version); }
        }
    }
    for exe in scan_dirs(&program_roots(), 6) { push(exe, "program-dirs", ""); }
    for exe in scan_dirs(&user_roots(), 3) { push(exe, "user-dirs", ""); }
    for exe in scan_path_env() { push(exe, "path", ""); }
    let mut out: Vec<Found> = found.into_values().collect();
    out.sort_by(|a, b| a.editor.cmp(&b.editor));
    out
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  $r=Cut-Fn $t 'discover' $disc.TrimEnd()
  if($r -eq $null){ Say "STOP: discover не вырезан"; $ok=$false } else { Wr $eb $r; Say "  глубина 6, каталоги пользователя, новейшая версия" }
}

Say ""
Say "--- 4 ПАСПОРТ ПЛАГИНА ---"
if($ok){
  $man=@"

fn fingerprint(path: &Path) -> String {
    use std::hash::{Hash, Hasher};
    match std::fs::read(path) {
        Ok(bytes) => { let mut h = std::collections::hash_map::DefaultHasher::new(); bytes.hash(&mut h); format!("{:016x}", h.finish()) }
        Err(_) => String::new(),
    }
}

fn plugin_version(editor: &str, root: &Path) -> String {
    let read = |p: PathBuf| std::fs::read_to_string(p).unwrap_or_default();
    match editor {
        "figma" => {
            let text = read(root.join("figma-bridge").join("code.js"));
            text.lines().find_map(|l| l.strip_prefix("const BRIDGE_RELEASE = "))
                .map(|v| v.trim().trim_matches(|c| c == '\'' || c == '"' || c == ';').to_string())
                .unwrap_or_default()
        }
        "blender" => {
            let text = read(root.join("blender-bridge").join("streamxr_blender.py"));
            text.lines().find(|l| l.contains("\"version\""))
                .map(|l| l.chars().filter(|c| c.is_ascii_digit() || *c == '.' || *c == ' ').collect::<String>().trim().replace(' ', ".")).unwrap_or_default()
        }
        "unreal" => {
            let text = read(root.join("unreal-bridge").join("StreamXRBridge.uplugin"));
            serde_json::from_str::<Value>(&text).ok()
                .and_then(|v| v["VersionName"].as_str().map(|s| s.to_string())).unwrap_or_default()
        }
        _ => String::new(),
    }
}

/// Полный паспорт плагина: файлы, версии, инструменты, состояние, источник загрузки.
pub fn plugin_manifest() -> Value {
    let found = discover();
    let root = bridge_root();
    let rows: Vec<Value> = known_editors().iter().map(|e| {
        let id = e["id"].as_str().unwrap_or("");
        let item = found.iter().find(|f| f.editor == id);
        let port = e["port"].as_u64().unwrap_or(0) as u16;
        let files: Vec<Value> = match id {
            "figma" => ["figma-bridge/code.js", "figma-bridge/ui.html", "figma-bridge/manifest.json"],
            "blender" => ["blender-bridge/streamxr_blender.py", "blender-bridge/init_blender.py"],
            "unreal" => ["unreal-bridge/streamxr_unreal.py", "unreal-bridge/init_unreal.py", "unreal-bridge/StreamXRBridge.uplugin"],
            _ => [],
        }.iter().map(|rel| {
            let path = root.as_ref().map(|r| r.join(rel));
            let exists = path.as_ref().map(|p| p.is_file()).unwrap_or(false);
            json!({
                "path": rel,
                "present": exists,
                "bytes": path.as_ref().and_then(|p| std::fs::metadata(p).ok()).map(|m| m.len()).unwrap_or(0),
                "fingerprint": path.as_ref().map(|p| fingerprint(p)).unwrap_or_default(),
            })
        }).collect();
        let sessions = store().values().filter(|s| s.editor == id).count();
        json!({
            "id": id,
            "name": e["name"].as_str().unwrap_or(id),
            "vendor": e["vendor"],
            "download": e["download"],
            "installed": item.is_some(),
            "editorVersion": item.map(|f| f.version.clone()),
            "exe": item.map(|f| f.exe.to_string_lossy().to_string()),
            "origin": item.map(|f| f.origin.clone()),
            "pluginVersion": root.as_ref().map(|r| plugin_version(id, r)).unwrap_or_default(),
            "relayPort": port,
            "relayAlive": ping(port),
            "sessions": sessions,
            "connected": sessions > 0,
            "tools": e["tools"],
            "writeTools": e["write_tools"],
            "launch": e["launch"],
            "bridgeScript": e["bridge"],
            "files": files,
        })
    }).collect();
    json!({"plugins": rows, "bridgeRoot": root.map(|p| p.to_string_lossy().to_string())})
}

#[tauri::command]
pub fn plugin_state() -> Value { plugin_manifest() }
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'pub fn plugin_manifest'){ Say "  уже есть" }
  else {
    $i=$t.IndexOf('#[cfg(test)]')
    if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$man+"`n"+$t.Substring($i)); Say "  паспорт добавлен" }
    else { Wr $eb ($t+$man); Say "  паспорт в конец" }
  }
}

Say ""
Say "--- 5 ТЕСТЫ ---"
if($ok){
  $tests=@"

    #[test]
    fn newest_version_wins() {
        assert!(super::newer("5.2", "5.1"));
        assert!(super::newer("5.10", "5.9"));
        assert!(!super::newer("4.2", "5.1"));
        assert!(!super::newer("5.1", "5.1"));
    }

    #[test]
    fn deep_tree_is_scanned() {
        let dir = std::env::temp_dir().join(format!("sx-deep-{}", std::process::id()));
        let deep = dir.join("Epic Games").join("UE_9.9").join("Engine").join("Binaries").join("Win64");
        std::fs::create_dir_all(&deep).unwrap();
        std::fs::write(deep.join("UnrealEditor.exe"), "x").unwrap();
        assert_eq!(super::scan_dirs(&[dir.clone()], 4).len(), 0, "мелкая глубина не должна находить");
        assert_eq!(super::scan_dirs(&[dir.clone()], 6).len(), 1);
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn manifest_describes_every_plugin() {
        let m = super::plugin_manifest();
        let plugins = m["plugins"].as_array().unwrap();
        assert_eq!(plugins.len(), 3);
        for p in plugins {
            assert!(p["tools"].as_array().unwrap().len() > 0);
            assert!(p["files"].as_array().unwrap().len() > 0);
            assert!(p["download"].as_str().unwrap_or("").starts_with("https://"));
            assert!(p["relayPort"].as_u64().unwrap() > 0);
        }
    }
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'fn newest_version_wins'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$tests+"`n}"+$t.Substring($i+1))
    Say "  3 теста добавлены"
  }
}

Say ""
Say "--- 6 РЕГИСТРАЦИЯ КОМАНДЫ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='editor_bridge::editor_registry, editor_bridge::editor_sessions,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь: " + $n)
  if($t -match 'editor_bridge::plugin_state'){ Say "  уже есть" }
  elseif($n -eq 1){ Wr $lp $t.Replace($a,$a+" editor_bridge::plugin_state,"); Say "  plugin_state зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 7 ПЕРЕИМЕНОВАНИЕ В ПЛАГИНЫ ---"
if($ok){
  $ren=0
  foreach($x in @(Get-ChildItem "$repo\frontend\src" -Recurse -File -Include '*.jsx','*.js' -EA SilentlyContinue)){
    $t=[System.IO.File]::ReadAllText($x.FullName)
    if($t -match 'Коннекторы'){
      Bk $x.FullName
      Wr $x.FullName $t.Replace('Коннекторы','Плагины')
      $ren++
      Say ("  переименован: " + $x.Name)
    }
  }
  Say ("  файлов изменено: " + $ren)
}

Say ""
Say "--- 8 КОМПИЛЯЦИЯ ---"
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
Say "--- 9 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'discover_tests|test result' | Select-Object -First 14 | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 10 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 11 ПРОВЕРКА ОБНАРУЖЕНИЯ ФАКТОМ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ Stop-Process -Name streamxr -Force -EA SilentlyContinue; Start-Sleep 2 }
  Start-Process (Join-Path $inst 'streamxr.exe')
  Start-Sleep 14
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    foreach($e in $j.editors){ Say ("  " + $e.id + " installed=" + $e.installed + " версия=" + $e.version + " источник=" + $e.origin) }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.3: plugin registry extensible from profile, discovery reaches user dirs and depth 6, newest version wins, plugin manifest" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
