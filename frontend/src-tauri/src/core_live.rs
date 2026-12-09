//! Горячее дооснащение работающего СТРИМа.
//! Навык, агент или знание появляется сразу и не требует новой версии.
//! Версия меняется только когда дорабатывается среда: ядро или плагин.

use serde_json::{json, Value};
use std::path::PathBuf;

const KINDS: [&str; 3] = ["agents", "skills", "knowledge"];

fn live_root() -> PathBuf {
    crate::app_root().join("data").join("profile").join("stream-core").join("live")
}

fn dependency(text: &str) -> Option<String> {
    let low = text.to_lowercase();
    for bad in ["qwen", "devstr", "bge-", "gpt-", "clau", "gemi", "газпром", "impuls", "спектр"] {
        if low.contains(bad) { return Some(bad.to_string()); }
    }
    None
}

pub fn equip(kind: &str, id: &str, body: &str) -> Result<Value, String> {
    if !KINDS.contains(&kind) {
        return Err("Вид: agents, skills или knowledge".into());
    }
    let clean: String = id.chars().filter(|c| c.is_ascii_alphanumeric() || *c == '-' || *c == '_').collect();
    if clean.is_empty() || clean.len() > 80 {
        return Err("Нужен короткий id латиницей".into());
    }
    if body.trim().chars().count() < 40 {
        return Err("Опиши метод, шаги и измеримый критерий успеха".into());
    }
    if let Some(bad) = dependency(body) {
        return Err(format!("Зависимость от {bad}. Обезличь: метод обязан работать у любой модели."));
    }
    let dir = live_root().join(kind);
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let path = dir.join(format!("{clean}.md"));
    std::fs::write(&path, body).map_err(|e| e.to_string())?;
    Ok(json!({"equipped": true, "kind": kind, "id": clean, "rebuild": false, "path": path.to_string_lossy()}))
}

pub fn arsenal() -> Value {
    let mut out = Vec::new();
    for kind in KINDS {
        let dir = live_root().join(kind);
        let rd = match std::fs::read_dir(&dir) { Ok(v) => v, Err(_) => continue };
        for entry in rd.flatten() {
            let p = entry.path();
            if p.extension().and_then(|x| x.to_str()) != Some("md") { continue; }
            let body = std::fs::read_to_string(&p).unwrap_or_default();
            out.push(json!({
                "kind": kind,
                "id": p.file_stem().and_then(|x| x.to_str()).unwrap_or(""),
                "title": body.lines().next().unwrap_or("").trim_start_matches('#').trim(),
                "body": body,
            }));
        }
    }
    let n = out.len();
    json!({"live": out, "count": n, "rebuild": false})
}

#[tauri::command]
pub fn sx_equip(kind: String, id: String, body: String) -> Result<Value, String> {
    equip(&kind, &id, &body)
}

#[tauri::command]
pub fn sx_live_arsenal() -> Value { arsenal() }

#[cfg(test)]
mod live_tests {
    use super::*;

    #[test]
    fn equip_rejects_dependency_on_a_model() {
        let r = equip("skills", "probe-model", "Метод: вызови qwen3.5:9b и получи результат шага, иначе не работает.");
        assert!(r.is_err(), "зависимость от модели не принимается");
    }

    #[test]
    fn equip_rejects_unknown_kind() {
        assert!(equip("plugins", "x", "достаточно длинный текст чтобы пройти проверку длины метода").is_err());
    }

    #[test]
    fn equipped_skill_is_visible_without_rebuild() {
        let body = "# Навык: проверка горячего дооснащения\nШаги: 1. Записать метод. 2. Прочитать из живого каталога.\nКритерий успеха: навык виден без пересборки.";
        let r = equip("skills", "hot-equip-probe", body).expect("обезличенный метод принимается");
        assert_eq!(r["rebuild"], false, "пересборка не нужна");
        let a = arsenal();
        assert!(a["live"].as_array().unwrap().iter().any(|x| x["id"] == "hot-equip-probe"), "дооснащение видно сразу");
        let _ = std::fs::remove_file(live_root().join("skills").join("hot-equip-probe.md"));
    }
}