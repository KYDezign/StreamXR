//! Канал главного окна к службе Роя. Порт и ключ остаются в Rust.
use serde::Deserialize;
use serde_json::{json, Value};
use std::{fs::File, io::Read, path::PathBuf};

const LIMIT: usize = 128 * 1024;
const OFFLINE: &str = "Нет связи со службой Роя.";
const INVALID: &str = "Некорректный ответ службы Роя.";
const LARGE: &str = "Сообщение Роя превышает 128 КиБ.";

#[derive(Deserialize)]
struct Endpoint {
    port: u16,
    token: String,
}

fn endpoint() -> Result<Option<Endpoint>, &'static str> {
    let path = PathBuf::from(std::env::var_os("LOCALAPPDATA").ok_or(OFFLINE)?)
        .join("StreamXR/Roy/brain-endpoint.json");
    if !path.is_absolute() {
        return Err(OFFLINE);
    }
    let file = match File::open(path) {
        Ok(file) => file,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(_) => return Err(OFFLINE),
    };
    let mut raw = Vec::new();
    file.take(1025).read_to_end(&mut raw).map_err(|_| OFFLINE)?;
    if raw.len() > 1024 {
        return Err(OFFLINE);
    }
    let ep: Endpoint = serde_json::from_slice(&raw).map_err(|_| OFFLINE)?;
    if ep.port == 0 || ep.token.len() != 64 || !ep.token.bytes().all(|c| c.is_ascii_hexdigit()) {
        return Err(OFFLINE);
    }
    Ok(Some(ep))
}

// Only a configured owner profile may start a receiver. No project or chat input.
#[cfg(windows)]
pub fn resume_saved() {
    use std::os::windows::process::CommandExt;
    let Some(local) = std::env::var_os("LOCALAPPDATA") else { return };
    let dir = PathBuf::from(local).join("StreamXR/Roy");
    let Ok(data) = std::fs::read(dir.join("desktop-start.json")) else { return };
    #[derive(Deserialize)]
    struct Launch { python: PathBuf, root: PathBuf }
    let Ok(Launch { python, root }) = serde_json::from_slice(&data) else { return };
    if !dir.join("roy.sqlite3").is_file() || !root.is_absolute() || root != crate::repo_root()
        || !python.is_absolute() || python.file_name() != Some(std::ffi::OsStr::new("pythonw.exe"))
        || !python.is_file() || !root.join("Roy.pyw").is_file() { return; }
    if let Err(e) = std::process::Command::new(python).current_dir(&root)
        .arg("-B").arg(root.join("Roy.pyw")).arg("--background")
        .creation_flags(0x08000000).spawn() {
        eprintln!("Не удалось запустить Роя {e}");
    }
}

#[tauri::command]
pub async fn sx_roy_brain(window: tauri::WebviewWindow, request: Value) -> Result<Value, String> {
    if window.label() != "main" {
        return Err("Рой доступен из главного окна.".into());
    }
    let action = request["action"].as_str().unwrap_or_default();
    let timeout = match action {
        "status" | "select" | "project_stream" | "progress" | "preview" | "pulse" | "project_lessons" | "project_advice" | "workshop_lesson" | "semantic" | "semantic_review" => 5,
        // Проверка квитанции заново читает и сверяет файлы сборки на диске.
        "workshop_review" => 30,
        "infer" => 125,
        _ => return Err("Неизвестная операция Роя.".into()),
    };
    let body = serde_json::to_vec(&request).map_err(|_| "Некорректный запрос к Рою.")?;
    if body.len() > LIMIT {
        return Err(LARGE.into());
    }
    let Some(ep) = endpoint()? else {
        return if action == "status" {
            Ok(json!({"offline": true}))
        } else {
            Err(OFFLINE.into())
        };
    };
    // Общий клиент локальных служб отключает прокси и перенаправления.
    let client = crate::local::client(timeout).map_err(|_| OFFLINE)?;
    let mut response = client
        .post(format!("http://127.0.0.1:{}/roy", ep.port))
        .bearer_auth(&ep.token)
        .header(reqwest::header::CONTENT_TYPE, "application/json")
        .body(body)
        .send()
        .await
        .map_err(|_| OFFLINE)?;
    let status = response.status().as_u16();
    if !matches!(status, 200 | 400 | 409 | 503) {
        return Err(INVALID.into());
    }
    let mut raw = Vec::new();
    while let Some(chunk) = response.chunk().await.map_err(|_| OFFLINE)? {
        if chunk.len() > LIMIT - raw.len() {
            return Err(LARGE.into());
        }
        raw.extend_from_slice(&chunk);
    }
    let result: Value = serde_json::from_slice(&raw).map_err(|_| INVALID)?;
    if !result.is_object() || result.to_string().contains(&ep.token) {
        return Err(INVALID.into());
    }
    if status == 200 {
        return Ok(result);
    }
    let error = result["error"]
        .as_str()
        .filter(|s| !s.trim().is_empty() && s.len() <= 1024 && !s.chars().any(char::is_control))
        .unwrap_or(INVALID);
    Err(error.into())
}
