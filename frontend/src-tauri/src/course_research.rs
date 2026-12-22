// course_research.rs — исследователь на Rust рядом с Python. Темы из заголовков, не из четырёх шаблонов.
use regex::Regex;
use rusqlite::{params, Connection};
use serde_json::{json, Value};
use std::path::Path;
use std::time::Duration;

fn open(path: &Path) -> Result<Connection, String> {
    let c = Connection::open(path).map_err(|e| format!("Каталог обучения недоступен: {}", e))?;
    let _ = c.busy_timeout(Duration::from_secs(12));
    c.execute_batch("
        create table if not exists research_topics(
            id integer primary key, source text not null, topic text not null,
            quote text not null default '', found_at text not null,
            unique(source, topic));
    ").map_err(|e| e.to_string())?;
    Ok(c)
}

fn clean(s: &str) -> String {
    let tags = Regex::new(r"(?s)<[^>]+>").unwrap();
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
    let head = Regex::new(r"(?is)<h[1-3][^>]*>(.*?)</h[1-3]>").unwrap();
    for c in head.captures_iter(&body) {
        let text = clean(c.get(1).map(|m| m.as_str()).unwrap_or(""));
        let n = text.chars().count();
        if n >= 8 && n <= 160 && !topics.iter().any(|(t, _)| *t == text) { topics.push((text, String::new())); }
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
    let mut links: Vec<String> = Vec::new();
    let href = Regex::new(r#"(?is)<a[^>]+href\s*=\s*["']([^"']+)["']"#).unwrap();
    for c in href.captures_iter(html) {
        let u = c.get(1).map(|m| m.as_str()).unwrap_or("").to_string();
        if u.starts_with("https://") && !u.contains('#') && !links.contains(&u) { links.push(u); }
        if links.len() >= 60 { break; }
    }
    (title, topics, links)
}

pub async fn step(db: &Path) -> Result<Value, String> {
    let picked = {
        let conn = open(db)?;
        conn.query_row("select url from sources where state='queued' order by rowid limit 1", [],
            |r| r.get::<_, String>(0)).ok()
    };
    let url = match picked {
        Some(u) => u,
        None => return Ok(json!({"idle": true, "reason": "очередь пуста — нажмите «Возобновить поиск»"})),
    };
    let parsed = match reqwest::Url::parse(&url) {
        Ok(u) => u,
        Err(e) => {
            let conn = open(db)?;
            let _ = conn.execute("update sources set state='unavailable', diagnostic=?1 where url=?2", params![format!("Ссылка не разобрана: {}", e), url]);
            return Ok(json!({"url": url, "state": "unavailable"}));
        }
    };
    if !crate::study_runtime::permitted_url(&parsed) {
        let conn = open(db)?;
        let _ = conn.execute("update sources set state='unavailable', diagnostic='Хост вне списка разрешённых' where url=?1", params![url]);
        return Ok(json!({"url": url, "state": "unavailable", "reason": "хост не разрешён"}));
    }
    let client = reqwest::Client::builder().timeout(Duration::from_secs(25))
        .user_agent("StreamXR Learning/1.0").build().map_err(|e| e.to_string())?;
    let html = match client.get(parsed).send().await {
        Ok(r) => match r.error_for_status() {
            Ok(r) => r.text().await.unwrap_or_default(),
            Err(e) => {
                let conn = open(db)?;
                let _ = conn.execute("update sources set state='unavailable', diagnostic=?1 where url=?2", params![format!("HTTP: {}", e), url]);
                let _ = conn.execute("insert into course_refresh_runs(source,reason,at) values(?1,'ответ HTTP с ошибкой',strftime('%s','now'))", params![url]);
                return Ok(json!({"url": url, "state": "unavailable", "reason": e.to_string()}));
            }
        },
        Err(e) => {
            let conn = open(db)?;
            let _ = conn.execute("update sources set state='unavailable', diagnostic=?1 where url=?2", params![format!("Сеть: {}", e), url]);
            return Ok(json!({"url": url, "state": "unavailable", "reason": e.to_string()}));
        }
    };
    let (title, topics, links) = parse_page(&html);
    let conn = open(db)?;
    let mut stored = 0usize;
    for (topic, quote) in &topics {
        if quote.is_empty() { continue; }
        stored += conn.execute(
            "insert or ignore into research_topics(source,topic,quote,found_at) values(?1,?2,?3,strftime('%Y-%m-%dT%H:%M:%S+00:00','now'))",
            params![url, topic, quote]).unwrap_or(0);
    }
    let evidence: String = topics.iter().filter(|(_, q)| !q.is_empty())
        .map(|(t, q)| format!("{}: {}", t, q)).collect::<Vec<_>>().join("\n");
    let mut noted = 0;
    if !evidence.is_empty() {
        let skill = topics.first().map(|(t, _)| t.clone()).unwrap_or_else(|| title.clone());
        noted = conn.execute(
            "insert or ignore into notes(source,skill,evidence,exercise,criterion,model,created_at,level) values(?1,?2,?3,?4,?5,'rust-research',strftime('%Y-%m-%dT%H:%M:%S+00:00','now'),'awaiting_practice')",
            params![url, skill, evidence.chars().take(4000).collect::<String>(),
                    format!("Проверить в редакторе: {}", skill),
                    "Фактические свойства объекта совпадают с описанием источника"]).unwrap_or(0);
    }
    let mut enqueued = 0;
    for link in links.iter().take(12) {
        if let Ok(u) = reqwest::Url::parse(link) {
            if crate::study_runtime::permitted_url(&u) {
                enqueued += conn.execute(
                    "insert or ignore into sources(url,kind,discovered_from,title,state,diagnostic,attempts) values(?1,'article',?2,NULL,'queued','',0)",
                    params![link, url]).unwrap_or(0);
            }
        }
    }
    let _ = conn.execute("update sources set state='read', title=case when ?1<>'' then ?1 else title end, diagnostic='', attempts=attempts+1 where url=?2", params![title, url]);
    let _ = conn.execute("insert into course_refresh_runs(source,reason,at) values(?1,'прочитано исследователем Rust',strftime('%s','now'))", params![url]);
    let queued: i64 = conn.query_row("select count(*) from sources where state='queued'", [], |r| r.get(0)).unwrap_or(0);
    let total: i64 = conn.query_row("select count(*) from research_topics", [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({"url": url, "title": title, "state": "read", "topics": topics.len(),
              "stored": stored, "note": noted, "enqueued": enqueued,
              "queued": queued, "topicsTotal": total}))
}

#[cfg(test)]
mod research_tests {
    use super::{clean, parse_page};

    #[test]
    fn headings_become_topics_without_backreferences() {
        let html = "<title>Guide</title><article><h2>Auto layout padding</h2><p>Padding controls the empty space between the boundary of a frame and its child layers.</p><h3>Grid resize</h3><p>Columns keep fractional width while the container changes size across two breakpoints.</p></article>";
        let (title, topics, _) = parse_page(html);
        assert_eq!(title, "Guide");
        assert_eq!(topics.len(), 2);
        assert!(topics[0].1.contains("Padding controls"));
    }

    #[test]
    fn links_collected_without_fragments() {
        let html = "<a href=\"https://help.figma.com/hc/a\">a</a><a href=\"https://help.figma.com/hc/a#x\">dup</a><a href=\"http://x.test/b\">http</a>";
        let (_, _, links) = parse_page(html);
        assert_eq!(links.len(), 1);
    }

    #[test]
    fn page_without_headings_yields_topic() {
        let html = "<title>Only text</title><p>Long enough paragraph describing a technique that the researcher can record as evidence for later practice.</p>";
        let (_, topics, _) = parse_page(html);
        assert_eq!(topics.len(), 1);
    }

    #[test]
    fn script_and_nav_ignored() {
        let html = "<script>var a=1;</script><nav><p>menu noise that should never become evidence for a lesson topic at all</p></nav><article><h2>Real topic here</h2><p>Real description of the technique that is long enough to be accepted as evidence.</p></article>";
        let (_, topics, _) = parse_page(html);
        assert_eq!(topics.len(), 1);
        assert!(topics[0].1.contains("Real description"));
    }

    #[test]
    fn entities_decoded() {
        assert_eq!(clean("<b>A &amp; B</b>&nbsp;C"), "A & B C");
    }
}