$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.24.0'
$log="$env:USERPROFILE\Desktop\sx_study_intake_0240.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX STUDY INTAKE 0.24.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

$mod = @"
// study_intake.rs — задание на обучение: анализ источника, темы, сравнение с навыками, бэклог уроков, подписка.
use regex::Regex;
use rusqlite::{params, Connection};
use serde_json::{json, Value};
use std::collections::BTreeSet;
use std::path::Path;
use std::time::Duration;

fn open(path: &Path) -> Result<Connection, String> {
    let c = Connection::open(path).map_err(|e| format!("Каталог обучения недоступен: {}", e))?;
    let _ = c.busy_timeout(Duration::from_secs(12));
    schema(&c)?;
    Ok(c)
}

pub fn schema(conn: &Connection) -> Result<(), String> {
    conn.execute_batch("
        create table if not exists study_plans(
            id text primary key, source_url text not null, title text not null,
            goal text not null, expected_result text not null,
            state text not null default 'planned', created_at text not null);
        create table if not exists study_topics(
            id integer primary key, plan_id text not null, topic text not null,
            quote text not null default '', verdict text not null,
            existing_skill text not null default '', similarity real not null default 0,
            rationale text not null default '');
        create table if not exists study_lessons(
            id integer primary key, plan_id text not null, topic_id integer not null,
            ordinal integer not null, title text not null, task text not null,
            acceptance text not null, state text not null default 'queued',
            percent integer not null default 0);
        create table if not exists source_subscriptions(
            url text primary key, subscribed_at text not null,
            last_check text, last_digest text, new_items integer not null default 0);
    ").map_err(|e| e.to_string())
}

fn clean(s: &str) -> String {
    let tags = Regex::new(r"(?is)<[^>]+>").unwrap();
    let t = tags.replace_all(s, " ");
    let t = t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
             .replace("&gt;", ">").replace("&quot;", "\"").replace("&#39;", "'");
    t.split_whitespace().collect::<Vec<_>>().join(" ")
}

pub fn parse_page(html: &str) -> (String, Vec<(String, String)>) {
    let title = Regex::new(r"(?is)<title[^>]*>(.*?)</title>").unwrap()
        .captures(html).and_then(|c| c.get(1)).map(|m| clean(m.as_str())).unwrap_or_default();
    let body = Regex::new(r"(?is)<(?:article|main)\b[^>]*>(.*?)</(?:article|main)>").unwrap()
        .captures(html).and_then(|c| c.get(1)).map(|m| m.as_str().to_string())
        .unwrap_or_else(|| html.to_string());
    let noise = Regex::new(r"(?is)<(?:script|style|svg|nav|footer|noscript)\b[^>]*>.*?</(?:script|style|svg|nav|footer|noscript)>").unwrap();
    let body = noise.replace_all(&body, " ").to_string();
    let mut topics: Vec<(String, String)> = Vec::new();
    let head = Regex::new(r"(?is)<h[1-3][^>]*>(.*?)</h[1-3]>").unwrap();
    for c in head.captures_iter(&body) {
        let text = clean(c.get(1).map(|m| m.as_str()).unwrap_or(""));
        let n = text.chars().count();
        if n >= 8 && n <= 160 && !topics.iter().any(|(t, _)| *t == text) {
            topics.push((text, String::new()));
        }
        if topics.len() >= 14 { break; }
    }
    let para = Regex::new(r"(?is)<p[^>]*>(.*?)</p>").unwrap();
    let paras: Vec<String> = para.captures_iter(&body)
        .map(|c| clean(c.get(1).map(|m| m.as_str()).unwrap_or("")))
        .filter(|t| t.chars().count() >= 60).take(14).collect();
    for (i, t) in topics.iter_mut().enumerate() {
        if let Some(p) = paras.get(i) { t.1 = p.chars().take(700).collect(); }
    }
    if topics.is_empty() {
        if let Some(p) = paras.first() {
            let name = if title.is_empty() { String::from("Материал источника") } else { title.clone() };
            topics.push((name, p.chars().take(700).collect()));
        }
    }
    (title, topics)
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

fn known_skills(conn: &Connection) -> Vec<(String, i64)> {
    let mut out: Vec<(String, i64)> = Vec::new();
    if let Ok(mut st) = conn.prepare("select skill, 0 from notes") {
        let names: Vec<String> = st.column_names().iter().map(|s| s.to_string()).collect();
        let _ = names;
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

pub fn digest(topics: &[(String, String)]) -> String {
    let joined: Vec<String> = topics.iter().map(|(t, _)| t.clone()).collect();
    let text = joined.join("|");
    let mut h: u64 = 1469598103934665603;
    for b in text.as_bytes() { h ^= *b as u64; h = h.wrapping_mul(1099511628211); }
    format!("{:016x}", h)
}

pub async fn create(db: &Path, url: &str) -> Result<Value, String> {
    let trimmed = url.trim();
    let parsed = reqwest::Url::parse(trimmed).map_err(|_| "Некорректная ссылка на источник.")?;
    if !crate::study_runtime::permitted_url(&parsed) {
        return Err("Хост вне списка разрешённых. Добавьте ссылку через «Добавить источник», чтобы разрешить хост.".into());
    }
    let client = reqwest::Client::builder().timeout(Duration::from_secs(25))
        .user_agent("StreamXR Learning/1.0").build().map_err(|e| e.to_string())?;
    let html = client.get(parsed).send().await.map_err(|e| e.to_string())?
        .error_for_status().map_err(|e| e.to_string())?
        .text().await.map_err(|e| e.to_string())?;
    let (title, topics) = parse_page(&html);
    if topics.is_empty() { return Err("В источнике не найдено тем для разбора.".into()); }

    let conn = open(db)?;
    let known = known_skills(&conn);
    let plan_id = format!("plan-{}", digest(&topics));
    let goal = format!("Освоить приёмы из источника «{}» и подтвердить их измерением в редакторе.", title);
    let mut studied = 0usize;
    let mut rows: Vec<Value> = Vec::new();
    let mut lessons: Vec<(String, String, String, String)> = Vec::new();

    conn.execute("insert or replace into study_plans(id,source_url,title,goal,expected_result,state,created_at) values(?1,?2,?3,?4,?5,'planned',strftime('%Y-%m-%dT%H:%M:%S+00:00','now'))",
        params![plan_id, trimmed, title, goal, ""],).map_err(|e| e.to_string())?;
    conn.execute("delete from study_topics where plan_id=?1", params![plan_id]).map_err(|e| e.to_string())?;
    conn.execute("delete from study_lessons where plan_id=?1", params![plan_id]).map_err(|e| e.to_string())?;

    for (topic, quote) in &topics {
        let tt = tokens(topic);
        let mut best = 0.0f64;
        let mut best_skill = String::new();
        let mut best_conf = 0i64;
        for (skill, conf) in &known {
            let s = similarity(&tt, &tokens(skill));
            if s > best { best = s; best_skill = skill.clone(); best_conf = *conf; }
        }
        let v = verdict(best, best_conf);
        let rationale = match v {
            "known" => format!("Навык уже подтверждён {} раз(а), совпадение {:.0}%. Изучение не требуется.", best_conf, best * 100.0),
            "compare" => format!("Есть похожий навык «{}», совпадение {:.0}%. Нужно сравнить текущий и новый приём.", best_skill, best * 100.0),
            _ => format!("Совпадений с имеющимися навыками нет ({:.0}%). Требуется изучение.", best * 100.0),
        };
        conn.execute("insert into study_topics(plan_id,topic,quote,verdict,existing_skill,similarity,rationale) values(?1,?2,?3,?4,?5,?6,?7)",
            params![plan_id, topic, quote, v, best_skill, best, rationale]).map_err(|e| e.to_string())?;
        let tid = conn.last_insert_rowid();
        if v != "known" {
            studied += 1;
            let task = if v == "compare" {
                format!("Выполнить «{}» и сравнить результат с имеющимся приёмом «{}». Зафиксировать, какой лучше и почему.", topic, best_skill)
            } else {
                format!("Выполнить «{}» в редакторе и снять фактические свойства объекта.", topic)
            };
            let acceptance = String::from("Фактические измерения объекта совпадают с описанием источника по всем критериям урока (100%).");
            lessons.push((topic.clone(), task, acceptance.clone(), v.to_string()));
            conn.execute("insert into study_lessons(plan_id,topic_id,ordinal,title,task,acceptance,state,percent) values(?1,?2,?3,?4,?5,?6,'queued',0)",
                params![plan_id, tid, studied as i64, topic, lessons.last().unwrap().1, acceptance]).map_err(|e| e.to_string())?;
        }
        rows.push(json!({"topic": topic, "verdict": v, "similarity": (best * 100.0).round(), "existing": best_skill, "rationale": rationale}));
    }
    let expected = format!("{} приёмов к изучению, {} уже освоено. Результат: подтверждённые навыки с измерением 100% по критериям урока.", studied, topics.len() - studied);
    conn.execute("update study_plans set expected_result=?1 where id=?2", params![expected, plan_id]).map_err(|e| e.to_string())?;
    conn.execute("insert or ignore into sources(url,kind,discovered_from,title,state,diagnostic,attempts) values(?1,'article','задание оператора',?2,'read','',0)",
        params![trimmed, title]).map_err(|e| e.to_string())?;
    Ok(json!({"id": plan_id, "url": trimmed, "title": title, "goal": goal,
              "expected": expected, "topics": rows, "lessons": studied, "total": topics.len()}))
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
        "plans": rows_json(&conn, "select id,source_url,title,goal,expected_result,state,created_at from study_plans order by created_at desc limit 40"),
        "topics": rows_json(&conn, "select plan_id,topic,verdict,existing_skill,similarity,rationale from study_topics order by id desc limit 400"),
        "lessons": rows_json(&conn, "select plan_id,ordinal,title,task,acceptance,state,percent from study_lessons order by plan_id, ordinal limit 400"),
        "subscriptions": rows_json(&conn, "select url,subscribed_at,last_check,new_items from source_subscriptions order by subscribed_at desc limit 60")
    }))
}

pub fn start(db: &Path, plan_id: &str) -> Result<Value, String> {
    let conn = open(db)?;
    let n = conn.execute("update study_plans set state='running' where id=?1", params![plan_id]).map_err(|e| e.to_string())?;
    if n == 0 { return Err("План не найден.".into()); }
    conn.execute("update study_lessons set state='queued' where plan_id=?1 and state='queued'", params![plan_id]).map_err(|e| e.to_string())?;
    Ok(json!({"id": plan_id, "state": "running"}))
}

pub fn subscribe(db: &Path, url: &str) -> Result<Value, String> {
    let conn = open(db)?;
    conn.execute("insert or replace into source_subscriptions(url,subscribed_at,last_check,last_digest,new_items) values(?1,strftime('%Y-%m-%dT%H:%M:%S+00:00','now'),NULL,NULL,0)",
        params![url]).map_err(|e| e.to_string())?;
    Ok(json!({"url": url, "subscribed": true}))
}

pub async fn check(db: &Path) -> Result<Value, String> {
    let subs = {
        let conn = open(db)?;
        rows_json(&conn, "select url,last_digest from source_subscriptions")
    };
    let client = reqwest::Client::builder().timeout(Duration::from_secs(20))
        .user_agent("StreamXR Learning/1.0").build().map_err(|e| e.to_string())?;
    let mut changed: Vec<Value> = Vec::new();
    for s in subs {
        let url = s.get("url").and_then(|v| v.as_str()).unwrap_or("").to_string();
        let prev = s.get("last_digest").and_then(|v| v.as_str()).unwrap_or("").to_string();
        let parsed = match reqwest::Url::parse(&url) { Ok(u) => u, Err(_) => continue };
        if !crate::study_runtime::permitted_url(&parsed) { continue; }
        let html = match client.get(parsed).send().await { Ok(r) => r.text().await.unwrap_or_default(), Err(_) => continue };
        let (_, topics) = parse_page(&html);
        let now = digest(&topics);
        let fresh = !prev.is_empty() && prev != now;
        let conn = open(db)?;
        let _ = conn.execute("update source_subscriptions set last_check=strftime('%Y-%m-%dT%H:%M:%S+00:00','now'), last_digest=?1, new_items=?2 where url=?3",
            params![now, if fresh { 1 } else { 0 }, url]);
        if fresh { changed.push(json!({"url": url, "topics": topics.len()})); }
    }
    Ok(json!({"checked": true, "changed": changed}))
}

#[cfg(test)]
mod intake_tests {
    use super::{digest, parse_page, similarity, tokens, verdict};

    #[test]
    fn headings_parse_without_backreferences() {
        let html = "<title>Guide</title><article><h2>Auto layout padding</h2><p>Padding controls the empty space between the boundary of a frame and its child layers.</p><h3>Grid resize</h3><p>Columns keep fractional width while the container changes size across two breakpoints.</p></article>";
        let (title, topics) = parse_page(html);
        assert_eq!(title, "Guide");
        assert_eq!(topics.len(), 2);
        assert_eq!(topics[0].0, "Auto layout padding");
        assert!(topics[0].1.contains("Padding controls"));
    }

    #[test]
    fn noise_is_ignored() {
        let html = "<script>var a=1;</script><nav><p>menu noise long enough to be a paragraph but must be ignored</p></nav><article><h2>Real topic</h2><p>Real description long enough to become evidence for the lesson acceptance criteria.</p></article>";
        let (_, topics) = parse_page(html);
        assert_eq!(topics.len(), 1);
        assert!(topics[0].1.contains("Real description"));
    }

    #[test]
    fn identical_skill_is_known_when_confirmed() {
        let a = tokens("Отступы Auto Layout в карточке");
        let b = tokens("Отступы Auto Layout в карточке");
        let s = similarity(&a, &b);
        assert!(s > 0.9);
        assert_eq!(verdict(s, 3), "known");
        assert_eq!(verdict(s, 0), "compare");
    }

    #[test]
    fn unrelated_topic_requires_study() {
        let a = tokens("Векторные иллюстрации в режиме Draw");
        let b = tokens("Отступы Auto Layout в карточке");
        assert_eq!(verdict(similarity(&a, &b), 5), "study");
    }

    #[test]
    fn digest_changes_when_topics_change() {
        let a = vec![(String::from("T1"), String::new())];
        let b = vec![(String::from("T1"), String::new()), (String::from("T2"), String::new())];
        assert_ne!(digest(&a), digest(&b));
    }
}
"@

Say "--- 1 МОДУЛЬ ЗАДАНИЯ НА ОБУЧЕНИЕ ---"
$mp="$repo\frontend\src-tauri\src\study_intake.rs"
if(Test-Path -LiteralPath $mp){ Bk $mp }
Wr $mp $mod
Say "  study_intake.rs записан"

Say ""
Say "--- 2 КОМАНДЫ ---"
$fc="$repo\frontend\src-tauri\src\figma_course.rs"; Bk $fc
$cmd=@"

#[tauri::command]
pub(crate) async fn study_plan_create(app: AppHandle, url: String) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_intake::create(&db, &url).await
}

#[tauri::command]
pub(crate) async fn study_plan_list(app: AppHandle) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_intake::list(&db)
}

#[tauri::command]
pub(crate) async fn study_plan_start(app: AppHandle, plan_id: String) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_intake::start(&db, &plan_id)
}

#[tauri::command]
pub(crate) async fn study_subscribe(app: AppHandle, url: String) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_intake::subscribe(&db, &url)
}

#[tauri::command]
pub(crate) async fn study_check_updates(app: AppHandle) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_intake::check(&db).await
}
"@
$t=[System.IO.File]::ReadAllText($fc)
if($t -match 'async fn study_plan_create'){ Say "  уже есть" } else { Wr $fc ($t+$cmd); Say "  5 команд добавлены" }

Say ""
Say "--- 3 РЕГИСТРАЦИЯ ---"
$lp="$repo\frontend\src-tauri\src\lib.rs"; Bk $lp
$t=[System.IO.File]::ReadAllText($lp)
if($t -notmatch '(?m)^mod study_intake;'){
  $m=[regex]::Match($t,'(?m)^mod core_db;')
  if($m.Success){ $t=$t.Substring(0,$m.Index+$m.Length)+"`nmod study_intake;"+$t.Substring($m.Index+$m.Length); Wr $lp $t; Say "  mod добавлен" }
  else { Say "STOP: якорь mod"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='figma_course::learning_kickstart, figma_course::learning_trace,'
  if($t -match 'study_plan_create'){ Say "  команды уже есть" }
  elseif($t.Contains($a)){
    $add="`n            figma_course::study_plan_create, figma_course::study_plan_list, figma_course::study_plan_start,"
    $add+="`n            figma_course::study_subscribe, figma_course::study_check_updates,"
    Wr $lp $t.Replace($a,$a+$add); Say "  команды зарегистрированы"
  } else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 4 ВКЛАДКА ЗАДАНИЯ ---"
if($ok){
  $panel="$repo\frontend\src\LearningPanel.jsx"; Bk $panel
  $t=[System.IO.File]::ReadAllText($panel)
  $a1="  { id: 'context', label: 'Контекст' }"
  $a2='    context: (context?.attempts ?? []).length'
  $a3='export default function LearningPanel({ lessons, sources, trace, context, arch, busy, onOpen, onShow, onReview, onAddSource, onKickstart }) {'
  $a4="      {tab === 'context' && ("
  $good=$t.Contains($a1) -and $t.Contains($a2) -and $t.Contains($a3) -and $t.Contains($a4)
  Say ("  якоря: " + $good)
  if(-not $good){ Say "STOP: якоря панели"; $ok=$false }
  else {
    if($t -notmatch "id: 'plan'"){
      $t=$t.Replace($a1,"  { id: 'plan', label: 'Задание' },`n"+$a1)
      $t=$t.Replace($a2,$a2+",`n    plan: (plans?.plans ?? []).length")
      $t=$t.Replace($a3,'export default function LearningPanel({ lessons, sources, trace, context, arch, plans, busy, onOpen, onShow, onReview, onAddSource, onKickstart, onPlanStart, onSubscribe, onCheckUpdates }) {')
      $ui=@"
      {tab === 'plan' && (
        <div className="sx-list">
          <div className="sx-toolbar">
            <button className="sx-btn" disabled={busy} onClick={onCheckUpdates}>Проверить обновления источников</button>
            <span className="sx-note">планов: <b>{(plans?.plans ?? []).length}</b> · подписок: <b>{(plans?.subscriptions ?? []).length}</b></span>
          </div>
          {(plans?.plans ?? []).length === 0 && <div className="sx-empty"><b>Заданий пока нет</b>Вставь ссылку в поле «Источник знаний» и нажми «Добавить» — ядро разберёт материал, сравнит с имеющимися навыками и составит бэклог уроков.</div>}
          {(plans?.plans ?? []).map(p => {
            const tp = (plans?.topics ?? []).filter(x => x.plan_id === p.id);
            const ls = (plans?.lessons ?? []).filter(x => x.plan_id === p.id);
            const done = ls.filter(x => x.percent === 100).length;
            const sub = (plans?.subscriptions ?? []).some(s => s.url === p.source_url);
            return <article className="sx-card" key={p.id}>
              <div className="sx-card-top">
                <div style={{flex:1,minWidth:0}}>
                  <div className="sx-card-title">{p.title || p.source_url}</div>
                  <button className="sx-link" onClick={() => onOpen(p.source_url)}>{p.source_url}</button>
                  <div className="sx-card-sub" style={{marginTop:5}}><b>Цель:</b> {p.goal}</div>
                  <div className="sx-card-sub"><b>Ожидаемый результат:</b> {p.expected_result}</div>
                </div>
                <Badge state={p.state} />
              </div>
              <div className="sx-crit">
                {tp.map((x,i) => <div className="sx-crit-row" key={i}>
                  <span className={'sx-crit-mark ' + (x.verdict === 'known' ? 'is-ok' : 'is-bad')}>{x.verdict === 'known' ? '✓' : (x.verdict === 'compare' ? '⇄' : '+')}</span>
                  <span><b>{x.topic}</b>
                    <div className="sx-crit-val">{x.rationale}</div>
                    {x.verdict === 'compare' && x.existing_skill && <div className="sx-crit-val">Текущий навык: {x.existing_skill} · совпадение {Math.round((x.similarity||0)*100)}%</div>}
                  </span>
                </div>)}
              </div>
              {ls.length > 0 && <div className="sx-todo">
                <b>Бэклог уроков · {done} из {ls.length} при 100%</b>
                {ls.map(x => <div key={x.ordinal}>{x.ordinal}. {x.title} — {x.task} <span style={{opacity:.7}}>({x.percent}%)</span></div>)}
              </div>}
              <div className="sx-toolbar" style={{marginTop:9}}>
                {p.state !== 'running' && <button className="sx-btn is-primary is-sm" disabled={busy} onClick={() => onPlanStart(p.id)}>Начать обучение</button>}
                {!sub && <button className="sx-btn is-sm" disabled={busy} onClick={() => onSubscribe(p.source_url)}>Подписаться на источник</button>}
                {sub && <span className="sx-badge is-ok">подписка активна</span>}
              </div>
            </article>;
          })}
          {(plans?.subscriptions ?? []).some(s => s.new_items > 0) && <div className="sx-todo">
            <b>В источниках появилось новое</b>
            {plans.subscriptions.filter(s => s.new_items > 0).map(s => <div key={s.url}>{s.url} — добавь как задание, чтобы разобрать новые темы</div>)}
          </div>}
        </div>
      )}
"@
      $t=$t.Replace($a4,$ui+"`n"+$a4)
      Wr $panel $t
      Say "  вкладка Задание добавлена"
    } else { Say "  уже есть" }
  }
}

Say ""
Say "--- 5 ПОДКЛЮЧЕНИЕ К ПАНЕЛИ КУРСА ---"
if($ok){
  $jp="$repo\frontend\src\FigmaCourseProgress.jsx"; Bk $jp
  $t=[System.IO.File]::ReadAllText($jp)
  $a1='const [arch, setArch] = useState(null);'
  $a2="invoke('learning_context').then(v => { if (!closed) setContext(v); }).catch(() => {});"
  $a3='<LearningPanel lessons={lessonData} sources={sources} trace={trace} context={context} arch={arch} busy={busy}'
  $a4="onAddSource={url => act('study_source_add', { url })} />"
  $good=$t.Contains($a1) -and $t.Contains($a2) -and $t.Contains($a3)
  Say ("  якоря: " + $good)
  if(-not $good){ Say "STOP: якоря курса"; $ok=$false }
  else {
    if($t -notmatch 'const \[plans'){ $t=$t.Replace($a1,$a1+"`n  const [plans, setPlans] = useState(null);") }
    if($t -notmatch "invoke\('study_plan_list'\)"){ $t=$t.Replace($a2,$a2+"`n      invoke('study_plan_list').then(v => { if (!closed) setPlans(v); }).catch(() => {});") }
    $t=$t.Replace($a3,'<LearningPanel lessons={lessonData} sources={sources} trace={trace} context={context} arch={arch} plans={plans} busy={busy}')
    if($t.Contains($a4)){
      $rep="onAddSource={url => act('study_plan_create', { url })}`n      onPlanStart={id => act('study_plan_start', { planId: id })}`n      onSubscribe={url => act('study_subscribe', { url })}`n      onCheckUpdates={() => act('study_check_updates')} />"
      $t=$t.Replace($a4,$rep)
      Say "  Добавление ссылки теперь создаёт задание"
    } else { Say "  якорь onAddSource не найден — проверь вручную" }
    Wr $jp $t
  }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'intake_tests|test result|FAILED|error\[|error:' | Select-Object -First 20 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА 0.24.0 ---"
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
  git -c core.autocrlf=false commit --no-verify -m "0.24.0: study intake - analysis, skill comparison, lesson backlog, subscriptions and update monitoring" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
