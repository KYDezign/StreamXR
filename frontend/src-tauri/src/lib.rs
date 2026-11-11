use serde::{Deserialize, Serialize};
use regex::Regex;
use serde_json::{json, Value};
use std::error::Error;
use std::sync::Mutex;
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use tauri::{Manager, State};

mod files;
mod local;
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
    std::process::Command::new(&file)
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

const SHELL_ALLOW: [&str; 8] = [
    "python verify_python.py",
    "python check_project.py",
    "python backlog.py",
    "python -m py_compile",
    "git status",
    "git log",
    "git diff",
    "cargo check",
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
        .invoke_handler(tauri::generate_handler![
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
            web_search,
            mcp::mcp_connect,
            mcp::mcp_disconnect,
            mcp::mcp_status,
            mcp::mcp_tools,
            mcp::mcp_call,
            journal_append,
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
            app_version,
            check_update,
            run_installer
        ])
        .run(tauri::generate_context!())
        .expect("error while running StreamXR");
}
