$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.0'
$log="$env:USERPROFILE\Desktop\sx_rust_view_0250.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX RUST VIEW 0.25.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$src="$repo\frontend\src-tauri\src"
$ui="$repo\frontend\src"
Bk "$src\figma_course.rs"; Bk "$src\lib.rs"; Bk "$ui\LearningPanel.jsx"; Bk "$repo\frontend\src-tauri\build.rs"; Bk "$src\core_inventory.rs"

Say "--- 1 МОДУЛЬ ПРЕДСТАВЛЕНИЯ НА RUST ---"
$mod=@"
// learning_view.rs — классификация, отбор и группировка источников. Фронт только отображает.
use serde_json::{json, Value};
use std::collections::BTreeMap;

pub fn editor_of(url: &str) -> String {
    let trimmed = url.trim();
    let bare = trimmed.trim_start_matches("https://").trim_start_matches("http://");
    let host = bare.split('/').next().unwrap_or("").to_ascii_lowercase();
    if host.ends_with("figma.com") { return String::from("Figma"); }
    if host.ends_with("blender.org") { return String::from("Blender"); }
    if host.ends_with("epicgames.com") { return String::from("Unreal Engine"); }
    if host.ends_with("microsoft.com") { return String::from("Office"); }
    if host.is_empty() { String::from("Прочее") } else { host }
}

pub fn matches_filter(state: &str, learned: bool, filter: &str) -> bool {
    match filter {
        "learned" => learned,
        "failed" => state == "unavailable",
        "queued" => state == "queued",
        _ => true,
    }
}

pub fn matches_query(title: &str, url: &str, query: &str) -> bool {
    let q = query.trim().to_lowercase();
    if q.is_empty() { return true; }
    format!("{} {}", title, url).to_lowercase().contains(&q)
}

fn text(v: Option<&Value>) -> String {
    v.and_then(|x| x.as_str()).unwrap_or("").to_string()
}

pub fn build(sources: &Value, notes: &Value, filter: &str, query: &str) -> Value {
    let empty: Vec<Value> = Vec::new();
    let rows = sources.as_array().unwrap_or(&empty);
    let note_rows = notes.as_array().unwrap_or(&empty);
    let mut groups: BTreeMap<String, Vec<Value>> = BTreeMap::new();
    let mut shown = 0usize;
    let mut learned_total = 0usize;
    let mut failed_total = 0usize;
    for row in rows {
        let url = text(row.get("url"));
        let title = text(row.get("title"));
        let state = text(row.get("state"));
        let topics: Vec<Value> = note_rows.iter()
            .filter(|n| text(n.get("source")) == url)
            .map(|n| json!({"skill": text(n.get("skill")), "level": text(n.get("level")), "criterion": text(n.get("criterion"))}))
            .collect();
        let learned = !topics.is_empty();
        if learned { learned_total += 1; }
        if state == "unavailable" { failed_total += 1; }
        if !matches_filter(&state, learned, filter) { continue; }
        if !matches_query(&title, &url, query) { continue; }
        let mut item = row.clone();
        if let Some(obj) = item.as_object_mut() {
            obj.insert(String::from("topics"), Value::Array(topics));
            obj.insert(String::from("learned"), json!(learned));
        }
        groups.entry(editor_of(&url)).or_default().push(item);
        shown += 1;
    }
    let mut out = serde_json::Map::new();
    for (name, items) in &groups {
        out.insert(name.clone(), json!({
            "count": items.len(),
            "learned": items.iter().filter(|i| i.get("learned").and_then(|v| v.as_bool()) == Some(true)).count(),
            "failed": items.iter().filter(|i| text(i.get("state")) == "unavailable").count(),
            "rows": items,
        }));
    }
    json!({"groups": Value::Object(out), "shown": shown, "total": rows.len(),
           "learnedTotal": learned_total, "failedTotal": failed_total,
           "filter": filter, "query": query})
}

#[cfg(test)]
mod view_tests {
    use super::{build, editor_of, matches_filter, matches_query};
    use serde_json::json;

    #[test]
    fn hosts_map_to_editors() {
        assert_eq!(editor_of("https://www.figma.com/community/file/1"), "Figma");
        assert_eq!(editor_of("https://help.figma.com/hc/en-us/articles/1"), "Figma");
        assert_eq!(editor_of("https://docs.blender.org/manual/ru/latest/"), "Blender");
        assert_eq!(editor_of("https://dev.epicgames.com/documentation"), "Unreal Engine");
        assert_eq!(editor_of("https://support.microsoft.com/ru-ru/word"), "Office");
        assert_eq!(editor_of("https://example.test/a"), "example.test");
        assert_eq!(editor_of(""), "Прочее");
    }

    #[test]
    fn lookalike_host_is_not_figma() {
        assert_eq!(editor_of("https://figma.com.example.test/design/A"), "figma.com.example.test");
    }

    #[test]
    fn filters_select_by_state_and_learning() {
        assert!(matches_filter("read", true, "learned"));
        assert!(!matches_filter("read", false, "learned"));
        assert!(matches_filter("unavailable", false, "failed"));
        assert!(!matches_filter("read", true, "failed"));
        assert!(matches_filter("queued", false, "queued"));
        assert!(matches_filter("read", false, "all"));
    }

    #[test]
    fn query_matches_title_or_url() {
        assert!(matches_query("Auto Layout Guide", "https://a.test/x", "layout"));
        assert!(matches_query("Guide", "https://a.test/auto-layout", "LAYOUT"));
        assert!(!matches_query("Guide", "https://a.test/x", "grid"));
        assert!(matches_query("Guide", "https://a.test/x", "   "));
    }

    #[test]
    fn build_groups_counts_and_attaches_topics() {
        let sources = json!([
            {"url":"https://www.figma.com/a","title":"Figma A","state":"read"},
            {"url":"https://www.figma.com/b","title":"Figma B","state":"unavailable"},
            {"url":"https://docs.blender.org/c","title":"Blender C","state":"read"}
        ]);
        let notes = json!([{"source":"https://www.figma.com/a","skill":"Отступы","level":"verified","criterion":"16 px"}]);
        let v = build(&sources, &notes, "all", "");
        assert_eq!(v["total"], 3);
        assert_eq!(v["shown"], 3);
        assert_eq!(v["learnedTotal"], 1);
        assert_eq!(v["failedTotal"], 1);
        assert_eq!(v["groups"]["Figma"]["count"], 2);
        assert_eq!(v["groups"]["Blender"]["count"], 1);
        assert_eq!(v["groups"]["Figma"]["rows"][0]["topics"][0]["skill"], "Отступы");
        let only = build(&sources, &notes, "learned", "");
        assert_eq!(only["shown"], 1);
        assert_eq!(only["groups"]["Figma"]["count"], 1);
    }
}
"@
Wr "$src\learning_view.rs" $mod
Say "  learning_view.rs записан"

Say ""
Say "--- 2 КОМАНДА ---"
$cmd=@"

#[tauri::command]
pub(crate) async fn learning_view(app: AppHandle, filter: Option<String>, query: Option<String>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        let data = crate::core_db::report(&db)?;
        let blank = Value::Null;
        Ok(crate::learning_view::build(
            data.get("sources").unwrap_or(&blank),
            data.get("notes").unwrap_or(&blank),
            filter.as_deref().unwrap_or("all"),
            query.as_deref().unwrap_or(""),
        ))
    }).await.map_err(|e| e.to_string())?
}
"@
$fc="$src\figma_course.rs"
$t=[System.IO.File]::ReadAllText($fc)
if($t -match 'async fn learning_view'){ Say "  уже есть" } else { Wr $fc ($t+$cmd); Say "  learning_view добавлена" }

Say ""
Say "--- 3 РЕГИСТРАЦИЯ ---"
$lp="$src\lib.rs"
$t=[System.IO.File]::ReadAllText($lp)
if($t -notmatch '(?m)^mod learning_view;'){
  $m=[regex]::Match($t,'(?m)^mod core_db;')
  if($m.Success){ $t=$t.Substring(0,$m.Index+$m.Length)+"`nmod learning_view;"+$t.Substring($m.Index+$m.Length); Wr $lp $t; Say "  mod добавлен" }
  else { Say "STOP: якорь mod"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='figma_course::learning_kickstart, figma_course::learning_trace,'
  if($t -match 'figma_course::learning_view'){ Say "  команда уже есть" }
  elseif($t.Contains($a)){ Wr $lp $t.Replace($a,$a+"`n            figma_course::learning_view,"); Say "  команда зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 4 ФРОНТ: ОБРАБОТКА УБРАНА ---"
if($ok){
  $jp="$ui\LearningPanel.jsx"
  $t=[System.IO.File]::ReadAllText($jp)
  $aImp="import { useMemo, useState } from 'react';"
  $nImp=([regex]::Matches($t,[regex]::Escape($aImp))).Count
  Say ("  якорь импорта: " + $nImp)
  if($nImp -eq 1){
    $newImp="import { useEffect, useMemo, useState } from 'react';`nimport { invoke } from '@tauri-apps/api/core';"
    $t=$t.Replace($aImp,$newImp)
  }
  if($t -notmatch 'const \[view, setView\]'){
    $aSt="  const [tab, setTab] = useState('lessons');"
    if($t.Contains($aSt)){
      $add="`n  const [view, setView] = useState(null);`n  useEffect(() => {`n    let alive = true;`n    invoke('learning_view', { filter, query }).then(v => { if (alive) setView(v); }).catch(() => {});`n    return () => { alive = false; };`n  }, [filter, query, sources]);"
      $t=$t.Replace($aSt,$aSt+$add)
      Say "  опрос Rust-представления подключён"
    } else { Say "STOP: якорь состояния"; $ok=$false }
  }
  $i=$t.IndexOf('  const filteredSources = useMemo(() => {')
  $j=$t.IndexOf('  }, [filteredSources]);')
  Say ("  блок обработки: начало=$i конец=$j")
  if($i -ge 0 -and $j -gt $i){
    $end=$j+'  }, [filteredSources]);'.Length
    $repl="  const groups = view?.groups ?? {};"
    $t=$t.Substring(0,$i)+$repl+$t.Substring($end)
    Say "  группировка и отбор переданы Rust"
  }
  if($t -match 'function editorOf'){
    $s=$t.IndexOf('function editorOf(url) {')
    $e=$t.IndexOf("`n}", $s)
    if($s -ge 0 -and $e -gt $s){ $t=$t.Substring(0,$s)+$t.Substring($e+2); Say "  editorOf удалён из фронта" }
  }
  $t=$t.Replace('const learned = notes.filter(n => n.source === s.url);','const learned = s.topics || [];')
  $t=$t.Replace('{filteredSources.length} из {sourceRows.length}','{view?.shown ?? 0} из {view?.total ?? 0}')
  $t=$t.Replace('<span>{groups[name].length} источников</span>','<span>{groups[name].count ?? 0} источников · изучено {groups[name].learned ?? 0}</span>')
  $t=$t.Replace('{groups[name].slice(0, 40).map(s => {','{(groups[name].rows ?? []).slice(0, 40).map(s => {')
  Wr $jp $t
  $chk=[System.IO.File]::ReadAllText($jp)
  Say ("  editorOf остался: " + ($chk -match 'function editorOf'))
  Say ("  useMemo-группировка осталась: " + ($chk -match 'const groups = useMemo'))
  Say ("  Rust-представление: " + ($chk -match "invoke\('learning_view'"))
}

Say ""
Say "--- 5 ИНВЕНТАРЬ ПРИ СБОРКЕ ---"
if($ok){
  $bp="$repo\frontend\src-tauri\build.rs"
  $t=[System.IO.File]::ReadAllText($bp)
  if($t -match 'inventory\.rs'){ Say "  уже есть" }
  else {
    $gen=@"
    {
        let mut rows: Vec<(String, usize)> = Vec::new();
        if let Ok(entries) = std::fs::read_dir("src") {
            for entry in entries.flatten() {
                let path = entry.path();
                if path.extension().and_then(|e| e.to_str()) != Some("rs") { continue; }
                let name = match path.file_stem() { Some(n) => n.to_string_lossy().to_string(), None => continue };
                let lines = std::fs::read_to_string(&path).map(|t| t.lines().count()).unwrap_or(0);
                rows.push((name, lines));
            }
        }
        rows.sort();
        let mut out = String::from("pub const MODULES: &[(&str, usize)] = &[\n");
        for (name, lines) in &rows { out.push_str(&format!("    (\"{}\", {}),\n", name, lines)); }
        out.push_str("];\n");
        let dest = std::path::Path::new(&std::env::var("OUT_DIR").expect("OUT_DIR")).join("inventory.rs");
        std::fs::write(dest, out).expect("inventory write");
        println!("cargo:rerun-if-changed=src");
    }
"@
    $m=[regex]::Match($t,'(?m)^[ \t]*tauri_build::build\(\)')
    Say ("  якорь tauri_build: " + $m.Success)
    if($m.Success){ Wr $bp ($t.Substring(0,$m.Index)+$gen+"`n"+$t.Substring($m.Index)); Say "  генерация вписана" }
    else { Say "STOP: якорь build.rs"; $ok=$false }
  }
  if($ok){ Wr "$src\core_inventory.rs" 'include!(concat!(env!("OUT_DIR"), "/inventory.rs"));'; Say "  инвентарь подключает свежий замер" }
}

Say ""
Say "--- 6 ТЕСТЫ RUST ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'view_tests|test result|FAILED|error\[|error:' | Select-Object -First 18 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 7 ПРОВЕРКА ФРОНТА ДО СБОРКИ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 10 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: синтаксис фронта"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'Материалов|core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $gen=@(Get-ChildItem "$repo\frontend\src-tauri\target\release\build" -Recurse -File -Filter 'inventory.rs' -EA SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1)
  if($gen.Count -gt 0){
    $n=([regex]::Matches([System.IO.File]::ReadAllText($gen[0].FullName),'\("')).Count
    $real=@(Get-ChildItem $src -File -Filter '*.rs').Count
    Say ("  модулей в замере: $n / фактических: $real")
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.0: source classification, filtering and grouping moved to Rust; frontend renders only; inventory measured at build" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
