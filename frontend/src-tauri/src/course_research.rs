// course_research.rs — исследователь курса на Rust. Без Python, без PowerShell, без node.
use regex::Regex;
use rusqlite::{params, Connection};
use serde_json::{json, Value};
use std::path::Path;
use std::time::Duration;

fn open(path: &Path) -> Result<Connection, String> {
    let c = Connection::open(path).map_err(|e| format!("Каталог обучения недоступен: {}", e))?;
    let _ = c.busy_timeout(Duration::from_secs(10));
    Ok(c)
}

fn clean(s: &str) -> String {
    let tags = Regex::new(r"(?is)<[^>]+>").unwrap();
    let t = tags.replace_all(s, " ");
    let t = t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
             .replace("&gt;", ">").replace("&quot;", "\"").replace("&#39;", "'");
    t.split_whitespace().collect::<Vec<_>>().join(" ")
}

pub fn parse_page(html: &str) -> (String, Vec<(String, String)>, Vec<String>) {
    let title = Regex::new(r"(?is)<title[^>]*>(.*?)</title>").unwrap()
        .captures(html).and_then(|c| c.get(1)).map(|m| clean(m.as_str())).unwrap_or_default();
    let body = Regex::new(r"(?is)<(?:article|main)\b[^>]*>(.*?)</(?:article|main)>").unwrap()
        .captures(html).and_then(|c| c.get(1)).map(|m| m.as_str().to_string())
        .unwrap_or_else(|| html.to_string());
    let noise = Regex::new(r"(?is)<(?:script|style|svg|nav|footer|noscript)\b[^>]*>.*?</(?:script|style|svg|nav|footer|noscript)>").unwrap();
    let body = noise.replace_all(&body, " ").to_string();

    let mut topics: Vec<(String, String)> = Vec::new();
    let head = Regex::new(r"(?is)<h([1-3])[^>]*>(.*?)</h\1>").unwrap();
    for c in head.captures_iter(&body) {
        let text = clean(c.get(2).map(|m| m.as_str()).unwrap_or(""));
        if text.chars().count() >= 8 && text.chars().count() <= 160 {
            topics.push((text, String::new()));
        }
        if topics.len() >= 12 { break; }
    }
    let para = Regex::new(r"(?is)<p[^>]*>(.*?)</p>").unwrap();
    let paras: Vec<String> = para.captures_iter(&body)
        .map(|c| clean(c.get(1).map(|m| m.as_str()).unwrap_or("")))
        .filter(|t| t.chars().count() >= 60).take(12).collect();
    for (i, t) in topics.iter_mut().enumerate() {
        if let Some(p) = paras.get(i) { t.1 = p.chars().take(600).collect(); }
    }
    if topics.is_empty() {
        if let Some(p) = paras.first() {
            let name = if title.is_empty() { String::from("Материал источника") } else { title.clone() };
            topics.push((name, p.chars().take(600).collect()));
        }
    }

    let mut links: Vec<String> = Vec::new();
    let href = Regex::new(r#"(?is)<a[^>]+href\s*=\s*["']([^"']+)["']"#).unwrap();
    for c in href.captures_iter(html) {
        let u = c.get(1).map(|m| m.as_str()).unwrap_or("").to_string();
        if u.starts_with("https://") && !u.contains('#') && !links.contains(&u) { links.push(u); }
        if links.len() >= 60 { break; }
    }
    (title, topics, links)
}

fn mark(conn: &Connection, url: &str, state: &str, title: &str, diagnostic: &str) -> Result<(), String> {
    conn.execute("update sources set state=?1, title=case when ?2<>'' then ?2 else title end, diagnostic=?3, attempts=attempts+1 where url=?4",
        params![state, title, diagnostic, url]).map_err(|e| e.to_string())?;
    Ok(())
}

fn log_run(conn: &Connection, url: &str, reason: &str) {
    let _ = conn.execute("insert into course_refresh_runs(source,reason,at) values(?1,?2,strftime('%s','now'))", params![url, reason]);
}

pub async fn step(db: &Path) -> Result<Value, String> {
    let picked = {
        let conn = open(db)?;
        conn.query_row("select url,kind from sources where state='queued' order by rowid limit 1", [],
            |r| Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?))).ok()
    };
    let (url, _kind) = match picked {
        Some(v) => v,
        None => return Ok(json!({"idle": true, "reason": "очередь источников пуста — нажмите «Возобновить поиск»"})),
    };
    let parsed = match reqwest::Url::parse(&url) {
        Ok(u) => u,
        Err(e) => {
            let conn = open(db)?;
            mark(&conn, &url, "unavailable", "", &format!("Некорректная ссылка: {}", e))?;
            log_run(&conn, &url, "ссылка не разобрана");
            return Ok(json!({"url": url, "state": "unavailable", "reason": e.to_string()}));
        }
    };
    if !crate::study_runtime::permitted_url(&parsed) {
        let conn = open(db)?;
        mark(&conn, &url, "unavailable", "", "Хост вне списка разрешённых")?;
        log_run(&conn, &url, "хост не разрешён");
        return Ok(json!({"url": url, "state": "unavailable", "reason": "хост не разрешён"}));
    }
    let client = reqwest::Client::builder().timeout(Duration::from_secs(25))
        .user_agent("StreamXR Learning/1.0").build().map_err(|e| e.to_string())?;
    let html = match client.get(parsed).send().await {
        Ok(r) => match r.error_for_status() {
            Ok(r) => r.text().await.unwrap_or_default(),
            Err(e) => {
                let conn = open(db)?;
                mark(&conn, &url, "unavailable", "", &format!("HTTP: {}", e))?;
                log_run(&conn, &url, "ответ HTTP с ошибкой");
                return Ok(json!({"url": url, "state": "unavailable", "reason": e.to_string()}));
            }
        },
        Err(e) => {
            let conn = open(db)?;
            mark(&conn, &url, "unavailable", "", &format!("Сеть: {}", e))?;
            log_run(&conn, &url, "сеть недоступна");
            return Ok(json!({"url": url, "state": "unavailable", "reason": e.to_string()}));
        }
    };

    let (title, topics, links) = parse_page(&html);
    let conn = open(db)?;
    let evidence: String = topics.iter().filter(|(_, e)| !e.is_empty())
        .map(|(s, e)| format!("{}: {}", s, e)).collect::<Vec<_>>().join("\n");
    let main_skill = topics.first().map(|(s, _)| s.clone()).unwrap_or_else(|| title.clone());
    let mut noted = 0;
    if !evidence.is_empty() {
        noted = conn.execute(
            "insert or ignore into notes(source,skill,evidence,exercise,criterion,model,created_at,level) values(?1,?2,?3,?4,?5,'rust-research',strftime('%Y-%m-%dT%H:%M:%S+00:00','now'),'awaiting_practice')",
            params![url, main_skill, evidence.chars().take(4000).collect::<String>(),
                    format!("Проверить в редакторе: {}", main_skill),
                    "Фактические свойства объекта совпадают с описанием источника"],
        ).map_err(|e| e.to_string())?;
    }
    let steps = json!(topics.iter().map(|(s, e)| json!({"topic": s, "quote": e})).collect::<Vec<_>>());
    let _ = conn.execute(
        "insert or replace into source_assignments(source,status,title,steps_json,locator,checked_at,detail) values(?1,'read',?2,?3,?4,strftime('%Y-%m-%dT%H:%M:%S+00:00','now'),?5)",
        params![url, title, steps.to_string(), url, format!("тем выделено: {}", topics.len())],
    );
    let mut enqueued = 0;
    for link in links.iter().take(12) {
        if let Ok(u) = reqwest::Url::parse(link) {
            if crate::study_runtime::permitted_url(&u) {
                enqueued += conn.execute(
                    "insert or ignore into sources(url,kind,discovered_from,title,state,diagnostic,attempts) values(?1,'article',?2,NULL,'queued','',0)",
                    params![link, url],
                ).unwrap_or(0);
            }
        }
    }
    mark(&conn, &url, "read", &title, "")?;
    log_run(&conn, &url, "прочитано исследователем Rust");
    let queued: i64 = conn.query_row("select count(*) from sources where state='queued'", [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({"url": url, "title": title, "state": "read", "topics": topics.len(),
              "note": noted, "enqueued": enqueued, "queued": queued}))
}

#[cfg(test)]
mod research_tests {
    use super::{clean, parse_page};

    #[test]
    fn headings_become_topics_with_quotes() {
        let html = "<html><head><title>Guide</title></head><body><article><h2>Auto layout padding</h2><p>Padding controls the empty space between the boundary of a frame and its child layers in every direction.</p><h2>Grid resize</h2><p>Columns keep their fractional width while the container changes size across two breakpoints.</p></article></body></html>";
        let (title, topics, _) = parse_page(html);
        assert_eq!(title, "Guide");
        assert_eq!(topics.len(), 2);
        assert_eq!(topics[0].0, "Auto layout padding");
        assert!(topics[0].1.contains("Padding controls"));
    }

    #[test]
    fn links_are_collected_without_fragments() {
        let html = "<a href=\"https://help.figma.com/hc/a\">a</a><a href=\"https://help.figma.com/hc/a#x\">dup</a><a href=\"http://x.test/b\">http</a>";
        let (_, _, links) = parse_page(html);
        assert_eq!(links.len(), 1);
        assert_eq!(links[0], "https://help.figma.com/hc/a");
    }

    #[test]
    fn page_without_headings_still_yields_topic() {
        let html = "<title>Only text</title><p>Long enough paragraph describing a technique that the researcher can record as evidence for later practice.</p>";
        let (_, topics, _) = parse_page(html);
        assert_eq!(topics.len(), 1);
        assert!(!topics[0].1.is_empty());
    }

    #[test]
    fn script_and_nav_are_ignored() {
        let html = "<script>var a=1;</script><nav><p>menu noise that should never become evidence for a lesson topic</p></nav><article><h2>Real topic here</h2><p>Real description of the technique that is long enough to be accepted as evidence.</p></article>";
        let (_, topics, _) = parse_page(html);
        assert_eq!(topics.len(), 1);
        assert!(topics[0].1.contains("Real description"));
    }

    #[test]
    fn entities_are_decoded() {
        assert_eq!(clean("<b>A &amp; B</b>&nbsp;C"), "A & B C");
    }
}