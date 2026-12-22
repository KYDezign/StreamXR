use serde_json::{json, Value};
use std::collections::BTreeSet;

const MAX_EDITORS: usize = 64;

pub(super) fn valid_principal(id: &str) -> bool {
    id.strip_prefix("win-").is_some_and(|hash| hash.len() == 64 &&
        hash.bytes().all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b)))
}

pub(super) fn validate(policy: &Value) -> Result<(),String> {
    let fields = policy.as_object().ok_or("Нужны права рабочего пространства.")?;
    let owner = policy["owner"].as_str().filter(|id| valid_principal(id)).ok_or("Неверный код владельца.")?;
    let editors = policy["editors"].as_array().ok_or("Нужен список редакторов.")?;
    if fields.len() != 2 || editors.len() > MAX_EDITORS { return Err("Проверьте права и число участников.".into()); }
    let mut seen = BTreeSet::new();
    for entry in editors {
        let id = entry.as_str().filter(|id| valid_principal(id)).ok_or("Неверный код редактора.")?;
        if id == owner || !seen.insert(id) { return Err("Участник уже входит в список прав.".into()); }
    }
    Ok(())
}

pub(super) fn role(policy: &Value, actor: &str) -> Result<&'static str,String> {
    validate(policy)?;
    if policy["owner"] == actor { return Ok("owner"); }
    if policy["editors"].as_array().unwrap().iter().any(|id| id == actor) { return Ok("editor"); }
    Ok("viewer")
}

pub(super) fn allow_content(current: &Value, next: &Value, actor: &str) -> Result<(),String> {
    if let Some(policy) = current.get("access") {
        if role(policy,actor)? == "viewer" { return Err("Доступен только просмотр конструктора.".into()); }
        if next.get("access") != Some(policy) {
            return Err("Права меняются владельцем через раздел «Доступ».".into());
        }
    }
    Ok(())
}

pub(super) fn update(current: &Value, actor: &str, editors: Vec<String>) -> Result<Value,String> {
    if let Some(policy) = current.get("access") {
        if role(policy,actor)? != "owner" { return Err("Изменять права может только владелец.".into()); }
    }
    let policy = json!({"owner":actor,"editors":editors});
    validate(&policy)?;
    let mut doc = current.clone();
    doc["schemaVersion"] = json!(4);
    doc["access"] = policy;
    Ok(doc)
}

// Derive the portable account identifier from the OS process token. Neither a
// window, an imported document nor a caller-supplied account name selects it.
#[cfg(windows)]
fn windows_identity() -> Result<String,String> {
    use std::mem::size_of;
    use windows::Win32::{Foundation::{CloseHandle,HANDLE},Security::{GetLengthSid,GetTokenInformation,IsValidSid,TOKEN_QUERY,TOKEN_USER,TokenUser},
        System::Threading::{GetCurrentProcess,OpenProcessToken}};
    unsafe {
        let mut token = HANDLE::default();
        OpenProcessToken(GetCurrentProcess(),TOKEN_QUERY,&mut token).map_err(|e| e.to_string())?;
        let result = (|| {
            let mut size = 0;
            let _ = GetTokenInformation(token,TokenUser,None,0,&mut size);
            if size < size_of::<TOKEN_USER>() as u32 || size > 65536 { return Err("Не удалось определить учётную запись Windows.".into()); }
            // TOKEN_USER includes a pointer, hence the machine-word alignment.
            let mut buffer = vec![0usize;(size as usize).div_ceil(size_of::<usize>())];
            GetTokenInformation(token,TokenUser,Some(buffer.as_mut_ptr().cast()),size,&mut size).map_err(|e| e.to_string())?;
            let sid = (*buffer.as_ptr().cast::<TOKEN_USER>()).User.Sid;
            if !IsValidSid(sid).as_bool() { return Err("Windows вернула некорректный SID.".into()); }
            let bytes = std::slice::from_raw_parts(sid.0.cast::<u8>(),GetLengthSid(sid) as usize);
            Ok(format!("win-{}",super::hash(bytes)))
        })();
        let _ = CloseHandle(token);
        result
    }
}

pub(super) fn identity() -> Result<String,String> {
    #[cfg(windows)] {
        static ID: std::sync::OnceLock<String> = std::sync::OnceLock::new();
        if let Some(id) = ID.get() { return Ok(id.clone()); }
        let id = windows_identity()?;
        let _ = ID.set(id.clone());
        Ok(id)
    }
    #[cfg(not(windows))] { Err("Для прав конструктора требуется учётная запись Windows.".into()) }
}
