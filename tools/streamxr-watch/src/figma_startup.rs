#![cfg_attr(windows, windows_subsystem = "windows")]

/// A user closing Stream while the same Figma session stays open must be respected.
#[derive(Default)]
struct FigmaSession { seen: bool }

impl FigmaSession {
    fn opened(&mut self, visible: bool) -> bool {
        let opened = visible && !self.seen;
        self.seen = visible;
        opened
    }
}

#[cfg(windows)]
mod desktop {
    use super::FigmaSession;
    use std::ffi::{OsStr, OsString};
    use std::os::windows::ffi::{OsStrExt, OsStringExt};
    use std::path::{Path, PathBuf};
    use std::ptr::null;
    use windows_sys::Win32::Foundation::*;
    use windows_sys::Win32::System::Diagnostics::ToolHelp::*;
    use windows_sys::Win32::System::Threading::*;
    use windows_sys::Win32::UI::WindowsAndMessaging::*;

    const INSTANCE: &str = r"Local\StreamXR.FigmaStartup.Instance";
    const STOP: &str = r"Local\StreamXR.FigmaStartup.Stop";
    const SYNC: u32 = 0x00100000;

    struct Handle(HANDLE);
    impl Drop for Handle {
        fn drop(&mut self) { unsafe { CloseHandle(self.0); } }
    }
    fn handle(raw: HANDLE) -> Option<Handle> {
        (!raw.is_null() && raw != INVALID_HANDLE_VALUE).then(|| Handle(raw))
    }
    fn wide(text: &str) -> Vec<u16> {
        OsStr::new(text).encode_wide().chain(Some(0)).collect()
    }
    fn image(pid: u32) -> Option<PathBuf> {
        let proc = handle(unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, 0, pid) })?;
        let mut buf = vec![0u16; 32768];
        let mut len = buf.len() as u32;
        (unsafe { QueryFullProcessImageNameW(proc.0, 0, buf.as_mut_ptr(), &mut len) } != 0)
            .then(|| PathBuf::from(OsString::from_wide(&buf[..len as usize])))
    }
    fn official_figma(path: &Path) -> bool {
        if !path.file_name().is_some_and(|name| name.eq_ignore_ascii_case("figma.exe")) { return false; }
        ["LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"].into_iter()
            .filter_map(std::env::var_os).map(PathBuf::from)
            .any(|base| path.starts_with(base.join("Figma")) || path.starts_with(base.join("Programs/Figma")))
    }
    struct Apps { figma_pids: Vec<u32>, stream: bool, figma_visible: bool }
    unsafe extern "system" fn find_figma(hwnd: HWND, data: LPARAM) -> i32 {
        let apps = &mut *(data as *mut Apps);
        if IsWindowVisible(hwnd) != 0 {
            let mut pid = 0;
            GetWindowThreadProcessId(hwnd, &mut pid);
            if apps.figma_pids.contains(&pid) && image(pid).as_deref().is_some_and(official_figma) {
                apps.figma_visible = true;
                return 0;
            }
        }
        1
    }
    fn apps(stream: &Path) -> Option<Apps> {
        let snap = handle(unsafe { CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0) })?;
        let mut apps = Apps { figma_pids: Vec::new(), stream: false, figma_visible: false };
        let mut entry: PROCESSENTRY32W = unsafe { std::mem::zeroed() };
        entry.dwSize = std::mem::size_of_val(&entry) as u32;
        let mut ok = unsafe { Process32FirstW(snap.0, &mut entry) };
        while ok != 0 {
            let len = entry.szExeFile.iter().position(|c| *c == 0).unwrap_or(entry.szExeFile.len());
            let name = &entry.szExeFile[..len];
            if matches_name(name, b"figma.exe") {
                apps.figma_pids.push(entry.th32ProcessID);
            } else if matches_name(name, b"streamxr.exe") && image(entry.th32ProcessID).as_deref() == Some(stream) {
                apps.stream = true;
            }
            ok = unsafe { Process32NextW(snap.0, &mut entry) };
        }
        if !apps.figma_pids.is_empty() {
            unsafe { EnumWindows(Some(find_figma), &mut apps as *mut Apps as LPARAM); }
        }
        Some(apps)
    }
    fn matches_name(observed: &[u16], name: &[u8]) -> bool {
        observed.len() == name.len() && observed.iter().zip(name)
            .all(|(&u, &b)| u <= 127 && (u as u8).eq_ignore_ascii_case(&b))
    }
    fn mutex() -> Option<Handle> {
        handle(unsafe { OpenMutexW(SYNC, 0, wide(INSTANCE).as_ptr()) })
    }
    fn stop() -> i32 {
        let Some(instance) = mutex() else { return 0 };
        // The event is created before the mutex is published.
        let Some(event) = handle(unsafe { OpenEventW(EVENT_MODIFY_STATE, 0, wide(STOP).as_ptr()) }) else { return 1 };
        if unsafe { SetEvent(event.0) } == 0 { return 1; }
        match unsafe { WaitForSingleObject(instance.0, 6000) } {
            WAIT_OBJECT_0 | WAIT_ABANDONED => 0, _ => 1,
        }
    }
    pub fn run() -> i32 {
        let arg = std::env::args().nth(1);
        if arg.as_deref() == Some("--stop") { return stop(); }
        if arg.as_deref() == Some("--status") { return i32::from(mutex().is_none()); }
        let Some(local) = std::env::var_os("LOCALAPPDATA") else { return 2 };
        let base = PathBuf::from(local).join("Programs/StreamXR");
        let stream = base.join("streamxr.exe");
        if arg.as_deref() == Some("--probe") {
            let Some(state) = apps(&stream) else { return 2 };
            println!("{}", serde_json::json!({"figmaVisible":state.figma_visible, "streamRunning":state.stream,
                "wouldLaunch":state.figma_visible && !state.stream}));
            return 0;
        }
        if arg.is_some() && arg.as_deref() != Some("--after-install") { return 2; }
        let source = base.join("resources/bridge/streamxr-figma-startup.exe");
        if !stream.is_file() || source.canonicalize().ok() != std::env::current_exe().and_then(std::fs::canonicalize).ok() {
            return 2;
        }
        let Some(event) = handle(unsafe { CreateEventW(null(), 1, 0, wide(STOP).as_ptr()) }) else { return 2 };
        let raw = unsafe { CreateMutexW(null(), 1, wide(INSTANCE).as_ptr()) };
        let existed = unsafe { GetLastError() } == ERROR_ALREADY_EXISTS;
        let Some(instance) = handle(raw) else { return 2 };
        if existed { return 0; }
        // Give an installer that requested /R the first opportunity to open the application.
        if arg.as_deref() == Some("--after-install") && unsafe { WaitForSingleObject(event.0, 6000) } != WAIT_TIMEOUT {
            unsafe { ReleaseMutex(instance.0); }
            return 0;
        }
        let mut session = FigmaSession::default();
        loop {
            if let Some(state) = apps(&stream) {
                if session.opened(state.figma_visible) && !state.stream {
                    let _ = std::process::Command::new(&stream).arg("--started-for-figma").spawn();
                }
            }
            if unsafe { WaitForSingleObject(event.0, 3000) } != WAIT_TIMEOUT { break; }
        }
        unsafe { ReleaseMutex(instance.0); }
        0
    }
}

fn main() {
    #[cfg(windows)]
    std::process::exit(desktop::run());
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn opens_once_for_existing_figma_and_respects_manual_close() {
        let mut session = FigmaSession::default();
        assert!(session.opened(true));           // Already open when Windows starts the observer.
        assert!(!session.opened(true));          // User closes Stream, keeps Figma open.
        assert!(!session.opened(false));
        assert!(session.opened(true));           // A new Figma session rearms the watcher.
    }
}
