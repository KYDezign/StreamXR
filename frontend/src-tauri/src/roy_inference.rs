//! Общая очередь с фоновой службой. Win32 mutex освобождает тот же поток,
//! который его захватил. Отмена async-задачи разрывает канал владения.
use serde_json::Value;

const BUSY: &str = "Локальная модель занята. Рой не загружает вторую модель поверх работающей.";
const INVALID: &str = "Профиль локальной модели изменился. Проверьте версию и квантизацию в СТРИМе.";
const PROFILES: &str = include_str!("../../../ontology/roy_models.json");

#[cfg(windows)]
fn hold(acquired: tokio::sync::oneshot::Sender<()>, done: std::sync::mpsc::Receiver<()>) {
    use std::ffi::c_void;
    #[link(name = "kernel32")]
    extern "system" {
        fn CreateMutexW(attributes: *const c_void, initial: i32, name: *const u16) -> *mut c_void;
        fn WaitForSingleObject(handle: *mut c_void, millis: u32) -> u32;
        fn ReleaseMutex(handle: *mut c_void) -> i32;
        fn CloseHandle(handle: *mut c_void) -> i32;
    }
    let name: Vec<_> = "Local\\StreamXR.Roy.Inference.v1\0".encode_utf16().collect();
    // SAFETY: name is NUL terminated. This handle is owned by this thread only.
    unsafe {
        let handle = CreateMutexW(std::ptr::null(), 0, name.as_ptr());
        if handle.is_null() { return; }
        for _ in 0..500 {
            if acquired.is_closed() { break; }
            match WaitForSingleObject(handle, 100) {
                0 | 0x80 => {
                    if acquired.send(()).is_ok() { let _ = done.recv(); }
                    ReleaseMutex(handle);
                    break;
                }
                0x102 => (),
                _ => break,
            }
        }
        CloseHandle(handle);
    }
}

fn approved(model: &str, item: &Value) -> bool {
    let Ok(profiles) = serde_json::from_str::<Vec<Value>>(PROFILES) else { return false; };
    crate::local_policy::tag(item).as_deref() == Some(model)
        && profiles.iter().any(|entry| entry["name"] == model
            && entry["digest"].is_string() && entry["digest"] == item["digest"]
            && entry["quantization"].is_string()
            && entry["quantization"] == item["details"]["quantization_level"])
}

pub(crate) async fn acquire(model: &str) -> Result<std::sync::mpsc::Sender<()>, String> {
    let (release,done) = std::sync::mpsc::channel::<()>();
    #[cfg(windows)] {
        let (ready,wait) = tokio::sync::oneshot::channel();
        std::thread::Builder::new().name("roy-model".into()).spawn(move || hold(ready,done))
            .map_err(|_| BUSY)?;
        wait.await.map_err(|_| BUSY)?;
    }
    #[cfg(not(windows))]
    drop(done);
    let client=crate::local::client(4)?;
    for path in ["tags","ps"] {
        let raw=client.get(format!("http://127.0.0.1:11434/api/{path}")).send().await
            .and_then(|res| res.error_for_status()).map_err(|_| INVALID)?
            .text().await.map_err(|_| INVALID)?;
        let info: Value=serde_json::from_str(&raw).map_err(|_| INVALID)?;
        let rows=info["models"].as_array().ok_or(INVALID)?;
        if path=="tags" {
            let candidates: Vec<_>=rows.iter().filter(|item| item["name"]==model).collect();
            if candidates.len()!=1 || !approved(model,candidates[0]) {return Err(INVALID.into());}
        } else if rows.iter().any(|item| !approved(model,item)) {
            return Err(BUSY.into());
        }
    }
    Ok(release)
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn roy_checks_model_identity_before_inference() {
        let registry=serde_json::from_str::<Vec<Value>>(PROFILES).unwrap();
        for row in registry {
            let model=row["name"].as_str().unwrap();
            let mut item=serde_json::json!({"name":model,"digest":row["digest"],
                "details":{"quantization_level":row["quantization"]}});
            assert!(approved(model,&item));
            item["remote_host"]="cloud".into();
            assert!(!approved(model,&item));
            item["remote_host"]=Value::Null;
            item["digest"]="unlisted".into();
            assert!(!approved(model,&item));
        }
    }
}
