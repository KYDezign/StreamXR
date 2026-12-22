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