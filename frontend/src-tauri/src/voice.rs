use serde_json::{json, Value};
use std::sync::Mutex;
use std::time::{Duration, Instant};
use tauri::Emitter;
use tokio::io::{AsyncBufReadExt, BufReader};

static ACTIVE: Mutex<Option<String>> = Mutex::new(None);

const DICTATE: &str = r#"
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
try {
    Add-Type -AssemblyName System.Speech
    $info = [Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() |
        Where-Object { $_.Culture.TwoLetterISOLanguageName -eq 'ru' } | Select-Object -First 1
    if (-not $info) { throw 'Локальное распознавание русской речи недоступно. Можно ввести текст через Win+H.' }
    $recognizer = [Speech.Recognition.SpeechRecognitionEngine]::new($info)
    $recognizer.LoadGrammar([Speech.Recognition.DictationGrammar]::new())
    $recognizer.SetInputToDefaultAudioDevice()
    $null = Register-ObjectEvent $recognizer RecognizeCompleted -SourceIdentifier recognition
    $recognizer.RecognizeAsync([Speech.Recognition.RecognizeMode]::Single)
    while ($null -eq ($done = Get-Event -SourceIdentifier recognition -ErrorAction SilentlyContinue | Select-Object -First 1)) {
        [Console]::WriteLine((@{level=$recognizer.AudioLevel} | ConvertTo-Json -Compress))
        Start-Sleep -Milliseconds 100
    }
    if ($done.SourceEventArgs.Error) { throw $done.SourceEventArgs.Error }
    [Console]::WriteLine((@{text=[string]$done.SourceEventArgs.Result.Text} | ConvertTo-Json -Compress))
} catch {
    [Console]::WriteLine((@{error=$_.Exception.Message} | ConvertTo-Json -Compress))
} finally {
    if ($recognizer) { $recognizer.Dispose() }
}"#;

#[tauri::command]
pub fn sx_voice_cancel(id: String) -> Result<(), String> {
    let mut active = ACTIVE.lock().map_err(|e| e.to_string())?;
    if active.as_deref() == Some(&id) { *active = None; }
    Ok(())
}

#[tauri::command]
pub async fn sx_voice_dictate(app: tauri::AppHandle, id: String) -> Result<String, String> {
    if uuid::Uuid::parse_str(&id).is_err() { return Err("Некорректная сессия микрофона.".into()); }
    {
        let mut active = ACTIVE.lock().map_err(|e| e.to_string())?;
        if active.is_some() { return Err("Микрофон уже используется.".into()); }
        *active = Some(id.clone());
    }
    let result = dictate(&app, &id).await;
    sx_voice_cancel(id)?;
    result
}

async fn dictate(app: &tauri::AppHandle, id: &str) -> Result<String, String> {
    let system = std::env::var_os("SystemRoot").ok_or("Для локальной диктовки требуется Windows.")?;
    let powershell = std::path::PathBuf::from(system).join("System32/WindowsPowerShell/v1.0/powershell.exe");
    let mut command = tokio::process::Command::new(powershell);
    #[cfg(windows)]
    command.creation_flags(0x08000000);
    let mut child = command.args(["-NoLogo","-NoProfile","-NonInteractive","-Command",DICTATE])
        .kill_on_drop(true).stdin(std::process::Stdio::null()).stdout(std::process::Stdio::piped()).stderr(std::process::Stdio::null())
        .spawn().map_err(|e| e.to_string())?;
    let mut lines = BufReader::new(child.stdout.take().ok_or("Нет связи с распознавателем.")?).lines();
    let started = Instant::now();
    loop {
        if ACTIVE.lock().map_err(|e| e.to_string())?.as_deref() != Some(id) { return Err("Диктовка отменена.".into()); }
        if started.elapsed() > Duration::from_secs(35) { return Err("Время диктовки истекло. Повторите фразу.".into()); }
        let Ok(line) = tokio::time::timeout(Duration::from_millis(180), lines.next_line()).await else { continue; };
        let raw = line.map_err(|e| e.to_string())?.ok_or("Распознаватель завершил работу без ответа.")?;
        let data: Value = serde_json::from_str(&raw).map_err(|_| "Некорректный ответ распознавателя.")?;
        if let Some(error) = data["error"].as_str() { return Err(error.into()); }
        if let Some(text) = data["text"].as_str() {
            return if text.trim().is_empty() { Err("Не удалось различить речь.".into()) } else { Ok(text.trim().into()) };
        }
        if let Some(level) = data["level"].as_u64() {
            let _ = app.emit_to("main", "sx-voice-level", json!({"id":id,"level":level.min(100)}));
        }
    }
}