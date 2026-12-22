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