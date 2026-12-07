$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.26.2'
$log="$env:USERPROFILE\Desktop\sx_route_0262.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX ROUTE 0.26.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$cr="$src\course_route.rs"; $fc="$src\figma_course.rs"; $lp="$src\lib.rs"
$jp="$repo\frontend\src\LearningPanel.jsx"; $cp="$repo\frontend\src\FigmaCourseProgress.jsx"
Bk $fc; Bk $lp; Bk $jp; Bk $cp
if(Test-Path -LiteralPath $cr){ Bk $cr }

Say "--- 1 ЧТО ЛЕЖИТ В source_assignments ---"
$py=@(
'import os,sqlite3,json',
'p=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core","learning","figma-community","catalog.sqlite3")',
'db=sqlite3.connect("file:"+p.replace("\\","/")+"?mode=ro",uri=True)',
'db.row_factory=sqlite3.Row',
'print("assignments",db.execute("select count(*) from source_assignments").fetchone()[0])',
'print("targets",db.execute("select count(*) from practice_targets").fetchone()[0])',
'n=0',
'for r in db.execute("select source,title,steps_json from source_assignments limit 6"):',
'    try: st=json.loads(r["steps_json"] or "[]")',
'    except Exception: st=[]',
'    print(" ",r["source"][:70],"пассажей",len(st))',
'    for x in st[:2]: print("    -",str(x.get("topic",""))[:60],"|",str(x.get("quote",""))[:70])'
)
$tmp=Join-Path $env:TEMP 'sx_assign.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 2 МОДУЛЬ МАРШРУТИЗАЦИИ НА RUST ---"
$mod=@"
// course_route.rs — маршрутизация прочитанных пассажей в цели практики по строгим шаблонам источника.
use regex::Regex;
use rusqlite::{params, Connection};
use serde_json::{json, Value};
use std::path::Path;
use std::time::Duration;

const PADDING_REF: &str = "https://help.figma.com/hc/en-us/articles/360040451373";
const GRID_REF: &str = "https://help.figma.com/hc/en-us/articles/31289469907863";
const VAR_REF: &str = "https://help.figma.com/hc/en-us/articles/15339657135383";

fn all_match(text: &str, patterns: &[&str]) -> bool {
    patterns.iter().all(|p| Regex::new(p).map(|r| r.is_match(text)).unwrap_or(false))
}

pub fn passage_technique(text: &str) -> Option<(&'static str, &'static str)> {
    let reject = Regex::new(r"(?i)\b(not|never|cannot|without|unsupported|except|don't|doesn't|can't)\b").unwrap();
    if reject.is_match(text) { return None; }
    let action = Regex::new(r"(?i)\b(use[sd]?|set(?:s|ting)?|control[s]?|measure[sd]?|define[sd]?|adjust[s]?|add[s]?|creates?|appl(?:y|ied)|bind|span[s]?|resize[sd]?|distribute[s]?|allow[s]?|update[s]?)\b").unwrap();
    if !action.is_match(text) { return None; }
    if all_match(text, &[
        r"(?i)\bauto[- ]layout\b", r"(?i)\bpadding\b",
        r"(?i)\b(edges?|sides?|boundar(?:y|ies)|border|insets?)\b",
        r"(?i)\b(child(?:ren)?|contents?|objects?|layers?|items?)\b",
    ]) { return Some(("figma.auto-layout.padding", PADDING_REF)); }
    if all_match(text, &[
        r"(?i)\bgrid(?:[- ]auto[- ]layout|[- ]flow)\b|\bauto[- ]layout grid\b",
        r"(?i)\bcolumns?\b",
        r"(?i)\b(spans?|spanning|fractional|flexible|resize[ds]?|resizing)\b",
    ]) { return Some(("figma.auto-layout.grid-resize", GRID_REF)); }
    if all_match(text, &[
        r"(?i)\b(color|colour|fill)s?\b", r"(?i)\bvariables?\b",
        r"(?i)\b(bind|apply|assign|link|bound|assigning|applying|linked|applied|using)\b",
        r"(?i)\b(layers?|objects?|elements?|fills?|components?|shapes?)\b",
        r"(?i)\b(change[sd]?|updat(?:e[sd]?|ing)|reflect(?:s|ed)?)\b",
    ]) { return Some(("figma.variables.shared-color", VAR_REF)); }
    None
}

fn open(path: &Path) -> Result<Connection, String> {
    let c = Connection::open(path).map_err(|e| format!("Каталог недоступен: {}", e))?;
    let _ = c.busy_timeout(Duration::from_secs(12));
    Ok(c)
}

pub fn route_all(path: &Path) -> Result<Value, String> {
    let conn = open(path)?;
    let mut stmt = conn.prepare("select source, title, steps_json from source_assignments")
        .map_err(|e| e.to_string())?;
    let names: Vec<String> = stmt.column_names().iter().map(|s| s.to_string()).collect();
    let _ = names;
    let mut rows = stmt.query([]).map_err(|e| e.to_string())?;
    let mut scanned = 0usize; let mut passages = 0usize;
    let mut added = 0usize; let mut found: Vec<Value> = Vec::new();
    while let Ok(Some(r)) = rows.next() {
        scanned += 1;
        let source: String = r.get(0).unwrap_or_default();
        let title: String = r.get(1).unwrap_or_default();
        let raw: String = r.get(2).unwrap_or_default();
        let steps: Value = serde_json::from_str(&raw).unwrap_or(Value::Null);
        let list = match steps.as_array() { Some(a) => a, None => continue };
        for step in list {
            let topic = step.get("topic").and_then(|v| v.as_str()).unwrap_or("");
            let quote = step.get("quote").and_then(|v| v.as_str()).unwrap_or("");
            if quote.trim().chars().count() < 40 { continue; }
            passages += 1;
            let text = format!("{} {}", topic, quote);
            let (technique, reference) = match passage_technique(&text) { Some(v) => v, None => continue };
            let excerpt: String = quote.chars().take(600).collect();
            let locator = format!("{}#:~:text={}", source, excerpt.split_whitespace().take(10).collect::<Vec<_>>().join("%20"));
            let _ = conn.execute(
                "insert or ignore into practice_target_sources(source,title,excerpt,locator,technique,equivalent_source) values(?1,?2,?3,?4,?5,NULL)",
                params![source, title.chars().take(240).collect::<String>(), excerpt, locator, technique]);
            let n = conn.execute(
                "insert or ignore into practice_targets(source,reference_source,technique) values(?1,?2,?3)",
                params![source, reference, technique]).map_err(|e| e.to_string())?;
            added += n;
            if n > 0 { found.push(json!({"source": source, "technique": technique, "topic": topic})); }
        }
    }
    let targets: i64 = conn.query_row("select count(*) from practice_targets", [], |r| r.get(0)).unwrap_or(0);
    let free: i64 = conn.query_row(
        "select count(*) from practice_targets t where not exists (select 1 from practice_attempts a where a.source=t.source and a.technique=t.technique)",
        [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({"sources": scanned, "passages": passages, "added": added, "targets": targets, "free": free, "found": found}))
}

#[cfg(test)]
mod route_tests {
    use super::{passage_technique, route_all};
    use rusqlite::Connection;

    #[test]
    fn padding_passage_matches() {
        let t = "Auto layout padding controls the empty space between the boundary of a frame and its child layers.";
        assert_eq!(passage_technique(t).map(|x| x.0), Some("figma.auto-layout.padding"));
    }

    #[test]
    fn grid_passage_matches() {
        let t = "Auto layout grid columns keep fractional width while a tile spanning two columns resizes with the container.";
        assert_eq!(passage_technique(t).map(|x| x.0), Some("figma.auto-layout.grid-resize"));
    }

    #[test]
    fn variable_passage_matches() {
        let t = "Apply a color variable to the fills of two layers; when you change the variable value both objects update.";
        assert_eq!(passage_technique(t).map(|x| x.0), Some("figma.variables.shared-color"));
    }

    #[test]
    fn negation_and_noise_rejected() {
        assert!(passage_technique("Auto layout padding cannot be applied to child layers near the boundary.").is_none());
        assert!(passage_technique("Slots let you add content inside a component instance.").is_none());
        assert!(passage_technique("Figma Draw is a set of visual design tools.").is_none());
    }

    #[test]
    fn action_word_is_required() {
        assert!(passage_technique("Auto layout padding is the space between boundary and child layers.").is_none());
    }

    #[test]
    fn routing_is_idempotent_and_needs_quote() {
        let dir = std::env::temp_dir().join(format!("sx-route-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table practice_targets(source text, reference_source text, technique text, primary key(source, technique));
            create table practice_target_sources(source text primary key, title text, excerpt text, locator text, technique text, equivalent_source text);
            create table practice_attempts(source text, technique text);
            create table source_assignments(source text primary key, title text, steps_json text);
        ").unwrap();
        let good = serde_json::to_string(&vec![serde_json::json!({
            "topic":"Auto layout padding",
            "quote":"Padding controls the empty space between the boundary of a frame and its child layers."
        })]).unwrap();
        let short = serde_json::to_string(&vec![serde_json::json!({"topic":"x","quote":"мало"})]).unwrap();
        {
            let c = Connection::open(&dir).unwrap();
            c.execute("insert into source_assignments values('https://a.test/p','Guide',?1)", [&good]).unwrap();
            c.execute("insert into source_assignments values('https://a.test/s','Short',?1)", [&short]).unwrap();
        }
        let r = route_all(&dir).unwrap();
        assert_eq!(r["added"], 1);
        assert_eq!(r["targets"], 1);
        assert_eq!(r["free"], 1);
        let again = route_all(&dir).unwrap();
        assert_eq!(again["added"], 0);
        let _ = std::fs::remove_file(&dir);
    }
}
"@
Wr $cr $mod
Say "  course_route.rs записан"

Say ""
Say "--- 3 КОМАНДА И РЕГИСТРАЦИЯ ---"
$cmd=@"

#[tauri::command]
pub(crate) async fn learning_route_passages(app: AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        crate::course_route::route_all(&db)
    }).await.map_err(|e| e.to_string())?
}
"@
$t=[System.IO.File]::ReadAllText($fc)
if($t -match 'async fn learning_route_passages'){ Say "  команда уже есть" } else { Wr $fc ($t+$cmd); Say "  команда добавлена" }
$t=[System.IO.File]::ReadAllText($lp)
if($t -notmatch '(?m)^mod course_route;'){
  $m=[regex]::Match($t,'(?m)^mod course_research;')
  if(-not $m.Success){ $m=[regex]::Match($t,'(?m)^mod core_db;') }
  if($m.Success){ $t=$t.Substring(0,$m.Index+$m.Length)+"`nmod course_route;"+$t.Substring($m.Index+$m.Length); Wr $lp $t; Say "  mod добавлен" }
  else { Say "STOP: якорь mod"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='figma_course::learning_promote_targets,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь команд: $n")
  if($t -match 'learning_route_passages'){ Say "  уже зарегистрирована" }
  elseif($n -ge 1){ Wr $lp $t.Replace($a,$a+" figma_course::learning_route_passages,"); Say "  зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 4 КНОПКА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($jp)
  $a='<button className="sx-btn" disabled={busy} onClick={onPromote}>Дополнить цели практики</button>'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь кнопки: $n")
  if($t -match 'onRoute'){ Say "  уже есть" }
  elseif($n -eq 1){
    $t=$t.Replace($a,$a+"`n            <button className=""sx-btn"" disabled={busy} onClick={onRoute}>Разобрать прочитанное на цели</button>")
    $t=$t.Replace('onKickstart, onPromote,','onKickstart, onPromote, onRoute,')
    Wr $jp $t
    Say ("  onRoute в пропсах: " + ($t -match 'onRoute,'))
  } else { Say "  кнопка пропущена" }
  $t2=[System.IO.File]::ReadAllText($cp)
  $a2="onPromote={() => act('learning_promote_targets')}"
  Say ("  якорь обработчика: " + ([regex]::Matches($t2,[regex]::Escape($a2))).Count)
  if($t2.Contains($a2) -and $t2 -notmatch 'learning_route_passages'){
    Wr $cp $t2.Replace($a2,$a2+" onRoute={() => act('learning_route_passages')}")
    Say "  обработчик подключён"
  }
}

Say ""
Say "--- 5 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'route_tests|test result|FAILED|error\[|error:' | Select-Object -First 18 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 6 ФРОНТ ДО СБОРКИ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: синтаксис"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.26.2: route read passages into practice targets with strict source patterns, closing the Rust researcher gap" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
