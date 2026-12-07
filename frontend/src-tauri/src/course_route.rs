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