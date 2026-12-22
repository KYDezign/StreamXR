
use serde::{Deserialize, Serialize};
use std::sync::Mutex;
use tauri::{Manager, WebviewUrl, WebviewWindow, WebviewWindowBuilder};

pub const WINDOW: &str = "work-observer";
pub const SOURCE_WINDOW: &str = "work-source";
pub const EVENT: &str = "streamxr-work-event";

#[derive(Clone, Default, Deserialize, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Scope {
    project_id: String,
    project: String,
    project_path: String,
    #[serde(default)]
    model: String,
    #[serde(default)]
    running_since: u64,
}

pub struct Observer {
    running_since: u64,
    scope: Mutex<Scope>,
    #[cfg(windows)]
    thumbnail: Mutex<Option<platform::Thumbnail>>,
}

impl Default for Observer {
    fn default() -> Self {
        let running_since = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_millis() as u64;
        Self {
            running_since,
            scope: Mutex::new(Scope::default()),
            #[cfg(windows)]
            thumbnail: Mutex::new(None),
        }
    }
}

impl Observer {
    pub fn clear(&self) {
        #[cfg(windows)]
        if let Ok(mut thumbnail) = self.thumbnail.lock() {
            *thumbnail = None;
        }
    }
}

#[tauri::command]
pub async fn work_observer_open(app: tauri::AppHandle, mut scope: Scope) -> Result<(), String> {
    use tauri::Emitter;

    let state = app.state::<Observer>();
    scope.running_since = state.running_since;
    *state.scope.lock().map_err(|error| error.to_string())? = scope.clone();
    if let Some(window) = app.get_webview_window(WINDOW) {
        window.emit("streamxr-work-scope", scope).map_err(|error| error.to_string())?;
        window.unminimize().map_err(|error| error.to_string())?;
        return window.set_focus().map_err(|error| error.to_string());
    }

    let shell = app.config().app.windows.iter().find(|config| config.label == "main")
        .ok_or("Отсутствует конфигурация главного окна")?;
    let mut builder = WebviewWindowBuilder::new(&app, WINDOW, WebviewUrl::App("index.html".into()))
        .title("Ход работы · StreamXR")
        .inner_size(1080., 690.)
        .min_inner_size(720., 470.)
        .decorations(shell.decorations);
    if let Some(color) = shell.background_color { builder = builder.background_color(color); }
    builder.build()
        .map(|_| ())
        .map_err(|error| error.to_string())
}

#[tauri::command]
pub fn work_observer_scope(state: tauri::State<Observer>) -> Result<Scope, String> {
    state.scope.lock().map(|stored| {
        let mut scope = stored.clone();
        scope.running_since = state.running_since;
        scope
    }).map_err(|error| error.to_string())
}

#[tauri::command]
pub async fn work_source_open(window: WebviewWindow, url: String) -> Result<(), String> {
    if !matches!(window.label(), WINDOW | "main") {
        return Err("Откройте окно хода работы.".into());
    }
    let page = reqwest::Url::parse(&url).map_err(|error| error.to_string())?;
    if !crate::study_runtime::permitted_url(&page) {
        return Err("Адрес не входит в список учебных сайтов.".into());
    }
    let app = window.app_handle();
    if let Some(source) = app.get_webview_window(SOURCE_WINDOW) {
        source.navigate(page).map_err(|error| error.to_string())?;
        source.unminimize().map_err(|error| error.to_string())?;
        return source.set_focus().map_err(|error| error.to_string());
    }
    WebviewWindowBuilder::new(app, SOURCE_WINDOW, WebviewUrl::External(page))
        .title("Учебный источник · StreamXR")
        .inner_size(1020., 730.)
        .on_navigation(crate::study_runtime::permitted_url)
        .build().map(|_| ()).map_err(|error| error.to_string())
}

#[derive(Serialize)]
pub struct EditorWindow {
    id: String,
    title: String,
    minimized: bool,
}

#[tauri::command]
pub fn work_editor_windows(window: WebviewWindow, connector: String) -> Result<Vec<EditorWindow>, String> {
    if !matches!(window.label(), WINDOW | "main") {
        return Err("Откройте ход работы.".into());
    }
    #[cfg(windows)]
    return platform::editors(&connector);
    #[cfg(not(windows))]
    {
        let _ = connector;
        Ok(Vec::new())
    }
}

#[tauri::command]
pub fn work_editor_preview(
    window: WebviewWindow,
    state: tauri::State<Observer>,
    connector: Option<String>,
    id: Option<String>,
    bounds: Option<[i32; 4]>,
    focus: Option<bool>,
) -> Result<(), String> {
    if !matches!(window.label(), WINDOW | "main") {
        return Err("Откройте ход работы.".into());
    }
    let Some((connector, id)) = connector.zip(id) else {
        state.clear();
        return Ok(());
    };

    #[cfg(windows)]
    return platform::preview(&window, &state, &connector, &id, bounds, focus == Some(true));
    #[cfg(not(windows))]
    {
        let _ = (connector, id, bounds, focus);
        Err("Живой просмотр окна доступен в Windows.".into())
    }
}

#[cfg(windows)]
mod platform {
    use super::{EditorWindow, Observer};
    use std::{ffi::c_void, path::Path};
    use tauri::WebviewWindow;
    use windows::{
        core::PWSTR,
        Win32::{
            Foundation::{CloseHandle, HWND, LPARAM, RECT},
            Graphics::Dwm::{
                DwmQueryThumbnailSourceSize, DwmRegisterThumbnail, DwmUnregisterThumbnail,
                DwmUpdateThumbnailProperties, DWM_THUMBNAIL_PROPERTIES, DWM_TNP_OPACITY,
                DWM_TNP_RECTDESTINATION, DWM_TNP_VISIBLE,
            },
            System::Threading::{OpenProcess, QueryFullProcessImageNameW, PROCESS_NAME_WIN32, PROCESS_QUERY_LIMITED_INFORMATION},
            UI::WindowsAndMessaging::{
                EnumWindows, GetWindowTextW, GetWindowThreadProcessId, IsIconic, IsWindowVisible,
                SetForegroundWindow, ShowWindow, SW_RESTORE,
            },
        },
    };

    pub struct Thumbnail {
        handle: isize,
        source: String,
    }

    impl Drop for Thumbnail {
        fn drop(&mut self) {
            let _ = unsafe { DwmUnregisterThumbnail(self.handle) };
        }
    }

    fn executables(connector: &str) -> &'static [&'static str] {
        match connector.to_ascii_lowercase().as_str() {
            "figma" | "figma_bridge" | "figma_mcp" => &["figma.exe"],
            "blender" | "blender_mcp" => &["blender.exe"],
            "unreal" | "unreal_engine" | "unreal_mcp" | "ue" | "ue5" => &["unrealeditor.exe"],
            "word" | "word_mcp" => &["winword.exe"],
            "powerpoint" | "powerpoint_mcp" => &["powerpnt.exe"],
            "excel" | "excel_mcp" => &["excel.exe"],
            _ => &[],
        }
    }

    fn executable(hwnd: HWND) -> Option<String> {
        let mut pid = 0;
        unsafe { GetWindowThreadProcessId(hwnd, Some(&mut pid)) };
        let process = unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid) }.ok()?;
        let mut buffer = vec![0u16; 32768];
        let mut size = buffer.len() as u32;
        let result = unsafe { QueryFullProcessImageNameW(process, PROCESS_NAME_WIN32, PWSTR(buffer.as_mut_ptr()), &mut size) };
        let _ = unsafe { CloseHandle(process) };
        result.ok()?;
        let path = String::from_utf16_lossy(&buffer[..size as usize]);
        Path::new(&path).file_name()?.to_str().map(str::to_ascii_lowercase)
    }

    pub fn editors(connector: &str) -> Result<Vec<EditorWindow>, String> {
        let allowed = executables(connector);
        let mut result = Vec::new();
        if allowed.is_empty() {
            return Ok(result);
        }
        let mut data = (allowed, &mut result);

        unsafe extern "system" fn collect(hwnd: HWND, param: LPARAM) -> windows::core::BOOL {
            let (allowed, result) = unsafe { &mut *(param.0 as *mut (&[&str], &mut Vec<EditorWindow>)) };
            if unsafe { IsWindowVisible(hwnd).as_bool() } {
                let mut title = [0u16; 512];
                let length = unsafe { GetWindowTextW(hwnd, &mut title) };
                if length > 0 && executable(hwnd).is_some_and(|name| allowed.contains(&name.as_str())) {
                    result.push(EditorWindow {
                        id: format!("{:x}", hwnd.0 as usize),
                        title: String::from_utf16_lossy(&title[..length as usize]),
                        minimized: unsafe { IsIconic(hwnd).as_bool() },
                    });
                }
            }
            true.into()
        }

        unsafe { EnumWindows(Some(collect), LPARAM(&mut data as *mut _ as isize)) }
            .map_err(|error| error.to_string())?;
        Ok(result)
    }

    pub fn preview(
        window: &WebviewWindow,
        state: &Observer,
        connector: &str,
        id: &str,
        bounds: Option<[i32; 4]>,
        focus: bool,
    ) -> Result<(), String> {
        let source = editors(connector)?.into_iter().find(|row| row.id == id)
            .ok_or("Окно редактора закрыто или сменилось.")?;
        let value = usize::from_str_radix(&source.id, 16).map_err(|error| error.to_string())?;
        let hwnd = HWND(value as *mut c_void);
        if focus {
            if source.minimized {
                let _ = unsafe { ShowWindow(hwnd, SW_RESTORE) };
            }
            return unsafe { SetForegroundWindow(hwnd) }.as_bool().then_some(())
                .ok_or_else(|| "Выберите окно редактора на панели задач Windows.".into());
        }

        let [left, top, right, bottom] = bounds.ok_or("Область просмотра недоступна.")?;
        let size = window.inner_size().map_err(|error| error.to_string())?;
        if left < 0 || top < 0 || right <= left || bottom <= top
            || right as u32 > size.width || bottom as u32 > size.height
        {
            return Err("Область просмотра находится за пределами окна.".into());
        }
        let mut preview = state.thumbnail.lock().map_err(|error| error.to_string())?;
        if source.minimized {
            *preview = None;
            return Err("Окно редактора свёрнуто. Откройте его для живого просмотра.".into());
        }
        if preview.as_ref().is_none_or(|current| current.source != id) {
            *preview = None;
            let destination = window.hwnd().map_err(|error| error.to_string())?;
            let handle = unsafe { DwmRegisterThumbnail(HWND(destination.0), hwnd) }
                .map_err(|error| error.to_string())?;
            *preview = Some(Thumbnail { handle, source: id.to_owned() });
        }
        let handle = preview.as_ref().ok_or("Изображение редактора недоступно.")?.handle;
        let dimensions = unsafe { DwmQueryThumbnailSourceSize(handle) }.map_err(|error| error.to_string())?;
        if dimensions.cx <= 0 || dimensions.cy <= 0 {
            *preview = None;
            return Err("Изображение редактора недоступно.".into());
        }
        let scale = (f64::from(right - left) / f64::from(dimensions.cx))
            .min(f64::from(bottom - top) / f64::from(dimensions.cy));
        let width = (f64::from(dimensions.cx) * scale).round() as i32;
        let height = (f64::from(dimensions.cy) * scale).round() as i32;
        let x = left + (right - left - width) / 2;
        let y = top + (bottom - top - height) / 2;
        let props = DWM_THUMBNAIL_PROPERTIES {
            dwFlags: DWM_TNP_RECTDESTINATION | DWM_TNP_VISIBLE | DWM_TNP_OPACITY,
            rcDestination: RECT { left: x, top: y, right: x + width, bottom: y + height },
            opacity: 255,
            fVisible: true.into(),
            ..Default::default()
        };
        let update = unsafe { DwmUpdateThumbnailProperties(handle, &props) };
        if let Err(error) = update {
            *preview = None;
            return Err(error.to_string());
        }
        Ok(())
    }
}
