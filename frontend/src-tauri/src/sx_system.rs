// sx_system.rs — сведения о компьютере, безопасный запрос к каталогу ollama.com и загрузка моделей Ollama с прогрессом.
// Только стандартная библиотека и tauri::Emitter, новых зависимостей в Cargo.toml не нужно.
use std::io::Read;
use std::path::Path;
use std::process::{Command, Stdio};
use tauri::Emitter;

fn hide(cmd: &mut Command) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    #[cfg(not(windows))]
    {
        let _ = cmd;
    }
}

fn ps(script: &str, envs: &[(&str, &str)]) -> Result<String, String> {
    let dir = std::env::temp_dir().join("streamxr-ps");
    std::fs::create_dir_all(&dir).map_err(|e| format!("каталог сценариев: {}", e))?;
    let path = dir.join(format!("sx-{}.ps1", uuid::Uuid::new_v4()));
    let mut bytes = vec![0xEF, 0xBB, 0xBF];
    bytes.extend_from_slice(script.as_bytes());
    std::fs::write(&path, &bytes).map_err(|e| format!("запись сценария: {}", e))?;
    let mut c = Command::new("powershell");
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        c.creation_flags(0x0800_0000);
    }
    c.stdin(std::process::Stdio::null());
    c.args(["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File"]);
    c.arg(&path);
    for (k, v) in envs {
        c.env(k, v);
    }
    c.stdout(Stdio::piped()).stderr(Stdio::piped());
    hide(&mut c);
    let out = c.output();
    let _ = std::fs::remove_file(&path);
    let out = out.map_err(|e| format!("powershell: {}", e))?;
    let s = String::from_utf8_lossy(&out.stdout).to_string();
    if s.trim().is_empty() {
        let err = String::from_utf8_lossy(&out.stderr).trim().to_string();
        return Err(if err.is_empty() { "пустой ответ powershell".to_string() } else { err });
    }
    Ok(s)
}

const SYSINFO: &str = r#"$ErrorActionPreference='SilentlyContinue'; [Console]::OutputEncoding=[System.Text.Encoding]::UTF8;
$c=Get-CimInstance Win32_Processor | Select-Object -First 1;
$o=Get-CimInstance Win32_OperatingSystem;
$g=@(Get-CimInstance Win32_VideoController | ForEach-Object { @{ name=$_.Name; ram=[double]$_.AdapterRAM } });
$nv=''; try { $nv=(& nvidia-smi --query-gpu=name,memory.total,memory.free --format=csv,noheader,nounits) -join ';' } catch {}
$d=@(Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Used -ne $null } | ForEach-Object { @{ name=$_.Name; free=[double]$_.Free; used=[double]$_.Used } });
@{ cpu=$c.Name; cores=$c.NumberOfCores; threads=$c.NumberOfLogicalProcessors; ramKb=[double]$o.TotalVisibleMemorySize; freeRamKb=[double]$o.FreePhysicalMemory; os=$o.Caption; gpus=$g; nvsmi=$nv; disks=$d; models=$env:OLLAMA_MODELS } | ConvertTo-Json -Compress -Depth 4"#;

/// Сведения о компьютере одной строкой JSON (разбирает hardware.js).
#[tauri::command]
pub async fn sxl_sysinfo() -> Result<String, String> {
    match tauri::async_runtime::spawn_blocking(|| ps(SYSINFO, &[])).await {
        Ok(r) => r,
        Err(e) => Err(e.to_string()),
    }
}

/// GET страницы каталога. Разрешён только https://ollama.com/.
#[tauri::command]
pub async fn sxl_web_get(url: String) -> Result<String, String> {
    if !url.starts_with("https://ollama.com/") || url.len() > 200 || url.chars().any(|c| c.is_whitespace() || c == '"' || c == '\'' || c == '`' || c == '$') {
        return Err("Разрешены только адреса https://ollama.com/".to_string());
    }
    let script = "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; [Console]::OutputEncoding=[System.Text.Encoding]::UTF8; (Invoke-WebRequest -UseBasicParsing -TimeoutSec 25 -Uri $env:SXL_URL).Content";
    let r = match tauri::async_runtime::spawn_blocking(move || ps(script, &[("SXL_URL", url.as_str())])).await {
        Ok(r) => r,
        Err(e) => Err(e.to_string()),
    };
    r.map(|mut s| {
        if s.len() > 3_000_000 {
            s.truncate(3_000_000);
        }
        s
    })
}

fn ollama_exe() -> String {
    if let Ok(p) = std::env::var("LOCALAPPDATA") {
        let c = Path::new(&p).join("Programs").join("Ollama").join("ollama.exe");
        if c.exists() {
            return c.to_string_lossy().to_string();
        }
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
                                let _ = app.emit("sxl_pull", format!("{}|{}", model, line));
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

/// `ollama pull <model>` с событиями sxl_pull вида «модель|строка». Конец: «модель|__done__:ok» или «:fail».
#[tauri::command]
pub async fn sxl_pull(app: tauri::AppHandle, model: String) -> Result<String, String> {
    let ok_name = !model.is_empty() && model.len() < 120 && model.chars().all(|c| c.is_ascii_alphanumeric() || ":._-/".contains(c));
    if !ok_name {
        return Err("Недопустимое имя модели".to_string());
    }
    let app2 = app.clone();
    let m = model.clone();
    let joined = tauri::async_runtime::spawn_blocking(move || -> Result<String, String> {
        let mut cmd = Command::new(ollama_exe());
        cmd.arg("pull").arg(&m).stdout(Stdio::piped()).stderr(Stdio::piped());
        hide(&mut cmd);
        let mut child = cmd.spawn().map_err(|e| format!("Не удалось запустить ollama: {}", e))?;
        let mut hs = Vec::new();
        if let Some(o) = child.stdout.take() {
            hs.push(pump(app2.clone(), m.clone(), o));
        }
        if let Some(e) = child.stderr.take() {
            hs.push(pump(app2.clone(), m.clone(), e));
        }
        let st = child.wait().map_err(|e| e.to_string())?;
        for h in hs {
            let _ = h.join();
        }
        let ok = st.success();
        let _ = app2.emit("sxl_pull", format!("{}|__done__:{}", m, if ok { "ok" } else { "fail" }));
        if ok {
            Ok(format!("{} загружена", m))
        } else {
            Err(format!("ollama pull {} завершился с ошибкой", m))
        }
    })
    .await;
    match joined {
        Ok(r) => r,
        Err(e) => Err(e.to_string()),
    }
}

/// Живая загрузка видеокарты NVIDIA: «занято, всего, свободно, загрузка %, температура» (МиБ, %, °C).
#[tauri::command]
pub async fn sxl_gpu_now() -> Result<String, String> {
    let joined = tauri::async_runtime::spawn_blocking(|| -> Result<String, String> {
        let mut c = Command::new("nvidia-smi");
        c.args(["--query-gpu=memory.used,memory.total,memory.free,utilization.gpu,temperature.gpu", "--format=csv,noheader,nounits"])
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());
        hide(&mut c);
        let out = c.output().map_err(|e| format!("nvidia-smi: {}", e))?;
        let s = String::from_utf8_lossy(&out.stdout).trim().to_string();
        if s.is_empty() {
            Err("nvidia-smi не ответил".to_string())
        } else {
            Ok(s)
        }
    })
    .await;
    match joined {
        Ok(r) => r,
        Err(e) => Err(e.to_string()),
    }
}

/// Локальный Ollama: только /api/ps (что загружено сейчас) и /api/show (возможности модели).
#[tauri::command]
pub async fn sxl_ollama(path: String, body: Option<String>) -> Result<String, String> {
    if path != "/api/ps" && path != "/api/show" {
        return Err("Разрешены только /api/ps и /api/show".to_string());
    }
    let b = body.unwrap_or_default();
    if b.len() > 2000 {
        return Err("Слишком длинный запрос".to_string());
    }
    let url = format!("http://127.0.0.1:11434{}", path);
    let script: &'static str = if path == "/api/show" {
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; (Invoke-WebRequest -UseBasicParsing -TimeoutSec 10 -Uri $env:SXL_URL -Method POST -ContentType 'application/json' -Body $env:SXL_BODY).Content"
    } else {
        "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; (Invoke-WebRequest -UseBasicParsing -TimeoutSec 8 -Uri $env:SXL_URL).Content"
    };
    match tauri::async_runtime::spawn_blocking(move || ps(script, &[("SXL_URL", url.as_str()), ("SXL_BODY", b.as_str())])).await {
        Ok(r) => r,
        Err(e) => Err(e.to_string()),
    }
}

#[cfg(test)]
mod ps_file_tests {
    #[test]
    fn powershell_runs_from_file() {
        let out = super::ps("Write-Output 'sx-file-ok'", &[]).expect("powershell failed");
        assert!(out.contains("sx-file-ok"), "unexpected output: {}", out);
    }
}