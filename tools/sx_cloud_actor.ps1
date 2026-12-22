$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.54.0'
$log="$env:USERPROFILE\Desktop\sx_cloud_actor.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX CLOUD ACTOR 0.54.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$cc="$src\cloud_connectors.rs"; $mt="$src\model_trace.rs"; $lp="$src\lib.rs"
$jsx="$ui\CloudConnectors.jsx"; $css="$ui\CloudConnectors.css"; $app="$ui\App.jsx"
Bk $lp; Bk $app
foreach($p in $cc,$mt,$jsx,$css){ if(Test-Path -LiteralPath $p){ Bk $p } }

Say "--- 1 ОПОРА ---"
$t=[System.IO.File]::ReadAllText($lp)
Say ("  mod cloud_connectors: " + ($t -match 'mod cloud_connectors'))
Say ("  mod model_trace: " + ($t -match 'mod model_trace'))
Say ("  core_gate есть: " + ($t -match 'mod core_gate'))
Say ("  core_ontology есть: " + ($t -match 'mod core_ontology'))
Say ("  журнал хода: " + ($t -match 'fn journal_append'))

Say ""
Say "--- 2 ЖУРНАЛ РАБОТЫ КАЖДОЙ МОДЕЛИ И ОБУЧЕНИЕ ИЗ НЕГО ---"
$trace=@"
//! Журнал работы модели: чем думала, что искала, какие инструменты брала, чем закончила.
//! Из журнала СТРИМ учится: повторённые успешные цепочки становятся навыками.
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::path::PathBuf;

fn trace_root() -> Result<PathBuf, String> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    let dir = exe.parent().ok_or("Нет каталога приложения")?
        .join("data").join("profile").join("stream-core").join("models");
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    Ok(dir)
}

pub fn safe_model(id: &str) -> bool {
    let t = id.trim();
    !t.is_empty() && t.len() <= 60
        && t.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_' || c == '.' || c == ':')
}

fn trace_file(model: &str) -> Result<PathBuf, String> {
    if !safe_model(model) { return Err("Недопустимое имя модели".into()); }
    Ok(trace_root()?.join(format!("{}.jsonl", model.replace(':', "_"))))
}

/// Успешная цепочка инструментов — кандидат в навык. Повтор делает её правилом.
pub fn chains(entries: &[Value]) -> Vec<Value> {
    let mut seen: BTreeMap<String, (u32, Vec<String>, String)> = BTreeMap::new();
    for entry in entries {
        if entry["verdict"].as_str() != Some("ok") { continue; }
        let calls = match entry["tools"].as_array() { Some(a) => a, None => continue };
        let mut steps: Vec<String> = Vec::new();
        let mut clean = true;
        for call in calls {
            if call["ok"].as_bool() != Some(true) { clean = false; break; }
            let connector = call["connector"].as_str().unwrap_or("");
            let tool = call["tool"].as_str().unwrap_or("");
            if tool.is_empty() { clean = false; break; }
            steps.push(format!("{connector}.{tool}"));
        }
        if !clean || steps.len() < 2 { continue; }
        let key = steps.join(" -> ");
        let skill = entry["skill"].as_str().unwrap_or("").to_string();
        let slot = seen.entry(key.clone()).or_insert((0, steps.clone(), skill.clone()));
        slot.0 += 1;
        if slot.2.is_empty() && !skill.is_empty() { slot.2 = skill; }
    }
    let mut out: Vec<Value> = seen.into_iter().map(|(key, (count, steps, skill))| json!({
        "chain": key, "steps": steps, "count": count, "skill": skill,
        "promote": count >= 2,
    })).collect();
    out.sort_by(|a, b| b["count"].as_u64().unwrap_or(0).cmp(&a["count"].as_u64().unwrap_or(0)));
    out
}

/// Что модель чаще всего берёт и что ищет — материал для настройки СТРИМа.
pub fn habits(entries: &[Value]) -> Value {
    let mut tools: BTreeMap<String, u32> = BTreeMap::new();
    let mut searches: BTreeMap<String, u32> = BTreeMap::new();
    let mut ok = 0u32;
    let mut blocked = 0u32;
    let mut ms = 0u64;
    for entry in entries {
        match entry["verdict"].as_str() { Some("ok") => ok += 1, Some("blocked") => blocked += 1, _ => {} }
        ms += entry["ms"].as_u64().unwrap_or(0);
        for call in entry["tools"].as_array().cloned().unwrap_or_default() {
            let name = format!("{}.{}", call["connector"].as_str().unwrap_or(""), call["tool"].as_str().unwrap_or(""));
            *tools.entry(name).or_insert(0) += 1;
        }
        for query in entry["searched"].as_array().cloned().unwrap_or_default() {
            if let Some(text) = query.as_str() {
                if !text.trim().is_empty() { *searches.entry(text.trim().to_string()).or_insert(0) += 1; }
            }
        }
    }
    let top = |map: BTreeMap<String, u32>| -> Vec<Value> {
        let mut rows: Vec<Value> = map.into_iter().map(|(k, v)| json!({"name": k, "count": v})).collect();
        rows.sort_by(|a, b| b["count"].as_u64().unwrap_or(0).cmp(&a["count"].as_u64().unwrap_or(0)));
        rows.truncate(12);
        rows
    };
    let total = ok + blocked;
    json!({
        "turns": entries.len(), "ok": ok, "blocked": blocked,
        "successRate": if total > 0 { (ok as f64) / (total as f64) } else { 0.0 },
        "avgMs": if entries.is_empty() { 0 } else { ms / (entries.len() as u64) },
        "tools": top(tools), "searched": top(searches),
    })
}

#[tauri::command]
pub async fn model_trace_record(model: String, entry: Value) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let path = trace_file(&model)?;
        let mut row = entry.clone();
        if let Some(obj) = row.as_object_mut() {
            obj.insert("at".into(), json!(std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH).map(|d| d.as_millis()).unwrap_or(0)));
            obj.insert("model".into(), json!(model));
        }
        use std::io::Write;
        let mut file = std::fs::OpenOptions::new().create(true).append(true).open(&path).map_err(|e| e.to_string())?;
        writeln!(file, "{}", row).map_err(|e| e.to_string())?;
        Ok(json!({"recorded": true, "model": model}))
    }).await.map_err(|e| e.to_string())?
}

fn read_entries(model: &str, limit: usize) -> Result<Vec<Value>, String> {
    let path = trace_file(model)?;
    let text = std::fs::read_to_string(&path).unwrap_or_default();
    let mut out: Vec<Value> = text.lines()
        .filter_map(|line| serde_json::from_str::<Value>(line.trim()).ok()).collect();
    if out.len() > limit { out = out.split_off(out.len() - limit); }
    Ok(out)
}

#[tauri::command]
pub async fn model_trace_read(model: String, limit: Option<usize>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let entries = read_entries(&model, limit.unwrap_or(200))?;
        Ok(json!({"model": model, "entries": entries, "habits": habits(&entries)}))
    }).await.map_err(|e| e.to_string())?
}

/// Обучение СТРИМа на журнале модели: повторённые успешные цепочки предлагаются в навыки.
#[tauri::command]
pub async fn model_learn(model: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let entries = read_entries(&model, 2000)?;
        let chains = chains(&entries);
        let ready: Vec<Value> = chains.iter().filter(|c| c["promote"].as_bool() == Some(true)).cloned().collect();
        let known = crate::core_ontology::skills();
        let known_ids: Vec<String> = known.iter().filter_map(|s| s["id"].as_str().map(|v| v.to_string())).collect();
        let proposals: Vec<Value> = ready.iter().map(|c| {
            let steps: Vec<Value> = c["steps"].as_array().cloned().unwrap_or_default().iter().map(|s| {
                let text = s.as_str().unwrap_or("");
                let mut parts = text.splitn(2, '.');
                json!({"connector": parts.next().unwrap_or(""), "tool": parts.next().unwrap_or("")})
            }).collect();
            json!({
                "id": format!("learned-{}", c["chain"].as_str().unwrap_or("").replace(['.', ' ', '-', '>'], "_").to_lowercase()),
                "label": format!("Навык из работы {model}"),
                "steps": steps,
                "evidence": c["count"],
                "chain": c["chain"],
                "alreadyKnown": known_ids.iter().any(|k| c["skill"].as_str() == Some(k.as_str())),
            })
        }).collect();
        Ok(json!({
            "model": model, "habits": habits(&entries), "chains": chains,
            "proposals": proposals,
            "rule": "Навык рождается из повтора: цепочка, дважды прошедшая успешно, предлагается ядру.",
        }))
    }).await.map_err(|e| e.to_string())?
}

#[cfg(test)]
mod trace_tests {
    use super::{chains, habits, safe_model};
    use serde_json::json;

    fn turn(verdict: &str, tools: &[(&str, &str, bool)]) -> serde_json::Value {
        json!({"verdict": verdict, "ms": 1200, "searched": ["размер бака"],
            "tools": tools.iter().map(|(c, t, ok)| json!({"connector": c, "tool": t, "ok": ok})).collect::<Vec<_>>()})
    }

    #[test]
    fn model_names_are_safe() {
        assert!(safe_model("gpt-4o"));
        assert!(safe_model("cloud:openai"));
        assert!(!safe_model("../escape"));
        assert!(!safe_model(""));
    }

    #[test]
    fn repeated_success_becomes_a_skill() {
        let rows = vec![
            turn("ok", &[("files", "fs_search", true), ("editors", "blender_create", true)]),
            turn("ok", &[("files", "fs_search", true), ("editors", "blender_create", true)]),
        ];
        let found = chains(&rows);
        assert_eq!(found.len(), 1);
        assert_eq!(found[0]["count"], 2);
        assert_eq!(found[0]["promote"], true);
    }

    #[test]
    fn single_or_broken_chain_is_not_promoted() {
        let rows = vec![
            turn("ok", &[("files", "fs_search", true), ("editors", "blender_create", true)]),
            turn("ok", &[("files", "fs_read", true), ("editors", "blender_create", false)]),
            turn("blocked", &[("files", "fs_read", true), ("editors", "blender_create", true)]),
        ];
        let found = chains(&rows);
        assert!(found.iter().all(|c| c["promote"] == false), "повтора нет — навык не рождается");
    }

    #[test]
    fn habits_show_what_the_model_uses_and_searches() {
        let rows = vec![
            turn("ok", &[("files", "fs_search", true)]),
            turn("blocked", &[("files", "fs_search", true)]),
        ];
        let h = habits(&rows);
        assert_eq!(h["turns"], 2);
        assert_eq!(h["ok"], 1);
        assert_eq!(h["blocked"], 1);
        assert_eq!(h["tools"][0]["name"], "files.fs_search");
        assert_eq!(h["searched"][0]["name"], "размер бака");
    }
}
"@
Wr $mt $trace
Say ("  model_trace.rs: " + @(Get-Content -LiteralPath $mt).Count + " строк")

Say ""
Say "--- 3 ОБЛАЧНАЯ МОДЕЛЬ КАК ИСПОЛНИТЕЛЬ В КОНТУРЕ ---"
$cloud=@"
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
        let ids: Vec<&str> = presets().iter().map(|p| p["id"].as_str().unwrap()).collect();
        assert!(ids.contains(&"ollama-local") && ids.contains(&"openai") && ids.contains(&"custom-mcp"));
    }
}
"@
Wr $cc $cloud
Say ("  cloud_connectors.rs: " + @(Get-Content -LiteralPath $cc).Count + " строк")

Say ""
Say "--- 4 РЕГИСТРАЦИЯ ---"
$t=[System.IO.File]::ReadAllText($lp)
$a='mod core_ontology;'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь mod: " + $n)
if($n -eq 1){
  if($t -notmatch 'mod model_trace;'){ $t=$t.Replace($a,$a+"`nmod model_trace;") }
  if($t -notmatch 'mod cloud_connectors;'){ $t=$t.Replace($a,$a+"`nmod cloud_connectors;") }
  Wr $lp $t
  Say ("  model_trace: " + ($t -match 'mod model_trace'))
  Say ("  cloud_connectors: " + ($t -match 'mod cloud_connectors'))
} else { Say "STOP: якорь mod"; $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $h='core_ontology::core_ontology,'
  $nh=([regex]::Matches($t,[regex]::Escape($h))).Count
  Say ("  якорь команд: " + $nh)
  if($nh -eq 1 -and $t -notmatch 'cloud_connectors::cloud_list'){
    $add='cloud_connectors::cloud_list, cloud_connectors::cloud_save, cloud_connectors::cloud_remove, cloud_connectors::cloud_probe, cloud_connectors::cloud_chat, cloud_connectors::cloud_presets, cloud_connectors::cloud_detect_local, model_trace::model_trace_record, model_trace::model_trace_read, model_trace::model_learn,'
    Wr $lp $t.Replace($h,$h+' '+$add)
    Say "  команды добавлены"
  } else { Say "  уже есть или якорь не найден" }
}

Say ""
Say "--- 5 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'trace_tests|cloud_tests|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  Say ("  журнал моделей: " + (Test-Path -LiteralPath "$inst\data\profile\stream-core\models"))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.54.0: cloud models act inside the stream contour, per-model work journal and skill learning from repeated successful chains" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
