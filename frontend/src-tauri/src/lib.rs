use serde::{Deserialize, Serialize};
use regex::Regex;
use serde_json::{json, Value};
use std::error::Error;
use std::sync::Mutex;
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use tauri::{Emitter, Manager, State};

mod work_observer;
mod learning_dashboard;
mod learning_day;
mod study_runtime;
mod figma_course;
mod core_gate;
mod dispatch_guard;
pub use core_gate::apply_profile_editor_access;
mod learning_nav;
mod core_db;
mod learning_view;
mod course_research;
mod course_route;
mod core_self;
mod core_inventory;
mod study_intake;
mod study_brief;
mod lesson_score;
mod figma_startup;
mod study_control;
mod ollama_tools;
mod files;
mod screen;
mod local;
mod local_policy;
mod stream_core;
mod voice;
mod core_store;
mod project_knowledge;
mod codex_chat;
mod mcp;

const OAUTH_URL: &str = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth";
const API_URL: &str = "https://api.giga.chat/v1/chat/completions";
const DEFAULT_MODEL: &str = "GigaChat-3-Ultra";
const KEYRING_SERVICE: &str = "StreamXR";
const KEYRING_USER: &str = "gigachat";
const ROUTER_BASE: &str = "https://routerapi.ru/api/v1";
const KEYRING_USER_ROUTER: &str = "routerapi";
const CHAD_BASE: &str = "https://ask.chadgpt.ru/api/v1";
const KEYRING_USER_CHAD: &str = "chadgpt";
const YANDEX_BASE: &str = "https://ai.api.cloud.yandex.net/v1";
const KEYRING_USER_YANDEX: &str = "yandex-ai-studio";
const SCOPES: [&str; 3] = ["GIGACHAT_API_PERS", "GIGACHAT_API_B2B", "GIGACHAT_API_CORP"];

#[derive(Serialize, Deserialize, Clone)]
struct Credentials {
    key: String,
    scope: String,
    insecure: bool,
}

#[derive(Serialize, Deserialize, Clone)]
struct ChatMessage {
    role: String,
    content: String,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct ChatReply {
    text: String,
    model: String,
    prompt_tokens: u64,
    completion_tokens: u64,
    total_tokens: u64,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct ConnectionStatus {
    configured: bool,
    scope: String,
    insecure: bool,
}

/// Кэш токена доступа: (токен, время истечения в мс).
#[derive(Default)]
struct TokenCache(Mutex<Option<(String, u64)>>);

fn now_ms() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis() as u64)
        .unwrap_or(0)
}

// Тестовый профиль: запуск с переменными STREAMXR_PROFILE и STREAMXR_DATA_DIR использует
// отдельные ключи и папку данных, чтобы тесты не сбивали настройки установленного приложения.
fn profile_suffix() -> String {
    std::env::var("STREAMXR_PROFILE").unwrap_or_default()
}

fn keyring_service() -> String {
    format!("{}{}", KEYRING_SERVICE, profile_suffix())
}

fn data_dir_override() -> Option<std::path::PathBuf> {
    std::env::var("STREAMXR_DATA_DIR")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .map(std::path::PathBuf::from)
}

fn entry() -> Result<keyring::Entry, String> {
    keyring::Entry::new(&keyring_service(), KEYRING_USER).map_err(|e| e.to_string())
}

fn load_credentials() -> Result<Credentials, String> {
    match entry()?.get_password() {
        Ok(s) => serde_json::from_str(&s)
            .map_err(|e| format!("Сохранённые данные подключения повреждены: {e}")),
        Err(keyring::Error::NoEntry) => Err(
            "Ключ GigaChat не задан. Откройте «Подключение» и введите ключ авторизации.".into(),
        ),
        Err(e) => Err(format!("Не удалось прочитать ключ: {e}")),
    }
}

fn describe(e: &reqwest::Error, insecure: bool) -> String {
    if e.is_timeout() && !e.is_connect() {
        return "GigaChat не ответил за 4 минуты. Запрос слишком большой или модель перегружена: \
                попробуйте более лёгкую модель (2 Pro, 2 Lite) или повторите позже."
            .to_string();
    }
    let mut text = e.to_string();
    let mut src = e.source();
    while let Some(s) = src {
        text.push_str(&format!(": {s}"));
        src = s.source();
    }
    if !insecure && e.is_connect() {
        text.push_str(
            ". Если это ошибка сертификата, включите «Не проверять сертификаты» в разделе «Подключение» \
             или установите российский корневой сертификат в Windows.",
        );
    }
    format!("Не удалось связаться с GigaChat: {text}")
}

fn describe_net(e: &reqwest::Error, who: &str) -> String {
    let mut text = e.to_string();
    let mut src = e.source();
    while let Some(s) = src {
        text.push_str(&format!(": {s}"));
        src = s.source();
    }
    format!("Не удалось связаться с {who}: {text}")
}

fn parse_reply(v: &Value, fallback_model: &str) -> ChatReply {
    let usage = &v["usage"];
    ChatReply {
        text: v["choices"][0]["message"]["content"]
            .as_str()
            .unwrap_or("")
            .to_string(),
        model: v["model"].as_str().unwrap_or(fallback_model).to_string(),
        prompt_tokens: usage["prompt_tokens"].as_u64().unwrap_or(0),
        completion_tokens: usage["completion_tokens"].as_u64().unwrap_or(0),
        total_tokens: usage["total_tokens"].as_u64().unwrap_or(0),
    }
}

fn build_client(creds: &Credentials) -> Result<reqwest::Client, String> {
    reqwest::Client::builder()
        .danger_accept_invalid_certs(creds.insecure)
        .connect_timeout(Duration::from_secs(20))
        .timeout(Duration::from_secs(240))
        .build()
        .map_err(|e| e.to_string())
}

async fn get_token(
    client: &reqwest::Client,
    creds: &Credentials,
    cache: &TokenCache,
) -> Result<String, String> {
    let cached = { cache.0.lock().unwrap().clone() };
    if let Some((token, expires)) = cached {
        if expires > now_ms() + 60_000 {
            return Ok(token);
        }
    }

    let resp = client
        .post(OAUTH_URL)
        .header("RqUID", uuid::Uuid::new_v4().to_string())
        .header("Authorization", format!("Basic {}", creds.key))
        .header("Accept", "application/json")
        .form(&[("scope", creds.scope.as_str())])
        .send()
        .await
        .map_err(|e| describe(&e, creds.insecure))?;

    let status = resp.status();
    let body = resp.text().await.map_err(|e| e.to_string())?;
    if !status.is_success() {
        return Err(format!(
            "GigaChat не выдал токен ({status}). Проверьте ключ и тип доступа. Ответ: {body}"
        ));
    }

    let v: Value = serde_json::from_str(&body).map_err(|e| format!("Неверный ответ: {e}"))?;
    let token = v["access_token"]
        .as_str()
        .ok_or("В ответе нет access_token")?
        .to_string();
    let expires = v["expires_at"]
        .as_u64()
        .unwrap_or_else(|| now_ms() + 25 * 60 * 1000);

    *cache.0.lock().unwrap() = Some((token.clone(), expires));
    Ok(token)
}

#[tauri::command]
fn save_credentials(
    key: String,
    scope: String,
    insecure: bool,
    cache: State<'_, TokenCache>,
) -> Result<(), String> {
    let key = key.trim().trim_start_matches("Basic ").trim().to_string();
    if key.is_empty() {
        return Err("Ключ пустой.".into());
    }
    if !SCOPES.contains(&scope.as_str()) {
        return Err("Неизвестный тип доступа.".into());
    }
    let creds = Credentials { key, scope, insecure };
    let json = serde_json::to_string(&creds).map_err(|e| e.to_string())?;
    entry()?.set_password(&json).map_err(|e| e.to_string())?;
    *cache.0.lock().unwrap() = None;
    Ok(())
}

#[tauri::command]
fn connection_status() -> ConnectionStatus {
    match load_credentials() {
        Ok(c) => ConnectionStatus {
            configured: true,
            scope: c.scope,
            insecure: c.insecure,
        },
        Err(_) => ConnectionStatus {
            configured: false,
            scope: "GIGACHAT_API_PERS".into(),
            insecure: false,
        },
    }
}

#[tauri::command]
fn clear_credentials(cache: State<'_, TokenCache>) -> Result<(), String> {
    match entry()?.delete_credential() {
        Ok(()) | Err(keyring::Error::NoEntry) => {}
        Err(e) => return Err(e.to_string()),
    }
    *cache.0.lock().unwrap() = None;
    Ok(())
}

// GigaChat принимает system-сообщение только первым: все system сливаем в одно в начале.
fn gigachat_messages(messages: &[ChatMessage]) -> Vec<ChatMessage> {
    let mut system: Vec<String> = Vec::new();
    let mut rest: Vec<ChatMessage> = Vec::new();
    for m in messages {
        if m.role == "system" {
            system.push(m.content.clone());
        } else {
            rest.push(m.clone());
        }
    }
    if system.is_empty() {
        return rest;
    }
    let mut out = vec![ChatMessage {
        role: "system".to_string(),
        content: system.join("\n\n"),
    }];
    out.extend(rest);
    out
}

#[tauri::command]
async fn gigachat_chat(app: tauri::AppHandle,
    messages: Vec<ChatMessage>,
    model: Option<String>,
    max_tokens: Option<u32>,
    cache: State<'_, TokenCache>,
) -> Result<ChatReply, String> {
    let task = uuid::Uuid::new_v4().to_string();
    let started_at = std::time::Instant::now();
    let requested = (model.as_deref().unwrap_or(DEFAULT_MODEL)).to_owned();
    crate::api_event(&app, &task, "gigachat", &requested, "start", 0)?;
    let result: Result<ChatReply, String> = async {
    let creds = load_credentials()?;
    let client = build_client(&creds)?;
    let model = model.unwrap_or_else(|| DEFAULT_MODEL.to_string());

    for attempt in 0..2 {
        let token = get_token(&client, &creds, &cache).await?;
        let resp = client
            .post(API_URL)
            .bearer_auth(&token)
            .header("Accept", "application/json")
            .json(&json!({ "model": model, "messages": gigachat_messages(&messages),
                "max_tokens": max_tokens.unwrap_or(1800).clamp(128, 4096) }))
            .send()
            .await
            .map_err(|e| describe(&e, creds.insecure))?;

        let status = resp.status();
        if status == reqwest::StatusCode::UNAUTHORIZED && attempt == 0 {
            *cache.0.lock().unwrap() = None;
            continue;
        }

        let body = resp.text().await.map_err(|e| e.to_string())?;
        if !status.is_success() {
            let hint = match status.as_u16() {
                402 => " Закончились токены или не оплачен пакет.",
                403 | 404 => " Модель может быть недоступна для вашего типа доступа.",
                429 => " Слишком много запросов, повторите позже.",
                _ => "",
            };
            return Err(format!("GigaChat вернул ошибку ({status}).{hint} {body}"));
        }

        let v: Value = serde_json::from_str(&body).map_err(|e| format!("Неверный ответ: {e}"))?;
        return Ok(parse_reply(&v, &model));
    }

    Err("Не удалось выполнить запрос к GigaChat.".into())
    }.await;
    let (phase, reported): (&str, &str) = match &result {
        Ok(reply) => (if !reply.text.trim().is_empty() { "reply" } else { "empty" }, &reply.model),
        Err(_) => ("error", &requested),
    };
    crate::api_event(&app, &task, "gigachat", reported, phase, started_at.elapsed().as_millis() as u64)?;
    result
}

// ---------- RouterAPI (OpenAI-совместимый: https://routerapi.ru/api/v1) ----------

fn compatible_entry(account: &str) -> Result<keyring::Entry, String> {
    keyring::Entry::new(&keyring_service(), account).map_err(|e| e.to_string())
}

fn router_entry() -> Result<keyring::Entry, String> {
    compatible_entry(KEYRING_USER_ROUTER)
}

fn chad_key() -> Result<String, String> {
    match compatible_entry(KEYRING_USER_CHAD)?.get_password() {
        Ok(key) if !key.trim().is_empty() => Ok(key),
        Ok(_) | Err(keyring::Error::NoEntry) => Err(
            "Ключ ChadGPT не задан. Откройте «Подключение» → «ChadGPT» и введите API-ключ.".into(),
        ),
        Err(error) => Err(format!("Не удалось прочитать ключ ChadGPT: {error}")),
    }
}

#[tauri::command]
fn save_chad_key(key: String) -> Result<(), String> {
    let key = key.trim().trim_start_matches("Bearer ").trim();
    if key.is_empty() || key.chars().any(char::is_whitespace) {
        return Err("Введите API-ключ ChadGPT без пробелов.".into());
    }
    compatible_entry(KEYRING_USER_CHAD)?.set_password(key).map_err(|e| e.to_string())
}

#[tauri::command]
fn chad_status() -> bool {
    chad_key().is_ok()
}

#[tauri::command]
fn clear_chad_key() -> Result<(), String> {
    match compatible_entry(KEYRING_USER_CHAD)?.delete_credential() {
        Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
        Err(error) => Err(error.to_string()),
    }
}

fn router_key() -> Result<String, String> {
    match router_entry()?.get_password() {
        Ok(k) if !k.trim().is_empty() => Ok(k),
        Ok(_) | Err(keyring::Error::NoEntry) => Err(
            "Ключ RouterAPI не задан. Откройте «Подключение» → «RouterAPI» и введите ключ.".into(),
        ),
        Err(e) => Err(format!("Не удалось прочитать ключ: {e}")),
    }
}

fn router_client() -> Result<reqwest::Client, String> {
    reqwest::Client::builder()
        .timeout(Duration::from_secs(180))
        .build()
        .map_err(|e| e.to_string())
}

fn router_error(status: reqwest::StatusCode, body: &str) -> String {
    let reason = match status.as_u16() {
        401 => "Неверный или отозванный ключ RouterAPI.",
        402 => "На балансе RouterAPI недостаточно средств.",
        403 => "Эта модель недоступна. Выберите другую из каталога.",
        404 => "Модель или адрес не найдены. Проверьте идентификатор модели.",
        429 => "Слишком много запросов. Подождите и повторите.",
        500..=599 => "Временная ошибка на стороне RouterAPI. Повторите позже.",
        _ => "Ошибка запроса.",
    };
    let short: String = body.chars().take(500).collect();
    format!("{reason} (HTTP {status}) {short}")
}

#[tauri::command]
fn save_router_key(key: String) -> Result<(), String> {
    let key = key.trim().trim_start_matches("Bearer ").trim().to_string();
    if key.is_empty() {
        return Err("Ключ пустой.".into());
    }
    router_entry()?.set_password(&key).map_err(|e| e.to_string())
}

#[tauri::command]
fn router_status() -> bool {
    router_key().is_ok()
}

#[tauri::command]
fn clear_router_key() -> Result<(), String> {
    match router_entry()?.delete_credential() {
        Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
        Err(e) => Err(e.to_string()),
    }
}


// Локальный провайдер Ollama для чата. Имена с префиксом sx, чтобы не пересекаться с модулем local.
#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct SxOllamaTags {
    available: bool,
    models: Vec<String>,
    error: String,
}


/// Кэш фактически установленных локальных моделей. Инструмент не зашивает имена моделей.
static INSTALLED_MODELS: std::sync::OnceLock<std::sync::Mutex<Vec<String>>> = std::sync::OnceLock::new();

pub fn remember_installed_models(names: Vec<String>) {
    let cell = INSTALLED_MODELS.get_or_init(|| std::sync::Mutex::new(Vec::new()));
    if let Ok(mut guard) = cell.lock() { *guard = names; }
}

/// Модель по умолчанию берётся из установленных по признакам класса, а не из имени в коде.
pub fn default_model_for(role: &str) -> Option<String> {
    let cell = INSTALLED_MODELS.get_or_init(|| std::sync::Mutex::new(Vec::new()));
    let guard = cell.lock().ok()?;
    let fits = |n: &str, keys: &[&str]| keys.iter().any(|k| n.to_lowercase().contains(k));
    let embed = ["embed", "bge", "e5", "minilm"];
    let vision = ["-vl", "vision", "llava"];
    let code = ["coder", "code", "devstral", "starcoder"];
    let want: &[&str] = match role { "embed" => &embed, "vision" => &vision, "code" => &code, _ => &[] };
    if !want.is_empty() {
        if let Some(n) = guard.iter().find(|n| fits(n, want)) { return Some(n.clone()); }
    }
    guard.iter().find(|n| !fits(n, &embed) && !fits(n, &vision)).cloned()
}
#[tauri::command]
async fn sx_ollama_tags() -> Result<SxOllamaTags, String> {
    let client = local::client(5)?;
    match client.get("http://127.0.0.1:11434/api/tags").send().await {
        Ok(r) => {
            let v: serde_json::Value = r.json().await.map_err(|e| e.to_string())?;
            let models: Vec<String> = v
                .get("models")
                .and_then(|x| x.as_array())
                .map(|arr| {
                    arr.iter()
                        .filter_map(local_policy::tag)
                        .collect()
                })
                .unwrap_or_default();
            remember_installed_models(models.clone());
            Ok(SxOllamaTags { available: true, models, error: String::new() })
        }
        Err(e) => Ok(SxOllamaTags {
            available: false,
            models: Vec::new(),
            error: format!("Ollama не отвечает на 127.0.0.1:11434: {e}"),
        }),
    }
}


// Локальные модели Ollama: список, загрузка с прогрессом, память, удаление, проверка.
#[derive(Clone, Serialize)]
#[serde(rename_all = "camelCase")]
struct SxPull {
    model: String,
    status: String,
    total: u64,
    completed: u64,
    percent: f64,
    done: bool,
    error: String,
    cancelled: bool,
}

#[derive(Clone, Default)]
struct SxPulls(std::sync::Arc<std::sync::Mutex<std::collections::HashMap<String, SxPull>>>);

fn sx_base() -> String {
    let raw = std::env::var("SX_OLLAMA_URL").unwrap_or_default();
    let t = raw.trim().trim_end_matches('/');
    if t.is_empty() {
        "http://127.0.0.1:11434".to_string()
    } else if t.starts_with("http://") || t.starts_with("https://") {
        t.to_string()
    } else {
        format!("http://{t}")
    }
}

fn sx_client(secs: u64) -> Result<reqwest::Client, String> {
    reqwest::Client::builder()
        .timeout(std::time::Duration::from_secs(secs))
        .build()
        .map_err(|e| e.to_string())
}

#[tauri::command]
async fn sx_ollama_list() -> Result<serde_json::Value, String> {
    let c = sx_client(8)?;
    let base = sx_base();
    let resp = c
        .get(format!("{base}/api/tags"))
        .send()
        .await
        .map_err(|e| format!("Ollama не отвечает на {base}: {e}"))?;
    let code = resp.status();
    if !code.is_success() {
        return Err(format!("Ollama вернула {code}"));
    }
    let v: serde_json::Value = resp.json().await.map_err(|e| e.to_string())?;
    let models = v.get("models").and_then(|m| m.as_array()).cloned().unwrap_or_default();
    let running = match c.get(format!("{base}/api/ps")).send().await {
        Ok(r) => r
            .json::<serde_json::Value>()
            .await
            .ok()
            .and_then(|p| p.get("models").and_then(|m| m.as_array()).cloned())
            .map(|arr| {
                arr.iter()
                    .filter_map(|m| m.get("name").and_then(|n| n.as_str()).map(String::from))
                    .collect::<Vec<String>>()
            })
            .unwrap_or_default(),
        Err(_) => Vec::new(),
    };
    let version = match c.get(format!("{base}/api/version")).send().await {
        Ok(r) => r
            .json::<serde_json::Value>()
            .await
            .ok()
            .and_then(|p| p.get("version").and_then(|n| n.as_str()).map(String::from))
            .unwrap_or_default(),
        Err(_) => String::new(),
    };
    Ok(serde_json::json!({ "models": models, "running": running, "version": version, "base": base }))
}

async fn sx_pull_task(pulls: SxPulls, name: String) -> Result<(), String> {
    let c = sx_client(7200)?;
    let mut resp = c
        .post(format!("{}/api/pull", sx_base()))
        .json(&serde_json::json!({ "model": name, "stream": true }))
        .send()
        .await
        .map_err(|e| format!("Ollama не отвечает: {e}"))?;
    let code = resp.status();
    if !code.is_success() {
        let t = resp.text().await.unwrap_or_default();
        return Err(format!("Ollama вернула {code}: {t}"));
    }
    let mut buf: Vec<u8> = Vec::new();
    loop {
        {
            let g = pulls.0.lock().map_err(|e| e.to_string())?;
            if let Some(p) = g.get(&name) {
                if p.cancelled {
                    return Err("загрузка отменена".into());
                }
            }
        }
        let chunk = resp.chunk().await.map_err(|e| e.to_string())?;
        let bytes = match chunk {
            Some(b) => b,
            None => break,
        };
        buf.extend_from_slice(&bytes);
        while let Some(pos) = buf.iter().position(|b| *b == b'\n') {
            let line: Vec<u8> = buf.drain(..=pos).collect();
            let s = String::from_utf8_lossy(&line).trim().to_string();
            if s.is_empty() {
                continue;
            }
            let v: serde_json::Value = match serde_json::from_str(&s) {
                Ok(x) => x,
                Err(_) => continue,
            };
            if let Some(e) = v.get("error").and_then(|x| x.as_str()) {
                return Err(e.to_string());
            }
            let total = v.get("total").and_then(|x| x.as_u64()).unwrap_or(0);
            let completed = v.get("completed").and_then(|x| x.as_u64()).unwrap_or(0);
            let status = v.get("status").and_then(|x| x.as_str()).unwrap_or("").to_string();
            let mut g = pulls.0.lock().map_err(|e| e.to_string())?;
            if let Some(p) = g.get_mut(&name) {
                if total > 0 {
                    p.total = total;
                }
                if completed > 0 {
                    p.completed = completed;
                }
                if p.total > 0 {
                    p.percent = (p.completed as f64 / p.total as f64 * 100.0).min(99.9);
                }
                if !status.is_empty() {
                    p.status = status;
                }
            }
        }
    }
    Ok(())
}

#[tauri::command]
async fn sx_ollama_pull(app: tauri::AppHandle, model: String) -> Result<(), String> {
    let name = model.trim().to_string();
    if name.is_empty() {
        return Err("Не указано имя модели.".into());
    }
    let pulls = tauri::Manager::state::<SxPulls>(&app).inner().clone();
    {
        let mut g = pulls.0.lock().map_err(|e| e.to_string())?;
        if let Some(p) = g.get(&name) {
            if !p.done {
                return Ok(());
            }
        }
        g.insert(
            name.clone(),
            SxPull {
                model: name.clone(),
                status: "подключение".into(),
                total: 0,
                completed: 0,
                percent: 0.0,
                done: false,
                error: String::new(),
                cancelled: false,
            },
        );
    }
    let job = name.clone();
    tauri::async_runtime::spawn(async move {
        let res = sx_pull_task(pulls.clone(), job.clone()).await;
        let mut g = match pulls.0.lock() {
            Ok(x) => x,
            Err(_) => return,
        };
        if let Some(p) = g.get_mut(&job) {
            p.done = true;
            match res {
                Ok(()) => {
                    p.percent = 100.0;
                    p.status = "готово".into();
                }
                Err(e) => {
                    p.status = "ошибка".into();
                    p.error = e;
                }
            }
        }
    });
    Ok(())
}

#[tauri::command]
fn sx_ollama_pull_status(app: tauri::AppHandle) -> Result<Vec<SxPull>, String> {
    let pulls = tauri::Manager::state::<SxPulls>(&app).inner().clone();
    let g = pulls.0.lock().map_err(|e| e.to_string())?;
    Ok(g.values().cloned().collect())
}

#[tauri::command]
fn sx_ollama_pull_cancel(app: tauri::AppHandle, model: String) -> Result<(), String> {
    let pulls = tauri::Manager::state::<SxPulls>(&app).inner().clone();
    let mut g = pulls.0.lock().map_err(|e| e.to_string())?;
    if let Some(p) = g.get_mut(model.trim()) {
        p.cancelled = true;
        p.status = "отмена".into();
    }
    Ok(())
}

#[tauri::command]
async fn sx_ollama_delete(model: String) -> Result<(), String> {
    let c = sx_client(60)?;
    let r = c
        .delete(format!("{}/api/delete", sx_base()))
        .json(&serde_json::json!({ "model": model.trim() }))
        .send()
        .await
        .map_err(|e| format!("Ollama не отвечает: {e}"))?;
    let code = r.status();
    if code.is_success() {
        return Ok(());
    }
    let t = r.text().await.unwrap_or_default();
    Err(format!("Ollama вернула {code}: {t}"))
}

#[tauri::command]
async fn sx_ollama_show(model: String) -> Result<serde_json::Value, String> {
    let c = sx_client(30)?;
    let r = c
        .post(format!("{}/api/show", sx_base()))
        .json(&serde_json::json!({ "model": model.trim() }))
        .send()
        .await
        .map_err(|e| format!("Ollama не отвечает: {e}"))?;
    let code = r.status();
    if !code.is_success() {
        return Err(format!("Ollama вернула {code}"));
    }
    r.json().await.map_err(|e| e.to_string())
}

#[tauri::command]
async fn sx_ollama_load(model: String, keep: Option<bool>) -> Result<String, String> {
    let c = sx_client(600)?;
    let alive = if keep.unwrap_or(true) { serde_json::json!("30m") } else { serde_json::json!(0) };
    let t0 = std::time::Instant::now();
    let r = c
        .post(format!("{}/api/generate", sx_base()))
        .json(&serde_json::json!({ "model": model.trim(), "prompt": "", "keep_alive": alive }))
        .send()
        .await
        .map_err(|e| format!("Ollama не отвечает: {e}"))?;
    let code = r.status();
    if !code.is_success() {
        let t = r.text().await.unwrap_or_default();
        return Err(format!("Ollama вернула {code}: {t}"));
    }
    let _ = r.text().await;
    Ok(format!("{} мс", t0.elapsed().as_millis()))
}

#[tauri::command]
async fn sx_ollama_probe(model: String) -> Result<serde_json::Value, String> {
    let c = sx_client(180)?;
    let t0 = std::time::Instant::now();
    let r = c
        .post(format!("{}/api/chat", sx_base()))
        .json(&serde_json::json!({
            "model": model.trim(),
            "stream": false,
            "messages": [{ "role": "user", "content": "Ответь одним словом: готов" }],
            "options": { "num_ctx": 2048, "num_predict": 16, "temperature": 0 }
        }))
        .send()
        .await
        .map_err(|e| format!("Ollama не отвечает: {e}"))?;
    let code = r.status();
    if !code.is_success() {
        let t = r.text().await.unwrap_or_default();
        return Err(format!("Ollama вернула {code}: {t}"));
    }
    let v: serde_json::Value = r.json().await.map_err(|e| e.to_string())?;
    let text = v.pointer("/message/content").and_then(|x| x.as_str()).unwrap_or("").trim().to_string();
    Ok(serde_json::json!({
        "ms": t0.elapsed().as_millis() as u64,
        "text": text,
        "tokens": v.get("eval_count").and_then(|x| x.as_u64()).unwrap_or(0)
    }))
}

/// Картинки кладутся в последнее сообщение пользователя: формат Ollama требует поле images.
pub fn attach_images(msgs: &mut [serde_json::Value], images: &[String]) {
    if images.is_empty() { return; }
    for item in msgs.iter_mut().rev() {
        if item.get("role").and_then(|v| v.as_str()) == Some("user") {
            if let Some(obj) = item.as_object_mut() {
                obj.insert("images".to_string(), serde_json::json!(images));
            }
            return;
        }
    }
}
#[tauri::command]
fn sx_cancel_chat(id: String) {
    if let Ok(calls) = CHAT_CANCEL.lock() {
        if let Some((_, stop)) = calls.iter().find(|(key,_)| key==&id) {
            stop.store(true,std::sync::atomic::Ordering::Release);
        }
    }
}

mod roy_inference;
mod roy_brain;

static CHAT_CANCEL: std::sync::Mutex<Vec<(String,std::sync::Arc<std::sync::atomic::AtomicBool>)>> = std::sync::Mutex::new(Vec::new());

#[tauri::command]
async fn sx_local_turn(id:String, roy: Option<bool>, messages:Vec<ChatMessage>, model:String, max_tokens:Option<u32>, format:Option<Value>, images:Option<Vec<String>>) -> Result<ChatReply,String> {
    let stop = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
    {
        let mut calls=CHAT_CANCEL.lock().map_err(|e|e.to_string())?;
        if calls.iter().any(|(key,_)|key==&id){return Err("Запрос уже выполняется".into());}
        calls.push((id.clone(),stop.clone()));
    }
    let mut work=Box::pin(async move {
        let _reservation=if roy==Some(true) { Some(roy_inference::acquire(&model).await?) } else { None };
        sx_ollama_chat(messages,model,max_tokens,format,images).await
    });
    let result=loop {
        if stop.load(std::sync::atomic::Ordering::Acquire){break Err("Поручение остановлено пользователем.".into());}
        if let Ok(reply)=tokio::time::timeout(std::time::Duration::from_millis(100),work.as_mut()).await {break reply;}
    };
    if let Ok(mut calls)=CHAT_CANCEL.lock(){calls.retain(|(key,_)|key!=&id);}
    result
}

#[tauri::command]
async fn sx_ollama_chat(
    messages: Vec<ChatMessage>,
    model: String,
    max_tokens: Option<u32>,
    format: Option<serde_json::Value>, images: Option<Vec<String>>) -> Result<ChatReply, String> {
    let model = model.trim().to_string();
    if model.is_empty() {
        return Err("Не выбрана локальная модель Ollama.".into());
    }
    let mut msgs: Vec<serde_json::Value> = messages
        .iter()
        .map(|m| serde_json::json!({ "role": m.role, "content": m.content }))
        .collect();
    let visual = images.as_ref().is_some_and(|v| !v.is_empty());
    local_policy::check(&model, if visual { "vision" } else { "completion" }).await?;
    let chars = messages.iter().map(|m| m.content.chars().count()).sum();
    if let Some(pics) = images.as_ref() { attach_images(&mut msgs, pics); }
    let mut body = serde_json::json!({
        "model": model,
        "messages": msgs,
        "stream": false,
        "think": false,
        "keep_alive":"3m",
        "options": local_policy::options(chars, max_tokens, visual)
    });
    if let Some(schema) = format {
        body["format"] = schema;
    }
    let client = local::client(local_policy::TURN_TIMEOUT.as_secs())?;
    let mut raw = String::new();
    for attempt in 0..2 {
        let resp = client
            .post("http://127.0.0.1:11434/api/chat")
            .json(&body)
            .send()
            .await
            .map_err(|e| format!("Ollama не отвечает: {e}. Запустите Ollama и загрузите модель. В облако запрос не отправлен."))?;
        let status = resp.status();
        raw = resp.text().await.map_err(|e| e.to_string())?;
        if status.is_success() {
            break;
        }
        if attempt == 0 && raw.to_lowercase().contains("think") {
            if let Some(o) = body.as_object_mut() {
                o.remove("think");
            }
            continue;
        }
        return Err(format!("Ollama вернула {status}: {raw}"));
    }
    let mut v: serde_json::Value =
        serde_json::from_str(&raw).map_err(|e| format!("Не разобран ответ Ollama: {e}"))?;
    let mut content = v
        .pointer("/message/content")
        .and_then(|c| c.as_str())
        .unwrap_or("")
        .to_string();
    if content.trim().is_empty() && v.get("done_reason").and_then(|x| x.as_str()) == Some("length") {
        let bigger = body["options"]["num_predict"].as_u64().unwrap_or(1024).saturating_mul(3).min(8192);
        body["options"]["num_predict"] = serde_json::json!(bigger);
        if let Ok(resp) = client.post("http://127.0.0.1:11434/api/chat").json(&body).send().await {
            if let Ok(text) = resp.text().await {
                if let Ok(v2) = serde_json::from_str::<serde_json::Value>(&text) {
                    let c2 = v2.pointer("/message/content").and_then(|c| c.as_str()).unwrap_or("").to_string();
                    if !c2.trim().is_empty() { content = c2; v = v2; }
                }
            }
        }
    }
    if v["done_reason"].as_str() == Some("length") || v["done"].as_bool() == Some(false) {
        return Err("Ollama прервала ответ. Неполная команда не выполнялась. Сократите объём шага.".into());
    }
    if content.trim().is_empty() {
        let reason = v.get("done_reason").and_then(|x| x.as_str()).unwrap_or("не указан");
        // ollama-content-only-do-not-use-thinking-as-output
        return Err(format!("Ollama не вернула итоговое message.content (done_reason: {reason}). Вызов инструментов не сформирован."));
    }
    let pt = v.get("prompt_eval_count").and_then(|x| x.as_u64()).unwrap_or(0);
    let ct = v.get("eval_count").and_then(|x| x.as_u64()).unwrap_or(0);
    Ok(ChatReply {
        text: content,
        model: model.clone(),
        prompt_tokens: pt as u64,
        completion_tokens: ct as u64,
        total_tokens: (pt + ct) as u64,
    })
}

#[tauri::command]
async fn router_chat(app: tauri::AppHandle, messages: Vec<ChatMessage>, model: String) -> Result<ChatReply, String> {
    let task = uuid::Uuid::new_v4().to_string();
    let started_at = std::time::Instant::now();
    let requested = (&model).to_owned();
    crate::api_event(&app, &task, "router", &requested, "start", 0)?;
    let result: Result<ChatReply, String> = async {
    let model = model.trim().to_string();
    if model.is_empty() {
        return Err("Не выбрана модель RouterAPI.".into());
    }
    let key = router_key()?;
    let client = router_client()?;
    let resp = client
        .post(format!("{ROUTER_BASE}/chat/completions"))
        .bearer_auth(key.trim())
        .header("Accept", "application/json")
        .json(&json!({ "model": model, "messages": messages }))
        .send()
        .await
        .map_err(|e| describe_net(&e, "RouterAPI"))?;

    let status = resp.status();
    let body = resp.text().await.map_err(|e| e.to_string())?;
    if !status.is_success() {
        return Err(router_error(status, &body));
    }
    let v: Value = serde_json::from_str(&body).map_err(|e| format!("Неверный ответ: {e}"))?;
    Ok(parse_reply(&v, &model))
    }.await;
    let (phase, reported): (&str, &str) = match &result {
        Ok(reply) => (if !reply.text.trim().is_empty() { "reply" } else { "empty" }, &reply.model),
        Err(_) => ("error", &requested),
    };
    crate::api_event(&app, &task, "router", reported, phase, started_at.elapsed().as_millis() as u64)?;
    result
}

#[tauri::command]
async fn router_models() -> Result<Vec<String>, String> {
    let key = router_key()?;
    let client = router_client()?;
    let resp = client
        .get(format!("{ROUTER_BASE}/models"))
        .bearer_auth(key.trim())
        .header("Accept", "application/json")
        .send()
        .await
        .map_err(|e| describe_net(&e, "RouterAPI"))?;

    let status = resp.status();
    let body = resp.text().await.map_err(|e| e.to_string())?;
    if !status.is_success() {
        return Err(router_error(status, &body));
    }
    let v: Value = serde_json::from_str(&body).map_err(|e| format!("Неверный ответ: {e}"))?;
    compatible_model_ids(&v)
}

fn compatible_model_ids(v: &Value) -> Result<Vec<String>, String> {
    let arr = v["data"]
        .as_array()
        .or_else(|| v.as_array())
        .ok_or("В ответе нет списка моделей.")?;
    let mut ids: Vec<String> = arr
        .iter()
        .filter_map(|m| m["id"].as_str().map(|s| s.to_string()))
        .collect();
    ids.sort();
    ids.dedup();
    if ids.is_empty() {
        return Err("Список моделей пуст.".into());
    }
    Ok(ids)
}

async fn chad_response(response: reqwest::Response) -> Result<Value, String> {
    let status = response.status();
    if !status.is_success() {
        let code = response.json::<Value>().await.ok().and_then(|body| {
            body.pointer("/error/code").or_else(|| body.pointer("/error/type"))
                .and_then(Value::as_str).map(str::to_owned)
        });
        let reason = match (status.as_u16(), code.as_deref()) {
            (401, _) => "Ключ ChadGPT неверен или отозван.",
            (402, _) | (429, Some("insufficient_quota")) => "Проверьте баланс API ChadGPT.",
            (403, _) => "ChadGPT отклонил доступ. Проверьте ключ и доступ к модели.",
            (404, _) => "Модель или адрес ChadGPT не найдены.",
            (429, _) => "ChadGPT ограничил число запросов. Повторите позже.",
            (500..=599, _) => "Временная ошибка ChadGPT. Повторите позже.",
            _ => "ChadGPT отклонил запрос. Проверьте идентификатор модели.",
        };
        return Err(format!("{reason} (HTTP {status})"));
    }
    response.json().await.map_err(|e| format!("Неверный ответ ChadGPT: {e}"))
}

#[tauri::command]
async fn chad_chat(app: tauri::AppHandle, messages: Vec<ChatMessage>, model: String, max_tokens: Option<u32>) -> Result<ChatReply, String> {
    let task = uuid::Uuid::new_v4().to_string();
    let started_at = std::time::Instant::now();
    let requested = (&model).to_owned();
    crate::api_event(&app, &task, "chad", &requested, "start", 0)?;
    let result: Result<ChatReply, String> = async {
    let model = model.trim();
    if model.is_empty() { return Err("Не выбрана модель ChadGPT.".into()); }
    let mut body = json!({ "model": model, "messages": messages, "stream": false });
    if let Some(limit) = max_tokens {
        body["max_completion_tokens"] = json!(limit);
    }
    let response = router_client()?.post(format!("{CHAD_BASE}/chat/completions"))
        .bearer_auth(chad_key()?).json(&body).send().await
        .map_err(|e| describe_net(&e, "ChadGPT"))?;
    Ok(parse_reply(&chad_response(response).await?, model))
    }.await;
    let (phase, reported): (&str, &str) = match &result {
        Ok(reply) => (if !reply.text.trim().is_empty() { "reply" } else { "empty" }, &reply.model),
        Err(_) => ("error", &requested),
    };
    crate::api_event(&app, &task, "chad", reported, phase, started_at.elapsed().as_millis() as u64)?;
    result
}

#[tauri::command]
async fn chad_models() -> Result<Vec<String>, String> {
    let response = router_client()?.get(format!("{CHAD_BASE}/models"))
        .bearer_auth(chad_key()?).send().await.map_err(|e| describe_net(&e, "ChadGPT"))?;
    compatible_model_ids(&chad_response(response).await?)
}

#[derive(Serialize, Deserialize)]
struct YandexCredentials {
    key: String,
    folder: String,
}

fn yandex_credentials() -> Result<Option<YandexCredentials>, String> {
    match compatible_entry(KEYRING_USER_YANDEX)?.get_password() {
        Ok(stored) => serde_json::from_str(&stored).map(Some)
            .map_err(|_| "Настройки Yandex AI Studio повреждены. Сохраните ключ заново.".into()),
        Err(keyring::Error::NoEntry) => Ok(None),
        Err(error) => Err(format!("Не удалось прочитать настройки Yandex AI Studio: {error}")),
    }
}

#[tauri::command]
fn save_yandex_key(key: String, folder: String) -> Result<(), String> {
    let key = key.trim().trim_start_matches("Api-Key ").trim();
    let folder = folder.trim();
    if folder.len() != 20 || !folder.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit()) {
        return Err("Укажите ID каталога Yandex Cloud из 20 строчных букв и цифр.".into());
    }
    if key.is_empty() || !key.bytes().all(|c| c.is_ascii_graphic()) {
        return Err("Введите API-ключ Yandex AI Studio без пробелов.".into());
    }
    let stored = serde_json::to_string(&YandexCredentials { key: key.into(), folder: folder.into() })
        .map_err(|_| "Не удалось подготовить настройки Yandex AI Studio.")?;
    compatible_entry(KEYRING_USER_YANDEX)?.set_password(&stored).map_err(|e| e.to_string())
}

#[tauri::command]
fn yandex_status() -> bool {
    matches!(yandex_credentials(), Ok(Some(_)))
}

#[tauri::command]
fn yandex_folder() -> Result<Option<String>, String> {
    Ok(yandex_credentials()?.map(|settings| settings.folder))
}

#[tauri::command]
fn clear_yandex_key() -> Result<(), String> {
    match compatible_entry(KEYRING_USER_YANDEX)?.delete_credential() {
        Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
        Err(error) => Err(error.to_string()),
    }
}

fn yandex_model_path<'a>(model: &'a str, folder: &str) -> Option<&'a str> {
    let model = model.trim();
    let path = if let Some(uri) = model.strip_prefix("gpt://") {
        let (owner, path) = uri.split_once('/')?;
        if owner != folder { return None; }
        path
    } else {
        model
    };
    path.split('/').all(|part| !part.is_empty() && part != "." && part != ".."
        && part.bytes().all(|c| c.is_ascii_alphanumeric() || b"._-@".contains(&c)))
        .then_some(path)
}

async fn yandex_request(
    method: reqwest::Method,
    endpoint: &str,
    credentials: &YandexCredentials,
    body: Option<Value>,
) -> Result<Value, String> {
    let mut auth = reqwest::header::HeaderValue::from_str(&format!("Api-Key {}", credentials.key))
        .map_err(|_| "Неверный формат ключа Yandex AI Studio.")?;
    auth.set_sensitive(true);
    let request = router_client()?.request(method, format!("{YANDEX_BASE}/{endpoint}"))
        .header(reqwest::header::AUTHORIZATION, auth)
        .header("OpenAI-Project", &credentials.folder);
    let request = if let Some(body) = body { request.json(&body) } else { request };
    let response = request.send().await.map_err(|e| describe_net(&e, "Yandex AI Studio"))?;
    let status = response.status();
    if !status.is_success() {
        let reason = match status.as_u16() {
            401 => "Проверьте API-ключ Yandex AI Studio.",
            402 => "Проверьте баланс и платёжный аккаунт Yandex Cloud.",
            403 => "Проверьте ID каталога, область API-ключа и право ai.languageModels.user.",
            404 => "Модель или каталог Yandex AI Studio не найдены.",
            429 => "Yandex AI Studio ограничил запросы. Проверьте квоту и повторите позже.",
            500..=599 => "Временная ошибка Yandex AI Studio. Повторите позже.",
            _ => "Yandex AI Studio отклонил запрос. Проверьте модель и параметры.",
        };
        return Err(format!("{reason} (HTTP {status})"));
    }
    response.json().await.map_err(|e| format!("Неверный ответ Yandex AI Studio: {e}"))
}

#[tauri::command]
async fn yandex_chat(app: tauri::AppHandle, messages: Vec<ChatMessage>, model: String, max_tokens: Option<u32>) -> Result<ChatReply, String> {
    let task = uuid::Uuid::new_v4().to_string();
    let started_at = std::time::Instant::now();
    let requested = (&model).to_owned();
    crate::api_event(&app, &task, "yandex", &requested, "start", 0)?;
    let result: Result<ChatReply, String> = async {
    let credentials = yandex_credentials()?.ok_or("Задайте API-ключ и ID каталога в подключении Yandex AI Studio.")?;
    let path = yandex_model_path(&model, &credentials.folder)
        .ok_or("Укажите ID модели Yandex AI Studio или URI модели из настроенного каталога.")?;
    let uri = format!("gpt://{}/{path}", credentials.folder);
    let mut body = json!({ "model": uri, "messages": messages, "stream": false });
    if let Some(limit) = max_tokens { body["max_tokens"] = json!(limit); }
    let data = yandex_request(reqwest::Method::POST, "chat/completions", &credentials, Some(body)).await?;
    Ok(parse_reply(&data, &model))
    }.await;
    let (phase, reported): (&str, &str) = match &result {
        Ok(reply) => (if !reply.text.trim().is_empty() { "reply" } else { "empty" }, &reply.model),
        Err(_) => ("error", &requested),
    };
    crate::api_event(&app, &task, "yandex", reported, phase, started_at.elapsed().as_millis() as u64)?;
    result
}

#[tauri::command]
async fn yandex_models() -> Result<Vec<String>, String> {
    let credentials = yandex_credentials()?.ok_or("Задайте API-ключ и ID каталога в подключении Yandex AI Studio.")?;
    let data = yandex_request(reqwest::Method::GET, "models", &credentials, None).await?;
    let ids: std::collections::BTreeSet<String> = compatible_model_ids(&data)?.iter()
        .filter_map(|id| yandex_model_path(id, &credentials.folder).map(str::to_owned)).collect();
    if ids.is_empty() { return Err("Каталог Yandex AI Studio не вернул совместимых идентификаторов моделей.".into()); }
    Ok(ids.into_iter().collect())
}

#[derive(Serialize)]
struct SearchHit {
    title: String,
    url: String,
    snippet: String,
}

fn clean_html(s: &str) -> String {
    let tags = Regex::new(r"(?s)<[^>]*>").unwrap();
    let text = tags.replace_all(s, "");
    text.replace("&amp;", "&")
        .replace("&quot;", "\"")
        .replace("&#x27;", "'")
        .replace("&#39;", "'")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&nbsp;", " ")
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
}

fn real_url(href: &str) -> Option<String> {
    if href.contains("duckduckgo.com/y.js") {
        return None; // реклама
    }
    if let Some(caps) = Regex::new(r"uddg=([^&]+)").unwrap().captures(href) {
        return urlencoding::decode(&caps[1]).ok().map(|c| c.into_owned());
    }
    if href.starts_with("http") {
        return Some(href.to_string());
    }
    None
}

#[tauri::command]
async fn web_search(query: String) -> Result<Vec<SearchHit>, String> {
    let q = query.trim();
    if q.is_empty() {
        return Err("Пустой поисковый запрос.".into());
    }
    let client = reqwest::Client::builder()
        .timeout(Duration::from_secs(20))
        .user_agent("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36")
        .build()
        .map_err(|e| e.to_string())?;

    let html = client
        .post("https://html.duckduckgo.com/html/")
        .form(&[("q", q)])
        .send()
        .await
        .map_err(|e| format!("Поиск недоступен: {e}"))?
        .error_for_status()
        .map_err(|e| format!("Поисковый сервис отклонил запрос: {e}"))?
        .text()
        .await
        .map_err(|e| e.to_string())?;

    let link_re = Regex::new(r#"(?s)<a[^>]*class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>"#).unwrap();
    let snip_re = Regex::new(r#"(?s)<a[^>]*class="result__snippet"[^>]*>(.*?)</a>"#).unwrap();

    let links: Vec<_> = link_re.captures_iter(&html).collect();
    let mut hits = Vec::new();
    for (i, caps) in links.iter().enumerate() {
        let whole = caps.get(0).unwrap();
        let end = whole.end();
        let next = links
            .get(i + 1)
            .map(|c| c.get(0).unwrap().start())
            .unwrap_or(html.len());
        let snippet = snip_re
            .captures(&html[end..next])
            .map(|c| clean_html(&c[1]))
            .unwrap_or_default();
        if let Some(url) = real_url(&caps[1]) {
            hits.push(SearchHit {
                title: clean_html(&caps[2]),
                url,
                snippet,
            });
        }
        if hits.len() >= 6 {
            break;
        }
    }

    if hits.is_empty() {
        return Err("Поиск не вернул результатов (возможно, поисковик временно ограничил запросы).".into());
    }
    Ok(hits)
}


// ---------- журнал процесса СТРИМ ----------
// Одна строка JSON на событие. Пишет только это приложение (один писатель).
// Сюда попадает только отфильтрованный текст запроса, ключи и полные промпты не пишутся.
static JOURNAL_WRITE: Mutex<()> = Mutex::new(());

fn api_event(app: &tauri::AppHandle, task: &str, provider: &str, model: &str, phase: &str, ms: u64) -> Result<(), String> {
    let safe = if model.len() <= 100 && model.chars().all(|c| c.is_ascii_alphanumeric() || "-_.:/".contains(c)) && !model.starts_with("sk-") {model} else {"unknown"};
    journal_append(app.clone(),json!({"eventId":uuid::Uuid::new_v4().to_string(),"taskId":task,
        "type":"cloud_api","channel":"api","provider":provider,"model":safe,"phase":phase,"ms":ms,
        "t":std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).unwrap_or_default().as_millis() as u64}))
}

fn journal_path(app: &tauri::AppHandle) -> Result<std::path::PathBuf, String> {
    if let Some(d) = data_dir_override() {
        std::fs::create_dir_all(&d).map_err(|e| format!("Не удалось создать папку данных: {e}"))?;
        return Ok(d.join("journal.jsonl"));
    }
    let dir = app
        .path()
        .app_data_dir()
        .map_err(|e| format!("Не найдена папка данных приложения: {e}"))?;
    std::fs::create_dir_all(&dir).map_err(|e| format!("Не удалось создать папку данных: {e}"))?;
    Ok(dir.join("journal.jsonl"))
}

#[tauri::command]
fn journal_append(app: tauri::AppHandle, event: Value) -> Result<(), String> {
    use std::io::Write;
    let _writer = JOURNAL_WRITE.lock().map_err(|error| error.to_string())?;
    let path = journal_path(&app)?;
    let line = serde_json::to_string(&event).map_err(|e| e.to_string())?;
    let mut file = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(&path)
        .map_err(|e| format!("Не удалось открыть журнал: {e}"))?;
    writeln!(file, "{line}").map_err(|e| format!("Не удалось записать в журнал: {e}"))?;
    let _ = app.emit(work_observer::EVENT, event);
    Ok(())
}

#[tauri::command]
fn journal_read(app: tauri::AppHandle, limit: Option<usize>) -> Result<Vec<Value>, String> {
    let path = journal_path(&app)?;
    let text = match std::fs::read_to_string(&path) {
        Ok(t) => t,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(vec![]),
        Err(e) => return Err(format!("Не удалось прочитать журнал: {e}")),
    };
    let mut items: Vec<Value> = text
        .lines()
        .filter_map(|l| serde_json::from_str::<Value>(l).ok())
        .collect();
    let max = limit.unwrap_or(2000);
    if items.len() > max {
        items = items.split_off(items.len() - max);
    }
    Ok(items)
}

#[tauri::command]
fn journal_info(app: tauri::AppHandle) -> Result<String, String> {
    Ok(journal_path(&app)?.to_string_lossy().to_string())
}

// --- Обновление приложения ---

/// Корень данных приложения: рядом с исполняемым файлом, а не на диске разработчика.
pub fn app_root() -> std::path::PathBuf {
    if let Ok(v) = std::env::var("STREAMXR_HOME") {
        if !v.trim().is_empty() { return std::path::PathBuf::from(v); }
    }
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() { return dir.to_path_buf(); }
    }
    std::path::PathBuf::from(".")
}

/// Корень репозитория: переменная, затем запись установки, затем данные приложения.
pub fn repo_root() -> std::path::PathBuf {
    if let Ok(v) = std::env::var("STREAMXR_REPO") {
        if !v.trim().is_empty() { return std::path::PathBuf::from(v); }
    }
    let note = app_root().join("data").join("repo-root.txt");
    if let Ok(v) = std::fs::read_to_string(&note) {
        let p = v.trim().to_string();
        if !p.is_empty() && std::path::Path::new(&p).is_dir() { return std::path::PathBuf::from(p); }
    }
    app_root()
}

/// Каталог релизов рядом с приложением.
pub fn release_dir_str() -> &'static str {
    static DIR: std::sync::OnceLock<String> = std::sync::OnceLock::new();
    DIR.get_or_init(|| app_root().join("release").to_string_lossy().to_string()).as_str()
}

// Группа 3: уровень Модели СТРИМ по оценкам в журнале опыта.
#[derive(Serialize)]
struct StreamLevel {
    level: u8,
    ok: usize,
    fail: usize,
    total: usize,
    next_at: usize,
}

#[tauri::command]
fn journal_level(app: tauri::AppHandle) -> Result<StreamLevel, String> {
    let path = journal_path(&app)?;
    let text = std::fs::read_to_string(&path).unwrap_or_default();
    #[derive(Default)]
    struct Observed {
        useful: bool,
        error: bool,
        started: bool,
        end: String,
        rating: String,
    }
    let mut turns = std::collections::HashMap::<String, Observed>::new();
    for line in text.lines() {
        let Ok(value) = serde_json::from_str::<Value>(line) else { continue };
        let Some(id) = value.get("taskId").and_then(Value::as_str) else { continue };
        let entry = turns.entry(id.to_owned()).or_default();
        let field = |key: &str| value.get(key).and_then(Value::as_str).unwrap_or("");
        match field("type") {
            "request" => entry.started = true,
            "exec" => {
                entry.useful |= field("status") == "ok";
                entry.error |= field("status") == "error";
            }
            "provider_stop" => entry.error = true,
            "decision" if field("kind") == "reject" => entry.error = true,
            "checkpoint" if field("status") != "waiting" => entry.end = field("status").into(),
            "outcome" => entry.rating = field("outcome").into(),
            _ => {}
        }
    }
    let (mut ok, mut fail, mut total) = (0usize, 0usize, 0usize);
    for entry in turns.values().filter(|entry| entry.started) {
        total += 1;
        if entry.rating == "ok" && entry.useful {
            ok += 1;
        } else if entry.rating == "fail" || entry.error || matches!(entry.end.as_str(), "blocked" | "error") {
            fail += 1;
        } else if entry.rating.is_empty() && entry.end == "answered" && entry.useful {
            ok += 1;
        }
    }
    let (level, next_at) = if total >= 1000 {
        (3u8, 1000usize)
    } else if total >= 200 {
        (2u8, 1000usize)
    } else if total >= 20 {
        (1u8, 200usize)
    } else {
        (0u8, 20usize)
    };
    Ok(StreamLevel { level, ok, fail, total, next_at })
}

// B42: заметка релиза и самодиагностика инструментов и связей после установки.
#[tauri::command]
fn release_note() -> Result<String, String> {
    let user = current_user_install();
    let p = release_directory(user).join(if user { "LATEST_USER.json" } else { "LATEST.json" });
    std::fs::read_to_string(&p).map_err(|e| format!("Заметки релиза нет: {e}"))
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct DiagItem {
    id: String,
    ok: bool,
    detail: String,
    hint: String,
}

#[tauri::command]
async fn diagnose(
    app: tauri::AppHandle,
    state: State<'_, mcp::McpState>,
) -> Result<Vec<DiagItem>, String> {
    let mut out = Vec::new();
    let gk = load_credentials().is_ok();
    out.push(DiagItem {
        id: "gigachat".into(),
        ok: gk,
        detail: if gk { "ключ задан".into() } else { "ключ не задан".into() },
        hint: "Откройте «Подключение → GigaChat» и введите ключ авторизации.".into(),
    });
    let rk = router_key().is_ok();
    out.push(DiagItem {
        id: "router".into(),
        ok: rk,
        detail: if rk { "ключ задан".into() } else { "ключ не задан".into() },
        hint: "Откройте «Подключение → RouterAPI» и введите ключ.".into(),
    });
    let ollama = reqwest::Client::builder()
        .timeout(Duration::from_secs(2))
        .build()
        .map_err(|e| e.to_string())?
        .get("http://127.0.0.1:11434/api/version")
        .send()
        .await
        .is_ok();
    out.push(DiagItem {
        id: "ollama".into(),
        ok: ollama,
        detail: if ollama { "доступна".into() } else { "недоступна".into() },
        hint: "Запустите Ollama: локальная модель СТРИМ ищет похожие случаи по опыту.".into(),
    });
    let roots = files::fs_roots_get(app).await.unwrap_or_default();
    out.push(DiagItem {
        id: "roots".into(),
        ok: !roots.is_empty(),
        detail: format!("папок с доступом: {}", roots.len()),
        hint: "«Коннекторы → Доступ к файлам»: выдайте папку проекта.".into(),
    });
    let conns = mcp::mcp_status(state).await.unwrap_or_default();
    out.push(DiagItem {
        id: "mcp".into(),
        ok: true,
        detail: if conns.is_empty() { "программы не подключены".into() } else { format!("подключено: {}", conns.join(", ")) },
        hint: "«Коннекторы»: подключайте Unreal, Blender, Figma по задаче.".into(),
    });
    let release_path = release_directory(current_user_install());
    let rel = std::fs::read_dir(&release_path).is_ok();
    out.push(DiagItem {
        id: "release".into(),
        ok: rel,
        detail: if rel { "папка релизов доступна".into() } else { "папка релизов недоступна".into() },
        hint: format!("Папка обновлений: {}", release_path.display()),
    });
    Ok(out)
}


#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct UpdateInfo {
    current: String,
    available: Option<String>,
    installer: Option<String>,
    automatic: bool,
}

fn version_key(v: &str) -> (u64, u64, u64) {
    let mut it = v.trim().trim_start_matches('v').split('.');
    let a = it.next().and_then(|s| s.parse().ok()).unwrap_or(0);
    let b = it.next().and_then(|s| s.parse().ok()).unwrap_or(0);
    let c = it
        .next()
        .and_then(|s| s.split(|ch: char| !ch.is_ascii_digit()).next()?.parse().ok())
        .unwrap_or(0);
    (a, b, c)
}

fn installer_version(name: &str) -> Option<&str> {
    let version = name.strip_prefix("StreamXR_")?.strip_suffix("_x64-setup.exe")?;
    let parts: Vec<_> = version.split('.').collect();
    (parts.len() == 3
        && parts.iter().all(|part| {
            !part.is_empty()
                && part.bytes().all(|byte| byte.is_ascii_digit())
                && part.parse::<u64>().is_ok()
        }))
    .then_some(version)
}

#[tauri::command]
fn read_build_info(app: tauri::AppHandle) -> Result<serde_json::Value,String> {
    let path = "frontend/src-tauri/tauri.conf.json";
    let bytes=std::fs::read(repo_root().join(path)).map_err(|e|e.to_string())?;
    let cfg:serde_json::Value=serde_json::from_slice(bytes.strip_prefix(&[239,187,191]).unwrap_or(&bytes)).map_err(|e|e.to_string())?;
    let version=cfg["version"].as_str().ok_or("Нет версии в конфигурации")?;
    let dist=cfg["build"]["frontendDist"].as_str().ok_or("Нет frontendDist")?;
    Ok(serde_json::json!({"file":path,"version":version,"installed":app.package_info().version.to_string(),
        "frontendDist":dist,"beforeBuildCommand":cfg["build"]["beforeBuildCommand"],"product":cfg["productName"]}))
}

#[tauri::command]
fn app_version(app: tauri::AppHandle) -> String {
    app.package_info().version.to_string()
}

#[derive(Deserialize)]
struct PublishedRelease {
    version: String,
    tested: bool,
    sha256: String,
    install_scope: Option<String>,
}

fn current_user_install() -> bool {
    if !cfg!(windows) || !profile_suffix().is_empty() || data_dir_override().is_some() {
        return false;
    }
    let Some(local) = std::env::var_os("LOCALAPPDATA") else { return false };
    let expected = std::path::PathBuf::from(local).join("Programs").join("StreamXR").join("streamxr.exe");
    match (std::env::current_exe().and_then(std::fs::canonicalize), expected.canonicalize()) {
        (Ok(running), Ok(installed)) => running == installed,
        _ => false,
    }
}

fn release_directory(current_user: bool) -> std::path::PathBuf {
    if current_user {
        if let Ok(exe) = std::env::current_exe() {
            if let Some(installation) = exe.parent() { return installation.join("data").join("updates"); }
        }
    }
    std::path::PathBuf::from(release_dir_str())
}

fn published_update(current: &str, current_user: bool) -> Option<(PublishedRelease, std::path::PathBuf)> {
    let dir = release_directory(current_user);
    let manifest = if current_user { "LATEST_USER.json" } else { "LATEST.json" };
    let release: PublishedRelease = serde_json::from_str(
        &std::fs::read_to_string(dir.join(manifest)).ok()?,
    ).ok()?;
    let scope = release.install_scope.as_deref().unwrap_or("perMachine");
    let name = format!("StreamXR_{}_x64-setup.exe", release.version);
    if scope != (if current_user { "currentUser" } else { "perMachine" })
        || !release.tested
        || installer_version(&name) != Some(release.version.as_str())
        || version_key(&release.version) <= version_key(current)
        || release.sha256.len() != 64
        || !release.sha256.bytes().all(|byte| byte.is_ascii_hexdigit())
    {
        return None;
    }
    let path = dir.join(name);
    let metadata = std::fs::symlink_metadata(&path).ok()?;
    (metadata.is_file() && metadata.len() > 0).then_some((release, path))
}

#[tauri::command]
fn check_update(app: tauri::AppHandle) -> UpdateInfo {
    let current = app.package_info().version.to_string();
    let automatic = current_user_install();
    match published_update(&current, automatic) {
        Some((release, path)) => UpdateInfo {
            current,
            available: Some(release.version),
            installer: Some(path.to_string_lossy().into_owned()),
            automatic,
        },
        None => UpdateInfo { current, available: None, installer: None, automatic },
    }
}

#[cfg(windows)]
fn launch_update(release: PublishedRelease, path: &std::path::Path, current_user: bool, background: bool) -> Result<(), String> {
    use sha2::{Digest, Sha256};
    use std::io::Read;
    use std::os::windows::ffi::OsStrExt;
    use std::os::windows::fs::OpenOptionsExt;

    #[link(name = "shell32")]
    extern "system" {
        fn ShellExecuteW(
            hwnd: *mut std::ffi::c_void, operation: *const u16, file: *const u16,
            parameters: *const u16, directory: *const u16, show: i32,
        ) -> isize;
    }

    let mut installer = std::fs::OpenOptions::new().read(true).share_mode(1).open(path)
        .map_err(|error| format!("Установщик недоступен: {error}"))?;
    let mut sha = Sha256::new();
    let mut buffer = [0u8; 64 * 1024];
    loop {
        let count = installer.read(&mut buffer).map_err(|error| error.to_string())?;
        if count == 0 { break; }
        sha.update(&buffer[..count]);
    }
    if !format!("{:x}", sha.finalize()).eq_ignore_ascii_case(&release.sha256) {
        return Err("Контрольная сумма установщика не совпала. Проверьте релиз.".into());
    }

    let verb: Vec<u16> = (if current_user { "open" } else { "runas" }).encode_utf16().chain([0]).collect();
    let file: Vec<u16> = path.as_os_str().encode_wide().chain([0]).collect();
    let flags = match (current_user, background) {
        (true, true) => "/S /UPDATE /R /ARGS --background-update",
        (true, false) => "/P /UPDATE /R",
        (false, _) => "/S /UPDATE /R",
    };
    let args: Vec<u16> = flags.encode_utf16().chain([0]).collect();
    let code = unsafe {
        ShellExecuteW(std::ptr::null_mut(), verb.as_ptr(), file.as_ptr(), args.as_ptr(),
                      std::ptr::null(), 1)
    };
    if code <= 32 {
        return Err(format!("Windows не запустила обновление (код {code}). Проверьте разрешение UAC."));
    }
    Ok(())
}

#[tauri::command]
async fn run_installer(app: tauri::AppHandle, path: String, automatic: Option<bool>, detected_at: Option<u64>) -> Result<(), String> {
    #[cfg(windows)]
    {
        if !profile_suffix().is_empty() || data_dir_override().is_some() {
            return Err("Установка недоступна в тестовом профиле.".into());
        }
        let current_user = current_user_install();
        if automatic == Some(true) && !current_user {
            return Err("Автоматическая установка доступна в установке для текущего пользователя.".into());
        }
        let current = app.package_info().version.to_string();
        let (release, expected) = published_update(&current, current_user).ok_or("Нет опубликованного обновления.")?;
        if std::path::Path::new(&path) != expected {
            return Err("Обновление изменилось. Проверьте список версий ещё раз.".into());
        }
        let bridge_guard = figma_bridge::begin_update().map_err(|error| format!("STREAMXR_UPDATE_BUSY: {error}"))?;
        let next = release.version.clone();
        let source = if automatic == Some(true) { "automatic" } else { "manual" };
        let mut event = json!({"kind":"update_install","source":source,"from":current,"to":next,"stage":"requested","t":now_ms()});
        if let Some(detected_at) = detected_at.filter(|_| automatic == Some(true)) {
            event["detectedAt"] = json!(detected_at);
        }
        journal_append(app.clone(), event.clone())?;
        let result = tauri::async_runtime::spawn_blocking(move || launch_update(release, &expected, current_user, automatic == Some(true)))
            .await.map_err(|error| error.to_string()).and_then(|value| value);
        event["stage"] = json!(if result.is_ok() { "launched" } else { "failed" });
        event["t"] = json!(now_ms());
        if let Err(error) = &result {
            event["error"] = json!(error);
        }
        if let Err(error) = journal_append(app.clone(), event) {
            eprintln!("Не удалось сохранить результат запуска обновления: {error}");
        }
        result?;
        // Tauri schedules exit; keep the bridge closed for the remaining lifetime of this process.
        std::mem::forget(bridge_guard);
        app.exit(0);
        Ok(())
    }
    #[cfg(not(windows))]
    {
        let _ = (app, path, automatic, detected_at);
        Err("Этот установщик доступен только на Windows.".into())
    }
}

// Dedicated Windows credential, deliberately separate from model provider credentials.
// Only a normal desktop launch may provision it. Requests must never rotate a key.
fn local_mcp_bearer(provision: bool) -> Result<String, String> {
    let unavailable = "Ключ локального MCP недоступен. Запустите установленный СТРИМ в своей учётной записи.";
    let vault = keyring::Entry::new_with_target("StreamXR.MCP.loopback.v1", "StreamXR", "MCP")
        .map_err(|_| unavailable)?;
    let bytes = match vault.get_secret() {
        Ok(value) => value,
        Err(keyring::Error::NoEntry) if provision => {
            let value = format!("{}{}", uuid::Uuid::new_v4().simple(), uuid::Uuid::new_v4().simple());
            vault.set_secret(value.as_bytes()).map_err(|_| unavailable)?;
            vault.get_secret().map_err(|_| unavailable)?
        }
        Err(_) => return Err(unavailable.into()),
    };
    if bytes.len() != 64 || !bytes.iter().all(u8::is_ascii_hexdigit) {
        return Err("Некорректный ключ локального MCP. Проверьте запись StreamXR.MCP.loopback.v1.".into());
    }
    String::from_utf8(bytes).map_err(|_| unavailable.into())
}

#[tauri::command]
async fn local_bridge_request(window: tauri::WebviewWindow, operation: String, params: Option<Value>) -> Result<Value, String> {
    if window.label() != "main" {
        return Err("Мост доступен из основного окна.".into());
    }
    let client = reqwest::Client::builder()
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .timeout(Duration::from_secs(if operation == "tools/call" { 120 } else { 4 }))
        .build().map_err(|error| error.to_string())?;
    let request = match operation.as_str() {
        "health" => client.get("http://127.0.0.1:8766/health"),
        "log" => client.get("http://127.0.0.1:8766/log"),
        "tools/list" | "tools/call" => {
            if operation == "tools/call" && (!profile_suffix().is_empty() || data_dir_override().is_some()) {
                return Err("Тестовый профиль может только проверить связь с рабочим мостом.".into());
            }
            client.post("http://127.0.0.1:8766/mcp")
                .header("Accept", "application/json")
                .json(&json!({"jsonrpc":"2.0","id":now_ms(),"method":operation,"params":params.unwrap_or_else(||json!({}))}))
        }
        _ => return Err("Неизвестная операция локального моста.".into()),
    };
    request.bearer_auth(local_mcp_bearer(false)?)
        .send().await.map_err(|error| error.to_string())?
        .error_for_status().map_err(|error| error.to_string())?
        .json().await.map_err(|error| error.to_string())
}

#[cfg(windows)]
fn start_installed_mcp(app: &tauri::AppHandle) -> Result<(), String> {
    use std::os::windows::process::CommandExt;
    if !current_user_install() {
        return Ok(());
    }
    let resources = app.path().resource_dir().map_err(|error| error.to_string())?;
    let script = resources.join("resources").join("mcp").join("streamxr_mcp_http.cjs");
    if !script.is_file() {
        return Err("В пакете отсутствует служба MCP.".into());
    }
    let profile = app.path().app_data_dir().map_err(|error| error.to_string())?;
    use sha2::{Digest, Sha256};
    let digest = Sha256::digest(local_mcp_bearer(true)?.as_bytes());
    std::process::Command::new("node.exe")
        .arg(script)
        .env("STREAMXR_MCP_BEARER_SHA256", format!("{digest:x}"))
        .env_remove("STREAMXR_MCP_BEARER")
        .env("STREAMXR_DATA_DIR", profile)
        .env("STREAMXR_DESKTOP_PID", std::process::id().to_string())
        .stdin(std::process::Stdio::null())
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .creation_flags(0x0800_0000)
        .spawn()
        .map_err(|error| error.to_string())?;
    Ok(())
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct AgentStats {
    steps: u64,
    roles: u64,
    last_role: String,
    last_status: String,
    last_ts: String,
}

#[tauri::command]
fn agent_stats() -> AgentStats {
    let path = &app_root().join("logs").join("agent_log.jsonl");
    let mut steps = 0u64;
    let mut roles = std::collections::HashSet::new();
    let mut last = (String::new(), String::new(), String::new());
    if let Ok(text) = std::fs::read_to_string(path) {
        for line in text.lines() {
            if let Ok(v) = serde_json::from_str::<Value>(line) {
                steps += 1;
                let g = |k: &str| v.get(k).and_then(|x| x.as_str()).unwrap_or("").to_string();
                roles.insert(g("role"));
                last = (g("role"), g("status"), g("ts"));
            }
        }
    }
    AgentStats { steps, roles: roles.len() as u64, last_role: last.0, last_status: last.1, last_ts: last.2 }
}

// --- Запуск команд из белого списка ---


// B42: фоновый запуск релизного контура.
fn start_release(package_built: bool) -> Result<String, String> {
    let root_buf = repo_root(); let root = root_buf.as_path();
    let logs = root.join("logs");
    let _ = std::fs::create_dir_all(&logs);
    let log_path = logs.join("dev_release.log");
    let out = std::fs::OpenOptions::new().create(true).append(true).open(&log_path)
        .map_err(|e| format!("Не открыт лог: {e}"))?;
    let err = out.try_clone().map_err(|e| e.to_string())?;
    let mut cmd = std::process::Command::new("python");
    cmd.stdin(std::process::Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    cmd.arg("dev_release.py");
    if package_built { cmd.arg("--package-built"); }
    cmd.current_dir(root)
        .env("PYTHONUTF8", "1")
        .stdin(std::process::Stdio::null())
        .stdout(out)
        .stderr(err);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    cmd.spawn().map_err(|e| format!("Не удалось запустить dev_release.py: {e}"))?;
    Ok(format!(
        "Релизный контур запущен в фоне (сборка идёт несколько минут). Ход: {}. По окончании здесь появится сообщение о релизе.",
        log_path.display()
    ))
}

// These are complete commands. Changes to the repository or releases require a separate capability.
fn shell_operation(command: &str) -> Option<&'static str> {
    match command {
        "python -V" | "git status" | "git status --porcelain" | "git status --short" |
        "git branch --show-current" | "git rev-parse HEAD" | "git rev-parse --abbrev-ref HEAD" |
        "git log -1 --oneline" | "git log -5 --oneline" | "git diff --stat" | "git diff --check" =>
            Some("inspect"),
        "python scripts/stream_release.py verify" | "python verify_python.py" |
        "python check_project.py" | "python ai_harness.py state" | "python repo_hygiene.py --brief" |
        "python backlog.py next" | "python backlog.py resume" |
        "cargo check" | "cargo test --lib" | "npm run build" => Some("verify"),
        "python dev_release.py" | "python dev_release.py --package-built" => Some("release"),
        _ => None,
    }
}

#[test]
fn shell_uses_exact_recipes() {
    assert_eq!(shell_operation("python -V"),Some("inspect"));
    assert_eq!(shell_operation("git status --porcelain"),Some("inspect"));
    for command in ["python -V extra", "git log anything", "python dev_release.py extra",
                    "git status\nnext", "git add .", "python -m pip", "npm run any"] {
        assert!(shell_operation(command).is_none());
    }
}

fn installed_asset(root: &std::path::Path, name: &str, expected: &str) -> Value {
    use sha2::{Digest, Sha256};
    let path = root.join(name);
    match std::fs::read(&path) {
        Ok(bytes) => {
            let actual = format!("{:x}", Sha256::digest(bytes));
            json!({"path":path,"status":if actual == expected {"verified"} else {"mismatch"},
                "expectedSha256":expected,"actualSha256":actual})
        }
        Err(error) => json!({"path":path,"status":if error.kind() == std::io::ErrorKind::NotFound {"missing"} else {"unreadable"},
            "expectedSha256":expected,"error":error.to_string()}),
    }
}

#[cfg(test)]
#[test]
fn devops_checks_actual_installed_bytes() {
    let root = tempfile::tempdir().unwrap();
    let expected = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";
    assert_eq!(installed_asset(root.path(), "asset", expected)["status"], "missing");
    std::fs::write(root.path().join("asset"), b"abc").unwrap();
    assert_eq!(installed_asset(root.path(), "asset", expected)["status"], "verified");
    std::fs::write(root.path().join("asset"), b"def").unwrap();
    assert_eq!(installed_asset(root.path(), "asset", expected)["status"], "mismatch");
}

fn release_assets(resources: &std::path::Path) -> [Value; 5] {
    [
        installed_asset(resources, "plugins/figma/code.js", env!("STREAMXR_BRIDGE_CODE_SHA256")),
        installed_asset(resources, "plugins/figma/ui.html", env!("STREAMXR_BRIDGE_UI_SHA256")),
        installed_asset(resources, "plugins/figma/manifest.json", env!("STREAMXR_BRIDGE_MANIFEST_SHA256")),
        installed_asset(resources, "brand/stream-mark.ico", env!("STREAMXR_ICON_SHA256")),
        installed_asset(resources, "bridge/streamxr-figma-startup.exe", env!("STREAMXR_FIGMA_STARTUP_SHA256")),
    ]
}

fn watch_installed_release(app: &tauri::AppHandle) -> Result<(), String> {
    let custom_install = !cfg!(debug_assertions) && std::env::current_exe()
        .is_ok_and(|exe| exe.with_file_name("uninstall.exe").is_file());
    if !current_user_install() && !custom_install { return Ok(()); }
    let resources = app.path().resource_dir().map_err(|error| error.to_string())?.join("resources");
    let assets = release_assets(&resources);
    let passed = assets.iter().all(|item| item["status"] == "verified");
    let state = json!({"version":env!("CARGO_PKG_VERSION"),"files":assets});
    let marker = journal_path(app)?.with_file_name("devops-release-check.json");
    let previous = std::fs::read(&marker).ok().and_then(|bytes| serde_json::from_slice::<Value>(&bytes).ok());
    if previous.as_ref() != Some(&state) {
        let timestamp = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)
            .map_err(|error| error.to_string())?.as_millis() as u64;
        journal_append(app.clone(), json!({"t":timestamp,"type":"exec","agent":"devops","connector":"ui",
            "tool":"installation_report","label":"DevOps · проверка ресурсов установки",
            "status":if passed {"ok"} else {"error"},"result":state,"changed":false}))?;
        core_store::atomic(&marker, &serde_json::to_vec(&state).map_err(|error| error.to_string())?)?;
    }
    Ok(())
}

#[tauri::command]
async fn installation_report(app: tauri::AppHandle) -> Result<Value, String> {
    let repo = std::path::Path::new(release_dir_str()).parent().ok_or("Нет пути к репозиторию")?;
    let config_path = repo.join("frontend/src-tauri/tauri.conf.json");
    let config: Option<Value> = std::fs::read(&config_path).ok().and_then(|data| serde_json::from_slice(&data).ok());
    let info = stream_core::sx_core_info(app.clone())?;
    let (branch, status) = if config.is_some() {
        (shell_run(app.clone(), "git rev-parse --abbrev-ref HEAD".into()).await, shell_run(app.clone(), "git status --porcelain".into()).await)
    } else { (Ok(String::new()), Ok(String::new())) };
    let resources = app.path().resource_dir().map_err(|e| e.to_string())?.join("resources");
    let artifacts = release_assets(&resources);
    let path = resources.join("mcp/streamxr_mcp_http.cjs");
    let recent = journal_read(app, Some(250))?;
    let errors: Vec<_> = recent.iter().rev().filter(|e| e["type"] == "exec" && e["status"] == "error").take(8)
        .map(|e| json!({"at":e["t"], "turn":e["taskId"], "operation":e["tool"], "connector":e["connector"]})).collect();
    Ok(json!({"executable":info["executable"],"runningVersion":info["version"],"pid":std::process::id(),
        "knowledge":info["path"],"journal":info["journalPath"],"mcpResource":path,"mcpResourceExists":path.is_file(),
        "repository":repo,"sourceConfig":config_path,"sourceVersion":config.as_ref().and_then(|value| value.get("version")),
        "branch":branch.as_deref().ok().and_then(|s| s.strip_prefix("[код 0]\n")).map(str::trim),
        "statusRead":status.as_deref().is_ok_and(|s| s.starts_with("[код 0]\n")),
        "dirty":status.as_deref().ok().and_then(|s| s.strip_prefix("[код 0]\n")).map(|s| !s.trim().is_empty()),
        "releaseResourcesVerified":artifacts.iter().all(|item| item["status"] == "verified"),"releaseResources":artifacts,
        "recentEvents":recent.len(),"failedOperations":errors}))
}

#[tauri::command]
async fn shell_run(app: tauri::AppHandle, command: String) -> Result<String, String> {
    let cmd = command.trim().to_string();
    let operation = shell_operation(&cmd);
    core_gate::authorize(&app, "app-agent", "shell_run", operation)?;
    if operation.is_none() { return Err("Нет такого шаблона команды.".into()); }
    // B42: релиз собирается долго, поэтому запускается отдельным процессом.
    if cmd == "python dev_release.py" || cmd == "python dev_release.py --package-built" {
        return start_release(cmd.ends_with("--package-built"));
    }
    let mut it = cmd.split_whitespace();
    let prog = match it.next() {
        Some(p) => p.to_string(),
        None => return Err("Не разобрать команду.".into()),
    };
    let args: Vec<String> = it.map(|s| s.to_string()).collect();
    let mut proc = tokio::process::Command::new(&prog);
    proc.args(&args)
        .current_dir(repo_root())
        .stdin(std::process::Stdio::null())
        .kill_on_drop(true);
    #[cfg(windows)]
    proc.creation_flags(0x0800_0000);
    let out = match tokio::time::timeout(Duration::from_secs(180), proc.output()).await {
        Ok(Ok(o)) => o,
        Ok(Err(e)) => return Err(format!("Не удалось запустить «{prog}»: {e}")),
        Err(_) => return Err("Команда не завершилась за 180 секунд.".into()),
    };
    let mut text = String::from_utf8_lossy(&out.stdout).to_string();
    let err = String::from_utf8_lossy(&out.stderr);
    if !err.trim().is_empty() {
        if !text.is_empty() {
            text.push('\n');
        }
        text.push_str(&err);
    }
    let code = out.status.code().unwrap_or(-1);
    if text.chars().count() > 4000 {
        text = text.chars().take(4000).collect::<String>() + "\n... (обрезано)";
    }
    Ok(format!("[код {code}]\n{text}"))
}

#[tauri::command]
async fn github_accounts() -> Result<Vec<String>, String> {
    let output = tokio::task::spawn_blocking(|| {
        std::process::Command::new("git")
            .args(["credential-manager", "github", "list", "--no-ui"])
            .output()
    })
    .await
    .map_err(|_| "Не удалось проверить вход GitHub.".to_string())?
    .map_err(|_| "Git или Git Credential Manager не найден. Установите Git for Windows с Credential Manager.".to_string())?;
    if !output.status.success() {
        return Err("Не удалось получить список учётных записей GitHub.".into());
    }
    let text = String::from_utf8_lossy(&output.stdout);
    let accounts = text
        .lines()
        .map(str::trim)
        .filter(|line| !line.is_empty() && line.len() <= 39 && line.chars().all(|c| c.is_ascii_alphanumeric() || c == '-'))
        .map(str::to_string)
        .collect();
    Ok(accounts)
}

#[tauri::command]
async fn github_login() -> Result<(), String> {
    let output = tokio::task::spawn_blocking(|| {
        std::process::Command::new("git")
            .args(["credential-manager", "github", "login", "--browser"])
            .output()
    })
    .await
    .map_err(|_| "Не удалось завершить вход GitHub.".to_string())?
    .map_err(|_| "Git или Git Credential Manager не найден. Установите Git for Windows с Credential Manager.".to_string())?;
    if output.status.success() {
        Ok(())
    } else {
        Err("Вход GitHub не завершён. Закончите авторизацию в браузере и повторите попытку.".into())
    }
}

#[tauri::command]
async fn github_logout(account: String) -> Result<(), String> {
    let account = account.trim().to_string();
    if account.is_empty() || account.len() > 39 || !account.chars().all(|c| c.is_ascii_alphanumeric() || c == '-') {
        return Err("Некорректное имя учётной записи GitHub.".into());
    }
    let output = tokio::task::spawn_blocking(move || {
        std::process::Command::new("git")
            .args(["credential-manager", "github", "logout", &account, "--no-ui"])
            .output()
    })
    .await
    .map_err(|_| "Не удалось отключить учётную запись GitHub.".to_string())?
    .map_err(|_| "Git или Git Credential Manager не найден.".to_string())?;
    if output.status.success() {
        Ok(())
    } else {
        Err("Не удалось отключить выбранную учётную запись GitHub.".into())
    }
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let mut args = std::env::args_os().skip(1);
    if args.next().as_deref() == Some(std::ffi::OsStr::new("--screen-png")) {
        if let Err(error) = screen::export(args.collect()) {
            eprintln!("{error}");
            std::process::exit(1);
        }
        return;
    }
    let dashboard_only = std::env::args_os().any(|arg| arg == "--learning-dashboard");
    let background = std::env::args_os().any(|arg| arg == "--started-for-figma" || arg == "--background-update");
    #[cfg(windows)]
    let _primary = if !dashboard_only && current_user_install() {
        match figma_startup::primary(!background) {
            Ok(Some(guard)) => Some(guard),
            Ok(None) => return,
            Err(error) => { eprintln!("Ошибка проверки запущенного СТРИМа: {error}"); return; }
        }
    } else { None };
    let mut context = tauri::generate_context!();
    #[cfg(windows)]
    installed_data::configure(&mut context);
    if dashboard_only {
        if let Some(window) = context.config_mut().app.windows.iter_mut().find(|w| w.label == "main") {
            window.url = tauri::WebviewUrl::App("index.html?view=learning-dashboard".into());
            window.title = "Обучение ядра · СТРИМ".into();
            window.decorations = true;
        }
    }
    if background {
        if let Some(window) = context.config_mut().app.windows.iter_mut().find(|w| w.label == "main") {
            window.focus = false;
        }
    }
    tauri::Builder::default()
        .manage(TokenCache::default())
        .manage(project_knowledge::Selection::default())
        .manage(work_observer::Observer::default())
        .manage(study_runtime::StudyRuntime::default())
        .manage(study_control::ControlRuntime::default())
        .setup(move |app| {
            if dashboard_only { return Ok(()); }
            let handle = app.handle();
            figma_bridge::attach_activity_source(handle);
            #[cfg(windows)]
            figma_bridge::watch_installed(handle);
            #[cfg(windows)]
            std::thread::spawn(roy_brain::resume_saved);
            editor_bridge::serve_editors(app.handle().clone());
            std::thread::spawn(|| { if let Err(error) = editor_bridge::sync_registry() { eprintln!("Реестр редакторов: {error}"); } });
            if let Err(error) = figma_startup::resume() {
                eprintln!("Автозапуск Bridge: {error}");
            }
            // Сначала переносим обученный профиль, затем добавляем отсутствующие базовые записи.
            if let Err(error) = core_store::initialize(handle) {
                eprintln!("Не удалось открыть собственное хранилище знаний: {error}");
            }
            match stream_core::sx_agents(handle.clone()) {
                Ok(agents) if agents.iter().any(|agent| agent.id == "devops" && agent.enabled) => {
                    if let Err(error) = watch_installed_release(handle) {
                        eprintln!("DevOps: проверка ресурсов установки недоступна: {error}");
                    }
                }
                Err(error) => eprintln!("Не удалось открыть библиотеку агентов: {error}"),
                Ok(_) => {}
            }
            if let Err(error) = stream_core::sx_skills(handle.clone()) {
                eprintln!("Не удалось открыть библиотеку навыков: {error}");
            }
            match figma_course::selected(handle) {
                Ok(true) => figma_course::resume(handle),
                Ok(false) => {
                    if let Err(error) = study_runtime::resume(handle) {
                        eprintln!("Не удалось восстановить учебный маршрут: {error}");
                    }
                    if let Err(error) = study_control::resume(handle) {
                        eprintln!("Не удалось восстановить контроль усвоения: {error}");
                    }
                }
                Err(error) => eprintln!("Не удалось прочитать учебный маршрут: {error}"),
            }
            #[cfg(windows)]
            if let Err(error) = start_installed_mcp(handle) {
                eprintln!("Не удалось запустить установленный MCP: {error}");
            }
            // В тестовом профиле окно подписано, чтобы не путать с установленным приложением.
            if !profile_suffix().is_empty() {
                if let Some(w) = app.get_webview_window("main") {
                    let _ = w.set_title("StreamXR (тест)");
                }
            }
            Ok(())
        })
        .manage(mcp::McpState::default())
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::Destroyed = event {
                if window.label() == work_observer::WINDOW {
                    if let Some(state) = window.app_handle().try_state::<work_observer::Observer>() {
                        state.clear();
                    }
                } else if window.label() == "main" {
                    if let Some(dashboard) = window.app_handle().get_webview_window("learning-dashboard") {
                        let _ = dashboard.close();
                    }
                    if let Some(source) = window.app_handle().get_webview_window(work_observer::SOURCE_WINDOW) {
                        let _ = source.close();
                    }
                    if let Some(observer) = window.app_handle().get_webview_window(work_observer::WINDOW) {
                        let _ = observer.close();
                    }
                    if let Some(state) = window.app_handle().try_state::<mcp::McpState>() {
                        mcp::kill_all(&state);
                    }
                }
            }
        })
        .manage(SxPulls::default())

        .invoke_handler(dispatch_guard::guard(tauri::generate_handler![core_live::sx_equip, core_live::sx_live_arsenal, 
            diagnose,
            release_note,
            agent_stats,
            shell_run,
            github_accounts,
            github_login,
            github_logout,
            save_credentials,
            connection_status,
            clear_credentials,
            gigachat_chat,
            save_router_key,
            router_status,
            clear_router_key,
            router_chat,
            router_models,
            save_chad_key,
            chad_status,
            clear_chad_key,
            chad_chat,
            chad_models,
            save_yandex_key,
            yandex_status,
            yandex_folder,
            clear_yandex_key,
            yandex_chat,
            yandex_models,
            sx_ollama_chat,
            project_knowledge::knowledge_select_project,
            project_knowledge::knowledge_read,
            project_knowledge::knowledge_write,
            project_knowledge::knowledge_list,
            project_knowledge::knowledge_export,
            core_store::sx_knowledge_info,
            core_store::sx_knowledge_list,
            core_store::sx_knowledge_read,
            core_store::sx_knowledge_export,
            core_store::sx_knowledge_import,
            voice::sx_voice_cancel,
            voice::sx_voice_dictate,
            core_store::sx_chat_sessions,
            core_store::sx_chat_save,
            core_store::sx_project_bind,
            core_store::sx_project_read,
            core_store::sx_project_write,
            core_store::sx_workspace_history, core_store::sx_workspace_version,
            core_store::sx_workspace_identity, core_store::sx_workspace_set_editors,
            core_store::sx_mcp_profiles, core_store::sx_mcp_poll, core_store::sx_mcp_waiting, core_store::sx_codex_models, sx_cancel_chat, sx_local_turn, roy_brain::sx_roy_brain, codex_chat::sx_qwen_login, codex_chat::codex_reply, codex_chat::cancel_codex_reply,
            core_store::sx_mcp_finish, core_store::sx_execution_trace, core_store::sx_verify_restore, core_store::sx_backlog_compare,
            stream_core::sx_agents,
            stream_core::sx_agent_save,
            stream_core::sx_agent_toggle,
            stream_core::sx_agent_remove,
            stream_core::sx_agents_reset,
            stream_core::sx_agent_import,
            stream_core::sx_models,
            stream_core::sx_model_save,
            stream_core::sx_skills,
            stream_core::sx_skill_get,
            stream_core::sx_skill_save,
            stream_core::sx_skill_remove,
            stream_core::sx_decision_log,
            stream_core::sx_decisions,
            stream_core::sx_core_info,
            sx_ollama_list,
            sx_ollama_pull,
            sx_ollama_pull_status,
            sx_ollama_pull_cancel,
            sx_ollama_delete,
            sx_ollama_show,
            sx_ollama_load,
            sx_ollama_probe,
            sx_ollama_tags,
            web_search,
            mcp::mcp_connect,
            mcp::mcp_disconnect,
            local_bridge_request,
            mcp::mcp_status,
            mcp::mcp_tools,
            mcp::mcp_call,
            journal_append,
            journal_level,
            journal_read,
            learning_day::learning_dashboard_day, learning_dashboard::learning_dashboard_snapshot, learning_dashboard::learning_dashboard_diagrams,
            learning_dashboard::learning_dashboard_reference, learning_dashboard::learning_dashboard_open, learning_dashboard::learning_dashboard_development,
            work_observer::work_observer_open,
            work_observer::work_observer_scope,
            work_observer::work_editor_windows,
            work_observer::work_editor_preview,
            work_observer::work_source_open,
            figma_course::figma_course_runtime,
            figma_course::figma_course_start,
            figma_course::figma_course_pause,
            figma_course::figma_course_show, figma_course::figma_course_open_source, figma_course::figma_course_retry_review,
            figma_course::study_sources_report, figma_course::study_source_add,
            core_gate::core_gate_check, core_gate::core_gate_registry, core_gate::core_policy_revision, core_gate::core_gate_grant_editor_access,
            figma_course::lesson_report,
            figma_course::lesson_accept,
            figma_course::lesson_review,
            editor_bridge::editor_plan_sessions, editor_bridge::editor_call_planned,
            figma_course::learning_kickstart, figma_course::learning_trace,
            editor_bridge::editor_discover, editor_bridge::editor_launch, editor_bridge::editor_connect, editor_bridge::editor_selftest, editor_bridge::editor_projects, editor_bridge::editor_tools, editor_bridge::editor_tool, editor_bridge::editor_new_project, editor_bridge::editor_call, editor_bridge::editor_probe, editor_bridge::editor_registry, editor_bridge::editor_sessions, editor_bridge::plugin_state, editor_bridge::plugin_activity, editor_bridge::core_pulse, core_policy::core_policy_report, core_ontology::core_ontology, cloud_connectors::cloud_list, cloud_connectors::cloud_save, cloud_connectors::cloud_remove, cloud_connectors::cloud_probe, cloud_connectors::cloud_chat, cloud_connectors::cloud_presets, cloud_connectors::cloud_detect_local, model_trace::model_trace_record, model_trace::model_trace_read, model_trace::model_learn, task_runner::task_preflight, task_runner::task_repair_plan, task_runner::task_verdict, task_runner::task_envelope, task_runner::task_envelope_check, task_runner::task_contrast, task_runner::task_promote, task_runner::task_attempt, drawing::drawing_read, drawing::drawing_build, drawing::drawing_open, core_ontology::ontology_skill, core_ontology::ontology_check_plan, core_graph::core_graph, editor_bridge::plugin_refresh,
            figma_course::learning_promote_targets, figma_course::learning_route_passages,
            figma_course::learning_view,
            figma_course::course_research_step,
            core_self::core_self, core_self::core_self_facts, core_self::core_self_report,
            figma_course::study_brief_create, figma_course::study_brief_list, figma_course::study_brief_place, figma_course::study_brief_start, figma_course::study_place_options, figma_course::study_plan_create, figma_course::study_plan_list, figma_course::study_plan_start,
            figma_course::study_subscribe, figma_course::study_check_updates,
            figma_course::learning_context, figma_course::core_architecture,
            learning_nav::learning_open, learning_nav::learning_open_browser,
            figma_startup::figma_autostart_status, figma_startup::figma_autostart_set,
            study_runtime::study_status,
            study_runtime::study_start,
            study_control::study_control_status,
            study_control::study_control_start,
            journal_info,
            installation_report,
            local::local_status,
            local::local_embed,
            local::local_chat,
            files::fs_roots_get,
            files::fs_root_add,
            files::fs_root_remove,
            files::fs_root_set_write,
            files::fs_tools,
            files::fs_call,
    screen::screen_list,
    screen::screen_capture,
    screen::screen_selfcheck,
    screen::asis_reference,
    screen::asis_window,
    screen::asis_compare,
    screen::asis_prune,
    screen::asis_atlas_previous,screen::asis_atlas_sheet,
            read_build_info,
            app_version,
            check_update,
            run_installer,
        figma_bridge::figma_tools, figma_bridge::figma_call, figma_bridge::figma_bridge_status, figma_bridge::figma_bridge_start,
        figma_bridge::figma_open_desktop,
        figma_bridge::figma_activate_plugin,
        sx_system::sxl_sysinfo, sx_system::sxl_web_get, sx_system::sxl_pull, sx_system::sxl_gpu_now, sx_system::sxl_ollama,
        ollama_tools::xr_ollama_pull,
        ollama_tools::xr_view_read,
        ollama_tools::xr_concepts_list,
        ollama_tools::xr_view_latest,
        local::ollama_chat,
    ]))
        .run(context)
        .expect("error while running StreamXR");
}

mod figma_bridge;
mod editor_bridge;
mod roy_editor_guard;
mod core_policy;
mod core_ontology;
mod cloud_connectors;
mod drawing;
mod model_trace;
mod task_runner;
mod core_graph;
mod core_live;
#[cfg(windows)]
mod figma_menu;
#[cfg(windows)]
mod installed_data;

mod sx_system;


#[cfg(test)]
mod vision_tests {
    use super::attach_images;
    use serde_json::json;

    #[test]
    fn images_land_on_the_last_user_message() {
        let mut m = vec![
            json!({"role":"system","content":"правила"}),
            json!({"role":"user","content":"первый"}),
            json!({"role":"assistant","content":"ответ"}),
            json!({"role":"user","content":"прочти чертёж"}),
        ];
        attach_images(&mut m, &["QUJD".to_string()]);
        assert_eq!(m[3]["images"][0], "QUJD");
        assert!(m[0].get("images").is_none(), "системное не трогается");
        assert!(m[1].get("images").is_none(), "раннее не трогается");
    }

    #[test]
    fn empty_images_change_nothing() {
        let mut m = vec![json!({"role":"user","content":"текст"})];
        attach_images(&mut m, &[]);
        assert!(m[0].get("images").is_none());
    }
}
