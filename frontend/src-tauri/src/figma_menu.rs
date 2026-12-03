use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::thread::sleep;
use std::time::{Duration, Instant};
use windows::core::{BSTR, PWSTR};
use windows::Win32::Foundation::{CloseHandle, HWND};
use windows::Win32::System::Com::{
    CoCreateInstance, CoInitializeEx, CoUninitialize, CLSCTX_INPROC_SERVER, COINIT_MULTITHREADED,
};
use windows::Win32::System::Threading::{
    OpenProcess, QueryFullProcessImageNameW, PROCESS_NAME_WIN32, PROCESS_QUERY_LIMITED_INFORMATION,
};
use windows::Win32::System::Variant::VARIANT;
use windows::Win32::UI::Accessibility::{
    CUIAutomation, IUIAutomation, IUIAutomationElement, IUIAutomationInvokePattern,
    PropertyConditionFlags_IgnoreCase, TreeScope_Children, TreeScope_Descendants,
    UIA_ButtonControlTypeId, UIA_EditControlTypeId, UIA_InvokePatternId, UIA_MenuItemControlTypeId,
    UIA_NamePropertyId, UIA_WindowControlTypeId,
};
use windows::Win32::UI::WindowsAndMessaging::{
    GetForegroundWindow, GetWindowTextW, GetWindowThreadProcessId,
};

static RUN: Mutex<()> = Mutex::new(());

struct ComApartment;

impl Drop for ComApartment {
    fn drop(&mut self) {
        unsafe {
            CoUninitialize();
        }
    }
}

fn process_id(hwnd: HWND) -> u32 {
    let mut pid = 0;
    unsafe {
        GetWindowThreadProcessId(hwnd, Some(&mut pid));
    }
    pid
}

fn is_figma(pid: u32) -> bool {
    let Ok(handle) = (unsafe { OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid) }) else {
        return false;
    };
    let mut image = vec![0u16; 32768];
    let mut len = image.len() as u32;
    let result = unsafe {
        QueryFullProcessImageNameW(
            handle,
            PROCESS_NAME_WIN32,
            PWSTR(image.as_mut_ptr()),
            &mut len,
        )
    };
    let _ = unsafe { CloseHandle(handle) };
    if result.is_err() {
        return false;
    }
    let image = PathBuf::from(String::from_utf16_lossy(&image[..len as usize]));
    if !image
        .file_name()
        .is_some_and(|name| name.to_string_lossy().eq_ignore_ascii_case("figma.exe"))
    {
        return false;
    }
    ["LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"]
        .into_iter()
        .any(|variable| {
            std::env::var_os(variable).is_some_and(|value| {
                let base = PathBuf::from(value);
                image.starts_with(base.join("Figma"))
                    || (variable == "LOCALAPPDATA"
                        && image.starts_with(base.join("Programs").join("Figma")))
            })
        })
}

fn find_named(
    automation: &IUIAutomation,
    hwnd: HWND,
    names: &[&str],
) -> Result<Option<IUIAutomationElement>, String> {
    unsafe {
        let window = automation
            .ElementFromHandle(hwnd)
            .map_err(|error| error.to_string())?;
        let mut found = None;
        for name in names {
            let condition = automation
                .CreatePropertyConditionEx(
                    UIA_NamePropertyId,
                    &VARIANT::from(BSTR::from(*name)),
                    PropertyConditionFlags_IgnoreCase,
                )
                .map_err(|error| error.to_string())?;
            let matches = window
                .FindAll(TreeScope_Descendants, &condition)
                .map_err(|error| error.to_string())?;
            for index in 0..matches.Length().map_err(|error| error.to_string())? {
                let Ok(element) = matches.GetElement(index) else {
                    continue;
                };
                if !element
                    .CurrentIsEnabled()
                    .is_ok_and(|enabled| enabled.as_bool())
                    || !element
                        .CurrentIsOffscreen()
                        .is_ok_and(|offscreen| !offscreen.as_bool())
                {
                    continue;
                }
                if found.is_some() {
                    return Err(format!(
                        "В меню Figma найдено несколько пунктов «{}».",
                        names[0]
                    ));
                }
                found = Some(element);
            }
        }
        Ok(found)
    }
}

fn wait_named(
    automation: &IUIAutomation,
    hwnd: HWND,
    names: &[&str],
) -> Result<IUIAutomationElement, String> {
    let deadline = Instant::now() + Duration::from_secs(3);
    loop {
        if let Some(item) = find_named(automation, hwnd, names)? {
            return Ok(item);
        }
        if Instant::now() >= deadline {
            return Err(format!(
                "В доступном меню Figma не найден пункт «{}».",
                names[0]
            ));
        }
        sleep(Duration::from_millis(150));
    }
}

// Only the explicit open-file command may ask Windows to bring the named editor forward.
pub fn request_document_focus(document: &str) {
    use windows::core::HSTRING;
    use windows::Win32::UI::WindowsAndMessaging::{FindWindowW, IsIconic, SetForegroundWindow, ShowWindowAsync, SW_RESTORE};

    let title = HSTRING::from(format!("{document} - Figma"));
    let Ok(hwnd) = (unsafe { FindWindowW(None, &title) }) else { return };
    if !is_figma(process_id(hwnd)) { return; }
    unsafe {
        if IsIconic(hwnd).as_bool() { let _ = ShowWindowAsync(hwnd, SW_RESTORE); }
        let _ = SetForegroundWindow(hwnd);
    }
}

// This path runs unattended. It never activates a window, sets focus, types text or
// moves the pointer. Only the foreground Figma editor can receive UIA Invoke actions.
pub fn foreground_document() -> Option<(HWND, String)> {
    unsafe {
        let hwnd = GetForegroundWindow();
        if hwnd.0.is_null() || !is_figma(process_id(hwnd)) {
            return None;
        }
        let mut title = [0u16; 512];
        let count = GetWindowTextW(hwnd, &mut title);
        if count <= 0 {
            return None;
        }
        let title = String::from_utf16_lossy(&title[..count as usize]);
        let name = title.strip_suffix(" - Figma")?.trim();
        if name.is_empty()
            || matches!(
                name.to_lowercase().as_str(),
                "home" | "recents" | "drafts" | "figma" | "недавние" | "черновики"
            )
        {
            return None;
        }
        Some((hwnd, name.into()))
    }
}

fn invoke_in_document(
    item: &IUIAutomationElement,
    hwnd: HWND,
    document: &str,
) -> Result<(), String> {
    if !foreground_document().is_some_and(|(current, name)| current == hwnd && name == document) {
        return Err("Фокус перешёл в другое окно или документ.".into());
    }
    unsafe {
        item.GetCurrentPatternAs::<IUIAutomationInvokePattern>(UIA_InvokePatternId)
            .and_then(|pattern| pattern.Invoke())
            .map_err(|_| "Элемент меню Figma недоступен для штатного запуска.".into())
    }
}

fn installed_button(
    automation: &IUIAutomation,
    hwnd: HWND,
    manifest: &Path,
) -> Result<IUIAutomationElement, String> {
    let path = manifest.to_string_lossy();
    let name = path.strip_prefix(r"\\?\").unwrap_or(&path);
    let path_group = wait_named(automation, hwnd, &[name])?;
    unsafe {
        let walker = automation.ControlViewWalker().map_err(|e| e.to_string())?;
        let row = path_group
            .CurrentBoundingRectangle()
            .map_err(|e| e.to_string())?;
        let parent = walker
            .GetParentElement(&path_group)
            .map_err(|e| e.to_string())?;
        let buttons = parent
            .FindAll(
                TreeScope_Children,
                &automation
                    .CreatePropertyCondition(
                        UIA_NamePropertyId,
                        &VARIANT::from(BSTR::from("StreamXR Bridge Development")),
                    )
                    .map_err(|e| e.to_string())?,
            )
            .map_err(|e| e.to_string())?;
        let mut found = None;
        for index in 0..buttons.Length().map_err(|e| e.to_string())? {
            let button = buttons.GetElement(index).map_err(|e| e.to_string())?;
            let bounds = button
                .CurrentBoundingRectangle()
                .map_err(|e| e.to_string())?;
            if button.CurrentControlType().ok() == Some(UIA_ButtonControlTypeId)
                && button.CurrentIsEnabled().is_ok_and(|b| b.as_bool())
                && button.CurrentIsOffscreen().is_ok_and(|b| !b.as_bool())
                && (bounds.left - row.left).abs() <= 3
                && (bounds.bottom - row.top).abs() <= 4
            {
                if found.is_some() {
                    return Err("Неоднозначная регистрация установленного плагина.".into());
                }
                found = Some(button);
            }
        }
        found.ok_or_else(|| "В Figma не найдена кнопка у установленного manifest.json.".into())
    }
}

pub fn launch_installed(
    hwnd: HWND,
    document: &str,
    manifest: &Path,
    replace_legacy: bool,
) -> Result<(), String> {
    let _guard = RUN
        .try_lock()
        .map_err(|_| "Уже выполняется подключение к Figma.")?;
    unsafe {
        CoInitializeEx(None, COINIT_MULTITHREADED)
            .ok()
            .map_err(|e| e.to_string())?;
    }
    let _com = ComApartment;
    let automation: IUIAutomation =
        unsafe { CoCreateInstance(&CUIAutomation, None, CLSCTX_INPROC_SERVER) }
            .map_err(|e| e.to_string())?;
    let focused = unsafe { automation.GetFocusedElement() }
        .ok()
        .and_then(|e| unsafe { e.CurrentControlType() }.ok());
    if matches!(focused,Some(kind) if kind==UIA_EditControlTypeId || kind==UIA_MenuItemControlTypeId)
    {
        return Err("Подключение отложено, пока вы работаете с полем или меню Figma.".into());
    }
    if find_named(&automation, hwnd, &["Actions", "Действия"])?.is_none() {
        return Err("Ожидание окна редактора Figma.".into());
    }
    if replace_legacy {
        if let Some(panel) = find_named(&automation, hwnd, &["StreamXR Bridge"])? {
            unsafe {
                if panel.CurrentControlType().ok() == Some(UIA_WindowControlTypeId) {
                    let close = panel
                        .FindFirst(
                            TreeScope_Descendants,
                            &automation
                                .CreatePropertyCondition(
                                    UIA_NamePropertyId,
                                    &VARIANT::from(BSTR::from("Close")),
                                )
                                .map_err(|e| e.to_string())?,
                        )
                        .map_err(|e| e.to_string())?;
                    if close.CurrentControlType().ok() != Some(UIA_ButtonControlTypeId) {
                        return Err("Кнопка закрытия старой панели недоступна.".into());
                    }
                    invoke_in_document(&close, hwnd, document)?;
                }
            }
        }
    }
    for names in [
        &["Main menu", "Главное меню"][..],
        &["Plugins", "Плагины"],
        &["Development", "Разработка"],
        &[
            "Manage plugins in development",
            "Управление плагинами в разработке",
        ],
    ] {
        let item = wait_named(&automation, hwnd, names)?;
        invoke_in_document(&item, hwnd, document)?;
    }
    let button = installed_button(&automation, hwnd, manifest)?;
    invoke_in_document(&button, hwnd, document)
}
