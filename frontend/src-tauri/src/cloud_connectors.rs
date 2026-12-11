//! Облачные модели: исполнители внутри контура СТРИМа, а не сторонние советники.
//! Говорят в чате, берут инструменты СТРИМа, подчиняются шлюзу и аксиомам.
//! Каждый ход пишется в журнал модели, из которого ядро учится.
use serde_json::{json, Value};
use std::path::PathBuf;

fn cloud_dir() -> Result<PathBuf, String> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let dir = exe.parent().ok_or("Нет каталога приложения")?
        .join("data").join("profile").join("stream-core").join("cloud");
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    Ok(dir)
}
fn registry_path() -> Result<PathBuf, String> { Ok(cloud_dir()?.join("connectors.json")) }
fn keys_path() -> Result<PathBuf, String> { Ok(cloud_dir()?.join("credentials.json")) }

pub fn safe_id(text: &str) -> bool {
    let t = text.trim();
    !t.is_empty() && t.len() <= 40 && t.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_')
}

pub fn read_json(path: &PathBuf) -> Value {
    std::fs::read_to_string(path).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_else(|| json!({}))
}

pub fn presets() -> Vec<Value> {
    vec![
        json!({"id":"ollama-local","label":"Ollama (локально)","kind":"api","baseUrl":"http://127.0.0.1:11434/v1","model":"","authKind":"none","needsKey":false}),
        json!({"id":"lmstudio-local","label":"LM Studio (локально)","kind":"api","baseUrl":"http://127.0.0.1:1234/v1","model":"","authKind":"none","needsKey":false}),
        json!({"id":"openai","label":"OpenAI","kind":"api","baseUrl":"https://api.openai.com/v1","model":"gpt-4o-mini","authKind":"bearer","needsKey":true}),
        json!({"id":"openrouter","label":"OpenRouter","kind":"api","baseUrl":"https://openrouter.ai/api/v1","model":"anthropic/claude-3.5-sonnet","authKind":"bearer","needsKey":true}),
        json!({"id":"deepseek","label":"DeepSeek","kind":"api","baseUrl":"https://api.deepseek.com/v1","model":"deepseek-chat","authKind":"bearer","needsKey":true}),
        json!({"id":"groq","label":"Groq","kind":"api","baseUrl":"https://api.groq.com/openai/v1","model":"llama-3.3-70b-versatile","authKind":"bearer","needsKey":true}),
        json!({"id":"dashscope","label":"Qwen / DashScope","kind":"api","baseUrl":"https://dashscope-intl.aliyuncs.com/compatible-mode/v1","model":"qwen-plus","authKind":"bearer","needsKey":true}),
        json!({"id":"mistral","label":"Mistral","kind":"api","baseUrl":"https://api.mistral.ai/v1","model":"mistral-large-latest","authKind":"bearer","needsKey":true}),
        json!({"id":"custom-api","label":"Свой API","kind":"api","baseUrl":"","model":"","authKind":"bearer","needsKey":true}),
        json!({"id":"custom-mcp","label":"Свой MCP","kind":"mcp","baseUrl":"","model":"","authKind":"none","needsKey":false}),
    ]
}

pub fn sanitize(list: &Value, keys: &Value) -> Value {
    let rows = list["connectors"].as_array().cloned().unwrap_or_default();
    let out: Vec<Value> = rows.iter().map(|row| {
        let id = row["id"].as_str().unwrap_or("");
        json!({
            "id": id, "label": row["label"], "kind": row["kind"], "baseUrl": row["baseUrl"],
            "model": row["model"], "authKind": row["authKind"], "headerName": row["headerName"],
            "enabled": row["enabled"].as_bool().unwrap_or(true),
            "actor": format!("cloud:{id}"),
            "hasKey": keys.get(id).and_then(|v| v.as_str()).map(|s| !s.is_empty()).unwrap_or(false),
        })
    }).collect();
    json!({"schema":1,"connectors":out})
}

pub fn parse_models(value: &Value) -> Vec<String> {
    let rows = value["data"].as_array().or_else(|| value["models"].as_array()).cloned().unwrap_or_default();
    let mut out: Vec<String> = rows.iter().filter_map(|r| r["id"].as_str().or_else(|| r["name"].as_str()).map(|s| s.to_string())).collect();
    out.sort(); out.dedup(); out
}

pub fn parse_chat(value: &Value) -> String {
    if let Some(t) = value["choices"][0]["message"]["content"].as_str() { return t.to_string(); }
    if let Some(t) = value["message"]["content"].as_str() { return t.to_string(); }
    if let Some(t) = value["response"].as_str() { return t.to_string(); }
    String::new()
}

fn auth_header(kind: &str, name: &str, key: &str) -> Option<(String, String)> {
    if key.is_empty() { return None; }
    match kind {
        "bearer" => Some(("Authorization".to_string(), format!("Bearer {key}"))),
        "header" => Some((if name.is_empty() { "Authorization".to_string() } else { name.to_string() }, key.to_string())),
        "api-key" => Some(("api-key".to_string(), key.to_string())),
        _ => None,
    }
}

fn find(id: &str) -> Result<(Value, String), String> {
    let list = read_json(&registry_path()?);
    let row = list["connectors"].as_array().cloned().unwrap_or_default().into_iter()
        .find(|r| r["id"].as_str() == Some(id)).ok_or_else(|| format!("Подключение {id} не найдено"))?;
    let keys = read_json(&keys_path()?);
    Ok((row, keys.get(id).and_then(|v| v.as_str()).unwrap_or("").to_string()))
}

#[tauri::command]
pub async fn cloud_presets() -> Result<Value, String> { Ok(json!({"presets": presets()})) }

#[tauri::command]
pub async fn cloud_list() -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(|| {
        let list = read_json(&registry_path()?);
        let keys = read_json(&keys_path()?);
        let value = if list.get("connectors").is_some() { list } else { json!({"schema":1,"connectors":[]}) };
        Ok(sanitize(&value, &keys))
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
pub async fn cloud_save(connector: Value, key: Option<String>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let id = connector["id"].as_str().unwrap_or("").trim().to_string();
        if !safe_id(&id) { return Err("Идентификатор: латиница, цифры, дефис, до 40 символов".into()); }
        let kind = connector["kind"].as_str().unwrap_or("api").to_string();
        if kind != "api" && kind != "mcp" { return Err("Тип: api или mcp".into()); }
        let base = connector["baseUrl"].as_str().unwrap_or("").trim().to_string();
        let low = base.to_lowercase();
        if !(low.starts_with("http://") || low.starts_with("https://")) { return Err("Адрес: http:// или https://".into()); }
        let path = registry_path()?;
        let mut rows = read_json(&path)["connectors"].as_array().cloned().unwrap_or_default();
        let row = json!({"id":id,"label":connector["label"].as_str().unwrap_or("").trim(),"kind":kind,
            "baseUrl":base,"model":connector["model"].as_str().unwrap_or("").trim(),
            "authKind":connector["authKind"].as_str().unwrap_or("none"),
            "headerName":connector["headerName"].as_str().unwrap_or(""),
            "enabled":connector["enabled"].as_bool().unwrap_or(true)});
        match rows.iter().position(|r| r["id"].as_str() == Some(id.as_str())) {
            Some(at) => rows[at] = row, None => rows.push(row),
        }
        std::fs::write(&path, json!({"schema":1,"connectors":rows}).to_string()).map_err(|e| e.to_string())?;
        if let Some(secret) = key {
            let kp = keys_path()?;
            let mut keys = read_json(&kp);
            if keys.as_object().is_none() { keys = json!({}); }
            if let Some(obj) = keys.as_object_mut() {
                if secret.trim().is_empty() { obj.remove(&id); } else { obj.insert(id.clone(), json!(secret.trim())); }
            }
            std::fs::write(&kp, keys.to_string()).map_err(|e| e.to_string())?;
        }
        Ok(sanitize(&read_json(&path), &read_json(&keys_path()?)))
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
pub async fn cloud_remove(id: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let path = registry_path()?;
        let rows: Vec<Value> = read_json(&path)["connectors"].as_array().cloned().unwrap_or_default()
            .into_iter().filter(|r| r["id"].as_str() != Some(id.as_str())).collect();
        std::fs::write(&path, json!({"schema":1,"connectors":rows}).to_string()).map_err(|e| e.to_string())?;
        let kp = keys_path()?;
        let mut keys = read_json(&kp);
        if let Some(obj) = keys.as_object_mut() { obj.remove(&id); }
        let _ = std::fs::write(&kp, keys.to_string());
        Ok(sanitize(&read_json(&path), &read_json(&kp)))
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
pub async fn cloud_probe(id: String) -> Result<Value, String> {
    let (row, key) = find(&id)?;
    let base = row["baseUrl"].as_str().unwrap_or("").trim_end_matches('/').to_string();
    if row["kind"].as_str() == Some("mcp") {
        return Ok(json!({"id":id,"reachable":true,"models":[],"detail":"MCP проверяется в разделе подключений"}));
    }
    let client = reqwest::Client::builder().timeout(std::time::Duration::from_secs(20)).build().map_err(|e| e.to_string())?;
    let mut req = client.get(format!("{base}/models"));
    if let Some((n, v)) = auth_header(row["authKind"].as_str().unwrap_or("none"), row["headerName"].as_str().unwrap_or(""), &key) { req = req.header(n, v); }
    match req.send().await {
        Ok(resp) => {
            let status = resp.status().as_u16();
            let body: Value = resp.json().await.unwrap_or_else(|_| json!({}));
            let models = parse_models(&body);
            Ok(json!({"id":id,"reachable":status<400,"status":status,"models":models,
                "detail": if status<400 { format!("моделей: {}", models.len()) } else { format!("ответ {status}") }}))
        }
        Err(e) => Ok(json!({"id":id,"reachable":false,"models":[],"detail":e.to_string()})),
    }
}

/// Ход облачной модели в чате СТРИМа. Инструменты предлагает она, исполняет ядро.
#[tauri::command]
pub async fn cloud_chat(app: tauri::AppHandle, id: String, messages: Value, max_tokens: Option<u32>) -> Result<Value, String> {
    let task = uuid::Uuid::new_v4().to_string();
    let started_at = std::time::Instant::now();
    let requested = ("").to_owned();
    crate::api_event(&app, &task, "cloud", &requested, "start", 0)?;
    let result: Result<Value, String> = async {
    let (row, key) = find(&id)?;
    if row["enabled"].as_bool() == Some(false) { return Err("Подключение выключено".into()); }
    let base = row["baseUrl"].as_str().unwrap_or("").trim_end_matches('/').to_string();
    let model = row["model"].as_str().unwrap_or("").to_string();
    if model.is_empty() { return Err("Модель не выбрана: нажмите Проверить".into()); }
    let actor = crate::core_gate::resolve_external_actor(Some(&format!("cloud:{id}")));
    let started = std::time::Instant::now();
    let body = json!({"model":model,"messages":messages,
        "max_tokens":max_tokens.unwrap_or(1536).clamp(64,4096),"temperature":0.2,"stream":false});
    let client = reqwest::Client::builder().timeout(std::time::Duration::from_secs(180)).build().map_err(|e| e.to_string())?;
    let mut req = client.post(format!("{base}/chat/completions")).json(&body);
    if let Some((n, v)) = auth_header(row["authKind"].as_str().unwrap_or("none"), row["headerName"].as_str().unwrap_or(""), &key) { req = req.header(n, v); }
    let resp = req.send().await.map_err(|e| format!("Облако не ответило: {e}"))?;
    let status = resp.status().as_u16();
    let value: Value = resp.json().await.map_err(|e| format!("Ответ не разобран: {e}"))?;
    if status >= 400 {
        return Err(format!("Облако {status}: {}", value["error"]["message"].as_str().unwrap_or("отказ")));
    }
    let text = parse_chat(&value);
    let usage = value.get("usage").cloned().unwrap_or(json!({}));
    let trace = json!({
        "phase":"answer","connector":id,"actor":actor,"ms":started.elapsed().as_millis() as u64,
        "verdict":"ok","prompt_tokens":usage["prompt_tokens"],"completion_tokens":usage["completion_tokens"],
        "tools":[],"searched":[],"skill":resolve_skill_hint(&text),
    });
    let _ = crate::model_trace::model_trace_record(format!("cloud:{id}"), trace).await;
    Ok(json!({"id":id,"model":model,"actor":actor,"text":text,"usage":usage,
        "rule":"Модель работает в контуре СТРИМа: её вызовы проходят шлюз и аксиомы, ход пишется в журнал."}))
    }.await;
    let (phase, reported): (&str, &str) = match &result {
        Ok(reply) => (if reply["text"].as_str().is_some_and(|v|!v.trim().is_empty()) { "reply" } else { "empty" }, reply["model"].as_str().unwrap_or("")),
        Err(_) => ("error", &requested),
    };
    crate::api_event(&app, &task, "cloud", reported, phase, started_at.elapsed().as_millis() as u64)?;
    result
}

fn resolve_skill_hint(text: &str) -> String {
    let skill = crate::core_ontology::resolve_skill(text);
    skill["id"].as_str().unwrap_or("").to_string()
}

#[tauri::command]
pub async fn cloud_detect_local() -> Result<Value, String> {
    let client = reqwest::Client::builder().timeout(std::time::Duration::from_secs(6)).build().map_err(|e| e.to_string())?;
    let mut found: Vec<Value> = Vec::new();
    for (id, label, base) in [("ollama-local","Ollama","http://127.0.0.1:11434/v1"),
                              ("lmstudio-local","LM Studio","http://127.0.0.1:1234/v1"),
                              ("llamacpp-local","llama.cpp","http://127.0.0.1:8080/v1")] {
        if let Ok(resp) = client.get(format!("{base}/models")).send().await {
            if resp.status().as_u16() < 400 {
                let body: Value = resp.json().await.unwrap_or_else(|_| json!({}));
                found.push(json!({"id":id,"label":label,"baseUrl":base,"models":parse_models(&body)}));
            }
        }
    }
    Ok(json!({"servers":found}))
}

#[cfg(test)]
mod cloud_tests {
    use super::{parse_chat, parse_models, presets, safe_id, sanitize};
    use serde_json::json;

    #[test]
    fn identifiers_are_safe() {
        assert!(safe_id("openai"));
        assert!(!safe_id("../escape"));
        assert!(!safe_id("облако"));
    }

    #[test]
    fn keys_never_leave_the_core() {
        let list = json!({"connectors":[{"id":"openai","kind":"api"}]});
        let out = sanitize(&list, &json!({"openai":"sk-secret"}));
        assert!(!out.to_string().contains("sk-secret"));
        assert_eq!(out["connectors"][0]["hasKey"], true);
        assert_eq!(out["connectors"][0]["actor"], "cloud:openai");
    }

    #[test]
    fn models_and_replies_parse_from_known_shapes() {
        assert_eq!(parse_models(&json!({"data":[{"id":"a"},{"id":"b"}]})).len(), 2);
        assert_eq!(parse_models(&json!({"models":[{"name":"qwen"}]})).len(), 1);
        assert_eq!(parse_chat(&json!({"choices":[{"message":{"content":"да"}}]})), "да");
        assert_eq!(parse_chat(&json!({"x":1})), "");
    }

    #[test]
    fn presets_cover_local_and_cloud() {
        let rows = presets();
        let ids: Vec<&str> = rows.iter().map(|p| p["id"].as_str().unwrap()).collect();
        assert!(ids.contains(&"ollama-local") && ids.contains(&"openai") && ids.contains(&"custom-mcp"));
    }
}