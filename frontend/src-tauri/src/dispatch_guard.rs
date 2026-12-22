//! Обязательная проверка источника вызова перед обработчиком Tauri.
//! Решение о доступе к данным дополнительно принимает шлюз конкретного инструмента.
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::sync::OnceLock;
use tauri::{ipc::Invoke, Manager, Wry};

const INVENTORY: &str = include_str!("../../../core/gate_inventory.json");

fn index(raw: &str) -> Option<BTreeMap<String, String>> {
    let doc: Value = serde_json::from_str(raw).ok()?;
    if doc["schema"] != 1 { return None; }
    let mut groups = BTreeMap::new();
    for group in doc["groups"].as_array()? {
        let id = group["id"].as_str()?;
        if id.is_empty() { return None; }
        for entry in group["commands"].as_array()? {
            let name = entry.as_str()?;
            if name.is_empty() || groups.insert(name.into(), id.into()).is_some() { return None; }
        }
    }
    Some(groups)
}

fn permit(label: &str, name: &str) -> Option<&'static str> {
    static REGISTRY: OnceLock<BTreeMap<String, String>> = OnceLock::new();
    let group = REGISTRY.get_or_init(|| index(INVENTORY).unwrap_or_default()).get(name)?;
    let allowed = match label {
        "main" => true,
        "work-observer" => matches!(name, "work_observer_scope" | "work_editor_windows"
            | "work_editor_preview" | "work_source_open" | "journal_read" | "study_status"
            | "study_start" | "study_control_status" | "app_version"),
        "learning-dashboard" => matches!(name, "learning_dashboard_open" | "learning_dashboard_diagrams"
            | "learning_dashboard_reference" | "learning_dashboard_snapshot" | "learning_dashboard_day"
            | "learning_dashboard_development" | "sx_skills" | "sx_skill_get" | "app_version"),
        _ => false,
    };
    allowed.then_some(group.as_str())
}

pub(crate) fn guard<F>(handler: F) -> impl Fn(Invoke<Wry>) -> bool + Send + Sync + 'static
where F: Fn(Invoke<Wry>) -> bool + Send + Sync + 'static {
    move |invoke| {
        let webview = invoke.message.webview_ref();
        let name = invoke.message.command();
        let label = webview.label();
        let group = permit(label, name);
        // Параметры, значения ключей, текст чата и содержимое документов не журналируются.
        let entry = json!({"at":crate::core_gate::stamp(), "actor":"desktop-window", "window":label,
            "tool":name.chars().take(96).collect::<String>(), "capability":"desktop.invoke",
            "stage":"dispatch", "group":group, "allowed":group.is_some()});
        if crate::core_gate::audit(webview.app_handle(), &entry).is_err() {
            invoke.resolver.reject("Журнал решений недоступен. Команда не выполнялась.");
            return true;
        }
        if group.is_none() {
            invoke.resolver.reject("Команда не зарегистрирована для этого окна.");
            return true;
        }
        handler(invoke)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn native_dispatch_does_not_inherit_the_main_window() {
        assert!(permit("main","knowledge_read").is_some());
        assert!(permit("main","not_a_registered_command").is_none());
        assert!(permit("work-observer","work_observer_scope").is_some());
        assert!(permit("learning-dashboard","learning_dashboard_snapshot").is_some());
        for label in ["work-observer","work-source","other","learning-dashboard"] {
            for name in ["shell_run","fs_call","core_gate_grant_editor_access","knowledge_write","run_installer"] {
                assert!(permit(label,name).is_none());
            }
        }
        assert!(permit("work-source","knowledge_read").is_none());
    }
    #[test]
    fn invalid_or_duplicate_dispatch_inventory_is_closed() {
        assert!(index("{}").is_none());
        assert!(index(r#"{"schema":1,"groups":[{"id":"a","commands":["b","b"]}]}"#).is_none());
        assert!(index(INVENTORY).unwrap().len()>200);
    }
}
