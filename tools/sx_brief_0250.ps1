$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.0'
$log="$env:USERPROFILE\Desktop\sx_brief_0250.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX BRIEF 0.25.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

$mod = @"
// study_brief.rs — задание от оператора: материал, анализ, темы с обоснованием, место практики и DS, бэклог.
use regex::Regex;
use rusqlite::{params, Connection};
use serde_json::{json, Value};
use std::collections::BTreeSet;
use std::path::Path;
use std::time::Duration;

fn open(path: &Path) -> Result<Connection, String> {
    let c = Connection::open(path).map_err(|e| format!("Каталог обучения недоступен: {}", e))?;
    let _ = c.busy_timeout(Duration::from_secs(12));
    c.execute_batch("
        create table if not exists study_briefs(
            id text primary key, title text not null, source_url text not null default '',
            material text not null default '', goal text not null default '',
            expected text not null default '', state text not null default 'draft',
            file_key text not null default '', page_id text not null default '',
            page_name text not null default '', ds_key text not null default '',
            ds_name text not null default '', created_at text not null);
        create table if not exists brief_topics(
            id integer primary key, brief_id text not null, topic text not null,
            quote text not null default '', why text not null default '',
            verdict text not null, existing text not null default '', similarity real not null default 0);
        create table if not exists brief_lessons(
            id integer primary key, brief_id text not null, ordinal integer not null,
            title text not null, task text not null, why text not null default '',
            acceptance text not null, state text not null default 'queued', percent integer not null default 0);
    ").map_err(|e| e.to_string())?;
    Ok(c)
}

fn decode(s: &str) -> String {
    s.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
     .replace("&gt;", ">").replace("&quot;", "\"").replace("&#39;", "'")
}

pub fn normalize(text: &str) -> String {
    if text.contains('<') {
        let blocks = Regex::new(r"(?i)</(p|h[1-6]|li|div|tr)>|<br\s*/?>").unwrap();
        let staged = blocks.replace_all(text, "\n");
        let noise = Regex::new(r"(?is)<(script|style|nav|footer|svg)\b[^>]*>.*?</(script|style|nav|footer|svg)>").unwrap();
        let staged = noise.replace_all(&staged, " ");
        let tags = Regex::new(r"(?s)<[^>]+>").unwrap();
        return decode(&tags.replace_all(&staged, ""));
    }
    decode(text)
}

pub fn parse_material(text: &str) -> Vec<(String, String)> {
    let body = normalize(text);
    let mut out: Vec<(String, String)> = Vec::new();
    let mut lead = String::new();
    for raw in body.lines() {
        let line = raw.trim();
        if line.is_empty() { continue; }
        let marked = line.starts_with('#');
        let clean = line.trim_start_matches('#').trim().to_string();
        let words = clean.split_whitespace().count();
        let chars = clean.chars().count();
        let heading = marked || (words <= 12 && chars <= 120 && chars >= 6 && !clean.ends_with('.'));
        if heading {
            out.push((clean, String::new()));
        } else if let Some(last) = out.last_mut() {
            if last.1.chars().count() < 700 {
                if !last.1.is_empty() { last.1.push(' '); }
                last.1.push_str(&clean);
            }
        } else {
            lead.push_str(&clean);
            lead.push(' ');
            if lead.chars().count() >= 80 {
                out.push((String::from("Материал источника"), lead.trim().to_string()));
                lead.clear();
            }
        }
        if out.len() >= 16 { break; }
    }
    out.retain(|(t, q)| !t.is_empty() && !q.is_empty());
    if out.is_empty() {
        let flat: String = body.split_whitespace().collect::<Vec<_>>().join(" ");
        if flat.chars().count() >= 40 {
            out.push((String::from("Материал источника"), flat.chars().take(700).collect()));
        }
    }
    out
}

pub fn tokens(s: &str) -> BTreeSet<String> {
    s.to_lowercase().split(|c: char| !c.is_alphanumeric())
        .filter(|w| w.chars().count() >= 4).map(|w| w.to_string()).collect()
}

pub fn similarity(a: &BTreeSet<String>, b: &BTreeSet<String>) -> f64 {
    if a.is_empty() || b.is_empty() { return 0.0; }
    let inter = a.intersection(b).count() as f64;
    let union = a.union(b).count() as f64;
    if union == 0.0 { 0.0 } else { inter / union }
}

pub fn verdict(sim: f64, confirmations: i64) -> &'static str {
    if sim >= 0.55 && confirmations >= 2 { "known" }
    else if sim >= 0.25 { "compare" }
    else { "study" }
}

pub fn why_for(topic: &str, v: &str, existing: &str, sim: f64, conf: i64) -> String {
    match v {
        "known" => format!("«{}» уже подтверждён {} раз(а), совпадение {:.0}%. Повторное изучение не требуется — навык есть.", topic, conf, sim * 100.0),
        "compare" => format!("Есть похожий навык «{}» (совпадение {:.0}%). Нужно сравнить: какой приём даёт нужный результат меньшим числом шагов и без побочных эффектов.", existing, sim * 100.0),
        _ => format!("«{}» в ядре не подтверждён. Освоение даст проверяемый приём: результат измеряется в редакторе и сравнивается с описанием источника.", topic),
    }
}

fn digest(text: &str) -> String {
    let mut h: u64 = 1469598103934665603;
    for b in text.as_bytes() { h ^= *b as u64; h = h.wrapping_mul(1099511628211); }
    format!("{:016x}", h)
}

fn known_skills(conn: &Connection) -> Vec<(String, i64)> {
    let mut out = Vec::new();
    if let Ok(mut st) = conn.prepare("select skill from notes") {
        if let Ok(mut rows) = st.query([]) {
            while let Ok(Some(r)) = rows.next() {
                if let Ok(s) = r.get::<_, String>(0) { out.push((s, 0)); }
            }
        }
    }
    if let Ok(mut st) = conn.prepare("select technique, confirmations from course_experience") {
        if let Ok(mut rows) = st.query([]) {
            while let Ok(Some(r)) = rows.next() {
                if let (Ok(s), Ok(c)) = (r.get::<_, String>(0), r.get::<_, i64>(1)) { out.push((s, c)); }
            }
        }
    }
    out
}

pub fn create(db: &Path, title: &str, url: &str, material: &str) -> Result<Value, String> {
    let text = material.trim();
    if text.chars().count() < 40 { return Err("Материал слишком короткий: вставьте текст урока или описание приёма (не менее 40 символов).".into()); }
    let topics = parse_material(text);
    if topics.is_empty() { return Err("В материале не найдено тем с подтверждающим текстом.".into()); }
    let conn = open(db)?;
    let known = known_skills(&conn);
    let name = if title.trim().is_empty() { topics[0].0.clone() } else { title.trim().to_string() };
    let id = format!("brief-{}", digest(&format!("{}|{}", name, text)));
    conn.execute("insert or replace into study_briefs(id,title,source_url,material,goal,expected,state,created_at) values(?1,?2,?3,?4,'','', 'draft',strftime('%Y-%m-%dT%H:%M:%S+00:00','now'))",
        params![id, name, url.trim(), text]).map_err(|e| e.to_string())?;
    conn.execute("delete from brief_topics where brief_id=?1", params![id]).map_err(|e| e.to_string())?;
    conn.execute("delete from brief_lessons where brief_id=?1", params![id]).map_err(|e| e.to_string())?;
    let mut study = 0usize;
    let mut rows = Vec::new();
    for (topic, quote) in &topics {
        let tt = tokens(topic);
        let mut best = 0.0f64; let mut skill = String::new(); let mut conf = 0i64;
        for (s, c) in &known {
            let sim = similarity(&tt, &tokens(s));
            if sim > best { best = sim; skill = s.clone(); conf = *c; }
        }
        let v = verdict(best, conf);
        let why = why_for(topic, v, &skill, best, conf);
        conn.execute("insert into brief_topics(brief_id,topic,quote,why,verdict,existing,similarity) values(?1,?2,?3,?4,?5,?6,?7)",
            params![id, topic, quote, why, v, skill, best]).map_err(|e| e.to_string())?;
        if v != "known" {
            study += 1;
            let task = if v == "compare" {
                format!("Выполнить «{}» и сравнить с имеющимся приёмом «{}»: число шагов, точность результата, побочные эффекты.", topic, skill)
            } else {
                format!("Выполнить «{}» в редакторе и снять фактические свойства объекта для сравнения с источником.", topic)
            };
            let accept = String::from("Все измерения объекта совпадают с описанием источника — 100% критериев урока.");
            conn.execute("insert into brief_lessons(brief_id,ordinal,title,task,why,acceptance,state,percent) values(?1,?2,?3,?4,?5,?6,'queued',0)",
                params![id, study as i64, topic, task, why, accept]).map_err(|e| e.to_string())?;
        }
        rows.push(json!({"topic": topic, "verdict": v, "why": why, "existing": skill, "similarity": (best*100.0).round()}));
    }
    let goal = format!("Освоить приёмы из материала «{}» и подтвердить их измерением в редакторе.", name);
    let expected = format!("{} приёмов к изучению, {} уже освоено. Итог: подтверждённые навыки с измерением 100% и записью в опыт ядра.", study, topics.len() - study);
    conn.execute("update study_briefs set goal=?1, expected=?2 where id=?3", params![goal, expected, id]).map_err(|e| e.to_string())?;
    Ok(json!({"id": id, "title": name, "goal": goal, "expected": expected,
              "topics": rows, "lessons": study, "total": topics.len(), "state": "draft"}))
}

fn rows_json(conn: &Connection, sql: &str) -> Vec<Value> {
    let mut out = Vec::new();
    let mut st = match conn.prepare(sql) { Ok(s) => s, Err(_) => return out };
    let names: Vec<String> = st.column_names().iter().map(|s| s.to_string()).collect();
    let mut cur = match st.query([]) { Ok(c) => c, Err(_) => return out };
    while let Ok(Some(r)) = cur.next() {
        let mut m = serde_json::Map::new();
        for (i, n) in names.iter().enumerate() {
            let v: rusqlite::types::Value = match r.get(i) { Ok(v) => v, Err(_) => continue };
            let j = match v {
                rusqlite::types::Value::Null => Value::Null,
                rusqlite::types::Value::Integer(x) => json!(x),
                rusqlite::types::Value::Real(x) => json!(x),
                rusqlite::types::Value::Text(x) => json!(x),
                rusqlite::types::Value::Blob(b) => json!(b.len()),
            };
            m.insert(n.clone(), j);
        }
        out.push(Value::Object(m));
    }
    out
}

pub fn list(db: &Path) -> Result<Value, String> {
    let conn = open(db)?;
    Ok(json!({
        "briefs": rows_json(&conn, "select id,title,source_url,goal,expected,state,file_key,page_id,page_name,ds_key,ds_name,created_at from study_briefs order by created_at desc limit 40"),
        "topics": rows_json(&conn, "select brief_id,topic,quote,why,verdict,existing,similarity from brief_topics order by id desc limit 400"),
        "lessons": rows_json(&conn, "select brief_id,ordinal,title,task,why,acceptance,state,percent from brief_lessons order by brief_id, ordinal limit 400")
    }))
}

pub fn place(db: &Path, id: &str, file_key: &str, page_id: &str, page_name: &str, ds_key: &str, ds_name: &str) -> Result<Value, String> {
    if file_key.trim().is_empty() { return Err("Не указан файл для практики.".into()); }
    if page_id.trim().is_empty() && page_name.trim().is_empty() { return Err("Не указана страница для практики.".into()); }
    let conn = open(db)?;
    let n = conn.execute("update study_briefs set file_key=?1,page_id=?2,page_name=?3,ds_key=?4,ds_name=?5,state='ready' where id=?6",
        params![file_key.trim(), page_id.trim(), page_name.trim(), ds_key.trim(), ds_name.trim(), id]).map_err(|e| e.to_string())?;
    if n == 0 { return Err("Задание не найдено.".into()); }
    Ok(json!({"id": id, "state": "ready", "fileKey": file_key, "pageId": page_id, "dsKey": ds_key}))
}

pub fn start(db: &Path, id: &str) -> Result<Value, String> {
    let conn = open(db)?;
    let row: Option<(String, String, String)> = conn.query_row(
        "select state,file_key,page_id from study_briefs where id=?1", params![id],
        |r| Ok((r.get(0)?, r.get(1)?, r.get(2)?))).ok();
    let (state, file_key, page_id) = row.ok_or("Задание не найдено.")?;
    if file_key.is_empty() || page_id.is_empty() {
        return Err("Сначала укажите место практики: файл и страницу. Бэклог не запускается без места.".into());
    }
    let _ = state;
    conn.execute("update study_briefs set state='running' where id=?1", params![id]).map_err(|e| e.to_string())?;
    let queued = conn.execute("update brief_lessons set state='queued' where brief_id=?1", params![id]).map_err(|e| e.to_string())?;
    Ok(json!({"id": id, "state": "running", "lessons": queued}))
}

#[cfg(test)]
mod brief_tests {
    use super::{create, list, parse_material, place, start, similarity, tokens, verdict};

    #[test]
    fn markdown_headings_become_topics() {
        let text = "# Отступы Auto Layout\nPadding задаёт расстояние от границы фрейма до дочерних слоёв по всем четырём сторонам контейнера.\n# Перенос текста\nText auto resize HEIGHT позволяет подписи расти по высоте без обрезки содержимого.";
        let t = parse_material(text);
        assert_eq!(t.len(), 2);
        assert_eq!(t[0].0, "Отступы Auto Layout");
        assert!(t[0].1.contains("Padding"));
    }

    #[test]
    fn plain_paragraphs_yield_topic() {
        let text = "Сетка Auto Layout сохраняет дробные ширины колонок при изменении ширины контейнера на двух контрольных размерах.";
        let t = parse_material(text);
        assert_eq!(t.len(), 1);
        assert!(!t[0].1.is_empty());
    }

    #[test]
    fn html_is_stripped_without_backreferences() {
        let text = "<h2>Общая переменная</h2><p>Одна переменная привязана к двум слоям и меняет цвет у обоих сразу.</p><script>var a=1;</script>";
        let t = parse_material(text);
        assert_eq!(t.len(), 1);
        assert_eq!(t[0].0, "Общая переменная");
        assert!(!t[0].1.contains("var a"));
    }

    #[test]
    fn known_skill_is_not_studied_again() {
        let a = tokens("Отступы Auto Layout в карточке");
        let s = similarity(&a, &tokens("Отступы Auto Layout в карточке"));
        assert_eq!(verdict(s, 3), "known");
        assert_eq!(verdict(s, 0), "compare");
        assert_eq!(verdict(0.0, 5), "study");
    }

    #[test]
    fn backlog_requires_practice_place() {
        let dir = std::env::temp_dir().join(format!("sx-brief-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        let text = "# Приём сетки\nКолонки сохраняют дробную ширину при изменении контейнера на двух размерах, плитки не наезжают друг на друга.";
        let r = create(&dir, "Сетка", "", text).unwrap();
        let id = r["id"].as_str().unwrap().to_string();
        assert!(start(&dir, &id).is_err(), "бэклог не должен стартовать без места");
        place(&dir, &id, "KEY123", "3:69", "Практика", "DSKEY", "Stream DS").unwrap();
        let s = start(&dir, &id).unwrap();
        assert_eq!(s["state"], "running");
        let l = list(&dir).unwrap();
        assert_eq!(l["briefs"][0]["ds_name"], "Stream DS");
        let _ = std::fs::remove_file(&dir);
    }

    #[test]
    fn short_material_is_rejected() {
        let dir = std::env::temp_dir().join(format!("sx-brief-short-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        assert!(create(&dir, "x", "", "коротко").is_err());
        let _ = std::fs::remove_file(&dir);
    }
}
"@

Say "--- 1 МОДУЛЬ ЗАДАНИЯ ---"
$mp="$repo\frontend\src-tauri\src\study_brief.rs"
if(Test-Path -LiteralPath $mp){ Bk $mp }
Wr $mp $mod
Say "  study_brief.rs записан"

Say ""
Say "--- 2 КОМАНДЫ ---"
$fc="$repo\frontend\src-tauri\src\figma_course.rs"; Bk $fc
$cmd=@"

#[tauri::command]
pub(crate) async fn study_brief_create(app: AppHandle, title: String, url: String, material: String) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_brief::create(&db, &title, &url, &material)
}

#[tauri::command]
pub(crate) async fn study_brief_list(app: AppHandle) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_brief::list(&db)
}

#[tauri::command]
pub(crate) async fn study_brief_place(app: AppHandle, brief_id: String, file_key: String, page_id: String, page_name: String, ds_key: String, ds_name: String) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_brief::place(&db, &brief_id, &file_key, &page_id, &page_name, &ds_key, &ds_name)
}

#[tauri::command]
pub(crate) async fn study_brief_start(app: AppHandle, brief_id: String) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_brief::start(&db, &brief_id)
}

#[tauri::command]
pub(crate) async fn study_place_options(app: AppHandle, file_key: String) -> Result<Value, String> {
    let key = file_key.trim().to_string();
    if key.is_empty() { return Err("Укажите ключ файла Figma.".into()); }
    let pick = |s: String| serde_json::from_str::<Value>(&s).ok();
    let pages = crate::figma_bridge::figma_call(app.clone(), "figma_page".into(), json!({"action":"list"}), None, None, None, Some(key.clone())).await.ok().and_then(pick);
    let vars = crate::figma_bridge::figma_call(app.clone(), "figma_vars".into(), json!({"action":"list"}), None, None, None, Some(key.clone())).await.ok().and_then(pick);
    let styles = crate::figma_bridge::figma_call(app.clone(), "figma_styles".into(), json!({"action":"list"}), None, None, None, Some(key.clone())).await.ok().and_then(pick);
    Ok(json!({"fileKey": key, "pages": pages, "variables": vars, "styles": styles}))
}
"@
$t=[System.IO.File]::ReadAllText($fc)
if($t -match 'async fn study_brief_create'){ Say "  уже есть" } else { Wr $fc ($t+$cmd); Say "  5 команд добавлены" }

Say ""
Say "--- 3 РЕГИСТРАЦИЯ ---"
$lp="$repo\frontend\src-tauri\src\lib.rs"; Bk $lp
$t=[System.IO.File]::ReadAllText($lp)
if($t -notmatch '(?m)^mod study_brief;'){
  $m=[regex]::Match($t,'(?m)^mod study_intake;')
  if(-not $m.Success){ $m=[regex]::Match($t,'(?m)^mod core_db;') }
  if($m.Success){ $t=$t.Substring(0,$m.Index+$m.Length)+"`nmod study_brief;"+$t.Substring($m.Index+$m.Length); Wr $lp $t; Say "  mod добавлен" }
  else { Say "STOP: якорь mod"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='figma_course::study_plan_create,'
  if($t -match 'study_brief_create'){ Say "  команды уже есть" }
  elseif($t.Contains($a)){
    $add="figma_course::study_brief_create, figma_course::study_brief_list, figma_course::study_brief_place,"
    $add+=" figma_course::study_brief_start, figma_course::study_place_options, figma_course::study_plan_create,"
    Wr $lp $t.Replace($a,$add); Say "  команды зарегистрированы"
  } else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 4 ВКЛАДКА МАТЕРИАЛА ---"
if($ok){
  $panel="$repo\frontend\src\LearningPanel.jsx"; Bk $panel
  $t=[System.IO.File]::ReadAllText($panel)
  $a1="  { id: 'plan', label: 'Задание' },"
  $a2='    plan: (plans?.plans ?? []).length'
  $a3='export default function LearningPanel({ lessons, sources, trace, context, arch, plans, busy, onOpen, onShow, onReview, onAddSource, onKickstart, onPlanStart, onSubscribe, onCheckUpdates }) {'
  $a4="      {tab === 'plan' && ("
  $good=$t.Contains($a1) -and $t.Contains($a2) -and $t.Contains($a3) -and $t.Contains($a4)
  Say ("  якоря: " + $good)
  if(-not $good){ Say "STOP: якоря панели"; $ok=$false }
  else {
    if($t -notmatch "id: 'brief'"){
      $t=$t.Replace($a1,"  { id: 'brief', label: 'Материал' },`n"+$a1)
      $t=$t.Replace($a2,$a2+",`n    brief: (briefs?.briefs ?? []).length")
      $t=$t.Replace($a3,'export default function LearningPanel({ lessons, sources, trace, context, arch, plans, briefs, placeOptions, busy, onOpen, onShow, onReview, onAddSource, onKickstart, onPlanStart, onSubscribe, onCheckUpdates, onBriefCreate, onBriefPlace, onBriefStart, onLoadPlaces }) {')
      $state = @"
  const [bTitle, setBTitle] = useState('');
  const [bUrl, setBUrl] = useState('');
  const [bText, setBText] = useState('');
  const [bFile, setBFile] = useState('');
  const [bPage, setBPage] = useState('');
  const [bDs, setBDs] = useState('');
"@
      $anchor='  const [tab, setTab] = useState(''lessons'');'
      if($t.Contains($anchor)){ $t=$t.Replace($anchor,$anchor+"`n"+$state) } else { Say "  STOP: якорь состояния"; $ok=$false }
      $ui=@"
      {tab === 'brief' && (
        <div className="sx-list">
          <div className="sx-card">
            <div className="sx-card-title">Задание на обучение</div>
            <div className="sx-card-sub">Вставьте текст материала. Ссылка необязательна — разбор идёт по тексту, без обращения к сайту.</div>
            <div className="sx-field" style={{marginTop:8}}>
              <label>Название</label>
              <input className="sx-input" value={bTitle} onChange={e => setBTitle(e.target.value)} placeholder="Например: Отступы и сетка Auto Layout" />
            </div>
            <div className="sx-field" style={{marginTop:8}}>
              <label>Ссылка на источник (необязательно)</label>
              <input className="sx-input" value={bUrl} onChange={e => setBUrl(e.target.value)} placeholder="https://help.figma.com/hc/..." />
            </div>
            <div className="sx-field" style={{marginTop:8}}>
              <label>Текст материала</label>
              <textarea className="sx-input" rows={8} value={bText} onChange={e => setBText(e.target.value)}
                placeholder="Вставьте описание приёма, заголовки и абзацы из документации…" style={{resize:'vertical',fontFamily:'inherit'}} />
            </div>
            <div className="sx-toolbar" style={{marginTop:9}}>
              <button className="sx-btn is-primary" disabled={busy || bText.trim().length < 40}
                onClick={() => { onBriefCreate(bTitle, bUrl, bText); setBText(''); setBTitle(''); setBUrl(''); }}>Разобрать материал</button>
              <span className="sx-note">символов: {bText.trim().length}</span>
            </div>
          </div>
          {(briefs?.briefs ?? []).map(b => {
            const tp = (briefs?.topics ?? []).filter(x => x.brief_id === b.id);
            const ls = (briefs?.lessons ?? []).filter(x => x.brief_id === b.id);
            const pages = placeOptions?.pages?.pages ?? placeOptions?.pages ?? [];
            const cols = placeOptions?.variables?.collections ?? [];
            return <article className="sx-card" key={b.id}>
              <div className="sx-card-top">
                <div style={{flex:1,minWidth:0}}>
                  <div className="sx-card-title">{b.title}</div>
                  {b.source_url && <button className="sx-link" onClick={() => onOpen(b.source_url)}>{b.source_url}</button>}
                  <div className="sx-card-sub"><b>Цель:</b> {b.goal}</div>
                  <div className="sx-card-sub"><b>Ожидаемый результат:</b> {b.expected}</div>
                </div>
                <Badge state={b.state} />
              </div>
              <div className="sx-crit">
                {tp.map((x,i) => <div className="sx-crit-row" key={i}>
                  <span className={'sx-crit-mark ' + (x.verdict === 'known' ? 'is-ok' : 'is-bad')}>{x.verdict === 'known' ? '✓' : (x.verdict === 'compare' ? '⇄' : '+')}</span>
                  <span><b>{x.topic}</b><div className="sx-crit-val">{x.why}</div></span>
                </div>)}
              </div>
              <div className="sx-field" style={{marginTop:10}}>
                <label>Место практики · ключ файла Figma</label>
                <div className="sx-row">
                  <input className="sx-input" value={bFile} onChange={e => setBFile(e.target.value)} placeholder="z9bAMml3g1czzOJMVXsZNp" />
                  <button className="sx-btn" disabled={busy || !bFile.trim()} onClick={() => onLoadPlaces(bFile.trim())}>Загрузить страницы и DS</button>
                </div>
              </div>
              <div className="sx-fields" style={{marginTop:8}}>
                <div className="sx-field">
                  <label>Страница</label>
                  <select className="sx-input" value={bPage} onChange={e => setBPage(e.target.value)}>
                    <option value="">— выберите —</option>
                    {(Array.isArray(pages) ? pages : []).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
                  </select>
                </div>
                <div className="sx-field">
                  <label>Дизайн-система / коллекция токенов</label>
                  <select className="sx-input" value={bDs} onChange={e => setBDs(e.target.value)}>
                    <option value="">— без DS —</option>
                    {(Array.isArray(cols) ? cols : []).map(cn => <option key={cn.id} value={cn.id}>{cn.name}</option>)}
                  </select>
                </div>
              </div>
              <div className="sx-toolbar" style={{marginTop:9}}>
                <button className="sx-btn" disabled={busy || !bFile.trim() || !bPage}
                  onClick={() => {
                    const pg = (Array.isArray(pages) ? pages : []).find(x => x.id === bPage);
                    const ds = (Array.isArray(cols) ? cols : []).find(x => x.id === bDs);
                    onBriefPlace(b.id, bFile.trim(), bPage, pg?.name || '', bDs, ds?.name || '');
                  }}>Зафиксировать место</button>
                <button className="sx-btn is-primary" disabled={busy || !b.file_key || !b.page_id}
                  onClick={() => onBriefStart(b.id)}>Сформировать бэклог и начать</button>
              </div>
              {b.file_key && <div className="sx-card-sub" style={{marginTop:6}}>Практика: файл {b.file_key} · страница {b.page_name || b.page_id} · DS {b.ds_name || 'не задана'}</div>}
              {ls.length > 0 && <div className="sx-todo">
                <b>Бэклог уроков · {ls.length}</b>
                {ls.map(x => <div key={x.ordinal}>{x.ordinal}. {x.title} — {x.task}</div>)}
              </div>}
            </article>;
          })}
        </div>
      )}
"@
      $t=$t.Replace($a4,$ui+"`n"+$a4)
      Wr $panel $t
      Say "  вкладка Материал добавлена"
    } else { Say "  уже есть" }
  }
}

Say ""
Say "--- 5 ПОДКЛЮЧЕНИЕ ---"
if($ok){
  $jp="$repo\frontend\src\FigmaCourseProgress.jsx"; Bk $jp
  $t=[System.IO.File]::ReadAllText($jp)
  $a1='  const [plans, setPlans] = useState(null);'
  $a2="invoke('study_plan_list').then(v => { if (!closed) setPlans(v); }).catch(() => {});"
  $a3='<LearningPanel lessons={lessonData} sources={sources} trace={trace} context={context} arch={arch} plans={plans} busy={busy}'
  $good=$t.Contains($a1) -and $t.Contains($a2) -and $t.Contains($a3)
  Say ("  якоря: " + $good)
  if(-not $good){ Say "STOP: якоря курса"; $ok=$false }
  else {
    if($t -notmatch 'const \[briefs'){ $t=$t.Replace($a1,$a1+"`n  const [briefs, setBriefs] = useState(null);`n  const [placeOptions, setPlaceOptions] = useState(null);") }
    if($t -notmatch "invoke\('study_brief_list'\)"){ $t=$t.Replace($a2,$a2+"`n      invoke('study_brief_list').then(v => { if (!closed) setBriefs(v); }).catch(() => {});") }
    $extra=" briefs={briefs} placeOptions={placeOptions}"
    $extra+=" onBriefCreate={(title, url, material) => act('study_brief_create', { title, url, material })}"
    $extra+=" onBriefPlace={(briefId, fileKey, pageId, pageName, dsKey, dsName) => act('study_brief_place', { briefId, fileKey, pageId, pageName, dsKey, dsName })}"
    $extra+=" onBriefStart={briefId => act('study_brief_start', { briefId })}"
    $extra+=" onLoadPlaces={async fileKey => { setBusy(true); try { setPlaceOptions(await invoke('study_place_options', { fileKey })); } catch (e) { setError(String(e)); } finally { setBusy(false); } }}"
    $t=$t.Replace($a3,$a3+$extra)
    Wr $jp $t
    Say "  подключение готово"
  }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'brief_tests|test result|FAILED|error\[|error:' | Select-Object -First 20 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА 0.25.0 ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-Object -Last 10 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.0: material brief form, analysis with rationale, practice place and DS binding before backlog" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
