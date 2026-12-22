use serde_json::{json, Value};

#[cfg(windows)]
mod user {
    use sha2::{Digest, Sha256};
    use std::io::ErrorKind;
    use std::os::windows::process::CommandExt;
    use std::path::PathBuf;
    use std::process::Command;
    use winreg::{enums::{HKEY_CURRENT_USER, KEY_READ, KEY_WRITE}, RegKey};

    const RUN: &str = r"Software\Microsoft\Windows\CurrentVersion\Run";
    const PREF: &str = r"Software\StreamXR\FigmaBridge";
    const NAME: &str = "StreamXR Figma Bridge";
    const NO_WINDOW: u32 = 0x08000000;

    pub(super) fn preference() -> Result<bool, String> {
        let root = RegKey::predef(HKEY_CURRENT_USER);
        match root.open_subkey(PREF).and_then(|key| key.get_value::<u32, _>("Enabled")) {
            Ok(value) => Ok(value != 0),
            Err(error) if error.kind() == ErrorKind::NotFound => Ok(true),
            Err(error) => Err(error.to_string()),
        }
    }

    fn helper() -> Result<PathBuf, String> {
        let path = std::env::current_exe().map_err(|e| e.to_string())?
            .with_file_name("resources").join("bridge").join("streamxr-figma-startup.exe");
        let bytes = std::fs::read(&path).map_err(|e| e.to_string())?;
        if format!("{:x}", Sha256::digest(bytes)) != env!("STREAMXR_FIGMA_STARTUP_SHA256") {
            return Err("Проверка файла службы автозапуска не пройдена".into());
        }
        Ok(path)
    }

    pub(super) fn running() -> bool {
        use windows::{core::w, Win32::{Foundation::CloseHandle, System::Threading::{OpenMutexW, SYNCHRONIZATION_SYNCHRONIZE}}};
        let Ok(handle) = (unsafe { OpenMutexW(SYNCHRONIZATION_SYNCHRONIZE, false, w!("Local\\StreamXR.FigmaStartup.Instance")) }) else { return false };
        let _ = unsafe { CloseHandle(handle) };
        true
    }

    pub(super) fn configure(enabled: bool, store_preference: bool) -> Result<(), String> {
        let root = RegKey::predef(HKEY_CURRENT_USER);
        let path = helper()?;
        let command = format!("\"{}\"", path.display());
        let (run, _) = root.create_subkey_with_flags(RUN, KEY_READ | KEY_WRITE).map_err(|e| e.to_string())?;
        let existing = match run.get_value::<String, _>(NAME) {
            Ok(value) => Some(value),
            Err(error) if error.kind() == ErrorKind::NotFound => None,
            Err(error) => return Err(error.to_string()),
        };
        if existing.as_ref().is_some_and(|value| value != &command) {
            return Err("Путь в записи автозагрузки отличается от текущей установки".into());
        }
        if enabled {
            if existing.is_none() { run.set_value(NAME, &command).map_err(|e| e.to_string())?; }
            if !running() {
                Command::new(path).creation_flags(NO_WINDOW).spawn().map_err(|e| e.to_string())?;
            }
        } else {
            if existing.is_some() { run.delete_value(NAME).map_err(|e| e.to_string())?; }
            let outcome = Command::new(path).arg("--stop").creation_flags(NO_WINDOW)
                .status().map_err(|e| e.to_string())?;
            if !outcome.success() { return Err("Наблюдатель пока не завершил работу".into()); }
        }
        if store_preference {
            root.create_subkey(PREF).and_then(|(key, _)| key.set_value("Enabled", &u32::from(enabled)))
                .map_err(|e| e.to_string())?;
        }
        Ok(())
    }
}

/// A simultaneous shortcut, installer /R, and Figma startup all target the same installed profile.
#[cfg(windows)]
pub(crate) fn primary(focus: bool) -> Result<Option<std::os::windows::io::OwnedHandle>, String> {
    use std::os::windows::io::{FromRawHandle, OwnedHandle};
    use windows::{core::{w, BOOL, PWSTR}, Win32::{
        Foundation::{CloseHandle, GetLastError, ERROR_ALREADY_EXISTS, HWND, LPARAM},
        System::Threading::{CreateMutexW, OpenProcess, QueryFullProcessImageNameW, PROCESS_NAME_WIN32, PROCESS_QUERY_LIMITED_INFORMATION},
        UI::WindowsAndMessaging::{EnumWindows, GetWindowThreadProcessId, IsIconic, IsWindowVisible, SetForegroundWindow, ShowWindow, SW_RESTORE},
    }};
    let handle = unsafe { CreateMutexW(None, false, w!("Local\\StreamXR.Installed.PrimaryWindow")) }.map_err(|e| e.to_string())?;
    let existing = unsafe { GetLastError() } == ERROR_ALREADY_EXISTS;
    let guard = unsafe { OwnedHandle::from_raw_handle(handle.0) };
    if !existing { return Ok(Some(guard)); }

    unsafe extern "system" fn restore(hwnd: HWND, param: LPARAM) -> BOOL {
        if !unsafe { IsWindowVisible(hwnd) }.as_bool() { return true.into(); }
        let mut pid = 0;
        unsafe { GetWindowThreadProcessId(hwnd, Some(&mut pid)); }
        let Ok(handle) = (unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid) }) else { return true.into() };
        let mut path = vec![0; 32768];
        let mut len = path.len() as u32;
        let result = unsafe { QueryFullProcessImageNameW(handle, PROCESS_NAME_WIN32, PWSTR(path.as_mut_ptr()), &mut len) };
        let _ = unsafe { CloseHandle(handle) };
        let expected = unsafe { &*(param.0 as *const std::path::PathBuf) };
        if result.is_ok() && std::path::Path::new(&String::from_utf16_lossy(&path[..len as usize])) == expected.as_path() {
            if unsafe { IsIconic(hwnd) }.as_bool() { let _ = unsafe { ShowWindow(hwnd, SW_RESTORE) }; }
            let _ = unsafe { SetForegroundWindow(hwnd) };
            return false.into();
        }
        true.into()
    }
    if focus {
        if let Ok(path) = std::env::current_exe() {
            let _ = unsafe { EnumWindows(Some(restore), LPARAM(&path as *const _ as isize)) };
        }
    }
    Ok(None)
}

pub(crate) fn enabled() -> bool {
    #[cfg(windows)]
    { crate::current_user_install() && user::preference().unwrap_or(false) }
    #[cfg(not(windows))]
    { false }
}

pub(crate) fn resume() -> Result<(), String> {
    #[cfg(windows)]
    if crate::current_user_install() && user::preference()? { user::configure(true, false)?; }
    Ok(())
}

#[tauri::command]
pub(crate) fn figma_autostart_status() -> Value {
    let available = crate::current_user_install();
    #[cfg(windows)]
    let running = available && user::running();
    #[cfg(not(windows))]
    let running = false;
    json!({"available": available, "enabled": enabled(), "running": running})
}

#[tauri::command]
pub(crate) fn figma_autostart_set(enabled: bool) -> Result<Value, String> {
    if !crate::current_user_install() { return Err("Автозапуск доступен в установленном пользовательском СТРИМе".into()); }
    #[cfg(windows)]
    user::configure(enabled, true)?;
    Ok(figma_autostart_status())
}
