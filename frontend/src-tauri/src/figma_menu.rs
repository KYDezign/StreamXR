use std::path::PathBuf;
use std::sync::Mutex;
use std::thread::sleep;
use std::time::{Duration, Instant};
use windows::core::{BSTR, PWSTR};
use windows::Win32::Foundation::{CloseHandle, HWND, POINT};
use windows::Win32::System::Com::{CoCreateInstance, CoInitializeEx, CoUninitialize, CLSCTX_INPROC_SERVER, COINIT_MULTITHREADED};
use windows::Win32::System::Threading::{OpenProcess, QueryFullProcessImageNameW, PROCESS_NAME_WIN32, PROCESS_QUERY_LIMITED_INFORMATION};
use windows::Win32::System::Variant::VARIANT;
use windows::Win32::UI::Accessibility::{
    CUIAutomation, IUIAutomation, IUIAutomationElement, IUIAutomationExpandCollapsePattern,
    IUIAutomationInvokePattern, PropertyConditionFlags_IgnoreCase, TreeScope_Children, TreeScope_Descendants,
    UIA_EditControlTypeId, UIA_ExpandCollapsePatternId, UIA_InvokePatternId, UIA_NamePropertyId,
};
use windows::Win32::UI::Input::KeyboardAndMouse::{
    mouse_event, SendInput, INPUT, INPUT_0, INPUT_KEYBOARD, KEYBDINPUT, KEYBD_EVENT_FLAGS,
    KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP,
    VIRTUAL_KEY, VK_CONTROL, VK_K,
};
use windows::Win32::UI::WindowsAndMessaging::{GetForegroundWindow, GetWindowThreadProcessId, SetCursorPos, SetForegroundWindow, WindowFromPoint};

struct ComApartment;

impl Drop for ComApartment {
    fn drop(&mut self) { unsafe { CoUninitialize(); } }
}

fn process_id(hwnd: HWND) -> u32 {
    let mut pid = 0;
    unsafe { GetWindowThreadProcessId(hwnd, Some(&mut pid)); }
    pid
}

fn is_figma(pid: u32) -> bool {
    let Ok(handle) = (unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid) }) else { return false; };
    let mut image = vec![0u16; 32768];
    let mut len = image.len() as u32;
    let result = unsafe { QueryFullProcessImageNameW(handle, PROCESS_NAME_WIN32, PWSTR(image.as_mut_ptr()), &mut len) };
    let _ = unsafe { CloseHandle(handle) };
    if result.is_err() { return false; }
    let image = PathBuf::from(String::from_utf16_lossy(&image[..len as usize]));
    if !image.file_name().is_some_and(|name| name.to_string_lossy().eq_ignore_ascii_case("figma.exe")) {
        return false;
    }
    ["LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"].into_iter().any(|variable| {
        std::env::var_os(variable).is_some_and(|value| {
            let base = PathBuf::from(value);
            image.starts_with(base.join("Figma"))
                || (variable == "LOCALAPPDATA" && image.starts_with(base.join("Programs").join("Figma")))
        })
    })
}

fn figma_window(automation: &IUIAutomation, expected_file: &str) -> Result<Option<HWND>, String> {
    unsafe {
        let root = automation.GetRootElement().map_err(|error| error.to_string())?;
        let children = root.FindAll(TreeScope_Children, &automation.CreateTrueCondition().map_err(|error| error.to_string())?)
            .map_err(|error| error.to_string())?;
        let mut matches = Vec::new();
        for index in 0..children.Length().map_err(|error| error.to_string())? {
            let Ok(window) = children.GetElement(index) else { continue; };
            if window.CurrentIsOffscreen().is_ok_and(|offscreen| offscreen.as_bool()) { continue; }
            let Ok(hwnd) = window.CurrentNativeWindowHandle() else { continue; };
            let Ok(title) = window.CurrentName() else { continue; };
            let title = title.to_string().to_lowercase();
            let file = title.strip_suffix(" - figma").unwrap_or(&title).trim();
            if hwnd.0.is_null() || !title.ends_with("figma")
                || (!expected_file.is_empty() && file != expected_file) || !is_figma(process_id(hwnd)) {
                continue;
            }
            matches.push(hwnd);
        }
        if matches.len() > 1 {
            return Err("Открыто несколько подходящих окон Figma. Нужен один целевой документ.".into());
        }
        Ok(matches.pop())
    }
}

fn find_named(automation: &IUIAutomation, hwnd: HWND, names: &[&str]) -> Result<Option<IUIAutomationElement>, String> {
    unsafe {
        let window = automation.ElementFromHandle(hwnd).map_err(|error| error.to_string())?;
        let mut found = None;
        for name in names {
            let condition = automation.CreatePropertyConditionEx(
                UIA_NamePropertyId, &VARIANT::from(BSTR::from(*name)), PropertyConditionFlags_IgnoreCase,
            )
                .map_err(|error| error.to_string())?;
            let matches = window.FindAll(TreeScope_Descendants, &condition).map_err(|error| error.to_string())?;
            for index in 0..matches.Length().map_err(|error| error.to_string())? {
                let Ok(element) = matches.GetElement(index) else { continue; };
                if !element.CurrentIsEnabled().is_ok_and(|enabled| enabled.as_bool())
                    || !element.CurrentIsOffscreen().is_ok_and(|offscreen| !offscreen.as_bool()) {
                    continue;
                }
                if found.is_some() {
                    return Err(format!("В меню Figma найдено несколько пунктов «{}».", names[0]));
                }
                found = Some(element);
            }
        }
        Ok(found)
    }
}

fn activate(element: &IUIAutomationElement, hwnd: HWND, submenu: bool) -> Result<(), String> {
    unsafe {
        let mut point = POINT::default();
        let has_point = element.GetClickablePoint(&mut point).is_ok_and(|available| available.as_bool());
        if has_point && GetForegroundWindow() == hwnd && process_id(WindowFromPoint(point)) == process_id(hwnd) {
            SetCursorPos(point.x, point.y).map_err(|error| error.to_string())?;
            if GetForegroundWindow() != hwnd || process_id(WindowFromPoint(point)) != process_id(hwnd) {
                return Err("Фокус окна Figma изменился во время запуска плагина.".into());
            }
            mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0);
            mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0);
            return Ok(());
        }
        if submenu {
            if let Ok(expand) = element.GetCurrentPatternAs::<IUIAutomationExpandCollapsePattern>(UIA_ExpandCollapsePatternId) {
                if expand.Expand().is_ok() { return Ok(()); }
            }
        }
        if let Ok(invoke) = element.GetCurrentPatternAs::<IUIAutomationInvokePattern>(UIA_InvokePatternId) {
            if invoke.Invoke().is_ok() { return Ok(()); }
        }
    }
    Err("Не удалось безопасно нажать пункт меню в окне Figma.".into())
}

fn keyboard(vk: VIRTUAL_KEY, scan: u16, flags: KEYBD_EVENT_FLAGS) -> INPUT {
    INPUT { r#type: INPUT_KEYBOARD, Anonymous: INPUT_0 { ki: KEYBDINPUT {
        wVk: vk, wScan: scan, dwFlags: flags, ..Default::default()
    } } }
}

fn send_keys(hwnd: HWND, keys: &[INPUT]) -> Result<(), String> {
    unsafe {
        if GetForegroundWindow() != hwnd {
            return Err("Поиск действий требует, чтобы нужное окно Figma было активно.".into());
        }
        if SendInput(keys, std::mem::size_of::<INPUT>() as i32) != keys.len() as u32 {
            return Err("Windows не приняла ввод в окно Figma.".into());
        }
    }
    Ok(())
}

fn wait_named(automation: &IUIAutomation, hwnd: HWND, names: &[&str]) -> Result<IUIAutomationElement, String> {
    let deadline = Instant::now() + Duration::from_secs(3);
    loop {
        if let Some(item) = find_named(automation, hwnd, names)? { return Ok(item); }
        if Instant::now() >= deadline {
            return Err(format!("В доступном меню Figma не найден пункт «{}».", names[0]));
        }
        sleep(Duration::from_millis(150));
    }
}

fn from_quick_actions(automation: &IUIAutomation, hwnd: HWND) -> Result<(), String> {
    send_keys(hwnd, &[
        keyboard(VK_CONTROL, 0, KEYBD_EVENT_FLAGS(0)), keyboard(VK_K, 0, KEYBD_EVENT_FLAGS(0)),
        keyboard(VK_K, 0, KEYEVENTF_KEYUP), keyboard(VK_CONTROL, 0, KEYEVENTF_KEYUP),
    ])?;
    let deadline = Instant::now() + Duration::from_secs(3);
    loop {
        let input = unsafe {
            automation.GetFocusedElement().ok().filter(|element| {
                element.CurrentProcessId().is_ok_and(|pid| pid as u32 == process_id(hwnd))
                    && element.CurrentControlType().is_ok_and(|kind| kind == UIA_EditControlTypeId)
                    && element.CurrentName().is_ok_and(|name| {
                        let name = name.to_string().to_lowercase();
                        name.contains("search") || name.contains("поиск")
                    })
            })
        };
        if input.is_some() { break; }
        if Instant::now() >= deadline {
            return Err("Figma не подтвердила фокус на поле поиска действий.".into());
        }
        sleep(Duration::from_millis(120));
    }
    let keys: Vec<_> = "StreamXR Bridge".encode_utf16().flat_map(|letter| [
        keyboard(VIRTUAL_KEY(0), letter, KEYEVENTF_UNICODE),
        keyboard(VIRTUAL_KEY(0), letter, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP),
    ]).collect();
    send_keys(hwnd, &keys)?;
    let plugin = wait_named(automation, hwnd, &["StreamXR Bridge", "StreamXR Bridge (Development)"])?;
    activate(&plugin, hwnd, false)
}

fn from_main_menu(automation: &IUIAutomation, hwnd: HWND) -> Result<(), String> {
    for (names, submenu) in [
        (&["Main menu", "Figma menu", "Figma", "Главное меню", "Меню Figma"][..], true),
        (&["Plugins", "Плагины"][..], true),
        (&["Development", "Разработка"][..], true),
        (&["StreamXR Bridge"][..], false),
    ] {
        let item = wait_named(automation, hwnd, names)?;
        activate(&item, hwnd, submenu)?;
    }
    Ok(())
}

pub fn run_bridge(expected_file: Option<String>) -> Result<String, String> {
    static RUN: Mutex<()> = Mutex::new(());
    let _guard = RUN.try_lock().map_err(|_| "СТРИМ уже запускает плагин Figma.")?;
    let expected = expected_file.unwrap_or_default().trim().to_lowercase();
    unsafe { CoInitializeEx(None, COINIT_MULTITHREADED).ok().map_err(|error| error.to_string())?; }
    let _com = ComApartment;
    let automation: IUIAutomation = unsafe { CoCreateInstance(&CUIAutomation, None, CLSCTX_INPROC_SERVER) }
        .map_err(|error| error.to_string())?;
    let start = Instant::now();
    let hwnd = loop {
        if let Some(window) = figma_window(&automation, &expected)? { break window; }
        if start.elapsed() > Duration::from_secs(12) {
            return Err("СТРИМ не увидел открытое окно нужного документа Figma.".into());
        }
        sleep(Duration::from_millis(300));
    };
    unsafe {
        let _ = SetForegroundWindow(hwnd);
        if GetForegroundWindow() != hwnd {
            if let Ok(window) = automation.ElementFromHandle(hwnd) {
                let _ = window.SetFocus();
            }
        }
    }
    if let Err(menu_error) = from_main_menu(&automation, hwnd) {
        from_quick_actions(&automation, hwnd).map_err(|search_error| format!("{menu_error} {search_error}"))?;
    }
    Ok("СТРИМ выбрал StreamXR Bridge в меню Figma.".into())
}
