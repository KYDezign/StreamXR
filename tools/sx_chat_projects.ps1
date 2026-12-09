$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.30.0'
$log="$env:USERPROFILE\Desktop\sx_chat_projects.txt"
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
Set-Content -Path $log -Value ("=== SX CHAT PROJECTS 0.30.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $fl="$src\files.rs"; $lp="$src\lib.rs"; $pj="$ui\PluginsPanel.jsx"
Bk $eb; Bk $fl; Bk $lp; Bk $pj

Say "--- 1 КАК ОБЪЯВЛЯЮТСЯ ИНСТРУМЕНТЫ ДЛЯ АГЕНТА ---"
$l=Get-Content -LiteralPath $fl -Encoding UTF8
$m=@(Select-String -LiteralPath $fl -Pattern 'pub async fn fs_tools' -Encoding UTF8 | Select-Object -First 1)
if($m.Count -gt 0){
  $s=$m[0].LineNumber-1; $e=[Math]::Min($s+34,$l.Count-1)
  for($i=$s;$i -le $e;$i++){ $x=$l[$i]; if($x.Length -gt 160){$x=$x.Substring(0,160)}; Say ("  " + ($i+1) + ": " + $x) }
}
Say "  --- что сейчас в панели плагинов ---"
$pt=[System.IO.File]::ReadAllText($pj)
Say ("  форм создания: " + ([regex]::Matches($pt,'sx-plug-proj')).Count)
Say ("  строк: " + @(Get-Content -LiteralPath $pj).Count)
Say ("  Session хранит tools: " + ([System.IO.File]::ReadAllText($eb) -match 'struct Session \{[^}]*tools'))

Say ""
Say "--- 2 ДОСТУП К РАЗРЕШЁННЫМ ПАПКАМ ---"
$acc=@"
/// Разрешённые папки для поиска проектов редакторов.
pub fn granted_roots(app: &AppHandle) -> Vec<String> {
    load_roots(app).map(|list| list.into_iter().map(|r| r.path).collect()).unwrap_or_default()
}

"@
$t=[System.IO.File]::ReadAllText($fl)
if($t -match 'pub fn granted_roots'){ Say "  уже есть" }
else {
  $a='fn t_roots(app: &AppHandle) -> Result<String, String> {'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь t_roots: " + $n)
  if($n -eq 1){ Wr $fl $t.Replace($a,$acc+$a); Say "  доступ добавлен" } else { Say "STOP: якорь"; $ok=$false }
}

Say ""
Say "--- 3 ПЛАГИН СООБЩАЕТ СВОИ ИНСТРУМЕНТЫ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $a='struct Session { editor: String, last_seen: u64, queue: Vec<Value>, results: BTreeMap<String, Value> }'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь Session: " + $n)
  if($t -match 'struct Session \{[^}]*tools'){ Say "  уже хранит" }
  elseif($n -eq 1){
    Wr $eb $t.Replace($a,'struct Session { editor: String, last_seen: u64, queue: Vec<Value>, results: BTreeMap<String, Value>, tools: Vec<String> }')
    Say "  поле tools добавлено"
  } else { Say "STOP: якорь Session"; $ok=$false }
  $t=[System.IO.File]::ReadAllText($eb)
  $a2='            store().insert(id.clone(), Session { editor: editor.into(), last_seen: now_ms(), ..Default::default() });'
  $n2=([regex]::Matches($t,[regex]::Escape($a2))).Count
  Say ("  якорь hello: " + $n2)
  if($t -match 'tools: declared_tools'){ Say "  уже пишет" }
  elseif($n2 -eq 1){
    $ins=@"
            let declared_tools: Vec<String> = payload.get("tools").and_then(|v| v.as_array())
                .map(|a| a.iter().filter_map(|x| x.as_str().map(|s| s.to_string())).collect())
                .unwrap_or_default();
            store().insert(id.clone(), Session { editor: editor.into(), last_seen: now_ms(), tools: declared_tools, ..Default::default() });
"@
    Wr $eb $t.Replace($a2,$ins.TrimEnd())
    Say "  инструменты плагина запоминаются"
  } else { Say "STOP: якорь hello"; $ok=$false }
}

Say ""
Say "--- 4 СВЕРКА ИНСТРУМЕНТОВ В ПАСПОРТЕ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $a='        let sessions = store().values().filter(|s| s.editor == id).count();'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь сессий: " + $n)
  if($t -match '"toolsNew"'){ Say "  уже есть" }
  elseif($n -eq 1){
    $ins=@"
        let sessions = store().values().filter(|s| s.editor == id).count();
        let expected: Vec<String> = e["tools"].as_array().cloned().unwrap_or_default()
            .iter().filter_map(|v| v.as_str().map(|s| s.to_string())).collect();
        let reported: Vec<String> = store().values().filter(|s| s.editor == id)
            .flat_map(|s| s.tools.clone()).collect();
        let tools_new: Vec<String> = reported.iter().filter(|t| !expected.contains(t)).cloned().collect();
        let tools_missing: Vec<String> = if reported.is_empty() { Vec::new() }
            else { expected.iter().filter(|t| !reported.contains(t)).cloned().collect() };
        let tools_ok = !reported.is_empty() && tools_missing.is_empty();
"@
    $t=$t.Replace($a,$ins.TrimEnd())
    $a2='            "tools": e["tools"],'
    $n2=([regex]::Matches($t,[regex]::Escape($a2))).Count
    Say ("  якорь tools: " + $n2)
    if($n2 -eq 1){
      $add=@"
            "tools": e["tools"],
            "toolsReported": reported,
            "toolsNew": tools_new,
            "toolsMissing": tools_missing,
            "toolsOk": tools_ok,
"@
      Wr $eb $t.Replace($a2,$add.TrimEnd())
      Say "  сверка добавлена"
    } else { Say "STOP: якорь tools"; $ok=$false }
  }
}

Say ""
Say "--- 5 СОЗДАНИЕ И ПОИСК ПРОЕКТОВ ДЛЯ АГЕНТА ---"
if($ok){
  $mod=@"

const PROJECT_SKIP: [&str; 9] = ["target", "node_modules", ".git", "intermediate", "saved", "binaries", "deriveddatacache", "build", ".venv"];

pub fn safe_name(name: &str) -> bool {
    let n = name.trim();
    !n.is_empty() && n.len() <= 48 && n.chars().all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-')
}

pub fn scan_projects(roots: &[String]) -> Vec<Value> {
    let mut out: Vec<Value> = Vec::new();
    let mut budget: u32 = 60000;
    fn walk(dir: &Path, depth: u32, out: &mut Vec<Value>, budget: &mut u32) {
        if depth == 0 || *budget == 0 { return; }
        let entries = match std::fs::read_dir(dir) { Ok(e) => e, Err(_) => return };
        for entry in entries.flatten() {
            if *budget == 0 { return; }
            *budget -= 1;
            let path = entry.path();
            let name = path.file_name().map(|n| n.to_string_lossy().to_lowercase()).unwrap_or_default();
            if path.is_dir() {
                if PROJECT_SKIP.contains(&name.as_str()) { continue; }
                walk(&path, depth - 1, out, budget);
            } else if name.ends_with(".blend") || name.ends_with(".uproject") {
                let editor = if name.ends_with(".blend") { "blender" } else { "unreal" };
                out.push(json!({
                    "editor": editor,
                    "name": path.file_stem().map(|n| n.to_string_lossy().to_string()).unwrap_or_default(),
                    "path": path.to_string_lossy().to_string(),
                    "bytes": std::fs::metadata(&path).map(|m| m.len()).unwrap_or(0),
                }));
            }
        }
    }
    for root in roots {
        let path = PathBuf::from(root);
        if path.is_dir() { walk(&path, 5, &mut out, &mut budget); }
    }
    out.sort_by(|a, b| a["name"].as_str().unwrap_or("").cmp(b["name"].as_str().unwrap_or("")));
    out
}

#[tauri::command]
pub async fn editor_projects(app: tauri::AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let roots = crate::files::granted_roots(&app);
        let projects = scan_projects(&roots);
        Ok(json!({"roots": roots.len(), "projects": projects}))
    }).await.map_err(|e| e.to_string())?
}

const BLENDER_NEW: &str = r#"
import bpy, sys
path = sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
scene.unit_settings.scale_length = 1.0
col = bpy.data.collections.new('StreamXR')
scene.collection.children.link(col)
bpy.ops.wm.save_as_mainfile(filepath=path)
print('STREAMXR_SAVED', path)
"#;

/// Новый чистый проект в указанной папке. Вызывается агентом по просьбе в чате.
#[tauri::command]
pub async fn editor_new_project(editor: String, directory: String, name: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        if !safe_name(&name) {
            return Err("Имя проекта: латиница, цифры, дефис и подчёркивание, до 48 символов".into());
        }
        let base = PathBuf::from(directory.trim());
        if !base.is_dir() { return Err(format!("Папка не найдена: {}", base.display())); }
        let dir = base.join(name.trim());
        std::fs::create_dir_all(&dir).map_err(|e| format!("Не удалось создать папку: {e}"))?;
        let item = discover().into_iter().find(|f| f.editor == editor)
            .ok_or_else(|| format!("Редактор {editor} не найден в системе"))?;
        if editor == "blender" {
            let file = dir.join(format!("{}.blend", name.trim()));
            let script = std::env::temp_dir().join(format!("sx-new-{}.py", now_ms()));
            std::fs::write(&script, BLENDER_NEW).map_err(|e| e.to_string())?;
            let output = Command::new(&item.exe)
                .args(["--background", "--python", &script.to_string_lossy(), "--", &file.to_string_lossy()])
                .output().map_err(|e| format!("Blender не запустился: {e}"))?;
            let _ = std::fs::remove_file(&script);
            if !file.is_file() {
                let tail: String = String::from_utf8_lossy(&output.stderr).chars().take(400).collect();
                return Err(format!("Blender не сохранил проект: {tail}"));
            }
            Ok(json!({"editor": editor, "project": file.to_string_lossy(), "directory": dir.to_string_lossy()}))
        } else if editor == "unreal" {
            let file = dir.join(format!("{}.uproject", name.trim()));
            let manifest = json!({
                "FileVersion": 3,
                "EngineAssociation": item.version,
                "Category": "",
                "Description": "StreamXR",
                "Modules": [],
                "Plugins": [
                    {"Name": "PythonScriptPlugin", "Enabled": true},
                    {"Name": "EditorScriptingUtilities", "Enabled": true}
                ]
            });
            std::fs::write(&file, serde_json::to_vec_pretty(&manifest).map_err(|e| e.to_string())?).map_err(|e| e.to_string())?;
            std::fs::create_dir_all(dir.join("Content")).map_err(|e| e.to_string())?;
            std::fs::create_dir_all(dir.join("Config")).map_err(|e| e.to_string())?;
            let crlf = std::str::from_utf8(&[13u8, 10u8]).unwrap_or(" ");
            let engine = format!("[/Script/PythonScriptPlugin.PythonScriptPluginSettings]{c}bDeveloperMode=True{c}", c = crlf);
            std::fs::write(dir.join("Config").join("DefaultEngine.ini"), engine).map_err(|e| e.to_string())?;
            let game = format!("[/Script/EngineSettings.GeneralProjectSettings]{c}ProjectName={n}{c}", c = crlf, n = name.trim());
            std::fs::write(dir.join("Config").join("DefaultGame.ini"), game).map_err(|e| e.to_string())?;
            Ok(json!({"editor": editor, "project": file.to_string_lossy(), "directory": dir.to_string_lossy()}))
        } else {
            Err(format!("Создание проекта для {editor} не поддержано"))
        }
    }).await.map_err(|e| e.to_string())?
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'pub async fn editor_new_project'){ Say "  уже есть" }
  else {
    $i=$t.IndexOf('#[cfg(test)]')
    if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$mod+"`n"+$t.Substring($i)); Say "  добавлены" }
    else { Say "STOP: якорь"; $ok=$false }
  }
}

Say ""
Say "--- 6 ПАНЕЛЬ: ТОЛЬКО СТАТУС ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($pj)
  $before=([regex]::Matches($t,'sx-plug-proj')).Count
  $rx='(?s)              \{p\.id === .unreal. \? \(.*?\n              \) : null\}\r?\n'
  $t=[regex]::Replace($t,$rx,'')
  $t=[regex]::Replace($t,'(?s)  const \[proj, setProj\] = useState\(\{\}\);\r?\n','')
  $t=[regex]::Replace($t,'proj\[p\.id\] \|\| null','null')
  $chip='                <Chip tone={files.length && present === files.length ? ''ok'' : ''bad''}>{present + ''/'' + files.length + '' файлов''}</Chip>'
  $n=([regex]::Matches($t,[regex]::Escape($chip))).Count
  Say ("  якорь чипа файлов: " + $n)
  if($t -notmatch 'toolsOk'){
    if($n -eq 1){
      $add=@"
                <Chip tone={files.length && present === files.length ? 'ok' : 'bad'}>{present + '/' + files.length + ' файлов'}</Chip>
                <Chip tone={p.toolsOk ? 'ok' : (p.toolsReported && p.toolsReported.length ? 'bad' : 'warn')}>
                  {p.toolsOk ? 'инструменты в порядке' : (p.toolsReported && p.toolsReported.length ? 'инструменты разошлись' : 'инструменты не подтверждены')}
                </Chip>
                {(p.toolsNew || []).length ? <Chip tone="warn">{'новых: ' + p.toolsNew.length}</Chip> : null}
"@
      $t=$t.Replace($chip,$add.TrimEnd())
      Say "  чипы инструментов добавлены"
    }
  }
  $detail='              <details className="sx-plug-det">'+"`n"+'                <summary>Инструментарий</summary>'
  $nd=([regex]::Matches($t,[regex]::Escape($detail))).Count
  Say ("  якорь инструментария: " + $nd)
  if($t -notmatch 'toolsMissing'){
    if($nd -eq 1){
      $rep=@"
              {(p.toolsMissing || []).length || (p.toolsNew || []).length ? (
                <div className="sx-plug-err">
                  {(p.toolsMissing || []).length ? <div>{'Ядро ждёт, но плагин не объявил: ' + p.toolsMissing.join(', ')}</div> : null}
                  {(p.toolsNew || []).length ? <div>{'Плагин объявил новое, ядро ещё не знает: ' + p.toolsNew.join(', ')}</div> : null}
                </div>
              ) : null}
              <details className="sx-plug-det">
                <summary>Инструментарий</summary>
"@
      $t=$t.Replace($detail,$rep.TrimEnd())
      Say "  расхождения показаны"
    }
  }
  Wr $pj $t
  Say ("  форм было: " + $before + "  стало: " + ([regex]::Matches($t,'sx-plug-proj')).Count)
  Say ("  статус инструментов: " + ($t -match 'toolsOk'))
}

Say ""
Say "--- 7 РЕГИСТРАЦИЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='editor_bridge::editor_connect,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь: " + $n)
  if($t -match 'editor_bridge::editor_projects'){ Say "  уже есть" }
  elseif($n -eq 1){ Wr $lp $t.Replace($a,$a+" editor_bridge::editor_projects, editor_bridge::editor_new_project,"); Say "  команды добавлены" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 8 ТЕСТЫ ---"
if($ok){
  $tests=@"

    #[test]
    fn project_names_are_safe() {
        assert!(super::safe_name("DemoXR"));
        assert!(super::safe_name("Line_01-A"));
        assert!(!super::safe_name(""));
        assert!(!super::safe_name("../escape"));
        assert!(!super::safe_name(&"x".repeat(60)));
    }

    #[test]
    fn projects_are_found_and_autosaves_skipped() {
        let dir = std::env::temp_dir().join(format!("sx-proj-{}", std::process::id()));
        std::fs::create_dir_all(dir.join("Work")).unwrap();
        std::fs::create_dir_all(dir.join("Saved")).unwrap();
        std::fs::write(dir.join("Work").join("Scene.blend"), "x").unwrap();
        std::fs::write(dir.join("Work").join("Game.uproject"), "{}").unwrap();
        std::fs::write(dir.join("Saved").join("Auto.blend"), "x").unwrap();
        let found = super::scan_projects(&[dir.to_string_lossy().to_string()]);
        assert_eq!(found.len(), 2);
        let _ = std::fs::remove_dir_all(&dir);
    }
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'fn project_names_are_safe'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$tests+"`n}"+$t.Substring($i+1))
    Say "  2 теста добавлены"
  }
}

Say ""
Say "--- 9 КОМПИЛЯЦИЯ ---"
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
Say "--- 10 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tcx=$LASTEXITCODE
  Pop-Location
  if($tcx -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tcx -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tcx)
  if($tcx -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 11 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 12 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 13 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 14 }
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.30.0: project creation commands for the agent, plugins page is status only with tool reconciliation" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
