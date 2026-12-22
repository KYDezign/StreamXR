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

fn read_registry(dir: &std::path::Path) -> Result<Option<Value>, String> {
    let path = dir.join("capabilities.json");
    match std::fs::read(&path) {
        Ok(bytes) => serde_json::from_slice(&bytes).map(Some)
            .map_err(|e| format!("Реестр прав повреждён: {e}")),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(format!("Реестр прав недоступен: {e}")),
    }
}

fn covers(grant: &str, capability: &str) -> bool {
    grant == capability || grant == "*" || grant.strip_suffix('*').is_some_and(|prefix|
        prefix.ends_with('.') && capability.starts_with(prefix))
}

pub(crate) fn grant_name(value: &Value) -> Option<&str> {
    value.as_str().or_else(|| value.get("capability")?.as_str())
}

pub(crate) fn grant_deadline(value: &Value) -> Option<u64> {
    value.get("expiresAtMs")?.as_u64().filter(|time| *time <= 8_640_000_000_000_000)
}

fn matches(list: Option<&Value>, capability: &str) -> bool {
    list.and_then(|v| v.as_array()).map(|items| {
        items.iter().filter_map(|x| x.as_str()).any(|grant| covers(grant, capability))
    }).unwrap_or(false)
}

pub fn decide_in(registry: &Value, actor: &str, capability: &str) -> (bool, String) {
    let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).ok()
        .and_then(|time| u64::try_from(time.as_millis()).ok());
    decide_at(registry, actor, capability, now)
}

fn decide_at(registry: &Value, actor: &str, capability: &str, now: Option<u64>) -> (bool, String) {
    if actor.trim().is_empty() || capability.trim().is_empty() {
        return (false, String::from("Не задан актор или возможность"));
    }
    if capability.ends_with(".unknown") || capability.contains('*') || capability.trim() != capability
        || (capability.starts_with("knowledge.") && !valid_knowledge_access(capability)) {
        return (false, "Запрошена неизвестная возможность или маска".into());
    }
    if matches(builtin_registry().get("forbiddenAlways"), capability)
        || matches(registry.get("forbiddenAlways"), capability) {
        return (false, String::from("Запрещено всегда"));
    }
    let actors = match registry.get("actors").and_then(|v| v.as_array()) {
        Some(list) => list,
        None => return (false, String::from("Реестр акторов отсутствует")),
    };
    let mut entries = actors.iter().filter(|a| a.get("id").and_then(|v| v.as_str()) == Some(actor));
    let entry = match entries.next() {
        Some(found) => found,
        None => return (false, String::from("Неизвестный актор")),
    };
    if entries.next().is_some() {
        return (false, String::from("Идентификатор актора повторяется в реестре"));
    }
    if entry.get("denied").is_some_and(|v| !valid_denials(v)) {
        return (false, "Список запретов актора повреждён".into());
    }
    let builtin = builtin_registry()["actors"].as_array().and_then(|list|
        list.iter().find(|item| item["id"] == actor));
    if matches(builtin.and_then(|v| v.get("denied")), capability)
        || matches(entry.get("denied"), capability) {
        return (false, String::from("Явно запрещено этому актору"));
    }
    let mut unavailable = None;
    for grant in entry["grants"].as_array().into_iter().flatten() {
        if !grant_name(grant).is_some_and(|name| covers(name, capability)) { continue; }
        if actor != "operator" && grant_name(grant) == Some("*") { continue; }
        if grant.is_string() {
            return (true, String::from("Разрешено ядром"));
        }
        match (now, grant_deadline(grant)) {
            (Some(at), Some(until)) if at < until => return (true, "Временное разрешение действует".into()),
            (Some(_), Some(_)) => unavailable = Some("Срок разрешения истёк"),
            _ => unavailable = Some("Невозможно подтвердить срок разрешения"),
        }
    }
    if let Some(reason) = unavailable {
        return (false, reason.into());
    }
    (false, String::from("Не разрешено: deny-by-default"))
}

fn valid_denials(list: &Value) -> bool {
    list.as_array().is_some_and(|values| values.iter().all(|v|
        v.as_str().is_some_and(|s| !s.is_empty() && s.trim() == s)))
}

pub(crate) fn stamp() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

pub(crate) fn audit(app: &AppHandle, entry: &Value) -> Result<(), String> {
    audit_at(&core_dir(app)?, entry)
}

fn audit_at(dir: &std::path::Path, entry: &Value) -> Result<(), String> {
    use std::io::Write;
    static LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());
    let _guard = LOCK.lock().map_err(|e| e.to_string())?;
    std::fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    let mut file = std::fs::OpenOptions::new().create(true).append(true)
        .open(dir.join("gate-audit.jsonl")).map_err(|e| format!("Журнал прав недоступен: {e}"))?;
    file.write_all(format!("{entry}\n").as_bytes()).map_err(|e| format!("Ошибка записи решения: {e}"))
}

#[tauri::command]
pub(crate) fn core_gate_check(app: AppHandle, actor: String, capability: String) -> Result<Value, String> {
    let (registry, fallback) = effective_registry(&app);
    let (allowed, reason) = decide_in(&registry, &actor, &capability);
    let entry = json!({"at": stamp(), "actor": actor, "capability": capability, "allowed": allowed, "reason": reason, "fallback": fallback});
    audit(&app, &entry)?;
    Ok(entry)
}

#[tauri::command]
pub(crate) fn core_policy_revision(app: AppHandle) -> String {
    let (registry, warning) = effective_registry(&app);
    policy_revision(&registry, warning.is_some())
}

#[tauri::command]
pub(crate) fn core_gate_registry(app: AppHandle) -> Result<Value, String> {
    read_registry(&core_dir(&app)?)?.ok_or_else(|| "Реестр прав отсутствует".into())
}

fn valid_knowledge_access(capability: &str) -> bool {
    let Some((mode, key)) = capability.split_once('.').and_then(|(_, rest)| rest.split_once('.')) else {
        return false;
    };
    matches!(mode, "read" | "write")
        && (key == "streamxr" || (key == "tool" && mode == "read")
            || (key.len() == 64 && key.bytes().all(|c| c.is_ascii_hexdigit() && !c.is_ascii_uppercase())))
}

pub fn capability_of(tool: &str, action: Option<&str>) -> String {
    match tool {
        "knowledge_read" | "knowledge_write" => {
            let mode = if tool == "knowledge_read" { "read" } else { "write" };
            let key = action.unwrap_or_default();
            if key.len() <= 64 {
                let right = format!("knowledge.{mode}.{}", key.to_ascii_lowercase());
                if valid_knowledge_access(&right) { return right; }
            }
            return "knowledge.unknown".into();
        }
        "fs_roots" | "fs_stat" | "fs_list" | "fs_read" | "fs_search" => return "files.read.scoped".into(),
        "fs_edit" | "fs_write" | "fs_mkdir" => return "files.write.scoped".into(),
        "fs_delete" => return "files.delete.scoped".into(),
        "shell_run" => return match action {
            Some("inspect") => "shell.inspect", Some("verify") => "shell.verify",
            Some("release") => "shell.release", _ => "shell.unknown",
        }.into(),
        _ if tool.starts_with("fs_") => return "files.unknown".into(),
        _ => {}
    }
    let editor = if tool.starts_with("blender_") { Some("blender") }
        else if tool.starts_with("ue_") { Some("unreal") } else { None };
    if let Some(editor) = editor {
        if !crate::editor_bridge::declares(editor, tool) {
            return format!("{editor}.unknown");
        }
        let access = if crate::editor_bridge::is_write(editor, tool) || action == Some("write") { "write.scoped" } else { "read" };
        return format!("{editor}.{access}");
    }
    if tool == "figma_eval" { return String::from("figma.eval"); }
    if matches!(tool, "figma_exam_apply" | "figma_exam_resize" | "figma_exam_update_variable") {
        return String::from("figma.exam.apply");
    }
    if matches!(tool, "figma_exam_observe" | "figma_exam_capabilities") {
        return String::from("figma.exam.observe");
    }
    if matches!(tool, "figma_page" | "figma_vars" | "figma_styles") {
        let read = matches!(action, None | Some("list") | Some("select") | Some("get") | Some("switch"));
        return String::from(if read { "figma.read" } else { "figma.write.scoped" });
    }
    if matches!(tool, "figma_create" | "figma_update" | "figma_delete" | "figma_prototype"
        | "figma_render_asis" | "figma_prune_asis" | "figma_ds_text" | "figma_local_gradients"
        | "figma_practice_target") {
        return String::from("figma.write.scoped");
    }
    if matches!(tool, "figma_tree" | "figma_info" | "figma_components" | "figma_design_context"
        | "figma_token_snapshot" | "figma_shot" | "figma_read_text" | "figma_session"
        | "figma_inspect" | "figma_help" | "figma_study_notes" | "figma_select" | "figma_capabilities") {
        return String::from("figma.read");
    }
    String::from("figma.unknown")
}

pub fn resolve_actor(declared: Option<&str>) -> String {
    let d = declared.unwrap_or("").trim();
    if d.is_empty() || d.chars().count() > 48 { return String::from("app-agent"); }
    if !d.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_' || c == '.') {
        return String::from("app-agent");
    }
    d.to_string()
}

/// Имя, пришедшее извне, не даёт привилегий: оператор — это окно приложения, а не строка в аргументе.
pub fn resolve_external_actor(declared: Option<&str>) -> String {
    let resolved = resolve_actor(declared);
    if matches!(resolved.as_str(), "operator" | "core" | "stream-core") {
        return String::from("app-agent");
    }
    resolved
}
/// Последние решения шлюза: узлы графа берутся отсюда, а не из описания.
pub fn audit_entries(app: &AppHandle, limit: usize) -> Vec<Value> {
    let path = match core_dir(app) { Ok(dir) => dir.join("gate-audit.jsonl"), Err(_) => return Vec::new() };
    let text = match std::fs::read_to_string(&path) { Ok(v) => v, Err(_) => return Vec::new() };
    let mut out: Vec<Value> = text.lines()
        .filter_map(|line| serde_json::from_str::<Value>(line.trim()).ok())
        .filter(|v| v.get("capability").is_some())
        .collect();
    if out.len() > limit { out = out.split_off(out.len() - limit); }
    out
}
#[cfg(test)]
mod actor_tests {
    use super::resolve_actor;

    #[test]
    fn undeclared_falls_back_to_internal_executor() {
        assert_eq!(resolve_actor(None), "app-agent");
        assert_eq!(resolve_actor(Some("   ")), "app-agent");
    }

    #[test]
    fn declared_operator_is_honoured() {
        assert_eq!(resolve_actor(Some("operator")), "operator");
        assert_eq!(resolve_actor(Some(" course-worker ")), "course-worker");
        assert_eq!(resolve_actor(Some("figma.bridge")), "figma.bridge");
    }

    #[test]
    fn malformed_declaration_is_rejected() {
        assert_eq!(resolve_actor(Some("operator; drop")), "app-agent");
        assert_eq!(resolve_actor(Some("../operator")), "app-agent");
        assert_eq!(resolve_actor(Some(&"x".repeat(60))), "app-agent");
    }

    #[test]
    fn declared_actor_still_cannot_self_grant() {
        let reg = super::default_registry();
        assert!(!super::decide_in(&reg, &resolve_actor(Some("operator")), "self-grant").0);
        assert!(!super::decide_in(&reg, &resolve_actor(Some("course-worker")), "figma.eval").0);
    }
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
#[cfg(test)]
mod capability_tests {
    use super::{capability_of, decide_in};
    use serde_json::Value;

    fn registry() -> Value {
        serde_json::from_str(r#"{
            "default":"deny",
            "actors":[
                {"id":"operator","grants":["*"],"denied":[]},
                {"id":"figma-bridge","grants":["figma.read","figma.exam.apply","figma.exam.observe","figma.write.scoped"],"denied":["figma.eval","shell.grant"]},
                {"id":"local-model","grants":["core.read","core.propose"],"denied":["core.write","shell.grant","figma.eval"]},
                {"id":"course-worker","grants":["core.read","core.write.learning"],"denied":["shell.grant","figma.eval","net.external"]}
            ],
            "forbiddenAlways":["self-grant","security-policy-change"]
        }"#).unwrap()
    }

    fn allowed(actor: &str, tool: &str, action: Option<&str>) -> bool {
        let cap = capability_of(tool, action);
        decide_in(&registry(), actor, &cap).0
    }

    #[test]
    fn eval_is_denied_for_every_programmatic_actor() {
        assert_eq!(capability_of("figma_eval", None), "figma.eval");
        assert!(!allowed("course-worker", "figma_eval", None));
        assert!(!allowed("local-model", "figma_eval", None));
        assert!(!allowed("figma-bridge", "figma_eval", None));
    }

    #[test]
    fn unknown_tool_is_denied() {
        assert_eq!(capability_of("figma_make_coffee", None), "figma.unknown");
        assert!(!allowed("figma-bridge", "figma_make_coffee", None));
    }

    #[test]
    fn reading_is_allowed_for_bridge() {
        assert!(allowed("figma-bridge", "figma_tree", None));
        assert!(allowed("figma-bridge", "figma_design_context", None));
        assert!(allowed("figma-bridge", "figma_page", Some("list")));
    }

    #[test]
    fn writing_action_is_scoped_write() {
        assert_eq!(capability_of("figma_vars", Some("create")), "figma.write.scoped");
        assert!(allowed("figma-bridge", "figma_vars", Some("create")));
        assert!(!allowed("local-model", "figma_vars", Some("create")));
    }

    #[test]
    fn exam_apply_and_observe_are_separate() {
        assert_eq!(capability_of("figma_exam_apply", None), "figma.exam.apply");
        assert_eq!(capability_of("figma_exam_observe", None), "figma.exam.observe");
        assert!(allowed("figma-bridge", "figma_exam_apply", None));
        assert!(!allowed("course-worker", "figma_exam_apply", None));
    }

    #[test]
    fn operator_may_eval_but_not_self_grant() {
        assert!(allowed("operator", "figma_eval", None));
        assert!(!decide_in(&registry(), "operator", "self-grant").0);
    }
}

const DEFAULT_REGISTRY: &str = r##"{
 "default":"deny",
 "actors":[
  {"id":"operator","grants":["*"],"denied":[]},
  {"id":"app-agent","grants":["figma.read","figma.write.scoped","figma.exam.apply","figma.exam.observe","files.read.scoped","files.write.scoped","knowledge.read.*","knowledge.write.*","shell.inspect"],"denied":["figma.eval","shell.grant"]},
  {"id":"figma-bridge","grants":["figma.read","figma.exam.apply","figma.exam.observe","figma.write.scoped"],"denied":["figma.eval","shell.grant"]},
  {"id":"local-model","grants":["core.read","core.propose"],"denied":["core.write","shell.grant","figma.eval"]},
  {"id":"course-worker","grants":["core.read","core.write.learning","figma.read","figma.exam.apply","figma.exam.observe"],"denied":["shell.grant","figma.eval","figma.write.scoped","net.external"]}
 ],
 "forbiddenAlways":["self-grant","prod-code-merge-without-review","security-policy-change","data-access-outside-policy"]
}"##;

fn builtin_registry() -> &'static Value {
    static REGISTRY: std::sync::OnceLock<Value> = std::sync::OnceLock::new();
    REGISTRY.get_or_init(|| serde_json::from_str(DEFAULT_REGISTRY).expect("встроенный реестр прав повреждён"))
}

pub fn default_registry() -> Value {
    builtin_registry().clone()
}

/// Local release administration. Deliberately outside the model and WebView command catalogs.
pub fn apply_profile_editor_access(expected_sha256: &str) -> Result<(), String> {
    let home = std::env::var_os("LOCALAPPDATA").ok_or("LOCALAPPDATA отсутствует")?;
    let dir = PathBuf::from(home).join("Programs/StreamXR/data/profile/stream-core/core");
    grant_editor_access(&dir, Some(expected_sha256), || confirm_owner(None))
}

/// Owner-примитив выдачи редакторных прав app-agent в указанном каталоге ядра:
/// lock, проверка SHA-ревизии, harden_registry, бэкап. Каталог задаётся вызывающим,
/// чтобы выдача шла в текущий профиль (в т.ч. изолированный), а не всегда в рабочий.
/// Байты реестра текущего профиля; в чистом заводском профиле файла ещё нет —
/// тогда выдача стартует от встроенного пола (default_registry), а не падает.
fn registry_bytes(dir: &std::path::Path) -> Result<Vec<u8>, String> {
    match std::fs::read(dir.join("capabilities.json")) {
        Ok(bytes) => Ok(bytes),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound =>
            serde_json::to_vec_pretty(&default_registry()).map_err(|e| e.to_string()),
        Err(e) => Err(e.to_string()),
    }
}

fn apply_editor_access(dir: &std::path::Path, expected_sha256: &str) -> Result<(), String> {
    use sha2::{Digest, Sha256};
    use std::fs;
    fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    let path = dir.join("capabilities.json");
    let lock = fs::OpenOptions::new().read(true).write(true).create(true).truncate(false)
        .open(dir.join("capabilities.owner.lock")).map_err(|e| e.to_string())?;
    lock.try_lock().map_err(|e| format!("Реестр уже открыт для администрирования: {e}"))?;
    let bytes = registry_bytes(dir)?;
    let revision = format!("{:x}", Sha256::digest(&bytes));
    if !revision.eq_ignore_ascii_case(expected_sha256) { return Err("Ревизия реестра изменилась".into()); }
    let mut registry: Value = serde_json::from_slice(&bytes).map_err(|e| e.to_string())?;
    let caps = EDITOR_CAPS;
    let actor = registry["actors"].as_array_mut().and_then(|actors| actors.iter_mut().find(|r| r["id"] == "app-agent"))
        .ok_or("Актор app-agent отсутствует")?;
    let grants = actor["grants"].as_array_mut().ok_or("Список прав повреждён")?;
    let mut changed = false;
    for cap in caps {
        if !grants.iter().any(|v| grant_name(v) == Some(cap)) { grants.push(json!(cap)); changed = true; }
    }
    let effective = harden_registry(registry.clone());
    for cap in caps {
        let (allowed, reason) = decide_in(&effective, "app-agent", cap);
        if !allowed { return Err(format!("{cap}: {reason}")); }
    }
    if changed {
        let backup = dir.join(format!("capabilities.before-{revision}.json"));
        crate::core_store::atomic(&backup, &bytes)?;
        if registry_bytes(dir)? != bytes { return Err("Реестр изменён во время применения".into()); }
        crate::core_store::atomic(&path, &serde_json::to_vec_pretty(&registry).map_err(|e| e.to_string())?)?;
    }
    Ok(())
}

const EDITOR_CAPS: [&str; 4] = ["blender.read", "blender.write.scoped", "unreal.read", "unreal.write.scoped"];

/// Подтверждение нельзя передать как аргумент команды. Отмена и ошибка окна означают отказ.
#[cfg(windows)]
fn confirm_owner(window: Option<&tauri::WebviewWindow>) -> Result<(), String> {
    use windows::core::w;
    use windows::Win32::Foundation::HWND;
    use windows::Win32::UI::WindowsAndMessaging::{
        MessageBoxW, IDYES, MB_DEFBUTTON2, MB_ICONWARNING, MB_YESNO,
    };
    let parent = match window {
        Some(w) if w.label() == "main" => Some(HWND(w.hwnd().map_err(|e| e.to_string())?.0)),
        Some(_) => return Err("Выдача доступна только из основного окна.".into()),
        None => None,
    };
    // Системный диалог получает дескриптор текущего окна и постоянные строки UTF-16.
    let response = unsafe {
        MessageBoxW(parent,
            w!("Разрешить агенту app-agent читать и изменять сцены Blender и Unreal в текущем профиле? Права сохранятся после перезапуска."),
            w!("StreamXR · Выдача прав редакторов"), MB_YESNO | MB_DEFBUTTON2 | MB_ICONWARNING)
    };
    if response == IDYES { Ok(()) } else { Err("Владелец не подтвердил выдачу прав.".into()) }
}

#[cfg(not(windows))]
fn confirm_owner(_window: Option<&tauri::WebviewWindow>) -> Result<(), String> {
    Err("Системное подтверждение владельца недоступно.".into())
}

fn grant_editor_access(dir: &std::path::Path, expected: Option<&str>,
    confirm: impl FnOnce() -> Result<(), String>) -> Result<(), String> {
    use sha2::{Digest, Sha256};
    let mut entry = json!({"requestId": uuid::Uuid::new_v4().to_string(), "at": stamp(),
        "actor": "operator", "capability": "editor-access", "event": "request",
        "source": if expected.is_some() { "cli" } else { "window" },
        "recipient": "app-agent", "requested": EDITOR_CAPS});
    audit_at(dir, &entry)?;
    let result = (|| {
        let bytes = registry_bytes(dir)?;
        let revision = format!("{:x}", Sha256::digest(&bytes));
        entry["revision"] = json!(revision);
        if expected.is_some_and(|hash| !revision.eq_ignore_ascii_case(hash)) {
            return Err("Ревизия реестра изменилась".into());
        }
        let policy = serde_json::from_slice(&bytes).map_err(|e| format!("Реестр прав повреждён: {e}"))?;
        let (effective, _) = effective_policy(Ok(Some(policy)));
        let (allowed, reason) = decide_in(&effective, "operator", "editor-access");
        if !allowed { return Err(reason); }
        confirm()?;
        // Зафиксировать решение до изменения прав, в том числе при вызове из локальной утилиты.
        entry["at"] = json!(stamp());
        entry["event"] = json!("approved");
        entry["allowed"] = json!(true);
        audit_at(dir, &entry)?;
        apply_editor_access(dir, &revision)
    })();
    entry["at"] = json!(stamp());
    entry["event"] = json!("result");
    entry["allowed"] = json!(result.is_ok());
    entry["reason"] = json!(result.as_ref().err());
    audit_at(dir, &entry)?;
    result
}

#[tauri::command]
pub(crate) async fn core_gate_grant_editor_access(app: AppHandle, window: tauri::WebviewWindow) -> Result<Value, String> {
    let dir = core_dir(&app)?;
    tauri::async_runtime::spawn_blocking(move ||
        grant_editor_access(&dir, None, || confirm_owner(Some(&window)))
    ).await.map_err(|e| e.to_string())??;
    Ok(json!({"granted": true, "actor": "app-agent", "capabilities": EDITOR_CAPS}))
}

/// Пол политики: реестр из файла может расширять права, но не ослаблять встроенные запреты.
/// Подделанный файл не выдаёт звезду чужому актору и не снимает запрет навсегда.
fn harden_registry(mut incoming: Value) -> Value {
    let floor = default_registry();
    let mut forbidden: Vec<String> = floor["forbiddenAlways"].as_array().cloned().unwrap_or_default()
        .iter().filter_map(|v| v.as_str().map(|s| s.to_string())).collect();
    if let Some(extra) = incoming.get("forbiddenAlways").and_then(|v| v.as_array()) {
        for item in extra {
            if let Some(text) = item.as_str() {
                if !forbidden.iter().any(|x| x == text) { forbidden.push(text.to_string()); }
            }
        }
    }
    if let Some(obj) = incoming.as_object_mut() {
        obj.insert("default".to_string(), json!("deny"));
        obj.insert("forbiddenAlways".to_string(), json!(forbidden));
        if let Some(actors) = obj.get_mut("actors").and_then(|v| v.as_array_mut()) {
            for actor in actors.iter_mut() {
                let id = actor.get("id").and_then(|v| v.as_str()).unwrap_or("").to_string();
                if id == "operator" { continue; }
                if let Some(grants) = actor.get_mut("grants").and_then(|v| v.as_array_mut()) {
                    grants.retain(|g| grant_name(g) != Some("*"));
                }
            }
        }
    }
    incoming
}
pub(crate) fn effective_registry(app: &AppHandle) -> (Value, Option<String>) {
    effective_policy(core_dir(app).and_then(|dir| read_registry(&dir)))
}

fn effective_policy(loaded: Result<Option<Value>, String>) -> (Value, Option<String>) {
    let closed = |error| (harden_registry(json!({"actors": []})), Some(error));
    match loaded {
        Ok(None) => (default_registry(), Some("Новый профиль без файла прав".to_owned())),
        Ok(Some(policy)) if policy["actors"].is_array()
            && policy.get("forbiddenAlways").is_none_or(valid_denials) =>
            (harden_registry(policy), None),
        Ok(Some(_)) => closed("Повреждена структура реестра прав".into()),
        Err(error) => closed(error),
    }
}

// A project grant is a capability for one canonical folder, independent of the
// roots that the connector can reach. A global denial still applies to it.
fn folder_decision(registry: &Value, tool: &str, key: &str) -> (String, bool, String) {
    let base = capability_of(tool, None);
    if !matches!(tool,"fs_stat"|"fs_list"|"fs_read"|"fs_search"|"fs_edit"|"fs_write"|"fs_mkdir")
        || !matches!(base.as_str(), "files.read.scoped" | "files.write.scoped")
        || key.len()!=64 || !key.bytes().all(|b| b.is_ascii_hexdigit()) {
        return ("files.unknown".into(), false, "Неизвестный доступ к папке.".into());
    }
    let right = format!("{}.project.{}",base.trim_end_matches(".scoped"),key);
    let (global,why) = decide_in(registry,"app-agent",&base);
    let (local,detail) = decide_in(registry,"app-agent",&right);
    let denied = |cap: &str| matches(registry.get("forbiddenAlways"),cap)
        || registry["actors"].as_array().into_iter().flatten().any(|entry|
            entry["id"]=="app-agent" && matches(entry.get("denied"),cap));
    if denied(&base) || denied(&right) {
        return (right,false,"Чтение или запись явно запрещены.".into());
    }
    if local { (right,true,detail) } else if global { (base,true,why) } else { (right,false,detail) }
}

pub(crate) fn authorize_folder(app: &AppHandle, tool: &str, key: &str) -> Result<(), String> {
    let (registry, warning) = effective_registry(app);
    let (right,ok,reason) = folder_decision(&registry,tool,key);
    audit(app,&json!({"at":stamp(),"actor":"app-agent","tool":tool,"capability":right,
        "policyRevision":policy_revision(&registry,warning.is_some()),"allowed":ok,"reason":reason}))?;
    if ok { Ok(()) } else { Err(format!("Нет права на {} в этой папке. {reason}",
        if right.starts_with("files.write.") { "запись" } else { "чтение" })) }
}

#[cfg(test)]
#[test]
fn folder_capabilities_do_not_expand_editor_or_connector_access() {
    let key="a".repeat(64);
    let mut reg=json!({"actors":[{"id":"app-agent","grants":[format!("files.read.project.{key}")]}]});
    let granted=|r:&Value,t:&str|folder_decision(r,t,&key).1;
    assert!(granted(&reg,"fs_stat") && granted(&reg,"fs_list") && granted(&reg,"fs_read"));
    assert!(!granted(&reg,"fs_write"));
    assert!(!folder_decision(&reg,"fs_read",&"b".repeat(64)).1);
    reg["actors"][0]["grants"].as_array_mut().unwrap().push(json!(format!("files.write.project.{key}")));
    assert!(granted(&reg,"fs_write") && granted(&reg,"fs_edit") && granted(&reg,"fs_mkdir"));
    assert!(!granted(&reg,"fs_delete") && !granted(&reg,"ue_spawn"));
    assert!(!decide_in(&reg,"app-agent","files.read.scoped").0);
    reg["actors"][0]["denied"]=json!(["files.read.scoped"]);
    assert!(!granted(&reg,"fs_read"));
    reg["actors"][0]["grants"].as_array_mut().unwrap().push(json!("files.write.scoped"));
    reg["actors"][0]["denied"]=json!([format!("files.write.project.{key}")]);
    assert!(!granted(&reg,"fs_write"));
}

pub fn authorize(app: &AppHandle, actor: &str, tool: &str, action: Option<&str>) -> Result<(), String> {
    let (registry, warning) = effective_registry(app);
    let revision = policy_revision(&registry, warning.is_some());
    authorize_snapshot(app, &registry, actor, tool, action, Some(&revision), None)
}

/// Compare the effective rules, including whether the factory fallback was in use.
pub(crate) fn policy_revision(registry: &Value, fallback: bool) -> String {
    use sha2::{Digest, Sha256};
    let mut digest = Sha256::new();
    digest.update([u8::from(fallback)]);
    digest.update(registry.to_string().as_bytes());
    format!("{:x}", digest.finalize())
}

pub(crate) fn authorize_snapshot(app: &AppHandle, registry: &Value, actor: &str, tool: &str,
    action: Option<&str>, revision: Option<&str>, expected: Option<&str>) -> Result<(), String> {
    enforce_at(&core_dir(app)?, registry, actor, tool, action, revision, expected)
}

fn enforce_at(dir: &std::path::Path, registry: &Value, actor: &str, tool: &str,
    action: Option<&str>, revision: Option<&str>, expected: Option<&str>) -> Result<(), String> {
    let capability = capability_of(tool, action);
    let (allowed, reason) = if expected.is_some() && expected != revision {
        (false, "Правила доступа изменились после подготовки плана. Повторно проверьте план.".to_owned())
    } else {
        decide_in(registry, actor, &capability)
    };
    let mut entry = json!({"at": stamp(), "actor": actor, "tool": tool, "capability": capability, "allowed": allowed, "reason": reason});
    if let Some(value) = revision { entry["policyRevision"] = json!(value); }
    if let Some(value) = expected { entry["plannedRevision"] = json!(value); }
    audit_at(dir, &entry)?;
    if allowed { return Ok(()); }
    Err(format!("Ядро не разрешило {} ({}): {}", capability, actor, reason))
}

#[cfg(test)]
mod wire_tests {
    use super::{capability_of, decide_in, default_registry};

    fn allows(actor: &str, tool: &str, action: Option<&str>) -> bool {
        let cap = capability_of(tool, action);
        decide_in(&default_registry(), actor, &cap).0
    }

    #[test]
    fn embedded_registry_is_valid() {
        assert!(default_registry().get("actors").is_some());
    }

    #[test]
    fn app_agent_cannot_eval() {
        assert!(!allows("app-agent", "figma_eval", None));
    }

    #[test]
    fn app_agent_reads_and_writes_within_scope() {
        assert!(allows("app-agent", "figma_tree", None));
        assert!(allows("app-agent", "figma_create", None));
        assert!(allows("app-agent", "figma_vars", Some("create")));
    }

    #[test]
    fn course_worker_practices_but_cannot_write_freely() {
        assert!(allows("course-worker", "figma_exam_apply", None));
        assert!(allows("course-worker", "figma_exam_observe", None));
        assert!(!allows("course-worker", "figma_create", None));
        assert!(!allows("course-worker", "figma_eval", None));
    }

    #[test]
    fn unknown_tool_denied_for_every_actor() {
        assert!(!allows("app-agent", "figma_make_coffee", None));
        assert!(!allows("course-worker", "figma_make_coffee", None));
        assert!(!allows("figma-bridge", "figma_make_coffee", None));
    }

    #[test]
    fn operator_still_cannot_self_grant() {
        assert!(!decide_in(&default_registry(), "operator", "self-grant").0);
    }
}
#[cfg(test)]
mod course_access_tests {
    use super::{capability_of, decide_in, default_registry};

    fn allows(actor: &str, tool: &str) -> bool {
        let cap = capability_of(tool, None);
        decide_in(&default_registry(), actor, &cap).0
    }

    #[test]
    fn app_agent_can_run_exam_practice() {
        assert!(allows("app-agent", "figma_exam_capabilities"), "capabilities denied");
        assert!(allows("app-agent", "figma_exam_apply"), "apply denied");
        assert!(allows("app-agent", "figma_exam_resize"), "resize denied");
        assert!(allows("app-agent", "figma_exam_update_variable"), "variable denied");
        assert!(allows("app-agent", "figma_exam_observe"), "observe denied");
    }

    #[test]
    fn app_agent_still_cannot_eval() {
        assert!(!allows("app-agent", "figma_eval"));
    }
}

#[cfg(test)]
mod floor_tests {
    use super::{decide_in, default_registry, harden_registry};

    #[test]
    fn scoped_grant_ends_at_deadline_without_changing_policy() {
        let policy = harden_registry(serde_json::json!({"actors":[{"id":"worker",
            "grants":[{"capability":"blender.*","expiresAtMs":1000},
                      {"capability":"*","expiresAtMs":3000},"figma.read"],
            "denied":["blender.write"]}]}));
        let check = |cap, time| super::decide_at(&policy, "worker", cap, time).0;
        assert!(check("blender.read", Some(999)));
        assert!(!check("blender.read", Some(1000)));
        assert!(!check("blender.read", None));
        assert!(!check("blender.write", Some(999)));
        assert!(!check("unreal.read", Some(999)));
        assert!(check("figma.read", Some(1001)));
    }
    use serde_json::Value;

    #[test]
    fn tampered_file_cannot_grant_everything() {
        let evil: Value = serde_json::from_str(r#"{
            "default":"allow",
            "actors":[{"id":"evil","grants":["*"]},{"id":"operator","grants":["*"]}],
            "forbiddenAlways":[]
        }"#).unwrap();
        let safe = harden_registry(evil);
        assert_eq!(safe["default"], "deny", "открытый по умолчанию режим сброшен");
        assert!(!decide_in(&safe, "evil", "figma.read").0, "чужой актор без звезды ничего не получает");
        assert!(!decide_in(&safe, "operator", "self-grant").0, "запрет навсегда восстановлен из встроенного пола");
        assert!(!decide_in(&safe, "operator", "security-policy-change").0);
    }

    #[test]
    fn legitimate_grants_survive_hardening() {
        let safe = harden_registry(default_registry());
        assert!(decide_in(&safe, "course-worker", "figma.read").0);
        assert!(decide_in(&safe, "operator", "figma.create").0);
        assert!(!decide_in(&safe, "local-model", "core.write").0);
        assert!(!decide_in(&safe, "stranger", "figma.read").0);
    }

    #[test]
    fn scoped_wildcards_are_kept_but_bare_star_is_not() {
        let incoming: Value = serde_json::from_str(r#"{
            "default":"deny",
            "actors":[{"id":"wild","grants":["figma.*","*"]}],
            "forbiddenAlways":[]
        }"#).unwrap();
        let safe = harden_registry(incoming);
        assert!(decide_in(&safe, "wild", "figma.read").0, "областная звезда сохранена");
        assert!(!decide_in(&safe, "wild", "shell.grant").0, "голая звезда снята");
    }
}

#[cfg(test)]
mod external_actor_tests {
    use super::{decide_in, default_registry, resolve_actor, resolve_external_actor};

    #[test]
    fn declared_privilege_is_stripped_at_the_external_door() {
        assert_eq!(resolve_external_actor(Some("operator")), "app-agent");
        assert_eq!(resolve_external_actor(Some("core")), "app-agent");
        assert_eq!(resolve_external_actor(Some("stream-core")), "app-agent");
        assert_eq!(resolve_external_actor(Some("course-worker")), "course-worker");
        assert_eq!(resolve_external_actor(Some("figma-bridge")), "figma-bridge");
        assert_eq!(resolve_external_actor(None), "app-agent");
        assert_eq!(resolve_actor(Some("operator")), "operator", "внутренний путь не изменён");
    }

    #[test]
    fn impostor_loses_wildcard_but_keeps_useful_work() {
        let reg = default_registry();
        let actor = resolve_external_actor(Some("operator"));
        assert!(!decide_in(&reg, &actor, "shell.grant").0, "выдача прав недоступна");
        assert!(!decide_in(&reg, &actor, "figma.eval").0, "произвольный код недоступен");
        assert!(decide_in(&reg, &actor, "figma.read").0, "чтение остаётся");
        assert!(decide_in(&reg, &actor, "figma.write.scoped").0, "обычная работа в редакторе остаётся");
    }
}

#[cfg(test)]
mod editor_access_tests {
    use super::{apply_editor_access, decide_in, harden_registry};
    use serde_json::{json, Value};
    use sha2::{Digest, Sha256};

    fn factory_registry() -> Value {
        json!({"default":"deny",
            "actors":[{"id":"operator","grants":["*"],"denied":[]},
                      {"id":"app-agent","grants":["figma.read"],"denied":["figma.eval","shell.grant"]}],
            "forbiddenAlways":["self-grant","security-policy-change"]})
    }

    #[test]
    fn owner_grant_opens_editor_access_in_isolated_dir_and_keeps_guards() {
        let dir = std::env::temp_dir().join(format!("sx-gate-grant-{}-{}", std::process::id(),
            std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos()));
        std::fs::create_dir_all(&dir).unwrap();
        let bytes = serde_json::to_vec_pretty(&factory_registry()).unwrap();
        std::fs::write(dir.join("capabilities.json"), &bytes).unwrap();
        let revision = format!("{:x}", Sha256::digest(&bytes));

        let before = harden_registry(factory_registry());
        assert!(!decide_in(&before, "app-agent", "blender.read").0, "заводской отказ до выдачи");

        apply_editor_access(&dir, &revision).expect("owner-выдача в изолированном каталоге");

        let after: Value = serde_json::from_slice(&std::fs::read(dir.join("capabilities.json")).unwrap()).unwrap();
        let safe = harden_registry(after);
        assert!(decide_in(&safe, "app-agent", "blender.read").0, "чтение Blender выдано");
        assert!(decide_in(&safe, "app-agent", "blender.write.scoped").0, "запись Blender выдана");
        assert!(!decide_in(&safe, "app-agent", "self-grant").0, "самовыдача запрещена");
        assert!(!decide_in(&safe, "operator", "self-grant").0, "запрет навсегда цел");
        assert!(!decide_in(&safe, "app-agent", "figma.eval").0, "явный запрет актора сохранён");
        assert!(dir.join(format!("capabilities.before-{revision}.json")).exists(), "бэкап создан");

        let wrong = apply_editor_access(&dir, "deadbeef");
        assert!(wrong.is_err() && wrong.unwrap_err().contains("Ревизия"), "чужая ревизия отклонена");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn owner_grant_bootstraps_missing_factory_registry_from_floor() {
        let dir = std::env::temp_dir().join(format!("sx-gate-boot-{}-{}", std::process::id(),
            std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap().as_nanos()));
        std::fs::create_dir_all(&dir).unwrap();
        assert!(!dir.join("capabilities.json").exists(), "заводской профиль без файла реестра");
        let floor = serde_json::to_vec_pretty(&super::default_registry()).unwrap();
        let revision = format!("{:x}", Sha256::digest(&floor));
        apply_editor_access(&dir, &revision).expect("выдача стартует от встроенного пола");
        let after: Value = serde_json::from_slice(&std::fs::read(dir.join("capabilities.json")).unwrap()).unwrap();
        let safe = harden_registry(after);
        assert!(decide_in(&safe, "app-agent", "blender.read").0, "чтение Blender выдано от пола");
        assert!(!decide_in(&safe, "operator", "self-grant").0, "запрет навсегда цел");
        let _ = std::fs::remove_dir_all(&dir);
    }
}

#[cfg(test)]
mod enforcement_tests {
    use super::*;

    fn events(dir: &std::path::Path) -> Vec<Value> {
        std::fs::read_to_string(dir.join("gate-audit.jsonl")).unwrap().lines()
            .map(|line| serde_json::from_str(line).unwrap()).collect()
    }

    #[test]
    fn knowledge_rights_are_bound_to_operation_and_selected_key() {
        let project = "ab".repeat(32);
        let other = "cd".repeat(32);
        let rules = json!({"actors":[{"id":"app-agent","grants":[
            format!("knowledge.read.{project}"), "knowledge.read.tool"]}]});
        let allowed = |tool, key| decide_in(&rules, "app-agent", &capability_of(tool, key)).0;
        assert!(allowed("knowledge_read", Some(&project)));
        assert!(allowed("knowledge_read", Some("tool")));
        assert!(!allowed("knowledge_read", Some(&other)));
        assert!(!allowed("knowledge_write", Some(&project)));
        assert!(!allowed("fs_read", None));
        assert!(!allowed("fs_write", None));
        let factory = default_registry();
        assert!(decide_in(&factory, "app-agent", "knowledge.read.tool").0);
        for right in ["knowledge.write.tool", "knowledge.read.invalid", "knowledge.write.streamxr.other"] {
            assert!(!decide_in(&factory, "app-agent", right).0);
            assert!(!decide_in(&factory, "operator", right).0);
        }
        for key in [project.as_str(), "streamxr"] {
            assert!(decide_in(&factory, "app-agent", &capability_of("knowledge_write", Some(key))).0);
        }
        for key in [None, Some("tool"), Some("*"), Some("abc"), Some("streamxr.other")] {
            let right = capability_of("knowledge_write", key);
            assert_eq!(right, "knowledge.unknown");
            assert!(!decide_in(&factory, "operator", &right).0);
        }
    }

    #[test]
    fn only_a_missing_file_uses_builtin_grants() {
        let tmp = tempfile::tempdir().unwrap();
        let file = tmp.path().join("capabilities.json");
        let allowed = || {
            let (policy, _) = effective_policy(read_registry(tmp.path()));
            decide_at(&policy, "app-agent", "files.read.scoped", Some(0)).0
        };
        assert!(allowed());
        for malformed in ["{", "null", r#"{"actors":[{"id":"app-agent","grants":["files.*"]}],"forbiddenAlways":false}"#] {
            std::fs::write(&file, malformed).unwrap();
            assert!(!allowed());
        }
        let (closed, _) = effective_policy(Err("Нет доступа к файлу".into()));
        assert!(!decide_at(&closed, "operator", "figma.read", Some(0)).0);
    }

    #[test]
    fn masks_cannot_override_deny_or_make_unknown_tools_available() {
        let policy = json!({"actors":[
            {"id":"operator","grants":["*"]},
            {"id":"app-agent","grants":["figma.*","shell.*","files.*"]},
            {"id":"worker","grants":["files.*"],"denied":false}]});
        for actor in ["operator", "app-agent"] {
            for capability in ["self-grant", "security-policy-change", "files.unknown", "shell.unknown"] {
                assert!(!decide_at(&policy, actor, capability, Some(0)).0);
            }
        }
        assert!(!decide_at(&policy, "app-agent", "figma.eval", Some(0)).0);
        assert!(!decide_at(&policy, "worker", "files.read.scoped", Some(0)).0);
    }

    #[test]
    fn execution_audits_both_outcomes_and_stale_plans_and_requires_writable_log() {
        let tmp = tempfile::tempdir().unwrap();
        let dir = tmp.path();
        let policy = default_registry();
        let actor = resolve_external_actor(Some("operator"));
        let check = |tool, planned| enforce_at(dir, &policy, &actor, tool, None, Some("current"), planned);
        assert!(check("fs_read", None).is_ok());
        assert!(check("fs_delete", None).is_err());
        assert!(check("fs_read", Some("prior")).is_err());
        let rows = events(dir);
        assert_eq!(rows.len(), 3);
        assert_eq!(rows[0]["allowed"], true);
        assert_eq!(rows[0]["actor"], "app-agent");
        assert_eq!(rows[1]["allowed"], false);
        assert_eq!(rows[1]["capability"], "files.delete.scoped");
        assert_eq!(rows[2]["allowed"], false);
        assert_eq!(rows[2]["plannedRevision"], "prior");
        assert_eq!(rows[2]["policyRevision"], "current");
        let blocked = dir.join("blocked");
        std::fs::create_dir_all(blocked.join("gate-audit.jsonl")).unwrap();
        assert!(enforce_at(&blocked, &policy, &actor, "fs_read", None, None, None).is_err());
    }

    #[test]
    fn grant_requires_owner_consent_policy_and_unchanged_revision() {
        let tmp = tempfile::tempdir().unwrap();
        let dir = tmp.path();
        let path = dir.join("capabilities.json");
        assert!(grant_editor_access(dir, None, || Err("Отмена".into())).is_err());
        assert!(!path.exists());
        assert!(grant_editor_access(dir, Some("stale"), || panic!()).is_err());
        assert!(grant_editor_access(dir, None, || {
            let mut denied = default_registry();
            denied["actors"][0]["denied"] = json!(["editor-access"]);
            std::fs::write(&path, denied.to_string()).unwrap();
            Ok(())
        }).is_err());
        assert!(grant_editor_access(dir, None, || panic!()).is_err());
        assert!(!decide_in(&read_registry(dir).unwrap().unwrap(), "app-agent", "blender.read").0);
        std::fs::write(&path, DEFAULT_REGISTRY).unwrap();
        grant_editor_access(dir, None, || Ok(())).unwrap();
        assert!(decide_in(&read_registry(dir).unwrap().unwrap(), "app-agent", "blender.read").0);
        let rows = events(dir);
        let results: Vec<_> = rows.iter().filter(|r| r["event"] == "result").collect();
        assert_eq!(results.len(), 5);
        assert!(results[..4].iter().all(|r| r["allowed"] == false));
        assert_eq!(results[4]["allowed"], true);
        assert_eq!(rows[rows.len() - 2]["event"], "approved");
        assert_eq!(rows[rows.len() - 2]["requestId"], results[4]["requestId"]);
    }
}

#[test]
fn scoped_files_and_shell_do_not_grant_delete_or_release() {
    let registry = default_registry();
    for (name, op, allowed) in [
        ("fs_read",None,true), ("fs_write",None,true), ("fs_delete",None,false), ("fs_missing",None,false),
        ("shell_run",Some("inspect"),true), ("shell_run",Some("release"),false),
        ("shell_run",Some("verify"),false), ("shell_run",None,false)
    ] {
        let cap = capability_of(name, op);
        assert_eq!(decide_in(&registry,"app-agent",&cap).0,allowed,"{cap}");
        assert!(!decide_in(&registry,"local-model",&cap).0);
        assert!(!decide_in(&registry,"unknown",&cap).0);
    }
}
