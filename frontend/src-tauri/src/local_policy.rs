//! Local model selection is checked in Rust even when the UI is bypassed.
use serde_json::{json, Value};
use std::time::Duration;

pub(crate) fn local_name(name: &str) -> bool {
    !name.trim().is_empty() && !name.split(['/', ':', '.', '-']).any(|p| p.eq_ignore_ascii_case("cloud"))
}

fn remote(info: &Value) -> bool {
    ["remote_host","remote_model"].iter().any(|key| {
        info[*key].as_str().is_some_and(|s| !s.trim().is_empty())
    })
}

pub(crate) fn tag(info: &Value) -> Option<String> {
    let name = info["name"].as_str()?;
    (local_name(name) && !remote(info)).then(|| name.to_string())
}

fn validate(info: &Value, operation: &str) -> Result<(), String> {
    if remote(info) {
        return Err("Эта модель выполняется на внешнем сервере. Выберите локальные веса.".into());
    }
    let caps = info["capabilities"].as_array().ok_or("Ollama не подтвердила возможности локальной модели.")?;
    if !caps.iter().any(|v| v.as_str() == Some(operation)) {
        return Err(match operation {
            "vision" => "Выбранная модель не читает изображения. Выберите локальную модель с поддержкой изображений.",
            "embedding" => "Выберите локальную модель для индексации.",
            _ => "Выбранная модель не поддерживает диалог.",
        }.into());
    }
    Ok(())
}

// Send only the model identifier until local execution and capabilities are confirmed.
pub(crate) async fn check(name: &str, operation: &str) -> Result<(), String> {
    if !local_name(name) {
        return Err("Укажите установленную локальную модель. Облачная замена отключена.".into());
    }
    let info = super::local::client(8)?
        .post("http://127.0.0.1:11434/api/show")
        .json(&json!({"model":name})).send().await
        .map_err(|e| format!("Ollama недоступна на этом компьютере. Запрос остался локальным. {e}"))?
        .error_for_status().map_err(|e| format!("Не удалось проверить локальную модель {name}. {e}"))?
        .json::<Value>().await.map_err(|e| format!("Ошибка проверки модели. {e}"))?;
    validate(&info, operation)
}

pub(crate) fn options(chars: usize, requested: Option<u32>, images: bool) -> Value {
    let output = requested.unwrap_or(2048).clamp(128,8192);
    let budget = chars.saturating_add(output as usize).saturating_add(512);
    let context = if images || budget > 8192 {16384} else if budget > 4096 {8192} else {4096};
    json!({"num_ctx":context, "num_predict":output,"temperature":if images {0.0} else {0.2}})
}

pub(crate) const TURN_TIMEOUT: Duration = Duration::from_secs(240);

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rejects_remote_aliases_and_missing_capabilities() {
        assert!(!local_name("model:cloud"));
        assert!(!local_name("x:90b-cloud"));
        assert!(tag(&json!({"name":"x","remote_model":"other"})).is_none());
        assert!(validate(&json!({"capabilities":["completion"],"remote_host":"external"}),"completion").is_err());
        assert!(validate(&json!({"capabilities":["embedding"]}),"completion").is_err());
        assert!(validate(&json!({}),"completion").is_err());
        assert!(validate(&json!({"capabilities":["completion"]}),"vision").is_err());
        assert!(validate(&json!({"capabilities":["vision","completion"]}),"vision").is_ok());
    }

    #[test]
    fn scales_context_by_request() {
        assert_eq!(options(150,None,false)["num_ctx"],4096);
        assert_eq!(options(5000,None,false)["num_ctx"],8192);
        assert_eq!(options(50,None,true)["num_ctx"],16384);
        assert_eq!(options(50000,Some(10000),false)["num_predict"],8192);
    }

    #[test]
    #[ignore = "Uses a local Ollama model, no external services"]
    fn local_ollama_proof() {
        let runtime = tokio::runtime::Builder::new_current_thread().enable_all().build().unwrap();
        runtime.block_on(async {
            let model = std::env::var("SX_TEST_MODEL").unwrap_or_else(|_|"qwen3.5:9b".into());
            let schema = json!({"type":"object","properties":{"delta":{"type":"integer"}},"required":["delta"],"additionalProperties":false});
            let result = crate::sx_ollama_chat(vec![crate::ChatMessage {
                role:"user".into(),content:"Вычисли отклонение факта 91 от плана 100 как факт минус план. Верни JSON с полем delta.".into()
            }],model.clone(),Some(256),Some(schema),None).await.unwrap();
            assert_eq!(serde_json::from_str::<Value>(&result.text).unwrap()["delta"], -9);
            assert!(check("sx-missing-proof-model:latest","completion").await.is_err());
            assert!(check("private:cloud","completion").await.is_err());
            println!("Verified local model {}. Delta -9. Missing and cloud models rejected. Tokens {}",model,result.total_tokens);
        });
    }
}
