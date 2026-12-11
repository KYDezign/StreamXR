//! Non-interactive cloud chat. The app owns MCP delivery and cancellation.
use serde_json::{json, Value};
use std::{
    path::PathBuf,
    sync::{Mutex, OnceLock},
    time::{Duration, Instant},
};
use tokio::{io::AsyncWriteExt, process::Command};

fn binary() -> Result<PathBuf, String> {
    static PATH: OnceLock<PathBuf> = OnceLock::new();
    if let Some(p) = PATH.get().filter(|p| p.is_file()) {
        return Ok(p.clone());
    }
    let ps = PathBuf::from(std::env::var_os("SystemRoot").ok_or("Нужен Windows")?)
        .join("System32/WindowsPowerShell/v1.0/powershell.exe");
    let mut cmd = std::process::Command::new(ps);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    let result=cmd.args(["-NoProfile","-NonInteractive","-Command",
        "[Console]::OutputEncoding=[Text.UTF8Encoding]::new(); Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1 -ExpandProperty InstallLocation"])
        .output().map_err(|e|e.to_string())?;
    let base = PathBuf::from(String::from_utf8_lossy(&result.stdout).trim());
    let exe = base.join("app/resources/codex.exe");
    if !base.is_absolute() || !exe.is_file() {
        return Err("Клиент Codex не найден. Проверьте установку и вход.".into());
    }
    let _ = PATH.set(exe.clone());
    Ok(exe)
}

fn parse_output(data: &[u8]) -> Result<String, String> {
    let mut answer = None;
    for line in data.split(|b| *b == b'\n') {
        let Ok(row) = serde_json::from_slice::<Value>(line) else {
            continue;
        };
        if row["type"] == "turn.failed" || row["type"] == "error" {
            return Err("Codex не завершил ответ. Проверьте вход, модель и лимит.".into());
        }
        if row["type"] == "item.completed"
            && row["item"]["type"] == "agent_message"
            && row["item"]["phase"] == "final_answer"
        {
            answer = row["item"]["text"].as_str().map(|v| v.trim().to_owned());
        }
    }
    let text = answer
        .filter(|s| !s.is_empty())
        .ok_or("Нет итогового ответа Codex.")?;
    if text.encode_utf16().count() > 16000 {
        return Err("Ответ длиннее лимита MCP. Запросите краткий вариант.".into());
    }
    Ok(text)
}

static ACTIVE: Mutex<Vec<String>> = Mutex::new(Vec::new());
struct Job(String);
impl Drop for Job {
    fn drop(&mut self) {
        if let Ok(mut jobs) = ACTIVE.lock() {
            jobs.retain(|id| id != &self.0);
        }
    }
}
#[tauri::command]
pub fn cancel_codex_reply(id: String) {
    if let Ok(mut jobs) = ACTIVE.lock() {
        jobs.retain(|key| key != &id);
    }
}
#[tauri::command]
pub async fn codex_reply(
    window: tauri::WebviewWindow,
    app: tauri::AppHandle,
    id: String,
    model: String,
    question: String,
    history: Value,
) -> Result<String, String> {
    if window.label() != "main"
        || uuid::Uuid::parse_str(&id).is_err()
        || question.trim().is_empty()
        || question.len() > 48000
        || history.to_string().len() > 90000
    {
        return Err("Проверьте вопрос и размер контекста.".into());
    }
    let profiles = crate::core_store::sx_mcp_profiles(app.clone(), None, None)?;
    if !profiles["profiles"].as_array().is_some_and(|a| {
        a.iter()
            .any(|p| p["enabled"] == true && p["name"] == "Codex")
    }) {
        return Err("Профиль Codex отключён.".into());
    }
    let home = std::env::var_os("CODEX_HOME")
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .or_else(|| {
            use tauri::Manager;
            app.path().home_dir().ok().map(|p| p.join(".codex"))
        })
        .ok_or("Нет каталога Codex")?;
    let catalog: Value = serde_json::from_slice(
        &std::fs::read(home.join("models_cache.json")).map_err(|_| "Обновите каталог Codex.")?,
    )
    .map_err(|_| "Ошибка каталога Codex.")?;
    let slug = catalog["models"]
        .as_array()
        .and_then(|a| {
            a.iter()
                .find(|m| m["visibility"] == "list" && m["display_name"] == model)
        })
        .and_then(|m| m["slug"].as_str())
        .filter(|s| {
            s.starts_with("gpt-")
                && s.len() < 100
                && s.bytes()
                    .all(|c| c.is_ascii_alphanumeric() || b"._-".contains(&c))
        })
        .ok_or("Выберите доступную облачную модель Codex.")?
        .to_owned();
    {
        let mut jobs = ACTIVE.lock().map_err(|e| e.to_string())?;
        if jobs.contains(&id) || jobs.len() >= 3 {
            return Err("Дождитесь предыдущего ответа Codex.".into());
        }
        jobs.push(id.clone());
    }
    let _job = Job(id.clone());
    let started = Instant::now();
    let event = |phase: &str| {
        crate::journal_append(
            app.clone(),
            json!({"type":"cloud_mcp","tool":"codex_reply","taskId":id,"eventId":uuid::Uuid::new_v4().to_string(),"client":"Codex","model":slug,"phase":phase,"t":crate::now_ms(),"ms":started.elapsed().as_millis() as u64}),
        )
    };
    event("start")?;
    let result=async {
        let exe=tokio::task::spawn_blocking(binary).await.map_err(|e|e.to_string())??;
        let dir=tempfile::tempdir().map_err(|e|e.to_string())?;
        let mut cmd=Command::new(exe);
        #[cfg(windows)] cmd.creation_flags(0x08000000);
        let mut child=cmd.args(["exec","--ephemeral","--ignore-user-config","--disable","shell_tool","--skip-git-repo-check","--sandbox","read-only","--model",&slug,"-c","model_reasoning_effort=\"low\"","--json","-"])
            .current_dir(dir.path()).kill_on_drop(true).stdin(std::process::Stdio::piped()).stdout(std::process::Stdio::piped()).stderr(std::process::Stdio::null())
            .spawn().map_err(|_|"Не удалось запустить Codex.".to_string())?;
        let prompt=format!("Ты отвечаешь в чате СТРИМа. Отвечай на языке пользователя. Режим диалога, без инструментов и действий на компьютере. Не утверждай, что выполнял действия. История этого разговора в JSON: {history}\nНовое сообщение:\n{question}");
        child.stdin.take().ok_or("Нет входа Codex")?.write_all(prompt.as_bytes()).await.map_err(|_|"Не удалось передать вопрос.")?;
        let mut pending=Box::pin(child.wait_with_output());
        loop{
            if !ACTIVE.lock().map_err(|e|e.to_string())?.contains(&id){return Err("Отменено.".to_string());}
            if started.elapsed()>Duration::from_secs(180){return Err("Codex не ответил за 3 минуты.".to_string());}
            if let Ok(out)=tokio::time::timeout(Duration::from_millis(100),pending.as_mut()).await{
                let out=out.map_err(|_|"Нет ответа Codex.")?;
                if !out.status.success(){return Err("Codex не завершил запрос. Проверьте вход в аккаунт и доступность модели.".to_string());}
                break parse_output(&out.stdout);
            }
        }
    }.await;
    event(if result.is_ok() { "reply" } else { "error" })?;
    result
}
#[cfg(test)]
mod tests {
    #[test]
    fn only_final_answers_are_forwarded() {
        assert!(super::parse_output(br#"{"type":"item.completed","item":{"type":"agent_message","phase":"commentary","text":"wait"}}"#).is_err());
        assert_eq!(super::parse_output(br#"{"type":"item.completed","item":{"type":"agent_message","phase":"final_answer","text":"OK"}}"#).unwrap(),"OK");
    }
}
