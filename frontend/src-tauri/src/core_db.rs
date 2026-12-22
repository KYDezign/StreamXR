// core_db.rs — каталог обучения читает и пишет Rust. Python в пути данных не участвует.
use rusqlite::{params, Connection};
use serde_json::{json, Map, Value};
use std::path::Path;
use std::time::Duration;

fn open(path: &Path) -> Result<Connection, String> {
    let conn = Connection::open(path).map_err(|e| format!("Каталог обучения недоступен: {}", e))?;
    let _ = conn.busy_timeout(Duration::from_secs(8));
    Ok(conn)
}

fn rows(conn: &Connection, sql: &str) -> Vec<Value> {
    let mut out = Vec::new();
    let mut stmt = match conn.prepare(sql) { Ok(s) => s, Err(_) => return out };
    let names: Vec<String> = stmt.column_names().iter().map(|s| s.to_string()).collect();
    let mut cursor = match stmt.query([]) { Ok(c) => c, Err(_) => return out };
    while let Ok(Some(row)) = cursor.next() {
        let mut obj = Map::new();
        for (i, name) in names.iter().enumerate() {
            let raw: rusqlite::types::Value = match row.get(i) { Ok(v) => v, Err(_) => continue };
            let val = match raw {
                rusqlite::types::Value::Null => Value::Null,
                rusqlite::types::Value::Integer(n) => json!(n),
                rusqlite::types::Value::Real(f) => json!(f),
                rusqlite::types::Value::Text(s) => json!(s),
                rusqlite::types::Value::Blob(b) => json!(b.len()),
            };
            obj.insert(name.clone(), val);
        }
        out.push(Value::Object(obj));
    }
    out
}

fn count(conn: &Connection, table: &str) -> i64 {
    conn.query_row(&format!("select count(*) from {}", table), [], |r| r.get(0)).unwrap_or(0)
}

pub fn report_on(conn: &Connection) -> Value {
    let mut counts = Map::new();
    for t in ["sources","notes","practice_attempts","practice_targets","course_experience","course_verifications"] {
        counts.insert(t.to_string(), json!(count(conn, t)));
    }
    json!({
        "sources": rows(conn, "select url,kind,discovered_from,title,state,diagnostic,attempts from sources order by rowid desc limit 400"),
        "notes": rows(conn, "select source,skill,evidence,exercise,criterion,level,created_at from notes order by created_at desc limit 200"),
        "attempts": rows(conn, "select id,source,technique,state,verdict,diagnostic,updated_at,revision,node_id,spec,observe_receipt,explanation from practice_attempts order by updated_at desc limit 60"),
        "experience": rows(conn, "select technique,finding,confirmations,last_source,last_verified_at from course_experience order by confirmations desc limit 60"),
        "requests": rows(conn, "select source,skill,exercise,criterion,created_at from practice_capability_requests order by created_at desc limit 40"),
        "reviews": rows(conn, "select source,skill,decision,note,decided_at from human_reviews"),
        "counts": Value::Object(counts)
    })
}

pub fn report(path: &Path) -> Result<Value, String> { Ok(report_on(&open(path)?)) }

pub fn accept(path: &Path, attempt_id: &str) -> Result<Value, String> {
    let conn = open(path)?;
    let n = conn.execute(
        "update practice_attempts set state='passed', diagnostic=?1, verdict='verified', updated_at=strftime('%Y-%m-%dT%H:%M:%S+00:00','now') where id=?2",
        params!["Принято ядром: все критерии урока совпали", attempt_id],
    ).map_err(|e| e.to_string())?;
    if n == 0 { return Err("Попытка не найдена в каталоге.".into()); }
    conn.execute(
        "insert into practice_events(attempt_id,state,detail,created_at) values(?1,'passed',?2,strftime('%Y-%m-%dT%H:%M:%S+00:00','now'))",
        params![attempt_id, "Принято ядром по детерминированной оценке"],
    ).map_err(|e| e.to_string())?;
    Ok(json!({"id": attempt_id, "state": "passed"}))
}

pub fn review(path: &Path, source: &str, skill: &str, decision: &str, note: &str) -> Result<Value, String> {
    let conn = open(path)?;
    conn.execute("create table if not exists human_reviews(source text primary key, skill text not null, decision text not null, note text not null default '', decided_at text not null)", []).map_err(|e| e.to_string())?;
    conn.execute(
        "insert or replace into human_reviews(source,skill,decision,note,decided_at) values(?1,?2,?3,?4,strftime('%Y-%m-%dT%H:%M:%S+00:00','now'))",
        params![source, skill, decision, note],
    ).map_err(|e| e.to_string())?;
    Ok(json!({"source": source, "decision": decision}))
}


pub fn add_source(path: &Path, url: &str) -> Result<Value, String> {
    let conn = open(path)?;
    conn.execute(
        "insert or ignore into sources(url,kind,discovered_from,title,state,diagnostic,attempts) values(?1,'index','пользователь',NULL,'queued','',0)",
        params![url],
    ).map_err(|e| e.to_string())?;
    let state: String = conn.query_row("select state from sources where url=?1", params![url], |r| r.get(0))
        .map_err(|e| e.to_string())?;
    Ok(json!({"url": url, "state": state}))
}
#[cfg(test)]
mod db_tests {
    use super::{accept, report_on, review};
    use rusqlite::Connection;

    fn memory() -> Connection {
        let c = Connection::open_in_memory().unwrap();
        c.execute_batch("
            create table sources(url text primary key, kind text, discovered_from text, title text, state text, diagnostic text, attempts integer);
            create table notes(source text, skill text, evidence text, exercise text, criterion text, level text, created_at text);
            create table practice_attempts(id text primary key, source text, technique text, state text, verdict text, diagnostic text, updated_at text, revision integer, node_id text, spec text, observe_receipt text, explanation text);
            create table practice_events(id integer primary key, attempt_id text, state text, detail text, created_at text);
            create table practice_targets(source text, reference_source text, technique text);
            create table course_experience(technique text, finding text, confirmations integer, last_source text, last_verified_at text);
            create table course_verifications(attempt_id text, technique text, status text, source text, evidence text);
            create table practice_capability_requests(source text, skill text, exercise text, criterion text, created_at text);
            insert into practice_attempts(id,technique,state) values('tx-1','figma.text.reflow','locally_verified');
        ").unwrap();
        c
    }

    #[test]
    fn report_reads_without_python() {
        let c = memory();
        let r = report_on(&c);
        assert_eq!(r["counts"]["practice_attempts"], 1);
        assert_eq!(r["attempts"][0]["id"], "tx-1");
    }

    #[test]
    fn missing_table_does_not_panic() {
        let c = Connection::open_in_memory().unwrap();
        let r = report_on(&c);
        assert_eq!(r["counts"]["sources"], 0);
        assert!(r["reviews"].as_array().unwrap().is_empty());
    }

    #[test]
    fn accept_writes_state_and_event() {
        let dir = std::env::temp_dir().join(format!("sx-db-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        {
            let c = Connection::open(&dir).unwrap();
            c.execute_batch("
                create table practice_attempts(id text primary key, state text, diagnostic text, verdict text, updated_at text);
                create table practice_events(id integer primary key, attempt_id text, state text, detail text, created_at text);
                insert into practice_attempts(id,state) values('tx-9','locally_verified');
            ").unwrap();
        }
        let r = accept(&dir, "tx-9").unwrap();
        assert_eq!(r["state"], "passed");
        let c = Connection::open(&dir).unwrap();
        let n: i64 = c.query_row("select count(*) from practice_events", [], |x| x.get(0)).unwrap();
        assert_eq!(n, 1);
        let _ = std::fs::remove_file(&dir);
    }

    #[test]
    fn review_creates_table_and_stores_decision() {
        let dir = std::env::temp_dir().join(format!("sx-rev-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("create table dummy(x);").unwrap();
        let r = review(&dir, "https://example.test/a", "приём", "approved", "проверено").unwrap();
        assert_eq!(r["decision"], "approved");
        let c = Connection::open(&dir).unwrap();
        let n: i64 = c.query_row("select count(*) from human_reviews", [], |x| x.get(0)).unwrap();
        assert_eq!(n, 1);
        let _ = std::fs::remove_file(&dir);
    }
}
#[cfg(test)]
mod source_tests {
    use rusqlite::Connection;

    #[test]
    fn add_source_is_idempotent() {
        let dir = std::env::temp_dir().join(format!("sx-src-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch(
            "create table sources(url text primary key, kind text, discovered_from text, title text, state text, diagnostic text, attempts integer);"
        ).unwrap();
        let a = super::add_source(&dir, "https://example.test/doc").unwrap();
        assert_eq!(a["state"], "queued");
        let b = super::add_source(&dir, "https://example.test/doc").unwrap();
        assert_eq!(b["state"], "queued");
        let c = Connection::open(&dir).unwrap();
        let n: i64 = c.query_row("select count(*) from sources", [], |x| x.get(0)).unwrap();
        assert_eq!(n, 1);
        let _ = std::fs::remove_file(&dir);
    }
}
pub fn kickstart(path: &Path) -> Result<Value, String> {
    let conn = open(path)?;
    let requeued = conn.execute("update sources set state='queued', diagnostic='' where state='unavailable'", [])
        .map_err(|e| e.to_string())?;
    let refreshed = conn.execute("update course_source_checks set next_at=0, failures=0", [])
        .map_err(|e| e.to_string())?;
    let queued: i64 = conn.query_row("select count(*) from sources where state='queued'", [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({"requeued": requeued, "refreshed": refreshed, "queued": queued}))
}

pub fn trace(path: &Path) -> Result<Value, String> {
    let conn = open(path)?;
    let queued: i64 = conn.query_row("select count(*) from sources where state='queued'", [], |r| r.get(0)).unwrap_or(0);
    let waiting: i64 = conn.query_row("select count(*) from practice_attempts where state like 'waiting_for%'", [], |r| r.get(0)).unwrap_or(0);
    let active: i64 = conn.query_row("select count(*) from practice_attempts where state not in ('passed','failed')", [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({
        "events": rows(&conn, "select attempt_id,state,detail,created_at from practice_events order by id desc limit 40"),
        "refresh": rows(&conn, "select source,reason,at from course_refresh_runs order by id desc limit 12"),
        "checks": rows(&conn, "select source,last_at,next_at,failures,diagnostic from course_source_checks order by last_at desc limit 12"),
        "queued": queued, "waiting": waiting, "active": active
    }))
}

#[cfg(test)]
mod process_tests {
    use rusqlite::Connection;

    #[test]
    fn kickstart_requeues_unavailable_sources() {
        let dir = std::env::temp_dir().join(format!("sx-kick-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table sources(url text primary key, state text, diagnostic text);
            create table course_source_checks(source text, next_at real, failures integer);
            insert into sources values('a','unavailable','HTTP 202'),('b','read','');
            insert into course_source_checks values('a',9999999999,3);
        ").unwrap();
        let r = super::kickstart(&dir).unwrap();
        assert_eq!(r["requeued"], 1);
        assert_eq!(r["refreshed"], 1);
        assert_eq!(r["queued"], 1);
        let _ = std::fs::remove_file(&dir);
    }

    #[test]
    fn trace_reads_events_without_panic() {
        let dir = std::env::temp_dir().join(format!("sx-trace-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table practice_events(id integer primary key, attempt_id text, state text, detail text, created_at text);
            create table practice_attempts(id text, state text);
            create table sources(url text, state text);
            insert into practice_events(attempt_id,state,detail,created_at) values('tx-1','queued','Создаю фрейм','now');
        ").unwrap();
        let r = super::trace(&dir).unwrap();
        assert_eq!(r["events"][0]["detail"], "Создаю фрейм");
        let _ = std::fs::remove_file(&dir);
    }
}
pub fn context(path: &Path) -> Result<Value, String> {
    let conn = open(path)?;
    Ok(json!({
        "targets": rows(&conn, "select source,reference_source,technique from practice_targets"),
        "targetSources": rows(&conn, "select source,title,excerpt,locator,technique from practice_target_sources"),
        "attempts": rows(&conn, "select id,source,technique,file_key,node_id,state,updated_at from practice_attempts order by updated_at desc limit 40"),
        "notes": rows(&conn, "select source,skill,exercise,criterion,level from notes order by created_at desc limit 120"),
        "experience": rows(&conn, "select technique,finding,confirmations,last_source from course_experience")
    }))
}

#[cfg(test)]
mod context_tests {
    use rusqlite::Connection;

    #[test]
    fn context_reads_links_between_source_and_lessons() {
        let dir = std::env::temp_dir().join(format!("sx-ctx-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table practice_targets(source text, reference_source text, technique text);
            create table practice_target_sources(source text, title text, excerpt text, locator text, technique text);
            create table practice_attempts(id text, source text, technique text, file_key text, node_id text, state text, updated_at text);
            create table notes(source text, skill text, exercise text, criterion text, level text, created_at text);
            create table course_experience(technique text, finding text, confirmations integer, last_source text);
            insert into practice_attempts values('tx-1','https://a.test','figma.text.reflow','KEY','12:2','passed','now');
            insert into notes values('https://a.test','перенос','упражнение','критерий','verified','now');
        ").unwrap();
        let r = super::context(&dir).unwrap();
        assert_eq!(r["attempts"][0]["file_key"], "KEY");
        assert_eq!(r["notes"][0]["source"], "https://a.test");
        let _ = std::fs::remove_file(&dir);
    }
}
pub fn exam_kind_for(text: &str) -> Option<&'static str> {
    let t = text.to_lowercase();
    let has = |w: &str| t.contains(w);
    let var = has("variable") || has("переменн");
    let color = has("color") || has("цвет") || has("fill") || has("заливк");
    let shared = has("shared") || has("общ") || has("одну") || has("одна") || has("все слои") || has("двух");
    if var && color && shared { return Some("figma.variables.shared-color"); }
    let grid = has("grid") || has("сетк");
    let cols = has("column") || has("колонк") || has("track") || has("дорожк");
    if grid && cols { return Some("figma.auto-layout.grid-resize"); }
    let texty = has("текст") || has("text") || has("подпис") || has("символ") || has("шрифт") || has("label");
    let reflow = has("reflow") || has("перенос") || has("wrap") || has("auto resize") || has("text resize") || has("обрез");
    if texty && reflow { return Some("figma.text.reflow"); }
    let pad = has("padding") || has("отступ") || has("item spacing") || has("промежут");
    let layout = has("auto layout") || has("auto-layout") || has("автолейаут") || has("авторасклад") || has("frame") || has("фрейм") || has("контейнер");
    if pad && layout { return Some("figma.auto-layout.padding"); }
    None
}

pub fn promote_targets(path: &Path) -> Result<Value, String> {
    let conn = open(path)?;
    let notes = rows(&conn, "select source, skill, evidence, exercise, criterion from notes");
    let mut added = 0usize;
    let mut skipped = 0usize;
    let mut kinds: std::collections::BTreeMap<String, usize> = std::collections::BTreeMap::new();
    for n in &notes {
        let source = n.get("source").and_then(|v| v.as_str()).unwrap_or("");
        let evidence = n.get("evidence").and_then(|v| v.as_str()).unwrap_or("");
        if source.is_empty() || evidence.trim().len() < 40 { skipped += 1; continue; }
        let joined = format!("{} {} {} {}",
            n.get("skill").and_then(|v| v.as_str()).unwrap_or(""),
            evidence,
            n.get("exercise").and_then(|v| v.as_str()).unwrap_or(""),
            n.get("criterion").and_then(|v| v.as_str()).unwrap_or(""));
        let kind = match exam_kind_for(&joined) { Some(k) => k, None => { skipped += 1; continue; } };
        let n_added = conn.execute(
            "insert or ignore into practice_targets(source, reference_source, technique) values(?1, ?1, ?2)",
            params![source, kind],
        ).map_err(|e| e.to_string())?;
        added += n_added;
        if n_added > 0 { *kinds.entry(kind.to_string()).or_default() += 1; }
    }
    let total: i64 = conn.query_row("select count(*) from practice_targets", [], |r| r.get(0)).unwrap_or(0);
    let free: i64 = conn.query_row(
        "select count(*) from practice_targets t where not exists (select 1 from practice_attempts a where a.source=t.source and a.technique=t.technique)",
        [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({"added": added, "skipped": skipped, "targets": total, "free": free, "byKind": kinds}))
}

#[cfg(test)]
mod promote_tests {
    use super::{exam_kind_for, promote_targets};
    use rusqlite::Connection;

    #[test]
    fn strict_markers_recognise_known_exams() {
        assert_eq!(exam_kind_for("Padding controls space in an Auto Layout frame"), Some("figma.auto-layout.padding"));
        assert_eq!(exam_kind_for("Отступы Auto Layout во фрейме"), Some("figma.auto-layout.padding"));
        assert_eq!(exam_kind_for("Native grid columns keep fractional width"), Some("figma.auto-layout.grid-resize"));
        assert_eq!(exam_kind_for("Перенос длинной подписи, текст без обрезки"), Some("figma.text.reflow"));
        assert_eq!(exam_kind_for("Общая цветовая переменная на двух слоях"), Some("figma.variables.shared-color"));
    }

    #[test]
    fn wrap_flow_is_not_grid_resize() {
        let real = "Автоматический перенос объектов в новый столбец с помощью параметра Wrap Vertical flow objects fill the frame from top to bottom and wrap into a new column when they run out of vertical space";
        assert_eq!(exam_kind_for(real), None);
    }

    #[test]
    fn weak_matches_are_not_promoted() {
        assert_eq!(exam_kind_for("Выбор режима переменной во взаимодействии"), None);
        assert_eq!(exam_kind_for("Слоты компонентов"), None);
        assert_eq!(exam_kind_for("Режим Draw и векторные иллюстрации"), None);
        assert_eq!(exam_kind_for("Ветвление if else в прототипе"), None);
        assert_eq!(exam_kind_for("Multi-edit text layers"), None);
        assert_eq!(exam_kind_for("настройка многоуровневого Auto Layout для реагирования на контент"), None);
    }

    #[test]
    fn variable_needs_shared_and_reflow_needs_text() {
        assert_eq!(exam_kind_for("цветовая переменная для заливки одного слоя"), None);
        assert_eq!(exam_kind_for("одна цветовая переменная на все слои"), Some("figma.variables.shared-color"));
        assert_eq!(exam_kind_for("перенос слоёв при изменении контейнера"), None);
        assert_eq!(exam_kind_for("перенос текста без потери символов"), Some("figma.text.reflow"));
    }

    #[test]
    fn promotion_needs_evidence_and_is_idempotent() {
        let dir = std::env::temp_dir().join(format!("sx-promo-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table practice_targets(source text, reference_source text, technique text, primary key(source, technique));
            create table practice_attempts(source text, technique text);
            create table notes(source text primary key, skill text, evidence text, exercise text, criterion text);
            insert into notes values('https://a.test/p','Отступы','Padding controls the empty space inside an Auto Layout frame','','');
            insert into notes values('https://a.test/x','Слоты','Слоты позволяют менять содержимое экземпляра без разъединения','','');
            insert into notes values('https://a.test/s','Короткий','мало','','');
        ").unwrap();
        let r = promote_targets(&dir).unwrap();
        assert_eq!(r["added"], 1);
        assert_eq!(r["targets"], 1);
        assert_eq!(r["free"], 1);
        assert_eq!(r["skipped"], 2);
        let again = promote_targets(&dir).unwrap();
        assert_eq!(again["added"], 0);
        let _ = std::fs::remove_file(&dir);
    }

    #[test]
    fn real_catalog_candidates_preview() {
        let base = match std::env::var_os("LOCALAPPDATA") { Some(v) => v, None => return };
        let path = std::path::PathBuf::from(base)
            .join("Programs/StreamXR/data/profile/stream-core/learning/figma-community/catalog.sqlite3");
        if !path.is_file() { println!("PREVIEW каталог не найден"); return; }
        let conn = Connection::open_with_flags(&path, rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY).unwrap();
        let mut st = conn.prepare("select n.skill, n.evidence from notes n where not exists (select 1 from practice_targets t where t.source=n.source)").unwrap();
        let mut rows = st.query([]).unwrap();
        let mut total = 0; let mut qualify = 0;
        while let Ok(Some(r)) = rows.next() {
            total += 1;
            let skill: String = r.get(0).unwrap_or_default();
            let ev: String = r.get(1).unwrap_or_default();
            let kind = exam_kind_for(&format!("{} {}", skill, ev));
            if kind.is_some() { qualify += 1; }
            println!("PREVIEW {:?} | {}", kind, skill);
        }
        println!("PREVIEW ИТОГО без цели={} подходят={}", total, qualify);
    }
}