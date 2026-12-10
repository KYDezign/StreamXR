//! Горячее дооснащение работающего СТРИМа.
//! Навык, агент или знание появляется сразу и не требует новой версии.
//! Версия меняется только когда дорабатывается среда: ядро или плагин.

use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

pub(crate) const KINDS: [&str; 3] = ["agents", "skills", "knowledge"];

pub(crate) fn live_root() -> PathBuf {
    if let Some(profile) = crate::data_dir_override() { return profile.join("stream-core/live"); }
    crate::app_root().join("data").join("profile").join("stream-core").join("live")
}

fn dependency(text: &str) -> Option<String> {
    let low = text.to_lowercase();
    for bad in ["qwen", "devstr", "bge-", "gpt-", "clau", "gemi", "газпром", "impuls", "спектр"] {
        if low.contains(bad) { return Some(bad.to_string()); }
    }
    None
}

pub(crate) fn validate_body(body: &str) -> Result<(), String> {
    if body.trim().chars().count() < 40 {
        return Err("Опиши метод, шаги и измеримый критерий успеха".into());
    }
    if let Some(bad) = dependency(body) {
        return Err(format!("Зависимость от {bad}. Обезличь: метод обязан работать у любой модели."));
    }
    Ok(())
}

pub fn equip(kind: &str, id: &str, body: &str) -> Result<Value, String> {
    if !KINDS.contains(&kind) {
        return Err("Вид: agents, skills или knowledge".into());
    }
    let clean: String = id.chars().filter(|c| c.is_ascii_alphanumeric() || *c == '-' || *c == '_').collect();
    if clean.is_empty() || clean.len() > 80 {
        return Err("Нужен короткий id латиницей".into());
    }
    validate_body(body)?;
    let dir = live_root().join(kind);
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let path = dir.join(format!("{clean}.md"));
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    crate::core_store::atomic(&path, body.as_bytes())?;
    Ok(json!({"equipped": true, "kind": kind, "id": clean, "rebuild": false, "path": path.to_string_lossy()}))
}

pub(crate) fn entries(live: &Path) -> Result<BTreeMap<String, String>, String> {
    let mut equipment = BTreeMap::new();
    for kind in KINDS {
        let entries = match std::fs::read_dir(live.join(kind)) {
            Ok(entries) => entries,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => continue,
            Err(e) => return Err(format!("Не удалось прочитать каталог {kind}: {e}")),
        };
        for entry in entries {
            let entry = entry.map_err(|e| e.to_string())?;
            let path = entry.path();
            if path.extension().and_then(|ext| ext.to_str()) != Some("md") || !entry.file_type().map_err(|e| e.to_string())?.is_file() { continue; }
            let id = path.file_stem().and_then(|stem| stem.to_str()).ok_or("Недопустимое имя файла дооснащения")?;
            let checked = crate::core_store::inside(live, &format!("{kind}/{id}.md"))?;
            equipment.insert(format!("{kind}/{id}"), std::fs::read_to_string(checked).map_err(|e| format!("{id}: {e}"))?);
        }
    }
    Ok(equipment)
}

fn arsenal() -> Result<Value, String> {
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let mut out = Vec::new();
    for (key, body) in entries(&live_root())? {
        let (kind, id) = key.split_once('/').ok_or("Нет категории дооснащения")?;
        out.push(json!({"kind":kind,"id":id,"title":body.lines().next().unwrap_or("").trim_start_matches('#').trim(),"body":body}));
    }
    Ok(json!({"count":out.len(),"live":out,"rebuild":false}))
}

#[tauri::command]
pub fn sx_equip(kind: String, id: String, body: String) -> Result<Value, String> {
    equip(&kind, &id, &body)
}

#[tauri::command]
pub fn sx_live_arsenal() -> Result<Value, String> { arsenal() }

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
        let a = arsenal().unwrap();
        assert!(a["live"].as_array().unwrap().iter().any(|x| x["id"] == "hot-equip-probe"), "дооснащение видно сразу");
        let _ = std::fs::remove_file(live_root().join("skills").join("hot-equip-probe.md"));
    }
}