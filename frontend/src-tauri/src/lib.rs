use serde::{Deserialize, Serialize};
use regex::Regex;
use serde_json::{json, Value};
use std::error::Error;
use std::sync::Mutex;
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use tauri::{Manager, State};

mod ollama_tools;
mod files;
mod screen;
mod local;
mod stream_core;
mod mcp;

const OAUTH_URL: &str = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth";
const API_URL: &str = "https://api.giga.chat/v1/chat/completions";
const DEFAULT_MODEL: &str = "GigaChat-3-Ultra";
const KEYRING_SERVICE: &str = "StreamXR";
const KEYRING_USER: &str = "gigachat";
const ROUTER_BASE: &str = "https://routerapi.ru/api/v1";
const KEYRING_USER_ROUTER: &str = "routerapi";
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
async fn gigachat_chat(
    messages: Vec<ChatMessage>,
    model: Option<String>,
    cache: State<'_, TokenCache>,
) -> Result<ChatReply, String> {
    let creds = load_credentials()?;
    let client = build_client(&creds)?;
    let model = model.unwrap_or_else(|| DEFAULT_MODEL.to_string());

    for attempt in 0..2 {
        let token = get_token(&client, &creds, &cache).await?;
        let resp = client
            .post(API_URL)
            .bearer_auth(&token)
            .header("Accept", "application/json")
            .json(&json!({ "model": model, "messages": gigachat_messages(&messages) }))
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
}

// ---------- RouterAPI (OpenAI-совместимый: https://routerapi.ru/api/v1) ----------

fn router_entry() -> Result<keyring::Entry, String> {
    keyring::Entry::new(&keyring_service(), KEYRING_USER_ROUTER).map_err(|e| e.to_string())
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

#[tauri::command]
async fn sx_ollama_tags() -> Result<SxOllamaTags, String> {
    let client = reqwest::Client::builder()
        .timeout(std::time::Duration::from_secs(5))
        .build()
        .map_err(|e| e.to_string())?;
    match client.get("http://127.0.0.1:11434/api/tags").send().await {
        Ok(r) => {
            let v: serde_json::Value = r.json().await.map_err(|e| e.to_string())?;
            let models = v
                .get("models")
                .and_then(|x| x.as_array())
                .map(|arr| {
                    arr.iter()
                        .filter_map(|m| m.get("name").and_then(|n| n.as_str()).map(String::from))
                        .collect()
                })
                .unwrap_or_default();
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

#[tauri::command]
async fn sx_ollama_chat(
    messages: Vec<ChatMessage>,
    model: String,
    max_tokens: Option<u32>,
) -> Result<ChatReply, String> {
    let model = model.trim().to_string();
    if model.is_empty() {
        return Err("Не выбрана локальная модель Ollama.".into());
    }
    let msgs: Vec<serde_json::Value> = messages
        .iter()
        .map(|m| serde_json::json!({ "role": m.role, "content": m.content }))
        .collect();
    let mut body = serde_json::json!({
        "model": model,
        "messages": msgs,
        "stream": false,
        "think": false,
        "options": { "num_ctx": 16384, "num_predict": max_tokens.unwrap_or(8192).clamp(128, 8192), "temperature": 0.2 }
    });
    let client = reqwest::Client::builder()
        .timeout(std::time::Duration::from_secs(600))
        .build()
        .map_err(|e| e.to_string())?;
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
    let v: serde_json::Value =
        serde_json::from_str(&raw).map_err(|e| format!("Не разобран ответ Ollama: {e}"))?;
    let mut content = v
        .pointer("/message/content")
        .and_then(|c| c.as_str())
        .unwrap_or("")
        .to_string();
    if content.trim().is_empty() {
        let thinking = v
            .pointer("/message/thinking")
            .and_then(|c| c.as_str())
            .unwrap_or("");
        if !thinking.trim().is_empty() {
            content = thinking.to_string();
        }
    }
    if content.trim().is_empty() {
        let reason = v.get("done_reason").and_then(|x| x.as_str()).unwrap_or("не указан");
        let snippet: String = raw.chars().take(300).collect();
        return Err(format!("Ollama вернула пустой ответ (done_reason: {reason}). Проверьте, что модель загружена, и повторите. Ответ: {snippet}"));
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
async fn router_chat(messages: Vec<ChatMessage>, model: String) -> Result<ChatReply, String> {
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
    let path = journal_path(&app)?;
    let line = serde_json::to_string(&event).map_err(|e| e.to_string())?;
    let mut file = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(&path)
        .map_err(|e| format!("Не удалось открыть журнал: {e}"))?;
    writeln!(file, "{line}").map_err(|e| format!("Не удалось записать в журнал: {e}"))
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

const RELEASE_DIR: &str = r"D:\XR\StreamXR\release";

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
    let (mut ok, mut fail, mut total) = (0usize, 0usize, 0usize);
    for line in text.lines() {
        if line.trim().is_empty() {
            continue;
        }
        let v: Value = match serde_json::from_str(line) {
            Ok(x) => x,
            Err(_) => continue,
        };
        if v.get("type").and_then(|t| t.as_str()) == Some("outcome") {
            total += 1;
            match v.get("outcome").and_then(|o| o.as_str()) {
                Some("ok") => ok += 1,
                Some("fail") => fail += 1,
                _ => {}
            }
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
    let p = std::path::Path::new(RELEASE_DIR).join("LATEST.json");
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
    let rel = std::fs::read_dir(RELEASE_DIR).is_ok();
    out.push(DiagItem {
        id: "release".into(),
        ok: rel,
        detail: if rel { "папка релизов доступна".into() } else { "папка релизов недоступна".into() },
        hint: "Проверьте путь D:\\XR\\StreamXR\\release.".into(),
    });
    Ok(out)
}


#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct UpdateInfo {
    current: String,
    available: Option<String>,
    installer: Option<String>,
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

#[tauri::command]
fn app_version(app: tauri::AppHandle) -> String {
    app.package_info().version.to_string()
}

#[tauri::command]
fn check_update(app: tauri::AppHandle) -> UpdateInfo {
    let current = app.package_info().version.to_string();
    let cur = version_key(&current);
    let mut best: Option<(String, String)> = None;
    if let Ok(entries) = std::fs::read_dir(RELEASE_DIR) {
        for e in entries.flatten() {
            let name = e.file_name().to_string_lossy().to_string();
            if !name.starts_with("StreamXR_") || !name.to_lowercase().ends_with(".exe") {
                continue;
            }
            let ver = name
                .trim_start_matches("StreamXR_")
                .split('_')
                .next()
                .unwrap_or("")
                .to_string();
            if ver.is_empty() {
                continue;
            }
            let key = version_key(&ver);
            let better = key > cur
                && best.as_ref().map(|(v, _)| key > version_key(v)).unwrap_or(true);
            if better {
                best = Some((ver, e.path().to_string_lossy().to_string()));
            }
        }
    }
    match best {
        Some((ver, path)) => UpdateInfo { current, available: Some(ver), installer: Some(path) },
        None => UpdateInfo { current, available: None, installer: None },
    }
}

#[tauri::command]
fn run_installer(path: String) -> Result<(), String> {
    let file = std::path::PathBuf::from(&path)
        .canonicalize()
        .map_err(|e| format!("Установщик не найден: {e}"))?;
    let root = std::path::Path::new(RELEASE_DIR)
        .canonicalize()
        .map_err(|e| format!("Папка релизов недоступна: {e}"))?;
    if !file.starts_with(&root) {
        return Err("Установщик вне папки релизов.".into());
    }
    let is_exe = file
        .extension()
        .and_then(|e| e.to_str())
        .map(|e| e.eq_ignore_ascii_case("exe"))
        .unwrap_or(false);
    if !is_exe {
        return Err("Это не .exe.".into());
    }
    // B42: установка per-machine (C:\Program Files) требует прав администратора: окно UAC.
    let shown = file.to_string_lossy().trim_start_matches(r"\\?\").replace("'", "''");
    std::process::Command::new("powershell")
        .args([
            "-NoProfile",
            "-WindowStyle",
            "Hidden",
            "-Command",
            &format!("Start-Process -FilePath '{shown}' -Verb RunAs"),
        ])
        .spawn()
        .map_err(|e| format!("Не удалось запустить установщик: {e}"))?;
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
    let path = std::path::Path::new(r"D:\XR\StreamXR\logs\agent_log.jsonl");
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
fn start_release() -> Result<String, String> {
    let root = std::path::Path::new(r"D:\XR\StreamXR");
    let logs = root.join("logs");
    let _ = std::fs::create_dir_all(&logs);
    let log_path = logs.join("dev_release.log");
    let out = std::fs::File::create(&log_path).map_err(|e| format!("Не создан лог: {e}"))?;
    let err = out.try_clone().map_err(|e| e.to_string())?;
    let mut cmd = std::process::Command::new("python");
    cmd.arg("dev_release.py")
        .current_dir(root)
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

const SHELL_ALLOW: [&str; 30] = [
    "python verify_python.py",
    "python programs.py",
    "python check_project.py",
    "python backlog.py",
    "python -m py_compile",
    "git status",
    "git log",
    "git diff",
    "cargo check",
    "python dev_release.py",
    "python repo_hygiene.py",
    "python ai_harness.py",
    "python mistakes.py",
    "python stream_self.py",
    "python stream_selfknowledge.py",
    "python auto_builder.py",
    "python stream_status.py",
    "python repo_warden.py",
    "python -m pytest",
    "python -V",
    "python -m pip",
    "git fetch",
    "git rev-parse",
    "git branch",
    "git show",
    "git add",
    "git commit",
    "cargo test",
    "cargo build",
    "npm run",
];

#[tauri::command]
async fn shell_run(command: String) -> Result<String, String> {
    let cmd = command.trim().to_string();
    if cmd.is_empty() {
        return Err("Пустая команда.".into());
    }
    if cmd.contains('|') || cmd.contains('>') || cmd.contains('&') || cmd.contains(';')
        || cmd.contains('\n') || cmd.contains("--output")
    {
        return Err("Символы | > & ; , перевод строки и --output запрещены.".into());
    }
    let allowed = SHELL_ALLOW
        .iter()
        .any(|p| cmd == *p || cmd.starts_with(&format!("{p} ")));
    if !allowed {
        return Err(format!("Команда не в белом списке: {cmd}"));
    }
    // B42: релиз собирается долго, поэтому запускается отдельным процессом.
    if cmd == "python dev_release.py" {
        return start_release();
    }
    let mut it = cmd.split_whitespace();
    let prog = match it.next() {
        Some(p) => p.to_string(),
        None => return Err("Не разобрать команду.".into()),
    };
    let args: Vec<String> = it.map(|s| s.to_string()).collect();
    let mut proc = tokio::process::Command::new(&prog);
    proc.args(&args)
        .current_dir(r"D:\XR\StreamXR")
        .stdin(std::process::Stdio::null());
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

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .manage(TokenCache::default())
        .setup(|app| {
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
                if let Some(state) = window.app_handle().try_state::<mcp::McpState>() {
                    mcp::kill_all(&state);
                }
            }
        })
        .manage(SxPulls::default())
        .manage(screen::ScreenState::default())
        .invoke_handler(tauri::generate_handler![
            diagnose,
            release_note,
            agent_stats,
            shell_run,
            save_credentials,
            connection_status,
            clear_credentials,
            gigachat_chat,
            save_router_key,
            router_status,
            clear_router_key,
            router_chat,
            router_models,
            sx_ollama_chat,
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
            mcp::mcp_status,
            mcp::mcp_tools,
            mcp::mcp_call,
            journal_append,
            journal_level,
            journal_read,
            journal_info,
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
            app_version,
            check_update,
            run_installer,
        figma_bridge::figma_tools, figma_bridge::figma_call, figma_bridge::figma_bridge_status, figma_bridge::figma_bridge_start,
        sx_system::sxl_sysinfo, sx_system::sxl_web_get, sx_system::sxl_pull, sx_system::sxl_gpu_now, sx_system::sxl_ollama,
        ollama_tools::xr_ollama_pull,
        ollama_tools::xr_view_read,
        ollama_tools::xr_concepts_list,
        ollama_tools::xr_view_latest,
        local::ollama_chat,
    ])
        .run(tauri::generate_context!())
        .expect("error while running StreamXR");
}

mod figma_bridge;

mod sx_system;
