// ollama_tools.rs — загрузка моделей Ollama с прогрессом и безопасный просмотр файлов для окна «Просмотр».
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use tauri::{Emitter, Manager};

fn ollama_exe() -> String {
    if let Ok(p) = std::env::var("LOCALAPPDATA") {
        let c = Path::new(&p).join("Programs").join("Ollama").join("ollama.exe");
        if c.exists() { return c.to_string_lossy().to_string(); }
    }
    "ollama".to_string()
}

fn pump<R: Read + Send + 'static>(app: tauri::AppHandle, model: String, mut r: R) -> std::thread::JoinHandle<()> {
    std::thread::spawn(move || {
        let mut buf = [0u8; 2048];
        let mut acc: Vec<u8> = Vec::new();
        loop {
            match r.read(&mut buf) {
                Ok(0) | Err(_) => break,
                Ok(n) => {
                    for &b in &buf[..n] {
                        if b == b'\r' || b == b'\n' {
                            if !acc.is_empty() {
                                let line = String::from_utf8_lossy(&acc).to_string();
                                let _ = app.emit("ollama_pull", serde_json::json!({"model": model, "line": line}));
                                acc.clear();
                            }
                        } else {
                            acc.push(b);
                        }
                    }
                }
            }
        }
    })
}

#[tauri::command]
pub async fn xr_ollama_pull(app: tauri::AppHandle, model: String) -> Result<String, String> {
    let ok_name = !model.is_empty() && model.len() < 120 && model.chars().all(|c| c.is_ascii_alphanumeric() || ":._-/".contains(c));
    if !ok_name { return Err("Недопустимое имя модели".to_string()); }
    let app2 = app.clone();
    let m = model.clone();
    let res = tauri::async_runtime::spawn_blocking(move || -> Result<String, String> {
        let mut cmd = Command::new(ollama_exe());
        cmd.arg("pull").arg(&m).stdout(Stdio::piped()).stderr(Stdio::piped());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }
        let mut child = cmd.spawn().map_err(|e| format!("Не удалось запустить ollama: {}", e))?;
        let mut hs = Vec::new();
        if let Some(o) = child.stdout.take() { hs.push(pump(app2.clone(), m.clone(), o)); }
        if let Some(e) = child.stderr.take() { hs.push(pump(app2.clone(), m.clone(), e)); }
        let st = child.wait().map_err(|e| e.to_string())?;
        for h in hs { let _ = h.join(); }
        let ok = st.success();
        let _ = app2.emit("ollama_pull", serde_json::json!({"model": m, "done": true, "ok": ok}));
        if ok { Ok(format!("{} загружена", m)) } else { Err(format!("ollama pull {} завершился с ошибкой", m)) }
    })
    .await
    .map_err(|e| e.to_string())?;
    res
}

fn b64enc(d: &[u8]) -> String {
    const T: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut o = String::with_capacity(d.len() * 4 / 3 + 4);
    for c in d.chunks(3) {
        let n = ((c[0] as u32) << 16) | ((*c.get(1).unwrap_or(&0) as u32) << 8) | (*c.get(2).unwrap_or(&0) as u32);
        o.push(T[((n >> 18) & 63) as usize] as char);
        o.push(T[((n >> 12) & 63) as usize] as char);
        o.push(if c.len() > 1 { T[((n >> 6) & 63) as usize] as char } else { '=' });
        o.push(if c.len() > 2 { T[(n & 63) as usize] as char } else { '=' });
    }
    o
}

fn runtime_folder(app: &tauri::AppHandle, name: &str) -> Result<PathBuf, String> {
    let base = match crate::data_dir_override() {
        Some(path) => path,
        None => app.path().app_data_dir().map_err(|error| error.to_string())?,
    };
    let path = base.join(name);
    std::fs::create_dir_all(&path).map_err(|error| error.to_string())?;
    Ok(path)
}

fn roots(app: &tauri::AppHandle) -> Vec<PathBuf> {
    [runtime_folder(app, "view"), runtime_folder(app, "stream-core")]
        .into_iter().filter_map(Result::ok).filter_map(|path| path.canonicalize().ok()).collect()
}

#[tauri::command]
pub fn xr_view_read(app: tauri::AppHandle, path: String, project_root: Option<String>) -> Result<serde_json::Value, String> {
    let p = Path::new(&path).canonicalize().map_err(|e| e.to_string())?;
    let project_png = project_root.as_deref().and_then(|r| crate::files::project_png_dir(&app, r, false).ok());
    if !(p.extension().is_some_and(|ext| ext == "png") && project_png.as_deref().is_some_and(|dir| p.parent() == Some(dir))) && !roots(&app).iter().any(|r| p.starts_with(r)) {
        return Err("Путь вне папок просмотра (concepts, view, данные приложения).".to_string());
    }
    let meta = std::fs::metadata(&p).map_err(|e| e.to_string())?;
    if !meta.is_file() || meta.len() > 40_000_000 { return Err("Не файл или больше 40 МБ".to_string()); }
    let bytes = std::fs::read(&p).map_err(|e| e.to_string())?;
    let ext = p.extension().and_then(|e| e.to_str()).unwrap_or("").to_lowercase();
    let mime = match ext.as_str() {
        "png" => "image/png", "jpg" | "jpeg" => "image/jpeg", "webp" => "image/webp",
        "html" | "htm" => "text/html", "glb" => "model/gltf-binary", "svg" => "image/svg+xml",
        _ => "application/octet-stream",
    };
    Ok(serde_json::json!({"mime": mime, "b64": b64enc(&bytes)}))
}

#[tauri::command]
pub fn xr_concepts_list(app: tauri::AppHandle) -> Result<Vec<String>, String> {
    let concepts = runtime_folder(&app, "stream-core")?.join("knowledge").join("concepts");
    std::fs::create_dir_all(&concepts).map_err(|error| error.to_string())?;
    let mut v: Vec<String> = Vec::new();
    for e in std::fs::read_dir(&concepts).map_err(|e| e.to_string())? {
        if let Ok(e) = e {
            let n = e.file_name().to_string_lossy().to_string();
            if n.to_lowercase().ends_with(".html") { v.push(n); }
        }
    }
    v.sort();
    Ok(v)
}

#[tauri::command]
pub fn xr_view_latest(app: tauri::AppHandle, project_root: Option<String>) -> Result<Option<String>, String> {
    let view = if let Some(root) = project_root.as_deref() {
        let dir = crate::files::project_png_dir(&app, root, true)?;
        dir
    } else { runtime_folder(&app, "view")? };
    let mut best: Option<(std::time::SystemTime, String)> = None;
    for e in std::fs::read_dir(&view).map_err(|e| e.to_string())? {
        if let Ok(e) = e {
            let n = e.file_name().to_string_lossy().to_string();
            let l = n.to_lowercase();
            if !(l.ends_with(".png") || l.ends_with(".jpg") || l.ends_with(".jpeg") || l.ends_with(".webp")) { continue; }
            if let Ok(t) = e.metadata().and_then(|m| m.modified()) {
                let full = e.path().to_string_lossy().to_string();
                if best.as_ref().map(|b| t > b.0).unwrap_or(true) { best = Some((t, full)); }
            }
        }
    }
    Ok(best.map(|b| b.1))
}
