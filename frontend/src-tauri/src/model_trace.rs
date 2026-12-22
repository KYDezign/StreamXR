//! Журнал работы модели: чем думала, что искала, какие инструменты брала, чем закончила.
//! Из журнала СТРИМ учится: повторённые успешные цепочки становятся навыками.
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::path::PathBuf;

fn trace_root() -> Result<PathBuf, String> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let profile = crate::data_dir_override().unwrap_or_else(|| exe.parent().unwrap_or(std::path::Path::new(".")).join("data").join("profile"));
    let dir = profile.join("stream-core").join("models");
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    Ok(dir)
}

pub fn safe_model(id: &str) -> bool {
    let t = id.trim();
    !t.is_empty() && t.len() <= 60
        && t.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_' || c == '.' || c == ':')
}

fn trace_file(model: &str) -> Result<PathBuf, String> {
    if !safe_model(model) { return Err("Недопустимое имя модели".into()); }
    Ok(trace_root()?.join(format!("{}.jsonl", model.replace(':', "_"))))
}

/// Успешная цепочка инструментов — кандидат в навык. Повтор делает её правилом.
pub fn chains(entries: &[Value]) -> Vec<Value> {
    let mut seen: BTreeMap<String, (u32, Vec<String>, String)> = BTreeMap::new();
    for entry in entries {
        if entry["verdict"].as_str() != Some("ok") { continue; }
        let calls = match entry["tools"].as_array() { Some(a) => a, None => continue };
        let mut steps: Vec<String> = Vec::new();
        let mut clean = true;
        for call in calls {
            if call["ok"].as_bool() != Some(true) { clean = false; break; }
            let connector = call["connector"].as_str().unwrap_or("");
            let tool = call["tool"].as_str().unwrap_or("");
            if tool.is_empty() { clean = false; break; }
            steps.push(format!("{connector}.{tool}"));
        }
        if !clean || steps.len() < 2 { continue; }
        let key = steps.join(" -> ");
        let skill = entry["skill"].as_str().unwrap_or("").to_string();
        let slot = seen.entry(key.clone()).or_insert((0, steps.clone(), skill.clone()));
        slot.0 += 1;
        if slot.2.is_empty() && !skill.is_empty() { slot.2 = skill; }
    }
    let mut out: Vec<Value> = seen.into_iter().map(|(key, (count, steps, skill))| json!({
        "chain": key, "steps": steps, "count": count, "skill": skill,
        "promote": count >= 2,
    })).collect();
    out.sort_by(|a, b| b["count"].as_u64().unwrap_or(0).cmp(&a["count"].as_u64().unwrap_or(0)));
    out
}

/// Что модель чаще всего берёт и что ищет — материал для настройки СТРИМа.
pub fn habits(entries: &[Value]) -> Value {
    let mut tools: BTreeMap<String, u32> = BTreeMap::new();
    let mut searches: BTreeMap<String, u32> = BTreeMap::new();
    let mut ok = 0u32;
    let mut blocked = 0u32;
    let mut errors = 0u32;
    let mut ms = 0u64;
    for entry in entries {
        match entry["verdict"].as_str() {
            Some("ok") => ok += 1,
            Some("blocked") => blocked += 1,
            Some("error") => errors += 1,
            _ => {}
        }
        ms += entry["ms"].as_u64().unwrap_or(0);
        for call in entry["tools"].as_array().cloned().unwrap_or_default() {
            let name = format!("{}.{}", call["connector"].as_str().unwrap_or(""), call["tool"].as_str().unwrap_or(""));
            *tools.entry(name).or_insert(0) += 1;
        }
        for query in entry["searched"].as_array().cloned().unwrap_or_default() {
            if let Some(text) = query.as_str() {
                if !text.trim().is_empty() { *searches.entry(text.trim().to_string()).or_insert(0) += 1; }
            }
        }
    }
    let top = |map: BTreeMap<String, u32>| -> Vec<Value> {
        let mut rows: Vec<Value> = map.into_iter().map(|(k, v)| json!({"name": k, "count": v})).collect();
        rows.sort_by(|a, b| b["count"].as_u64().unwrap_or(0).cmp(&a["count"].as_u64().unwrap_or(0)));
        rows.truncate(12);
        rows
    };
    let total = ok + blocked + errors;
    json!({
        "turns": entries.len(), "ok": ok, "blocked": blocked, "errors": errors,
        "assessed": total, "unclassified": entries.len() - total as usize,
        "successRate": if total > 0 { (ok as f64) / (total as f64) } else { 0.0 },
        "avgMs": if entries.is_empty() { 0 } else { ms / (entries.len() as u64) },
        "tools": top(tools), "searched": top(searches),
    })
}

#[tauri::command]
pub async fn model_trace_record(model: String, entry: Value) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let path = trace_file(&model)?;
        let mut row = entry;
        let obj = row.as_object_mut().ok_or("Запись журнала должна быть объектом")?;
        obj.insert("at".into(), json!(std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH).map(|d| d.as_millis()).unwrap_or(0)));
        obj.insert("model".into(), json!(model));
        use std::io::Write;
        let mut file = std::fs::OpenOptions::new().create(true).append(true).open(&path).map_err(|e| e.to_string())?;
        file.write_all(format!("{row}\n").as_bytes()).map_err(|e| e.to_string())?;
        Ok(json!({"recorded": true, "model": model}))
    }).await.map_err(|e| e.to_string())?
}

fn read_entries(model: &str, limit: usize) -> Result<Vec<Value>, String> {
    let path = trace_file(model)?;
    read_trace_path(&path, limit)
}

fn read_trace_path(path: &std::path::Path, limit: usize) -> Result<Vec<Value>, String> {
    use std::io::{BufRead, BufReader, ErrorKind};
    let file = match std::fs::File::open(path) {
        Ok(file) => file,
        Err(error) if error.kind() == ErrorKind::NotFound => return Ok(Vec::new()),
        Err(error) => return Err(format!("Журнал модели не открыт: {error}")),
    };
    let mut out = Vec::new();
    for (index, line) in BufReader::new(file).lines().enumerate() {
        let line = line.map_err(|error| format!("Ошибка чтения журнала, строка {}: {error}", index + 1))?;
        if line.trim().is_empty() { continue; }
        let row: Value = serde_json::from_str(&line)
            .map_err(|error| format!("Повреждена строка {} журнала: {error}", index + 1))?;
        if !row.is_object() { return Err(format!("Ожидалась запись журнала в строке {}", index + 1)); }
        out.push(row);
    }
    if out.len() > limit { out = out.split_off(out.len() - limit); }
    Ok(out)
}

#[tauri::command]
pub async fn model_trace_read(model: String, limit: Option<usize>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let entries = read_entries(&model, limit.unwrap_or(200))?;
        Ok(json!({"model": model, "entries": entries, "habits": habits(&entries)}))
    }).await.map_err(|e| e.to_string())?
}

/// Обучение СТРИМа на журнале модели: повторённые успешные цепочки предлагаются в навыки.
#[tauri::command]
pub async fn model_learn(model: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let entries = read_entries(&model, 2000)?;
        let chains = chains(&entries);
        let ready: Vec<Value> = chains.iter().filter(|c| c["promote"].as_bool() == Some(true)).cloned().collect();
        let known = crate::core_ontology::skills();
        let known_ids: Vec<String> = known.iter().filter_map(|s| s["id"].as_str().map(|v| v.to_string())).collect();
        let proposals: Vec<Value> = ready.iter().map(|c| {
            let steps: Vec<Value> = c["steps"].as_array().cloned().unwrap_or_default().iter().map(|s| {
                let text = s.as_str().unwrap_or("");
                let mut parts = text.splitn(2, '.');
                json!({"connector": parts.next().unwrap_or(""), "tool": parts.next().unwrap_or("")})
            }).collect();
            json!({
                "id": format!("learned-{}", c["chain"].as_str().unwrap_or("").replace(['.', ' ', '-', '>'], "_").to_lowercase()),
                "label": format!("Навык из работы {model}"),
                "steps": steps,
                "evidence": c["count"],
                "chain": c["chain"],
                "alreadyKnown": known_ids.iter().any(|k| c["skill"].as_str() == Some(k.as_str())),
            })
        }).collect();
        Ok(json!({
            "model": model, "habits": habits(&entries), "chains": chains,
            "proposals": proposals,
            "rule": "Навык рождается из повтора: цепочка, дважды прошедшая успешно, предлагается ядру.",
        }))
    }).await.map_err(|e| e.to_string())?
}

#[cfg(test)]
mod trace_tests {
    use super::{chains, habits, safe_model};
    use serde_json::json;

    fn turn(verdict: &str, tools: &[(&str, &str, bool)]) -> serde_json::Value {
        json!({"verdict": verdict, "ms": 1200, "searched": ["размер бака"],
            "tools": tools.iter().map(|(c, t, ok)| json!({"connector": c, "tool": t, "ok": ok})).collect::<Vec<_>>()})
    }

    #[test]
    fn missing_and_damaged_journals_are_distinct() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("model.jsonl");
        assert!(super::read_trace_path(&path, 2).unwrap().is_empty());
        std::fs::write(&path, "{\"ms\":1}\n{\"ms\":2}\n").unwrap();
        assert_eq!(super::read_trace_path(&path, 1).unwrap(), vec![json!({"ms":2})]);
        for bad in ["broken", "[]"] {
            std::fs::write(&path, format!("{{}}\n{bad}\n")).unwrap();
            assert!(super::read_trace_path(&path, 10).unwrap_err().contains('2'));
        }
    }

    #[test]
    fn model_names_are_safe() {
        assert!(safe_model("gpt-4o"));
        assert!(safe_model("cloud:openai"));
        assert!(!safe_model("../escape"));
        assert!(!safe_model(""));
    }

    #[test]
    fn repeated_success_becomes_a_skill() {
        let rows = vec![
            turn("ok", &[("files", "fs_search", true), ("editors", "blender_create", true)]),
            turn("ok", &[("files", "fs_search", true), ("editors", "blender_create", true)]),
        ];
        let found = chains(&rows);
        assert_eq!(found.len(), 1);
        assert_eq!(found[0]["count"], 2);
        assert_eq!(found[0]["promote"], true);
    }

    #[test]
    fn single_or_broken_chain_is_not_promoted() {
        let rows = vec![
            turn("ok", &[("files", "fs_search", true), ("editors", "blender_create", true)]),
            turn("ok", &[("files", "fs_read", true), ("editors", "blender_create", false)]),
            turn("blocked", &[("files", "fs_read", true), ("editors", "blender_create", true)]),
        ];
        let found = chains(&rows);
        assert!(found.iter().all(|c| c["promote"] == false), "повтора нет — навык не рождается");
    }

    #[test]
    fn success_rate_counts_failed_attempts_and_keeps_unknown_outcomes_separate() {
        let rows = [turn("ok", &[]), turn("error", &[]), turn("blocked", &[]), json!({"phase":"vision"})];
        let h = habits(&rows);
        assert_eq!(h["turns"], 4);
        assert_eq!(h["assessed"], 3);
        assert_eq!(h["errors"], 1);
        assert_eq!(h["unclassified"], 1);
        assert_eq!(h["successRate"].as_f64(), Some(1.0 / 3.0));
        assert_eq!(habits(&rows[3..])["assessed"], 0);
    }

    #[test]
    fn habits_show_what_the_model_uses_and_searches() {
        let rows = vec![
            turn("ok", &[("files", "fs_search", true)]),
            turn("blocked", &[("files", "fs_search", true)]),
        ];
        let h = habits(&rows);
        assert_eq!(h["turns"], 2);
        assert_eq!(h["ok"], 1);
        assert_eq!(h["blocked"], 1);
        assert_eq!(h["tools"][0]["name"], "files.fs_search");
        assert_eq!(h["searched"][0]["name"], "размер бака");
    }
}