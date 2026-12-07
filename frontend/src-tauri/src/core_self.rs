// core_self.rs — СТРИМ описывает себя замером, а не предметными знаниями о Figma.
use serde_json::{json, Value};
use std::path::PathBuf;
use std::time::Duration;
use tauri::{AppHandle, Manager};

fn profile(app: &AppHandle) -> Result<PathBuf, String> {
    match crate::data_dir_override() {
        Some(dir) => Ok(dir),
        None => app.path().app_data_dir().map_err(|e| e.to_string()),
    }
}

fn port_open(port: u16) -> bool {
    let addr = std::net::SocketAddr::from(([127, 0, 0, 1], port));
    std::net::TcpStream::connect_timeout(&addr, Duration::from_millis(400)).is_ok()
}

fn figma_processes() -> usize {
    let mut cmd = std::process::Command::new("tasklist");
    cmd.args(["/FI", "IMAGENAME eq Figma.exe", "/FO", "CSV", "/NH"]);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    match cmd.output() {
        Ok(o) => String::from_utf8_lossy(&o.stdout).matches("Figma.exe").count(),
        Err(_) => 0,
    }
}

pub fn inventory() -> Vec<Value> {
    crate::core_inventory::MODULES.iter()
        .map(|(name, lines)| json!({"module": name, "lines": lines}))
        .collect()
}

pub fn total_lines() -> usize {
    crate::core_inventory::MODULES.iter().map(|(_, l)| l).sum()
}

pub fn measure(app: &AppHandle) -> Result<Value, String> {
    let base = profile(app)?;
    let db = base.join("stream-core/learning/figma-community/catalog.sqlite3");
    let counts = if db.is_file() {
        crate::core_db::report(&db).ok()
            .and_then(|v| v.get("counts").cloned())
            .unwrap_or_else(|| json!({}))
    } else { json!({}) };
    let arch = std::fs::read_to_string(base.join("stream-core/core/architecture.json"))
        .ok().and_then(|t| serde_json::from_str::<Value>(&t).ok())
        .unwrap_or_else(|| json!({"note": "модель архитектуры не найдена в профиле"}));
    let modules = inventory();
    Ok(json!({
        "product": "СТРИМ",
        "version": env!("CARGO_PKG_VERSION"),
        "shell": "Tauri v2: ядро на Rust, интерфейс на React, один исполняемый файл",
        "language": "Rust (ядро), TypeScript/React (интерфейс)",
        "moduleCount": modules.len(),
        "totalLines": total_lines(),
        "modules": modules,
        "transports": {
            "mcp": {"port": 8766, "listening": port_open(8766), "role": "хост инструментов для агентов"},
            "relay": {"port": 8765, "listening": port_open(8765), "role": "очередь команд плагина Figma"}
        },
        "editors": {"figma": {"processes": figma_processes(), "role": "инструмент интеграции, не состав системы"}},
        "storage": {"engine": "SQLite через rusqlite", "path": "stream-core/learning/figma-community/catalog.sqlite3", "counts": counts},
        "architecture": arch,
        "selfNotSubject": {
            "self": "модули Rust, транспорты, каталог, шлюз прав, оценщик урока",
            "subject": "knowledge/figma_ref — предметные знания о дизайне, к составу системы отношения не имеют"
        }
    }))
}

#[tauri::command]
pub(crate) fn core_self(app: AppHandle) -> Result<Value, String> {
    measure(&app)
}

#[cfg(test)]
mod self_tests {
    use super::{inventory, total_lines};

    #[test]
    fn inventory_is_measured_not_empty() {
        let inv = inventory();
        assert!(inv.len() >= 10, "модулей слишком мало: {}", inv.len());
        assert!(total_lines() > 1000);
    }

    #[test]
    fn inventory_contains_core_modules() {
        let names: Vec<String> = inventory().iter()
            .filter_map(|v| v.get("module").and_then(|m| m.as_str()).map(|s| s.to_string()))
            .collect();
        for expected in ["core_db", "core_gate", "lesson_score", "figma_bridge", "figma_course"] {
            assert!(names.iter().any(|n| n == expected), "нет модуля {}", expected);
        }
    }

    #[test]
    fn every_module_has_positive_size() {
        for m in inventory() {
            assert!(m.get("lines").and_then(|l| l.as_u64()).unwrap_or(0) > 0);
        }
    }
}