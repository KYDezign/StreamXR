// core_gate.rs — единый шлюз доступа ядра. Права выдаёт ядро, актор не расширяет себя сам.
use serde_json::{json, Value};
use std::path::PathBuf;
use tauri::{AppHandle, Manager};

fn profile(app: &AppHandle) -> Result<PathBuf, String> {
    match crate::data_dir_override() {
        Some(dir) => Ok(dir),
        None => app.path().app_data_dir().map_err(|e| e.to_string()),
    }
}

fn core_dir(app: &AppHandle) -> Result<PathBuf, String> {
    Ok(profile(app)?.join("stream-core/core"))
}

fn load_registry(app: &AppHandle) -> Result<Value, String> {
    let path = core_dir(app)?.join("capabilities.json");
    let text = std::fs::read_to_string(&path).map_err(|e| format!("Реестр прав недоступен: {}", e))?;
    serde_json::from_str(&text).map_err(|e| format!("Реестр прав повреждён: {}", e))
}

fn matches(list: Option<&Value>, capability: &str) -> bool {
    list.and_then(|v| v.as_array()).map(|items| {
        items.iter().filter_map(|x| x.as_str()).any(|grant| {
            grant == capability
                || grant == "*"
                || (grant.ends_with(".*") && capability.starts_with(&grant[..grant.len() - 1]))
        })
    }).unwrap_or(false)
}

pub fn decide_in(registry: &Value, actor: &str, capability: &str) -> (bool, String) {
    if actor.trim().is_empty() || capability.trim().is_empty() {
        return (false, String::from("Не задан актор или возможность"));
    }
    if matches(registry.get("forbiddenAlways"), capability) {
        return (false, String::from("Запрещено всегда"));
    }
    let actors = match registry.get("actors").and_then(|v| v.as_array()) {
        Some(list) => list,
        None => return (false, String::from("Реестр акторов отсутствует")),
    };
    let entry = match actors.iter().find(|a| a.get("id").and_then(|v| v.as_str()) == Some(actor)) {
        Some(found) => found,
        None => return (false, String::from("Неизвестный актор")),
    };
    if matches(entry.get("denied"), capability) {
        return (false, String::from("Явно запрещено этому актору"));
    }
    if matches(entry.get("grants"), capability) {
        return (true, String::from("Разрешено ядром"));
    }
    (false, String::from("Не разрешено: deny-by-default"))
}

fn stamp() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn audit(app: &AppHandle, entry: &Value) {
    if let Ok(dir) = core_dir(app) {
        let _ = std::fs::create_dir_all(&dir);
        if let Ok(mut file) = std::fs::OpenOptions::new().create(true).append(true).open(dir.join("gate-audit.jsonl")) {
            use std::io::Write;
            let _ = writeln!(file, "{}", entry);
        }
    }
}

#[tauri::command]
pub(crate) fn core_gate_check(app: AppHandle, actor: String, capability: String) -> Result<Value, String> {
    let registry = load_registry(&app)?;
    let (allowed, reason) = decide_in(&registry, &actor, &capability);
    let entry = json!({"at": stamp(), "actor": actor, "capability": capability, "allowed": allowed, "reason": reason});
    audit(&app, &entry);
    Ok(entry)
}

#[tauri::command]
pub(crate) fn core_gate_registry(app: AppHandle) -> Result<Value, String> {
    load_registry(&app)
}

#[cfg(test)]
mod tests {
    use super::decide_in;
    use serde_json::Value;

    fn registry() -> Value {
        serde_json::from_str(r#"{
            "default":"deny",
            "actors":[
                {"id":"operator","grants":["*"],"denied":[]},
                {"id":"figma-bridge","grants":["figma.read","figma.exam.apply"],"denied":["figma.eval","shell.grant"]},
                {"id":"local-model","grants":["core.read","core.propose"],"denied":["core.write","shell.grant"]},
                {"id":"wild","grants":["figma.*"],"denied":["figma.eval"]}
            ],
            "forbiddenAlways":["self-grant","security-policy-change"]
        }"#).unwrap()
    }

    #[test]
    fn unknown_actor_is_denied() {
        let (ok, _) = decide_in(&registry(), "stranger", "figma.read");
        assert!(!ok);
    }

    #[test]
    fn undeclared_capability_is_denied() {
        let (ok, _) = decide_in(&registry(), "local-model", "figma.exam.apply");
        assert!(!ok);
    }

    #[test]
    fn forbidden_always_overrides_operator_wildcard() {
        let (ok, _) = decide_in(&registry(), "operator", "self-grant");
        assert!(!ok);
    }

    #[test]
    fn explicit_deny_overrides_prefix_grant() {
        let (ok, _) = decide_in(&registry(), "wild", "figma.eval");
        assert!(!ok);
    }

    #[test]
    fn prefix_grant_allows_matching_capability() {
        let (ok, _) = decide_in(&registry(), "wild", "figma.read");
        assert!(ok);
    }

    #[test]
    fn declared_grant_is_allowed() {
        let (ok, _) = decide_in(&registry(), "figma-bridge", "figma.exam.apply");
        assert!(ok);
    }

    #[test]
    fn empty_input_is_denied() {
        let (ok, _) = decide_in(&registry(), "", "figma.read");
        assert!(!ok);
    }
}