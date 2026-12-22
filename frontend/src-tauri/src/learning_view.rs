// learning_view.rs — классификация, отбор и группировка источников. Фронт только отображает.
use serde_json::{json, Value};
use std::collections::BTreeMap;

pub fn editor_of(url: &str) -> String {
    let trimmed = url.trim();
    let bare = trimmed.trim_start_matches("https://").trim_start_matches("http://");
    let host = bare.split('/').next().unwrap_or("").to_ascii_lowercase();
    if host.ends_with("figma.com") { return String::from("Figma"); }
    if host.ends_with("blender.org") { return String::from("Blender"); }
    if host.ends_with("epicgames.com") { return String::from("Unreal Engine"); }
    if host.ends_with("microsoft.com") { return String::from("Office"); }
    if host.is_empty() { String::from("Прочее") } else { host }
}

pub fn matches_filter(state: &str, learned: bool, filter: &str) -> bool {
    match filter {
        "learned" => learned,
        "failed" => state == "unavailable",
        "queued" => state == "queued",
        _ => true,
    }
}

pub fn matches_query(title: &str, url: &str, query: &str) -> bool {
    let q = query.trim().to_lowercase();
    if q.is_empty() { return true; }
    format!("{} {}", title, url).to_lowercase().contains(&q)
}

fn text(v: Option<&Value>) -> String {
    v.and_then(|x| x.as_str()).unwrap_or("").to_string()
}

pub fn build(sources: &Value, notes: &Value, filter: &str, query: &str) -> Value {
    let empty: Vec<Value> = Vec::new();
    let rows = sources.as_array().unwrap_or(&empty);
    let note_rows = notes.as_array().unwrap_or(&empty);
    let mut groups: BTreeMap<String, Vec<Value>> = BTreeMap::new();
    let mut shown = 0usize;
    let mut learned_total = 0usize;
    let mut failed_total = 0usize;
    for row in rows {
        let url = text(row.get("url"));
        let title = text(row.get("title"));
        let state = text(row.get("state"));
        let topics: Vec<Value> = note_rows.iter()
            .filter(|n| text(n.get("source")) == url)
            .map(|n| json!({"skill": text(n.get("skill")), "level": text(n.get("level")), "criterion": text(n.get("criterion"))}))
            .collect();
        let learned = !topics.is_empty();
        if learned { learned_total += 1; }
        if state == "unavailable" { failed_total += 1; }
        if !matches_filter(&state, learned, filter) { continue; }
        if !matches_query(&title, &url, query) { continue; }
        let mut item = row.clone();
        if let Some(obj) = item.as_object_mut() {
            obj.insert(String::from("topics"), Value::Array(topics));
            obj.insert(String::from("learned"), json!(learned));
        }
        groups.entry(editor_of(&url)).or_default().push(item);
        shown += 1;
    }
    let mut out = serde_json::Map::new();
    for (name, items) in &groups {
        out.insert(name.clone(), json!({
            "count": items.len(),
            "learned": items.iter().filter(|i| i.get("learned").and_then(|v| v.as_bool()) == Some(true)).count(),
            "failed": items.iter().filter(|i| text(i.get("state")) == "unavailable").count(),
            "rows": items,
        }));
    }
    json!({"groups": Value::Object(out), "shown": shown, "total": rows.len(),
           "learnedTotal": learned_total, "failedTotal": failed_total,
           "filter": filter, "query": query})
}

#[cfg(test)]
mod view_tests {
    use super::{build, editor_of, matches_filter, matches_query};
    use serde_json::json;

    #[test]
    fn hosts_map_to_editors() {
        assert_eq!(editor_of("https://www.figma.com/community/file/1"), "Figma");
        assert_eq!(editor_of("https://help.figma.com/hc/en-us/articles/1"), "Figma");
        assert_eq!(editor_of("https://docs.blender.org/manual/ru/latest/"), "Blender");
        assert_eq!(editor_of("https://dev.epicgames.com/documentation"), "Unreal Engine");
        assert_eq!(editor_of("https://support.microsoft.com/ru-ru/word"), "Office");
        assert_eq!(editor_of("https://example.test/a"), "example.test");
        assert_eq!(editor_of(""), "Прочее");
    }

    #[test]
    fn lookalike_host_is_not_figma() {
        assert_eq!(editor_of("https://figma.com.example.test/design/A"), "figma.com.example.test");
    }

    #[test]
    fn filters_select_by_state_and_learning() {
        assert!(matches_filter("read", true, "learned"));
        assert!(!matches_filter("read", false, "learned"));
        assert!(matches_filter("unavailable", false, "failed"));
        assert!(!matches_filter("read", true, "failed"));
        assert!(matches_filter("queued", false, "queued"));
        assert!(matches_filter("read", false, "all"));
    }

    #[test]
    fn query_matches_title_or_url() {
        assert!(matches_query("Auto Layout Guide", "https://a.test/x", "layout"));
        assert!(matches_query("Guide", "https://a.test/auto-layout", "LAYOUT"));
        assert!(!matches_query("Guide", "https://a.test/x", "grid"));
        assert!(matches_query("Guide", "https://a.test/x", "   "));
    }

    #[test]
    fn build_groups_counts_and_attaches_topics() {
        let sources = json!([
            {"url":"https://www.figma.com/a","title":"Figma A","state":"read"},
            {"url":"https://www.figma.com/b","title":"Figma B","state":"unavailable"},
            {"url":"https://docs.blender.org/c","title":"Blender C","state":"read"}
        ]);
        let notes = json!([{"source":"https://www.figma.com/a","skill":"Отступы","level":"verified","criterion":"16 px"}]);
        let v = build(&sources, &notes, "all", "");
        assert_eq!(v["total"], 3);
        assert_eq!(v["shown"], 3);
        assert_eq!(v["learnedTotal"], 1);
        assert_eq!(v["failedTotal"], 1);
        assert_eq!(v["groups"]["Figma"]["count"], 2);
        assert_eq!(v["groups"]["Blender"]["count"], 1);
        assert_eq!(v["groups"]["Figma"]["rows"][0]["topics"][0]["skill"], "Отступы");
        let only = build(&sources, &notes, "learned", "");
        assert_eq!(only["shown"], 1);
        assert_eq!(only["groups"]["Figma"]["count"], 1);
    }
}