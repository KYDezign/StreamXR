// Локальный рантайм (Ollama): состояние, эмбеддинги, чат. Всё остаётся на этом компьютере.
use serde::Serialize;
use serde_json::{json, Value};
use std::time::Duration;

const OLLAMA_BASE: &str = "http://127.0.0.1:11434";

pub(crate) fn client(secs: u64) -> Result<reqwest::Client, String> {
    reqwest::Client::builder()
        .timeout(Duration::from_secs(secs))
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .map_err(|e| e.to_string())
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct LocalStatus {
    available: bool,
    models: Vec<String>,
    error: String,
}

fn down(error: String) -> LocalStatus {
    LocalStatus {
        available: false,
        models: vec![],
        error,
    }
}

async fn status_inner() -> LocalStatus {
    let c = match client(3) {
        Ok(c) => c,
        Err(e) => return down(e),
    };
    let resp = match c.get(format!("{OLLAMA_BASE}/api/tags")).send().await {
        Ok(r) => r,
        Err(e) => return down(format!("Ollama не отвечает: {e}")),
    };
    if !resp.status().is_success() {
        return down(format!("Ollama: HTTP {}", resp.status()));
    }
    let v: Value = resp.json().await.unwrap_or(Value::Null);
    let mut models: Vec<String> = v["models"]
        .as_array()
        .map(|a| {
            a.iter()
                .filter_map(crate::local_policy::tag)
                .collect()
        })
        .unwrap_or_default();
    models.sort();
    LocalStatus {
        available: true,
        models,
        error: String::new(),
    }
}

#[tauri::command]
pub async fn local_status() -> Result<LocalStatus, String> {
    Ok(status_inner().await)
}

#[tauri::command]
pub async fn local_embed(model: String, texts: Vec<String>) -> Result<Vec<Vec<f32>>, String> {
    if texts.is_empty() {
        return Ok(vec![]);
    }
    crate::local_policy::check(&model, "embedding").await?;
    let c = client(60)?;
    let resp = c
        .post(format!("{OLLAMA_BASE}/api/embed"))
        .json(&json!({ "model": model, "input": texts }))
        .send()
        .await
        .map_err(|e| format!("Локальная модель недоступна: {e}"))?;
    let status = resp.status();
    let body = resp.text().await.map_err(|e| e.to_string())?;
    if !status.is_success() {
        let short: String = body.chars().take(300).collect();
        return Err(format!("Ollama: HTTP {status} {short}"));
    }
    let v: Value = serde_json::from_str(&body).map_err(|e| format!("Неверный ответ: {e}"))?;
    let rows = v["embeddings"].as_array().ok_or("В ответе нет embeddings.")?;
    let mut out: Vec<Vec<f32>> = Vec::with_capacity(rows.len());
    for row in rows {
        let vec: Vec<f32> = row
            .as_array()
            .map(|r| r.iter().filter_map(|x| x.as_f64().map(|f| f as f32)).collect())
            .unwrap_or_default();
        out.push(vec);
    }
    Ok(out)
}

#[allow(dead_code)]
#[tauri::command]
pub async fn ollama_chat(
    messages: Vec<Value>,
    model: Option<String>,
) -> Result<String, String> {
    let model = model.or_else(|| crate::default_model_for("chat")).unwrap_or_default();
    crate::local_policy::check(&model, "completion").await?;
    let c = client(120)?;
    let body = serde_json::json!({
        "model": model,
        "messages": messages,
        "stream": false,
        "keep_alive": "3m",
        "options": {"num_ctx": 16384, "num_predict": 2048, "temperature": 0.7}
    });
    let resp = c
        .post(format!("{OLLAMA_BASE}/api/chat"))
        .json(&body)
        .send()
        .await
        .map_err(|e| format!("Ollama недоступен: {e}. Запустите: ollama serve"))?;
    let status = resp.status();
    let text = resp.text().await.map_err(|e| e.to_string())?;
    if !status.is_success() {
        let short: String = text.chars().take(300).collect();
        return Err(format!("Ollama HTTP {status}: {short}"));
    }
    let v: serde_json::Value = serde_json::from_str(&text)
        .map_err(|e| format!("Ollama JSON: {e}"))?;
    Ok(v["message"]["content"].as_str().unwrap_or("").to_string())
}

#[tauri::command]
pub async fn local_chat(
    model: String,
    messages: Vec<Value>,
    json_mode: bool,
) -> Result<String, String> {
    crate::local_policy::check(&model, "completion").await?;
    let c = client(90)?;
    let mut body = json!({
        "model": model,
        "messages": messages,
        "stream": false,
        "keep_alive": "3m",
        "think": false,
        "options": { "temperature": 0.1, "num_ctx": 4096, "num_predict": 300 }
    });
    if json_mode {
        body["format"] = json!("json");
    }
    for attempt in 0..2 {
        let resp = c
            .post(format!("{OLLAMA_BASE}/api/chat"))
            .json(&body)
            .send()
            .await
            .map_err(|e| format!("Локальная модель недоступна: {e}"))?;
        let status = resp.status();
        let text = resp.text().await.map_err(|e| e.to_string())?;
        if status.is_success() {
            let v: Value = serde_json::from_str(&text).map_err(|e| format!("Неверный ответ: {e}"))?;
            return Ok(v["message"]["content"].as_str().unwrap_or("").to_string());
        }
        if attempt == 0 && text.contains("think") {
            // модель не поддерживает режим размышления: повторяем без параметра
            if let Some(o) = body.as_object_mut() {
                o.remove("think");
            }
            continue;
        }
        let short: String = text.chars().take(300).collect();
        return Err(format!("Ollama: HTTP {status} {short}"));
    }
    Err("Локальная модель не ответила.".into())
}
