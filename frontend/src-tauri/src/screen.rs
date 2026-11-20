// Коннектор «Экран»: скриншоты окон. Шаг 1 — только «глаза», без управления мышью.
use base64::{engine::general_purpose::STANDARD as B64, Engine};
use screenshots::Screen;
use serde::{Deserialize, Serialize};
use std::sync::Mutex;
use tauri::AppHandle;

#[derive(Serialize, Deserialize, Clone)]
pub struct WindowInfo {
    pub id: u32,
    pub title: String,
    pub x: i32,
    pub y: i32,
    pub width: u32,
    pub height: u32,
    pub own: bool,
}

#[derive(Serialize)]
pub struct Capture {
    pub id: u32,
    pub title: String,
    pub width: u32,
    pub height: u32,
    pub png_base64: String,
    pub bytes: usize,
    pub note: String,
}

#[derive(Default)]
pub struct ScreenState(Mutex<Vec<WindowInfo>>);

fn collect_windows() -> Vec<WindowInfo> {
    let mut out = Vec::new();
    let screens = match Screen::all() {
        Ok(s) => s,
        Err(_) => return out,
    };
    for (i, s) in screens.iter().enumerate() {
        let d = s.display_info;
        out.push(WindowInfo {
            id: (i as u32) + 1,
            title: format!("Экран {} ({}x{})", i + 1, d.width, d.height),
            x: d.x,
            y: d.y,
            width: d.width,
            height: d.height,
            own: false,
        });
    }
    out
}

#[tauri::command]
pub async fn screen_list(state: tauri::State<'_, ScreenState>) -> Result<Vec<WindowInfo>, String> {
    let wins = collect_windows();
    *state.0.lock().map_err(|e| e.to_string())? = wins.clone();
    Ok(wins)
}

#[tauri::command]
pub async fn screen_capture(
    _app: AppHandle,
    state: tauri::State<'_, ScreenState>,
    id: u32,
) -> Result<Capture, String> {
    let wins = state.0.lock().map_err(|e| e.to_string())?.clone();
    let w = wins.iter().find(|w| w.id == id).ok_or("Окно не найдено. Обновите список.")?;
    let screens = Screen::all().map_err(|e| format!("Не удалось получить экраны: {e}"))?;
    let idx = (id as usize).saturating_sub(1);
    let s = screens.get(idx).ok_or("Экран не найден.")?;
    let img = s.capture().map_err(|e| format!("Не удалось сделать снимок: {e}"))?;
    let bytes = img.to_vec();
    let width = img.width() as u32;
    let height = img.height() as u32;
    let rgba = image::RgbaImage::from_raw(width, height, bytes)
        .ok_or_else(|| "Не удалось создать изображение".to_string())?;
    let mut buf: Vec<u8> = Vec::new();
    let mut cursor = std::io::Cursor::new(&mut buf);
    image::DynamicImage::ImageRgba8(rgba)
        .write_to(&mut cursor, image::ImageOutputFormat::Png)
        .map_err(|e| format!("Не удалось закодировать PNG: {e}"))?;
    let b64 = B64.encode(&buf);
    let note = format!(
        "Снимок экрана {} ({}x{}). Координаты внутри снимка: 0..1000 по обеим осям. Для реальных пикселей умножайте на {} и {}.",
        w.title, w.width, w.height, w.width, w.height
    );
    Ok(Capture {
        id: w.id,
        title: w.title.clone(),
        width: w.width,
        height: w.height,
        png_base64: b64,
        bytes: buf.len(),
        note,
    })
}

#[tauri::command]
pub async fn screen_selfcheck(_app: AppHandle) -> Result<Capture, String> {
    let screens = Screen::all().map_err(|e| format!("Не удалось получить экраны: {e}"))?;
    let s = screens.first().ok_or("Экран не найден.")?;
    let img = s.capture().map_err(|e| format!("Не удалось сделать снимок: {e}"))?;
    let bytes = img.to_vec();
    let width = img.width() as u32;
    let height = img.height() as u32;
    let rgba = image::RgbaImage::from_raw(width, height, bytes)
        .ok_or_else(|| "Не удалось создать изображение".to_string())?;
    let mut buf: Vec<u8> = Vec::new();
    let mut cursor = std::io::Cursor::new(&mut buf);
    image::DynamicImage::ImageRgba8(rgba)
        .write_to(&mut cursor, image::ImageOutputFormat::Png)
        .map_err(|e| format!("Не удалось закодировать PNG: {e}"))?;
    let b64 = B64.encode(&buf);
    let d = s.display_info;
    Ok(Capture {
        id: 0,
        title: "StreamXR selfcheck (главный экран)".into(),
        width: d.width,
        height: d.height,
        png_base64: b64,
        bytes: buf.len(),
        note: "Снимок главного экрана для самодиагностики. Передайте в модель с видением (qwen-vl:8b) для проверки, что на экране ожидаемый вид.".into(),
    })
}
