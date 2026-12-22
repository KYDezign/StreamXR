// learning_nav.rs — ссылка на место в Figma идёт через плагин, затем Desktop, браузер только по согласию.
use serde_json::{json, Value};
use std::path::PathBuf;
use std::time::SystemTime;
use tauri::AppHandle;

pub struct Target { pub kind: String, pub key: String, pub node: String }

pub fn classify(url: &str) -> Result<Target, String> {
    let t = url.trim();
    if t.is_empty() || t.len() > 600 { return Err("Пустая или слишком длинная ссылка.".into()); }
    let parsed = tauri::Url::parse(t).map_err(|_| "Некорректная ссылка.")?;
    if parsed.scheme() != "https" { return Err("Нужна ссылка https://".into()); }
    if !parsed.username().is_empty() || parsed.password().is_some() || parsed.port().is_some() {
        return Err("Ссылка не должна содержать учётные данные или порт.".into());
    }
    let host = parsed.host_str().unwrap_or("").to_ascii_lowercase();
    let segs: Vec<&str> = parsed.path().split('/').filter(|s| !s.is_empty()).collect();
    let mut kind = String::from("web");
    let mut key = String::new();
    if host == "figma.com" || host == "www.figma.com" {
        if segs.len() >= 2 && (segs[0] == "design" || segs[0] == "file") {
            kind = String::from("file"); key = segs[1].to_string();
        } else if segs.len() >= 3 && segs[0] == "community" && segs[1] == "file" {
            kind = String::from("community"); key = segs[2].to_string();
        }
    }
    let mut node = String::new();
    for (k, v) in parsed.query_pairs() {
        if k == "node-id" { node = v.replace('-', ":"); }
    }
    Ok(Target { kind, key, node })
}

pub fn desktop_uri(t: &Target) -> String {
    if t.node.is_empty() { format!("figma://file/{}", t.key) }
    else { format!("figma://file/{}?node-id={}", t.key, t.node.replace(':', "-")) }
}

pub fn figma_exe() -> Option<PathBuf> {
    let base = std::env::var_os("LOCALAPPDATA")?;
    let root = PathBuf::from(base).join("Figma");
    let direct = root.join("Figma.exe");
    if direct.is_file() { return Some(direct); }
    let mut best: Option<(SystemTime, PathBuf)> = None;
    for entry in std::fs::read_dir(&root).ok()?.flatten() {
        let name = entry.file_name().to_string_lossy().to_string();
        if !name.starts_with("app-") { continue; }
        let exe = entry.path().join("Figma.exe");
        if !exe.is_file() { continue; }
        let stamp = entry.metadata().and_then(|m| m.modified()).unwrap_or(SystemTime::UNIX_EPOCH);
        let newer = match &best { Some((t, _)) => stamp > *t, None => true };
        if newer { best = Some((stamp, exe)); }
    }
    best.map(|(_, p)| p)
}

fn launch_desktop(uri: &str) -> Result<(), String> {
    let exe = figma_exe().ok_or("Figma Desktop не найден.")?;
    let mut cmd = std::process::Command::new(exe);
    cmd.arg(uri);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    cmd.spawn().map_err(|e| format!("Не удалось запустить Figma Desktop: {}", e))?;
    Ok(())
}

fn wide(s: &str) -> Vec<u16> { s.encode_utf16().chain(std::iter::once(0)).collect() }

fn shell_open(target: &str) -> Result<(), String> {
    #[cfg(windows)]
    {
        use windows::core::PCWSTR;
        use windows::Win32::UI::Shell::ShellExecuteW;
        use windows::Win32::UI::WindowsAndMessaging::SW_SHOWNORMAL;
        let op = wide("open");
        let file = wide(target);
        let code = unsafe {
            ShellExecuteW(None, PCWSTR(op.as_ptr()), PCWSTR(file.as_ptr()),
                          PCWSTR::null(), PCWSTR::null(), SW_SHOWNORMAL)
        };
        if code.0 as isize <= 32 { return Err(format!("Система не открыла ссылку (код {}).", code.0 as isize)); }
        Ok(())
    }
    #[cfg(not(windows))]
    { let _ = target; Err("Открытие доступно только в Windows.".into()) }
}

#[tauri::command]
pub(crate) async fn learning_open(app: AppHandle, url: String) -> Result<Value, String> {
    let t = classify(&url)?;
    if t.kind == "web" {
        shell_open(url.trim())?;
        return Ok(json!({"opened":"browser","kind":"web"}));
    }
    let tool = if t.node.is_empty() { "figma_info" } else { "figma_select" };
    let args = if t.node.is_empty() { json!({}) } else { json!({"node_ids":[t.node.clone()], "zoom": true}) };
    let attempt = crate::figma_bridge::figma_call_as(
        app.clone(), tool.to_string(), args, None, None, None, Some(t.key.clone()), Some(String::from("operator")), None
    ).await;
    let plugin_error = match attempt { Ok(_) => String::new(), Err(e) => e };
    if plugin_error.is_empty() {
        return Ok(json!({"opened":"plugin","kind":t.kind,"key":t.key,"node":t.node}));
    }
    let uri = desktop_uri(&t);
    match launch_desktop(&uri) {
        Ok(()) => Ok(json!({"opened":"desktop","kind":t.kind,"key":t.key,"node":t.node,
                            "uri":uri,"pluginError":plugin_error})),
        Err(e) => Ok(json!({"opened":"none","needsConsent":true,"url":url.trim(),"kind":t.kind,
                            "pluginError":plugin_error,"desktopError":e})),
    }
}

#[tauri::command]
pub(crate) fn learning_open_browser(url: String) -> Result<Value, String> {
    classify(&url)?;
    shell_open(url.trim())?;
    Ok(json!({"opened":"browser"}))
}

#[cfg(test)]
mod nav_tests {
    use super::{classify, desktop_uri, figma_exe};

    #[test]
    fn design_link_becomes_desktop_uri_with_node() {
        let t = classify("https://www.figma.com/design/z9bAMml3g1czzOJMVXsZNp?node-id=12-2#receipt-abc").unwrap();
        assert_eq!(t.kind, "file");
        assert_eq!(t.node, "12:2");
        assert_eq!(desktop_uri(&t), "figma://file/z9bAMml3g1czzOJMVXsZNp?node-id=12-2");
    }

    #[test]
    fn community_link_becomes_desktop_uri() {
        let t = classify("https://www.figma.com/community/file/1484548529005244626").unwrap();
        assert_eq!(t.kind, "community");
        assert_eq!(desktop_uri(&t), "figma://file/1484548529005244626");
    }

    #[test]
    fn documentation_stays_browser() {
        assert_eq!(classify("https://help.figma.com/hc/en-us/articles/31289464393751").unwrap().kind, "web");
    }

    #[test]
    fn lookalike_host_rejected_as_figma() {
        assert_eq!(classify("https://figma.com.example.com/design/AbC").unwrap().kind, "web");
    }

    #[test]
    fn plain_http_rejected() {
        assert!(classify("http://figma.com/design/AbC").is_err());
    }

    #[test]
    fn desktop_executable_is_discoverable() {
        if std::env::var_os("LOCALAPPDATA").is_some() {
            let found = figma_exe();
            if let Some(p) = found { assert!(p.is_file()); }
        }
    }
}
