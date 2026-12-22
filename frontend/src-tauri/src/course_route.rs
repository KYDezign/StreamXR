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
    let mut stmt = conn.prepare("select source, skill, evidence from notes").map_err(|e| e.to_string())?;
    let mut rows = stmt.query([]).map_err(|e| e.to_string())?;
    let mut scanned = 0usize; let mut passages = 0usize; let mut added = 0usize;
    let mut found: Vec<Value> = Vec::new();
    while let Ok(Some(r)) = rows.next() {
        scanned += 1;
        let source: String = r.get(0).unwrap_or_default();
        let title: String = r.get(1).unwrap_or_default();
        let evidence: String = r.get(2).unwrap_or_default();
        if source.is_empty() { continue; }
        for line in evidence.lines() {
            let text = line.trim();
            if text.chars().count() < 40 { continue; }
            passages += 1;
            let (technique, reference) = match passage_technique(text) { Some(v) => v, None => continue };
            let excerpt: String = text.chars().take(600).collect();
            let locator = format!("{}#:~:text={}", source,
                excerpt.split_whitespace().take(10).collect::<Vec<_>>().join("%20"));
            let _ = conn.execute(
                "insert or ignore into practice_target_sources(source,title,excerpt,locator,technique,equivalent_source) values(?1,?2,?3,?4,?5,NULL)",
                params![source, title.chars().take(240).collect::<String>(), excerpt, locator, technique]);
            let n = conn.execute(
                "insert or ignore into practice_targets(source,reference_source,technique) values(?1,?2,?3)",
                params![source, reference, technique]).map_err(|e| e.to_string())?;
            added += n;
            if n > 0 { found.push(json!({"source": source, "technique": technique,
                "passage": excerpt.chars().take(120).collect::<String>()})); }
        }
    }
    let targets: i64 = conn.query_row("select count(*) from practice_targets", [], |r| r.get(0)).unwrap_or(0);
    let free: i64 = conn.query_row(
        "select count(*) from practice_targets t where not exists (select 1 from practice_attempts a where a.source=t.source and a.technique=t.technique)",
        [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({"notes": scanned, "passages": passages, "added": added, "targets": targets, "free": free, "found": found}))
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
        assert!(passage_technique("Padding is the empty or white space between the edge of a parent auto layout frame and its objects.").is_none());
    }

    #[test]
    fn routing_reads_evidence_lines_and_is_idempotent() {
        let dir = std::env::temp_dir().join(format!("sx-route-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table practice_targets(source text, reference_source text, technique text, primary key(source, technique));
            create table practice_target_sources(source text primary key, title text, excerpt text, locator text, technique text, equivalent_source text);
            create table practice_attempts(source text, technique text);
            create table notes(source text primary key, skill text, evidence text);
            insert into notes values('https://a.test/m','Смешанный','Слоты: Slots are flexible areas placed inside main components that let you freely add content.
Set padding to control the empty space between the boundary of an auto layout frame and its child layers.');
            insert into notes values('https://a.test/s','Короткий','мало');
        ").unwrap();
        let r = route_all(&dir).unwrap();
        assert_eq!(r["passages"], 2);
        assert_eq!(r["added"], 1, "цель только из подходящей строки");
        assert_eq!(r["free"], 1);
        let again = route_all(&dir).unwrap();
        assert_eq!(again["added"], 0);
        let _ = std::fs::remove_file(&dir);
    }

    #[test]
    fn real_catalog_route_preview() {
        let base = match std::env::var_os("LOCALAPPDATA") { Some(v) => v, None => return };
        let path = std::path::PathBuf::from(base)
            .join("Programs/StreamXR/data/profile/stream-core/learning/figma-community/catalog.sqlite3");
        if !path.is_file() { println!("PREVIEW каталог не найден"); return; }
        let conn = Connection::open_with_flags(&path, rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY).unwrap();
        let mut st = conn.prepare("select evidence from notes").unwrap();
        let mut rows = st.query([]).unwrap();
        let mut total = 0; let mut qualify = 0;
        while let Ok(Some(r)) = rows.next() {
            let ev: String = r.get(0).unwrap_or_default();
            for line in ev.lines() {
                let t = line.trim();
                if t.chars().count() < 40 { continue; }
                total += 1;
                let k = passage_technique(t);
                if k.is_some() { qualify += 1; }
                println!("PREVIEW {:?} | {}", k.map(|x| x.0), t.chars().take(85).collect::<String>());
            }
        }
        println!("PREVIEW ИТОГО пассажей={} подходят={}", total, qualify);
    }
}