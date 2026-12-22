// Собственное хранилище знаний и переносимых состояний СТРИМа.
use base64::Engine;
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::collections::{BTreeMap, BTreeSet};
use std::path::{Component, Path, PathBuf};
use std::sync::Mutex;
use tauri::Manager;

#[path = "workspace_access.rs"]
mod access;
#[path = "workspace_history.rs"]
mod history;

pub(crate) static STORE_LOCK: Mutex<()> = Mutex::new(());
pub(crate) const SEED: &str = include_str!("knowledge_seed.tool.json");

pub(crate) fn root(app: &tauri::AppHandle) -> Result<PathBuf, String> {
    let base = match crate::data_dir_override() {
        Some(path) => path,
        None => app.path().app_data_dir().map_err(|error| error.to_string())?,
    };
    let path = base.join("stream-core");
    std::fs::create_dir_all(&path).map_err(|error| error.to_string())?;
    Ok(path)
}

pub(crate) fn hash(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}

fn relative(value: &str) -> Result<PathBuf, String> {
    let path = Path::new(value);
    if value.is_empty() || value.contains('\\') || value.contains(':')
        || !path.components().all(|part| matches!(part, Component::Normal(_)))
    {
        return Err("Нужен внутренний относительный путь без переходов между папками.".into());
    }
    Ok(path.to_path_buf())
}

pub(crate) fn inside(base: &Path, key: &str) -> Result<PathBuf, String> {
    let target = base.join(relative(key)?);
    if let Some(parent) = target.parent() {
        std::fs::create_dir_all(parent).map_err(|error| error.to_string())?;
        let canonical = parent.canonicalize().map_err(|error| error.to_string())?;
        let allowed = base.canonicalize().map_err(|error| error.to_string())?;
        if !canonical.starts_with(allowed) {
            return Err("Ссылка ведёт за границы собственного хранилища.".into());
        }
    }
    if target.symlink_metadata().map(|meta| meta.file_type().is_symlink()).unwrap_or(false) {
        return Err("Символьная ссылка в хранилище не поддерживается.".into());
    }
    Ok(target)
}

fn read_json(path: &Path, fallback: Value) -> Result<Value, String> {
    match std::fs::read(path) {
        Ok(data) => serde_json::from_slice(&data).map_err(|error| format!("{}: {error}", path.display())),
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => Ok(fallback),
        Err(error) => Err(error.to_string()),
    }
}

pub(crate) fn atomic(path: &Path, bytes: &[u8]) -> Result<(), String> {
    use std::io::Write;
    let parent = path.parent().ok_or("Нет папки назначения")?;
    std::fs::create_dir_all(parent).map_err(|error| error.to_string())?;
    let temporary = parent.join(format!(".pending-{}", uuid::Uuid::new_v4()));
    let outcome = (|| {
        let mut file = std::fs::OpenOptions::new().write(true).create_new(true)
            .open(&temporary).map_err(|error| error.to_string())?;
        file.write_all(bytes).map_err(|error| error.to_string())?;
        file.sync_all().map_err(|error| error.to_string())?;
        drop(file);
        std::fs::rename(&temporary, path).map_err(|error| error.to_string())
    })();
    if outcome.is_err() {
        let _ = std::fs::remove_file(&temporary);
    }
    outcome
}

fn write_json(path: &Path, value: &Value) -> Result<(), String> {
    atomic(path, &serde_json::to_vec_pretty(value).map_err(|error| error.to_string())?)
}

fn validate_clients(value: &Value) -> Result<(), String> {
    let rows = value.as_array().filter(|r| r.len() <= 128).ok_or("Ожидается список до 128 профилей MCP.")?;
    let mut names = BTreeSet::new();
    for row in rows {
        let name = row["name"].as_str().unwrap_or("").trim();
        if name.is_empty() || name.len() > 160 || name.chars().any(char::is_control)
            || !names.insert(name.to_lowercase()) {
            return Err("Проверьте имя клиента MCP. Имена должны быть уникальными.".into());
        }
        if row.as_object().map(|obj| obj.len()) != Some(4)
            || !matches!(row["transport"].as_str(), Some("streamableHttp" | "sse" | "stdio"))
            || !row["enabled"].is_boolean()
            || !row["description"].as_str().is_some_and(|s| s.len() <= 2048) {
            return Err("Неверные поля профиля MCP.".into());
        }
    }
    Ok(())
}

#[tauri::command]
pub fn sx_mcp_profiles(app: tauri::AppHandle, expected: Option<Value>, profiles: Option<Value>) -> Result<Value,String> {
    let _guard = STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let path = inside(&root(&app)?, "mcp/clients.json")?;
    let mut current = read_json(&path, json!([
        {"name":"Codex","description":"Codex MCP","transport":"streamableHttp","enabled":true},
        {"name":"Qwen","description":"Qwen Desktop","transport":"sse","enabled":true},
        {"name":"Qwen Code","description":"Qwen CLI","transport":"streamableHttp","enabled":true}
    ]))?;
    validate_clients(&current)?;
    if let Some(next) = profiles {
        if expected.as_ref() != Some(&current) {return Err("Список уже изменился. Обновите профили.".into());}
        validate_clients(&next)?;
        write_json(&path,&next)?;
        current = next;
    }
    let script = app.path().resource_dir().map_err(|e| e.to_string())?.join("resources/mcp/streamxr_mcp_server.js");
    Ok(json!({"profiles":current,"script":script.is_file().then_some(script)}))
}

#[test]
fn mcp_profile_schema() {
    let row = json!({"name":"Qwen","description":"","transport":"sse","enabled":true});
    assert!(validate_clients(&json!([row])).is_ok());
    assert!(validate_clients(&json!([row,row])).is_err());
    let mut extended = row;
    extended["command"] = json!("other");
    assert!(validate_clients(&json!([extended])).is_err());
}

pub(crate) fn read_learning_state(app: &tauri::AppHandle, key: &str) -> Result<Value, String> {
    read_json(&inside(&root(app)?, key)?, Value::Null)
}

pub(crate) fn save_learning_state(app: &tauri::AppHandle, key: &str, value: &Value) -> Result<(), String> {
    write_json(&inside(&root(app)?, key)?, value)
}

pub(crate) fn save_learning_note(app: &tauri::AppHandle, topic: &str, body: &str) -> Result<String, String> {
    if !valid_id(topic) {
        return Err("Недопустимый ID учебного направления.".into());
    }
    let key = format!("learning/editors/{topic}.md");
    let store = root(app)?.join("knowledge");
    atomic(&inside(&store, &key)?, body.as_bytes())?;
    Ok(key)
}

pub(crate) fn bytes(entry: &Value) -> Result<Vec<u8>, String> {
    let content = entry["content"].as_str().ok_or("Нет содержимого материала")?;
    if entry["encoding"] == "base64" {
        base64::engine::general_purpose::STANDARD.decode(content).map_err(|error| error.to_string())
    } else {
        Ok(content.as_bytes().to_vec())
    }
}

fn valid_id(id: &str) -> bool {
    !id.is_empty() && id.len() <= 120 && !id.starts_with('.') && !id.contains("..")
        && id.chars().all(|letter| letter.is_alphanumeric() || matches!(letter, '-' | '_' | '.'))
}

fn workspace_group_valid(group: &Value, columns: usize) -> bool {
    if columns == 0 { return matches!(group.as_str(), Some("status" | "priority" | "area")); }
    group.as_str().and_then(|v| v.strip_prefix("col:"))
        .is_some_and(|s| s.parse::<usize>().is_ok_and(|index| index < columns && index.to_string() == s))
}

fn validate_csv_table(table: &Value) -> Result<usize, String> {
    let data = table["dataset"].as_object().ok_or("Нет данных таблицы CSV.")?;
    let columns = data.get("columns").and_then(Value::as_array).ok_or("Нет заголовков CSV.")?;
    let rows = data.get("rows").and_then(Value::as_array).ok_or("Нет строк CSV.")?;
    if data.len() != 2 || columns.is_empty() || columns.len() > 48 || rows.len() > 2500 {
        return Err("Неверные размеры или поля набора CSV.".into());
    }
    let mut names = BTreeSet::new();
    for column in columns {
        let name = column.as_str().filter(|name| !name.trim().is_empty() && name.chars().count() <= 120)
            .ok_or("Проверьте заголовок CSV.")?;
        if !names.insert(name.trim().to_lowercase()) { return Err("Название столбца CSV повторяется.".into()); }
    }
    for row in rows {
        let cells = row.as_array().ok_or("Строка CSV должна быть массивом.")?;
        if cells.len() != columns.len() || cells.iter().any(|c| c.as_str().is_none_or(|s| s.chars().count() > 4096)) {
            return Err("Проверьте число и длину значений строки CSV.".into());
        }
    }
    let filter = table["filter"].as_object().ok_or("Нет фильтра CSV.")?;
    if filter.len() != 2 || filter.get("column").and_then(Value::as_u64).is_none_or(|n| n >= columns.len() as u64)
        || !filter.get("value").is_some_and(|v| v.is_null() || v.is_string()) {
        return Err("Недопустимый фильтр CSV.".into());
    }
    Ok(columns.len())
}

fn validate_workspace(value: &Value) -> Result<(), String> {
    let object = value.as_object().ok_or("Ожидался объект конструктора проекта.")?;
    let version = value["schemaVersion"].as_u64();
    if !matches!(version, Some(1 | 2 | 3 | 4)) || !matches!(value["layout"].as_str(), Some("columns" | "rows"))
        || object.keys().any(|key| !matches!(key.as_str(), "schemaVersion" | "layout" | "widgets") && !(key == "access" && version == Some(4))) {
        return Err("Некорректная схема или раскладка конструктора проекта.".into());
    }
    if version == Some(4) { access::validate(&value["access"])?; }
    if version >= Some(2) && serde_json::to_vec(value).map_err(|e| e.to_string())?.len() > 2 * 1024 * 1024 {
        return Err("Рабочее пространство превышает 2 МБ.".into());
    }
    let widgets = value["widgets"].as_array().ok_or("В конструкторе нужен массив widgets.")?;
    if widgets.len() > 64 { return Err("В проекте допускается до 64 виджетов.".into()); }
    let mut ids = BTreeSet::new();
    let mut tables = BTreeMap::new();
    let mut linked = Vec::new();
    for widget in widgets {
        let fields = widget.as_object().ok_or("Ожидался объект виджета.")?;
        let id = widget["id"].as_str().filter(|id| !id.is_empty() && id.len() <= 80 && id.bytes()
            .all(|ch| ch.is_ascii_alphanumeric() || matches!(ch, b'-' | b'_' | b'.'))).ok_or("У виджета некорректный ID.")?;
        if !ids.insert(id) { return Err(format!("Виджет {id} повторяется.")); }
        if widget["title"].as_str().is_none_or(|name| name.trim().is_empty() || name.chars().count() > 120) {
            return Err(format!("Проверьте заголовок виджета {id}."));
        }
        let allowed: &[&str] = match widget["type"].as_str() {
            Some("table") => {
                let csv = version >= Some(2) && widget["source"] == "csv";
                let columns = if csv { validate_csv_table(widget)? } else {
                    let filter = &widget["filter"];
                    if widget["source"] != "backlog" || filter.as_object().is_none_or(|fields| fields.len() != 1)
                        || !matches!(filter["status"].as_str(), Some("all" | "todo" | "doing" | "blocked" | "done")) {
                        return Err(format!("Проверьте источник и фильтр таблицы {id}."));
                    }
                    0
                };
                if !workspace_group_valid(&widget["groupBy"], columns) { return Err("Неверная группировка таблицы.".into()); }
                tables.insert(id, columns);
                if csv { &["id","type","title","groupBy","source","filter","dataset"] }
                else { &["id","type","title","groupBy","source","filter"] }
            }
            Some("chart") | Some("kpi") => {
                let kpi = widget["type"] == "kpi";
                if kpi && version < Some(2) { return Err("Для KPI требуется версия схемы 2 или выше.".into()); }
                let table = widget["tableId"].as_str().ok_or("Виджету нужна таблица проекта.")?;
                linked.push((widget, table, kpi));
                if kpi { &["id","type","title","tableId"] }
                else if version >= Some(3) {
                    if let Some(rule) = fields.get("interaction") {
                        if rule.as_object().is_none_or(|fields| fields.len() != 3)
                            || rule["event"] != "category.select" || rule["action"] != "filterBoundTable"
                            || !rule["minCount"].as_u64().is_some_and(|n| (1..=1_000_000).contains(&n)) {
                            return Err("Недопустимое правило выбора категории графика.".into());
                        }
                    }
                    &["id","type","title","tableId","groupBy","interaction"]
                } else { &["id","type","title","tableId","groupBy"] }
            }
            _ => return Err(format!("Неизвестный тип виджета {id}.")),
        };
        if fields.keys().any(|key| !allowed.contains(&key.as_str())) {
            return Err(format!("Неизвестное поле в виджете {id}."));
        }
    }
    for (widget, table, kpi) in linked {
        let columns = tables.get(table).ok_or("Для виджета не найдена связанная таблица.")?;
        if !kpi && !workspace_group_valid(&widget["groupBy"], *columns) { return Err("Неверное поле графика.".into()); }
    }
    Ok(())
}

fn validate_snapshot(snapshot: &Value) -> Result<(), String> {
    if snapshot["schemaVersion"] != 1 {
        return Err("Неподдерживаемая версия резервной копии.".into());
    }
    for group in ["agents", "skills", "models", "journal", "decisions"] {
        if !snapshot[group].is_array() {
            return Err(format!("В копии нет массива {group}."));
        }
    }
    let agents: Vec<crate::stream_core::SxAgent> = serde_json::from_value(snapshot["agents"].clone())
        .map_err(|error| error.to_string())?;
    let skills: Vec<crate::stream_core::SxSkill> = serde_json::from_value(snapshot["skills"].clone())
        .map_err(|error| error.to_string())?;
    for id in agents.iter().map(|item| item.id.as_str()).chain(skills.iter().map(|item| item.id.as_str())) {
        if !valid_id(id) { return Err(format!("Недопустимый ID {id}")); }
    }
    for model in snapshot["models"].as_array().ok_or("Нет моделей")? {
        if model["id"].as_str().filter(|id| !id.is_empty()).is_none() { return Err("У модели нет ID".into()); }
    }
    for skill in skills {
        if !snapshot["skillBodies"][&skill.id].is_string() {
            return Err(format!("Нет текста навыка {}", skill.id));
        }
    }
    let documents = snapshot["documents"].as_object().ok_or("Нет списка материалов")?;
    for (key, entry) in documents {
        relative(key)?;
        bytes(entry)?;
    }
    if let Some(live) = snapshot.get("live") {
        for (key, body) in live.as_object().ok_or("Некорректный каталог дооснащения")? {
            let (kind, id) = key.split_once('/').ok_or("Нет категории дооснащения")?;
            if !crate::core_live::KINDS.contains(&kind) || id.is_empty() || id.len() > 80
                || !id.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-' || c == b'_') {
                return Err(format!("Некорректная запись дооснащения: {key}"));
            }
            crate::core_live::validate_body(body.as_str().ok_or("Нет текста дооснащения")?)?;
        }
    }
    let projects = snapshot["projects"].as_object().ok_or("Нет списка проектов")?;
    for (key, project) in projects {
        if !valid_id(key) || (project.get("backlog").is_none() && project.get("workspace").is_none())
            || project.get("backlog").is_some_and(|backlog| !backlog["tasks"].is_array()) {
            return Err(format!("Некорректный проект {key}"));
        }
        if let Some(workspace) = project.get("workspace") { validate_workspace(workspace)?; }
    }
    Ok(())
}

fn archive(dir: &Path, category: &str, id: &str, value: &Value) -> Result<(), String> {
    let data = serde_json::to_vec_pretty(value).map_err(|error| error.to_string())?;
    atomic(&dir.join("conflicts").join(category).join(format!("{}-{}.json", hash(id.as_bytes()), hash(&data))), &data)
}

fn merge_records(dir: &Path, group: &str, incoming: &Value) -> Result<(), String> {
    let path = dir.join(format!("{group}.json"));
    let current = read_json(&path, json!([]))?;
    let mut records = current.as_array().ok_or("Повреждён локальный реестр")?.clone();
    for item in incoming.as_array().ok_or("Ожидался массив записей")? {
        let id = item["id"].as_str().ok_or("Нет ID записи")?;
        let found = records.iter().position(|old| old["id"] == id && (group != "models" || old["provider"] == item["provider"]));
        match found {
            None => records.push(item.clone()),
            Some(index) if records[index] == *item => (),
            Some(index) => {
                if item["updated"].as_u64().unwrap_or(0) > records[index]["updated"].as_u64().unwrap_or(0) {
                    archive(dir, group, id, &records[index])?;
                    records[index] = item.clone();
                } else {
                    archive(dir, group, id, item)?;
                }
            }
        }
    }
    write_json(&path, &json!(records))
}

fn json_lines(path: &Path) -> Result<Vec<Value>, String> {
    let text = match std::fs::read_to_string(path) {
        Ok(text) => text,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(vec![]),
        Err(error) => return Err(error.to_string()),
    };
    text.lines().filter(|line| !line.trim().is_empty())
        .map(|line| serde_json::from_str(line).map_err(|error| error.to_string())).collect()
}

fn merge_lines(path: &Path, incoming: &Value) -> Result<(), String> {
    let mut rows = json_lines(path)?;
    let mut existing = BTreeMap::<String, usize>::new();
    for row in &rows { *existing.entry(row.to_string()).or_default() += 1; }
    for row in incoming.as_array().ok_or("Нет журнала в копии")? {
        if let Some(count) = existing.get_mut(&row.to_string()) {
            if *count > 0 { *count -= 1; continue; }
        }
        rows.push(row.clone());
    }
    rows.sort_by_key(|row| row["t"].as_i64().unwrap_or(0));
    let text = rows.iter().map(Value::to_string).collect::<Vec<_>>().join("\n") + "\n";
    atomic(path, text.as_bytes())
}

fn import_data(dir: &Path, snapshot: &Value) -> Result<(), String> {
    import_at(dir, &dir.join("live"), snapshot)
}

fn import_at(dir: &Path, live: &Path, snapshot: &Value) -> Result<(), String> {
    validate_snapshot(snapshot)?;
    let previous_skills = read_json(&dir.join("skills.json"), json!([]))?;
    merge_records(dir, "agents", &snapshot["agents"])?;
    merge_records(dir, "skills", &snapshot["skills"])?;
    merge_records(dir, "models", &snapshot["models"])?;
    let selected = read_json(&dir.join("skills.json"), json!([]))?;
    for skill in snapshot["skills"].as_array().ok_or("Нет навыков")? {
        let id = skill["id"].as_str().ok_or("Нет ID")?;
        let path = inside(&dir.join("skills"), &format!("{id}.md"))?;
        let incoming = snapshot["skillBodies"][id].as_str().ok_or("Нет тела навыка")?;
        let chosen = selected.as_array().ok_or("Нет реестра")?.iter().find(|row| row["id"] == id);
        if !path.exists() || chosen == Some(skill) {
            if path.exists() {
                let old_body = std::fs::read_to_string(&path).map_err(|error| error.to_string())?;
                if old_body != incoming {
                    archive(dir, "skill-bodies", id, &json!({"body":old_body,"metadata":previous_skills}))?;
                }
            }
            atomic(&path, incoming.as_bytes())?;
        } else if std::fs::read_to_string(&path).map_err(|error| error.to_string())? != incoming {
            archive(dir, "skill-bodies", id, &json!({"body":incoming,"metadata":skill}))?;
        }
    }
    if let Some(entries) = snapshot["live"].as_object() {
        for (key, value) in entries {
            let body = value.as_str().ok_or("Нет инструкции дооснащения")?;
            let file = inside(live, &format!("{key}.md"))?;
            match std::fs::read_to_string(&file) {
                Ok(current) if current != body => archive(dir, "live", key, &json!({"key":key,"body":body}))?,
                Ok(_) => (),
                Err(e) if e.kind() == std::io::ErrorKind::NotFound => atomic(&file, body.as_bytes())?,
                Err(e) => return Err(format!("Не удалось прочитать {key}: {e}")),
            }
        }
    }
    let knowledge = dir.join("knowledge");
    std::fs::create_dir_all(&knowledge).map_err(|error| error.to_string())?;
    for (key, entry) in snapshot["documents"].as_object().ok_or("Нет материалов")? {
        let path = inside(&knowledge, key)?;
        let content = bytes(entry)?;
        if path.exists() && std::fs::read(&path).map_err(|error| error.to_string())? != content {
            archive(dir, "documents", key, entry)?;
        } else {
            atomic(&path, &content)?;
        }
    }
    for (key, project) in snapshot["projects"].as_object().ok_or("Нет проектов")? {
        let folder = dir.join("projects").join(key);
        if let Some(workspace) = project.get("workspace") {
            let path = inside(dir, &format!("projects/{key}/workspace.json"))?;
            if !path.exists() {
                write_json(&path, workspace)?;
            } else if read_json(&path, Value::Null)? != *workspace {
                archive(dir, "workspaces", key, workspace)?;
            }
        }
        if project.get("backlog").is_none() { continue; }
        let path = folder.join("backlog.json");
        if !path.exists() {
            write_json(&path, &project["backlog"])?;
            write_json(&folder.join("backlog_log.json"), &project["log"])?;
        } else {
            let local = read_json(&path, json!({}))?;
            if local != project["backlog"] {
                archive(dir, "projects", key, project)?;
                let mut merged = local.clone();
                if let (Some(current), Some(other)) = (merged["tasks"].as_array_mut(), project["backlog"]["tasks"].as_array()) {
                    for task in other {
                        if !current.iter().any(|row| row["id"] == task["id"]) { current.push(task.clone()); }
                    }
                }
                write_json(&path, &merged)?;
            }
        }
    }
    merge_lines(&dir.parent().ok_or("Нет профиля")?.join("journal.jsonl"), &snapshot["journal"])?;
    merge_lines(&dir.join("decisions.jsonl"), &snapshot["decisions"])?;
    Ok(())
}

fn collect_documents(base: &Path, path: &Path, out: &mut BTreeMap<String, Value>) -> Result<(), String> {
    if !path.exists() { return Ok(()); }
    for entry in std::fs::read_dir(path).map_err(|error| error.to_string())? {
        let entry = entry.map_err(|error| error.to_string())?;
        let kind = entry.file_type().map_err(|error| error.to_string())?;
        if kind.is_symlink() { continue; }
        if kind.is_dir() { collect_documents(base, &entry.path(), out)?; }
        else if kind.is_file() {
            let key = entry.path().strip_prefix(base).map_err(|error| error.to_string())?.to_string_lossy().replace('\\', "/");
            let raw = std::fs::read(entry.path()).map_err(|error| error.to_string())?;
            let value = match String::from_utf8(raw.clone()) {
                Ok(text) => json!({"content":text,"encoding":"text","updated":0}),
                Err(_) => json!({"content":base64::engine::general_purpose::STANDARD.encode(raw),"encoding":"base64","updated":0}),
            };
            out.insert(key, value);
        }
    }
    Ok(())
}

fn sanitize(value: &mut Value) {
    static PATTERNS: std::sync::OnceLock<Vec<regex::Regex>> = std::sync::OnceLock::new();
    let patterns = PATTERNS.get_or_init(|| [
        r"sk-[A-Za-z0-9_-]{20,}", r"gh[pousr]_[A-Za-z0-9_]{30,}",
        r"glpat-[A-Za-z0-9_-]{20,}",
        r"(?i)((?:password|passwd|api[_-]?key|access[_-]?token|secret)\s*[:=]\s*)[^\s,}\]]+",
    ].iter().filter_map(|pattern| regex::Regex::new(pattern).ok()).collect());
    match value {
        Value::String(text) => {
            for regex in patterns {
                *text = regex.replace_all(text, "***").into_owned();
            }
        }
        Value::Array(items) => items.iter_mut().for_each(sanitize),
        Value::Object(items) => items.values_mut().for_each(sanitize),
        _ => (),
    }
}

// Redaction also runs over user-defined IDs. A masked ID must stay valid and
// every chart must keep pointing to the same table after exporting.
fn redact_workspace_ids(workspace: &mut Value) {
    let widgets = workspace["widgets"].as_array_mut().expect("validated workspace");
    let mut used: BTreeSet<String> = widgets.iter().filter_map(|w| w["id"].as_str().map(String::from)).collect();
    let mut aliases = BTreeMap::new();
    let mut number = 0;
    for widget in widgets.iter_mut() {
        if let Some(columns) = widget.pointer_mut("/dataset/columns").and_then(Value::as_array_mut) {
            // Bindings use column positions, so names may be disambiguated after masking.
            let mut names = BTreeSet::new();
            let mut index = 0;
            for col in columns {
                sanitize(col);
                let name = col.as_str().expect("validated CSV column").trim().to_lowercase();
                if names.insert(name) { continue; }
                loop {
                    index += 1;
                    let label = format!("Столбец {index}");
                    if names.insert(label.to_lowercase()) { *col = json!(label); break; }
                }
            }
        }
        let mut masked = widget["id"].clone();
        sanitize(&mut masked);
        if masked == widget["id"] { continue; }
        let alias = loop {
            number += 1;
            let candidate = format!("redacted-widget-{number}");
            if used.insert(candidate.clone()) { break candidate; }
        };
        aliases.insert(widget["id"].as_str().unwrap().to_owned(), alias.clone());
        widget["id"] = json!(alias);
    }
    for widget in widgets {
        if let Some(alias) = widget["tableId"].as_str().and_then(|id| aliases.get(id)) {
            widget["tableId"] = json!(alias);
        }
    }
}

fn export_data(dir: &Path) -> Result<Value, String> {
    export_at(dir, &dir.join("live"))
}

fn export_at(dir: &Path, live: &Path) -> Result<Value, String> {
    let equipment = crate::core_live::entries(live)?;
    let skills = read_json(&dir.join("skills.json"), json!([]))?;
    let mut bodies = BTreeMap::new();
    for skill in skills.as_array().ok_or("Повреждён реестр навыков")? {
        let id = skill["id"].as_str().ok_or("Нет ID навыка")?;
        let path = inside(&dir.join("skills"), &format!("{id}.md"))?;
        bodies.insert(id.to_string(), std::fs::read_to_string(path).map_err(|error| error.to_string())?);
    }
    let mut documents = BTreeMap::new();
    collect_documents(&dir.join("knowledge"), &dir.join("knowledge"), &mut documents)?;
    let mut projects = BTreeMap::new();
    let folder = dir.join("projects");
    if folder.exists() {
        for entry in std::fs::read_dir(folder).map_err(|error| error.to_string())? {
            let entry = entry.map_err(|error| error.to_string())?;
            if entry.file_type().map_err(|error| error.to_string())?.is_dir() {
                let key = entry.file_name().to_string_lossy().into_owned();
                if !valid_id(&key) { return Err(format!("Некорректный ID проекта {key}.")); }
                let backlog = entry.path().join("backlog.json");
                let log = entry.path().join("backlog_log.json");
                let workspace = inside(dir, &format!("projects/{key}/workspace.json"))?;
                let mut project = json!({});
                if backlog.try_exists().map_err(|e| e.to_string())? || log.try_exists().map_err(|e| e.to_string())? {
                    project["backlog"] = read_json(&backlog, json!({"tasks":[]}))?;
                    project["log"] = read_json(&log, json!([]))?;
                }
                if workspace.try_exists().map_err(|e| e.to_string())? {
                    let mut data = read_json(&workspace, Value::Null)?;
                    validate_workspace(&data)?;
                    redact_workspace_ids(&mut data);
                    project["workspace"] = data;
                }
                if project != json!({}) { projects.insert(key, project); }
            }
        }
    }
    let mut data = json!({
        "schemaVersion":1,"sourceVersion":env!("CARGO_PKG_VERSION"),
        "agents":read_json(&dir.join("agents.json"),json!([]))?,
        "skills":skills,"skillBodies":bodies,"live":equipment,
        "models":read_json(&dir.join("models.json"),json!([]))?,
        "documents":documents,"projects":projects,
        "journal":json_lines(&dir.parent().ok_or("Нет профиля")?.join("journal.jsonl"))?,
        "decisions":json_lines(&dir.join("decisions.jsonl"))?,
    });
    sanitize(&mut data);
    Ok(data)
}

pub fn initialize(app: &tauri::AppHandle) -> Result<(), String> {
    let _guard = STORE_LOCK.lock().map_err(|error| error.to_string())?;
    initialize_dir(&root(app)?)
}

#[derive(serde::Deserialize)]
struct FigmaLesson {
    id: String,
    name: String,
    triggers: Vec<String>,
    agent: String,
    method: String,
    test: String,
    needs: String,
}

fn add_figma_curriculum(dir: &Path, only: Option<&str>) -> Result<(), String> {
    let path = dir.join("skills.json");
    let mut registry = read_json(&path, json!([]))?;
    let rows = registry.as_array_mut().ok_or("Повреждён реестр навыков")?;
    let lessons: Vec<FigmaLesson> = serde_json::from_str(include_str!("figma_curriculum.json"))
        .map_err(|error| error.to_string())?;
    let mut added = false;
    for lesson in lessons.into_iter().filter(|lesson| only.is_none_or(|id| id == lesson.id)) {
        if rows.iter().filter_map(|row| row["id"].as_str()).any(|id| id.eq_ignore_ascii_case(&lesson.id)) {
            continue;
        }
        let body = format!("{}\nМетодика для практики. Исполнитель: {}.\nДоступ: {}.\n{}\nКонтроль: {}\nУровень подтверждается отдельной практикой с ID результата и повторной проверкой.",
            lesson.name, lesson.agent, lesson.needs, lesson.method, lesson.test);
        let document = inside(&dir.join("skills"), &format!("{}.md", lesson.id))?;
        if !document.exists() { atomic(&document, body.as_bytes())?; }
        rows.push(json!({"id":lesson.id,"name":format!("Figma · {}",lesson.name),"triggers":lesson.triggers,
            "enabled":true,"source":"curriculum","updated":0}));
        added = true;
    }
    if added { write_json(&path, &registry)?; }
    Ok(())
}

fn initialize_dir(dir: &Path) -> Result<(), String> {
    let marker = dir.join("knowledge_manifest.json");
    let mut previous = read_json(&marker, json!({}))?;
    if previous["version"] == env!("CARGO_PKG_VERSION") && previous["devopsAgentVersion"] == 1
        && previous["royCoordinatorVersion"] == 2 {
        if previous["figmaCurriculumVersion"] != 2 {
            add_figma_curriculum(dir, Some("figma-verified-action"))?;
            previous["figmaCurriculumVersion"] = json!(2);
            write_json(&marker, &previous)?;
        }
        return Ok(());
    }
    let bundle: Value = serde_json::from_str(SEED).map_err(|error| error.to_string())?;
    validate_snapshot(&bundle["snapshot"])?;
    if dir.join("skills.json").exists() {
        let backup = export_data(&dir)?;
        let mut encoder = flate2::write::GzEncoder::new(Vec::new(), flate2::Compression::new(3));
        serde_json::to_writer(&mut encoder, &backup).map_err(|error| error.to_string())?;
        let compressed = encoder.finish().map_err(|error| error.to_string())?;
        let name = format!("before-update-{}.json.gz", uuid::Uuid::new_v4());
        atomic(&dir.join("exports").join(name), &compressed)?;
    }
    let knowledge = dir.join("knowledge");
    std::fs::create_dir_all(&knowledge).map_err(|error| error.to_string())?;
    let mut hashes: BTreeMap<String, String> = match previous.get("hashes") {
        Some(entries) => serde_json::from_value(entries.clone()).map_err(|error| error.to_string())?,
        None => BTreeMap::new(),
    };
    for (key, entry) in bundle["files"].as_object().ok_or("Нет встроенных материалов")? {
        let path = inside(&knowledge, key)?;
        let content = bytes(entry)?;
        let digest = hash(&content);
        if path.exists() {
            let current = std::fs::read(&path).map_err(|error| error.to_string())?;
            let previous_hash = previous["hashes"][key].as_str().unwrap_or("");
            if hash(&current) != previous_hash && current != content {
                archive(&dir, "updated-documents", key, entry)?;
                hashes.insert(key.clone(), digest);
                continue;
            }
        }
        atomic(&path, &content)?;
        hashes.insert(key.clone(), digest);
    }
    // Снимок заводского профиля переносится один раз. После этого история принадлежит пользователю.
    if previous.get("version").is_none() {
        if !dir.join("agents.json").exists() {
            crate::stream_core::sx_seed(dir)?;
            let builtins = read_json(&dir.join("agents.json"), json!([]))?;
            let mut defaults = bundle["snapshot"].clone();
            if let (Some(builtins), Some(entries)) = (builtins.as_array(), defaults["agents"].as_array_mut()) {
                entries.retain(|entry| !builtins.iter().any(|agent| agent["id"] == entry["id"]));
            }
            import_data(dir, &defaults)?;
        } else {
            import_data(dir, &bundle["snapshot"])?;
        }
    }
    add_figma_curriculum(dir, None)?;
    let agents_path = dir.join("agents.json");
    let mut agents = read_json(&agents_path, json!([]))?;
    if let Some(rows) = agents.as_array_mut() {
        if previous["devopsAgentVersion"] != 1 && !rows.iter().any(|row| {
            row["id"].as_str().is_some_and(|id| id.eq_ignore_ascii_case("devops"))
        }) {
            let devops = bundle["snapshot"]["agents"].as_array()
                .and_then(|defaults| defaults.iter().find(|row| row["id"] == "devops"))
                .ok_or("В заводском реестре отсутствует агент DevOps")?;
            rows.push(devops.clone());
        }
        for agent in rows {
            if previous["royCoordinatorVersion"] != 2 {
                crate::stream_core::upgrade_coordinator(agent)?;
                if agent["id"] == "roy" {
                    let body = bundle["files"]["agents/roy.md"]["content"].as_str().ok_or("Нет инструкции Роя")?;
                    crate::stream_core::upgrade_imported_coordinator(agent, body, 20,
                        "fe3e3909506fc23f23b59a0922c6aa85006f1cee5ee8f7c2088ffa178715d6ab")?;
                }
            }
            let id = agent["id"].as_str().unwrap_or("");
            let key = format!("agents/{id}.md");
            let document = knowledge.join(&key);
            if document.is_file() {
                let body = std::fs::read_to_string(document).map_err(|error| error.to_string())?;
                let instruction = agent["instruction"].as_str().unwrap_or("");
                if instruction.is_empty() || previous["hashes"][&key].as_str() == Some(hash(instruction.as_bytes()).as_str()) {
                    agent["instruction"] = json!(body);
                }
            }
        }
    }
    write_json(&agents_path, &agents)?;
    let merge_index = |name: &str| {
        let mut entries = previous[name].as_object().cloned().unwrap_or_default();
        if let Some(incoming) = bundle[name].as_object() { entries.extend(incoming.clone()); }
        entries
    };
    write_json(&marker, &json!({
        "version":env!("CARGO_PKG_VERSION"),"figmaCurriculumVersion":2,"devopsAgentVersion":1,"royCoordinatorVersion":2,"hashes":hashes,
        "aliases":merge_index("aliases"),"references":merge_index("references"),"unresolved":bundle["unresolved"],
    }))
}

#[tauri::command]
pub fn sx_knowledge_info(app: tauri::AppHandle) -> Result<Value, String> {
    initialize(&app)?;
    let dir = root(&app)?;
    let manifest = read_json(&dir.join("knowledge_manifest.json"),json!({}))?;
    Ok(json!({"root":dir.to_string_lossy(),"knowledgePath":dir.join("knowledge"),"exportsPath":dir.join("exports"),"version":manifest["version"],
        "files":manifest["hashes"].as_object().map(|items|items.len()).unwrap_or(0),
        "unresolved":manifest["unresolved"],"conflicts":dir.join("conflicts").exists()}))
}

#[tauri::command]
pub fn sx_knowledge_list(app: tauri::AppHandle, query: Option<String>) -> Result<Value, String> {
    initialize(&app)?;
    let dir = root(&app)?;
    let mut files = BTreeMap::new();
    collect_documents(&dir.join("knowledge"),&dir.join("knowledge"),&mut files)?;
    let query = query.unwrap_or_default().to_lowercase();
    Ok(json!(files.into_iter().filter(|(key,_)|key.to_lowercase().contains(&query))
        .map(|(key,entry)|json!({"path":key,"encoding":entry["encoding"]})).collect::<Vec<_>>()))
}

#[tauri::command]
pub fn sx_knowledge_read(app: tauri::AppHandle, path: String, start_line: Option<usize>, max_lines: Option<usize>) -> Result<Value, String> {
    initialize(&app)?;
    let dir = root(&app)?;
    let manifest = read_json(&dir.join("knowledge_manifest.json"),json!({}))?;
    let lookup = path.replace('\\', "/");
    let key = manifest["aliases"][&lookup].as_str().unwrap_or(&lookup);
    let file = inside(&dir.join("knowledge"),key).map_err(|error| {
        format!("{error} core.read принимает путь документа из core.list. Для расположения и состояния ядра вызови core.info без аргументов.")
    })?;
    if file.is_dir() {
        return Err("Указана папка. Вызови core.list с частью пути и выбери документ из результата.".into());
    }
    let raw = std::fs::read(&file).map_err(|error|format!("Материал {key} не найден внутри СТРИМа: {error}"))?;
    let filename = key.rsplit('/').next().unwrap_or(key).to_ascii_lowercase();
    let source_kind = if matches!(filename.as_str(), "stream_self.md" | "check_report.md" | "self_report.md") {
        "historical_report"
    } else if key.starts_with("source/") {
        "source_snapshot"
    } else {
        "knowledge_document"
    };
    match String::from_utf8(raw.clone()) {
        Ok(text) => {
            let all: Vec<&str> = text.lines().collect();
            let start = start_line.unwrap_or(1).max(1) - 1;
            let end = (start + max_lines.unwrap_or(100).min(1000)).min(all.len());
            let content = if start < all.len() { all[start..end].join("\n") } else { String::new() };
            Ok(json!({"path":key,"encoding":"text","sourceKind":source_kind,"content":content,"lines":all.len(),"startLine":start+1}))
        }
        Err(_) => Ok(json!({"path":key,"encoding":"base64","sourceKind":source_kind,"content":base64::engine::general_purpose::STANDARD.encode(raw)})),
    }
}

// A named legacy job can run only when the workspace resolves it unambiguously.
pub(crate) fn project_id_text(value: &Value) -> Option<String> {
    match value {
        Value::String(id) if !id.trim().is_empty() => Some(id.clone()),
        Value::Number(id) => Some(id.to_string()),
        _ => None,
    }
}

fn matches_job_project(job: &Value, project: &str, interface: &Value) -> Result<bool, &'static str> {
    if let Some(id) = job.get("projectId") {
        let wanted = project_id_text(id).ok_or("Некорректный ID проекта в поручении.")?;
        if interface["projects"].as_array().is_some_and(|rows| !rows.is_empty()
            && rows.iter().all(|row| project_id_text(&row["id"]).is_some())
            && !rows.iter().any(|row| project_id_text(&row["id"]).as_ref() == Some(&wanted))) {
            return Err("Проект не найден. Передайте точный projectId из sx_desktop или имя в поле project.");
        }
        return Ok(project_id_text(&interface["projectId"]).as_ref() == Some(&wanted));
    }
    let name = project.to_lowercase();
    if job["project"].as_str().map(str::to_lowercase).as_deref() != Some(name.as_str()) {
        return Ok(false);
    }
    if let Some(projects) = interface["projects"].as_array() {
        if projects.iter().filter(|p| p["name"].as_str().is_some_and(|n| n.to_lowercase() == name)).count() > 1 {
            return Err("Есть несколько проектов с этим именем. Отправьте поручение с projectId.");
        }
    }
    Ok(true)
}

#[tauri::command]
pub fn sx_mcp_waiting(app: tauri::AppHandle) -> bool {
    root(&app).ok().and_then(|dir| std::fs::read_dir(dir.join("mcp/inbox")).ok())
        .is_some_and(|mut entries| entries.any(|entry| entry.is_ok_and(|row| row.path().extension().is_some_and(|ext| ext=="json"))))
}

fn visible_codex_models(value: &Value) -> Vec<String> {
    let mut out = Vec::new();
    for model in value["models"].as_array().into_iter().flatten() {
        if model["visibility"] != "list" { continue; }
        if let Some(name) = model["display_name"].as_str().filter(|s| !s.is_empty() && s.len()<=100 && !s.chars().any(char::is_control)) {
            if !out.iter().any(|n|n==name) { out.push(name.to_owned()); }
        }
    }
    out
}

#[tauri::command]
pub fn sx_codex_models(app: tauri::AppHandle) -> Result<Vec<String>,String> {
    let home = std::env::var_os("CODEX_HOME").filter(|s|!s.is_empty()).map(PathBuf::from)
        .or_else(||app.path().home_dir().ok().map(|p|p.join(".codex"))).ok_or("Нет каталога Codex")?;
    let file = home.join("models_cache.json");
    if !file.is_file() {return Ok(vec![]);}
    let data: Value = serde_json::from_slice(&std::fs::read(file).map_err(|e|e.to_string())?).map_err(|_|"Проверьте список моделей в Codex")?;
    Ok(visible_codex_models(&data))
}

#[test]
fn codex_catalog_omits_hidden_and_duplicates() {
    let data=json!({"models":[{"visibility":"list","display_name":"A"},{"visibility":"hide","display_name":"B"},{"visibility":"list","display_name":"A"}]});
    assert_eq!(visible_codex_models(&data), vec!["A"]);
}

#[tauri::command]
pub fn sx_mcp_poll(
    app: tauri::AppHandle, project: String, ready: bool, actions_ready: Option<bool>, busy_chat: Option<bool>, interface_state: Option<Value>,
) -> Result<Option<Value>, String> {
    let bridge = root(&app)?.join("mcp");
    if !bridge.is_dir() {
        return Ok(None);
    }
    // Recover only jobs with a durable, matching result left by an earlier process.
    if let Ok(entries) = std::fs::read_dir(bridge.join("active")) {
        for entry in entries.filter_map(Result::ok) {
            let name = entry.file_name();
            let Some(id) = name.to_str().and_then(|value| value.strip_suffix(".json")) else { continue };
            if !mcp_job_id(id) || !entry.file_type().map(|kind| kind.is_file()).unwrap_or(false) { continue; }
            let result = inside(&bridge, &format!("results/{id}.json"))?;
            if read_json(&result, Value::Null).is_ok_and(|value| value["id"] == id) {
                let _ = std::fs::remove_file(entry.path());
            }
        }
    }
    let seen = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)
        .map_err(|error| error.to_string())?.as_secs();
    let controls_ready = actions_ready.unwrap_or(false) && interface_state.is_some();
    let mut heartbeat = json!({
        "seen": seen, "project": project, "ready": ready, "version": env!("CARGO_PKG_VERSION"),
    });
    if let Some(state) = interface_state {
        heartbeat["interface"] = state;
        heartbeat["actionsReady"] = json!(controls_ready);
    }
    write_json(&inside(&bridge, "desktop.json")?, &heartbeat)?;
    let chat_ready = ready && !project.trim().is_empty();
    if !chat_ready && !controls_ready {
        return Ok(None);
    }
    let inbox = bridge.join("inbox");
    let entries = match std::fs::read_dir(&inbox) {
        Ok(entries) => entries,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(error) => return Err(error.to_string()),
    };
    let mut jobs = Vec::new();
    for entry in entries.filter_map(Result::ok) {
        let name = entry.file_name();
        let Some(id) = name.to_str().and_then(|value| value.strip_suffix(".json")) else { continue };
        if !mcp_job_id(id) || !entry.file_type().map(|kind| kind.is_file()).unwrap_or(false) {
            continue;
        }
        let input = inside(&bridge, &format!("inbox/{id}.json"))?;
        let Ok(job) = read_json(&input, Value::Null) else { continue };
        if job["id"] != id {
            continue;
        }
        if let Some(action) = job["action"].as_str() {
            if busy_chat == Some(true)
                && !matches!(action, "read_view" | "review_plan" | "inspect" | "describe" | "inspect_rendered" | "enqueue_task" | "chat_notice" | "chat_exchange")
                && !crate::figma_course::background_exam_allowed(&app, action, &job["arguments"])
            {
                continue;
            }
            if !controls_ready || action.is_empty() || action.len() > 60 || !job["arguments"].is_object()
                || job["arguments"].to_string().len() > 120_000 {
                continue;
            }
        } else {
            let request = job["request"].as_str().unwrap_or("");
            if !chat_ready || request.trim().is_empty() || request.chars().count() > 12_000 {
                continue;
            }
            match matches_job_project(&job, &project, &heartbeat["interface"]) {
                Ok(true) => (),
                Ok(false) => continue,
                Err(reason) => {
                    let result = inside(&bridge, &format!("results/{id}.json"))?;
                    if !result.exists() {
                        let mut receipt = json!({"id":id, "project":job["project"], "status":"blocked",
                            "summary":reason, "steps":[]});
                        if job["submissionHash"].is_string() {
                            receipt["projectId"] = job["projectId"].clone();
                            receipt["submissionHash"] = job["submissionHash"].clone();
                        }
                        write_json(&result, &receipt)?;
                    }
                    std::fs::remove_file(input).or_else(|e| if e.kind() == std::io::ErrorKind::NotFound { Ok(()) } else { Err(e) })
                        .map_err(|e| e.to_string())?;
                    continue;
                }
            }
        }
        jobs.push((job["submittedAt"].as_f64().unwrap_or_default(), id.to_owned(), input, job));
    }
    jobs.sort_by(|left, right| left.0.total_cmp(&right.0).then(left.1.cmp(&right.1)));
    for (_, id, input, job) in jobs {
        let active = inside(&bridge, &format!("active/{id}.json"))?;
        if active.exists() { continue; }
        match std::fs::rename(input, active) {
            Ok(()) => return Ok(Some(job)),
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => continue,
            Err(error) => return Err(error.to_string()),
        }
    }
    Ok(None)
}

fn mcp_job_id(id: &str) -> bool {
    id.len() == 32 && id.bytes().all(|byte| byte.is_ascii_digit() || (b'a'..=b'f').contains(&byte))
}

#[tauri::command]
pub async fn sx_execution_trace(app: tauri::AppHandle, project: String, project_id: Option<String>, project_path: Option<String>, exclude_turn: Option<String>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let dir = root(&app)?.join("mcp/results");
        let journal = crate::journal_read(app, Some(4000))?;
        let mut runs = recent_trace(&journal, &project, project_id.as_deref(), project_path.as_deref(), exclude_turn.as_deref());
        if !runs.is_empty() && dir.is_dir() {
            let mut latest: BTreeSet<String> = runs.iter().filter_map(|r| r["turn"].as_str().map(str::to_owned)).collect();
            let mut entries = std::fs::read_dir(dir).map_err(|e| e.to_string())?
                .filter_map(Result::ok).filter_map(|e| {
                    let meta = e.metadata().ok()?;
                    (meta.is_file() && meta.len() < 1_000_000 && e.path().extension()?.to_str()? == "json")
                        .then_some((meta.modified().ok()?, e.path()))
                }).collect::<Vec<_>>();
            entries.sort_by(|a,b| b.0.cmp(&a.0));
            for (_, file) in entries.into_iter().take(300) {
                let Ok(job) = read_json(&file, Value::Null) else { continue };
                let Some(turn) = job["turnId"].as_str() else { continue };
                if !latest.contains(turn) { continue; }
                if let Some(id) = project_id_text(&job["projectId"]) {
                    if project_id.as_deref().is_some_and(|wanted| wanted != id) { continue; }
                } else if job["project"] != project { continue; }
                if let Some(row) = runs.iter_mut().find(|r| r["turn"] == turn && (r["job"].is_null() || r["job"] == job["id"])) {
                    row["job"] = job["id"].clone();
                    row["result"] = job["status"].clone();
                    latest.remove(turn);
                }
            }
        }
        Ok(json!({"project": project, "runs": runs}))
    }).await.map_err(|e| e.to_string())?
}

#[cfg(test)]
mod execution_trace_tests {
    use super::*;
    #[test]
    fn external_jobs_follow_project_identity_and_legacy_names() {
        let view = json!({"projectId":42,"projects":[{"id":42,"name":"Деталь"},{"id":"b","name":"деталь"}]});
        assert_eq!(matches_job_project(&json!({"projectId":"42","project":"Старое имя"}), "Деталь", &view), Ok(true));
        assert_eq!(matches_job_project(&json!({"projectId":"b","project":"Деталь"}), "Деталь", &view), Ok(false));
        assert!(matches_job_project(&json!({"project":"Деталь"}), "Деталь", &view).is_err());
        assert!(matches_job_project(&json!({"project":"Деталь","projectId":{}}), "Деталь", &view).is_err());
        assert!(matches_job_project(&json!({"projectId":"Деталь"}), "Деталь", &view).is_err());
        assert_eq!(matches_job_project(&json!({"projectId":"42"}), "Деталь", &json!({})), Ok(false));
        let unique = json!({"projectId":"a","projects":[{"id":"a","name":"Деталь"}]});
        assert_eq!(matches_job_project(&json!({"project":"деталь"}), "Деталь", &unique), Ok(true));
    }

    #[test]
    fn active_mcp_job_and_mentor_continuation_have_distinct_owners() {
        let mut request = json!({"type":"request","project":"P","taskId":"original",
            "origin":{"channel":"mcp","reference":"job","message":"m","session":"s"}});
        let mut events = vec![request.clone()];
        request["taskId"] = json!("continuation");
        request["origin"]["delegation"] = json!({"parentTurnId":"original","attemptId":"advice"});
        events.push(request);
        let runs = recent_trace(&events, "P", None, None, None);
        assert_eq!(runs[1]["job"], "job");
        assert_eq!(runs[1]["result"], "running");
        assert!(runs[0]["job"].is_null());
        assert_eq!(runs[0]["origin"]["delegation"]["parentTurnId"], "original");
    }

    #[test]
    fn traces_local_runs_without_mcp_or_source_files_and_keeps_projects_separate() {
        let events = vec![
            json!({"type":"request","taskId":"a","project":"Test","projectId":"p1","text":"Inspect"}),
            json!({"type":"work_call_finish","taskId":"a","tool":"read","status":"ok","callId":"op","workTask":"B01","planId":"plan"}),
            json!({"type":"exec","taskId":"a","tool":"read","status":"ok","callId":"op"}),
            json!({"type":"preflight_reject","taskId":"a","tool":"write","status":"error","workTask":"B02","planId":"plan"}),
            json!({"type":"checkpoint","taskId":"a","status":"answered"}),
            json!({"type":"request","taskId":"b","project":"Test","projectId":"p2","text":"Other project"}),
            json!({"type":"request","taskId":"c","project":"Test","projectId":"p1","text":"Current inquiry"})];
        let rows = recent_trace(&events,"Test",Some("p1"),None,Some("c"));
        assert_eq!(rows.len(),1);
        assert_eq!(rows[0]["steps"].as_array().unwrap().len(),2);
        assert_eq!(rows[0]["steps"][0]["callId"],"op");
        assert_eq!(rows[0]["steps"][0]["planId"],"plan");
        assert_eq!(rows[0]["steps"][1]["workTask"],"B02");
        assert!(rows[0]["steps"][1]["callId"].is_null());
        assert_eq!(rows[0]["result"],"answered");
        assert!(rows[0]["job"].is_null());
    }
}

fn recent_trace(journal: &[Value], project: &str, project_id: Option<&str>, project_path: Option<&str>, exclude: Option<&str>) -> Vec<Value> {
    let mut seen = BTreeSet::new();
    let mut runs = Vec::new();
    for request in journal.iter().rev().filter(|e| e["type"] == "request") {
        let Some(turn) = request["taskId"].as_str() else { continue };
        if let (Some(wanted), Some(actual)) = (project_id, project_id_text(&request["projectId"])) {
            if wanted != actual { continue; }
        } else {
            if request["project"].as_str().unwrap_or("") != project { continue; }
            if let (Some(wanted), Some(actual)) = (project_path, request["projectPath"].as_str()) {
                if !actual.replace('\\', "/").eq_ignore_ascii_case(&wanted.replace('\\', "/")) { continue; }
            }
        }
        if Some(turn) == exclude || !seen.insert(turn) { continue; }
        let events: Vec<_> = journal.iter().filter(|e| e["taskId"] == turn).collect();
        let rich: BTreeSet<_> = events.iter().filter(|e| e["type"] == "exec").filter_map(|e| e["callId"].as_str()).collect();
        let call_steps: BTreeMap<_, _> = events.iter().filter(|e| e["type"] == "work_call_finish")
            .filter_map(|e| Some((e["callId"].as_str()?, (e["planId"].as_str()?, e["workTask"].as_str()?))))
            .collect();
        let measured_calls: BTreeSet<_> = events.iter().filter(|e| e["type"] == "practice_verified")
            .filter(|e| crate::drawing::measured_scene(e).is_some()).filter_map(|e| e["callId"].as_str()).collect();
        let mut steps: Vec<_> = events.iter().rev().filter_map(|e| {
            let scene = crate::drawing::measured_scene(e);
            let call = e["callId"].as_str();
            let include = match e["type"].as_str()? {
                "practice_verified" => scene.is_some(),
                "exec" => !call.is_some_and(|id| measured_calls.contains(id)),
                "work_call_finish" => !call.is_some_and(|id| rich.contains(id) || measured_calls.contains(id)),
                "preflight_reject" => true,
                _ => false,
            };
            if !include { return None; }
            let mut step = json!({"type":e["type"],"connector":e["connector"],"tool":e["tool"],"status":e["status"],
                "planId":e["planId"],"workTask":e["workTask"],"executionMode":e["executionMode"],"skill":e["skill"],"methodStep":e["methodStep"],"callId":e["callId"]});
            if e["type"] == "exec" && e["planId"].is_null() && e["workTask"].is_null() {
                if let Some((plan, task)) = call.and_then(|id| call_steps.get(id)) {
                    step["planId"] = json!(plan);
                    step["workTask"] = json!(task);
                }
            }
            if let Some(scene) = scene {
                step["scene"] = scene;
                step["observationId"] = e["eventId"].clone();
                step["session"] = e["session"].clone();
            }
            Some(step)
        }).take(48).collect();
        steps.reverse();
        let checkpoint = events.iter().rev().find(|e| e["type"] == "checkpoint").and_then(|e| e["status"].as_str());
        let origin = &request["origin"];
        let job = origin["reference"].as_str().filter(|id| !id.is_empty()
            && origin["channel"] == "mcp" && origin["delegation"].is_null());
        runs.push(json!({"turn":turn,"job":job,"task":request["text"].as_str().unwrap_or("").lines().next(),
            "steps":steps,"origin":request["origin"],"projectId":request["projectId"],"result":checkpoint.unwrap_or("running"),"checkpoint":checkpoint}));
        if runs.len() == 6 { break; }
    }
    runs
}

#[tauri::command]
pub fn sx_mcp_finish(app: tauri::AppHandle, id: String, result: Value) -> Result<(), String> {
    if !mcp_job_id(&id) || !matches!(result["status"].as_str(), Some("answered" | "interrupted" | "error" | "blocked")) {
        return Err("Недопустимый результат поручения MCP.".into());
    }
    let bridge = root(&app)?.join("mcp");
    let active = read_json(&inside(&bridge, &format!("active/{id}.json"))?, Value::Null)?;
    if active["id"] != id {
        return Err("Поручение MCP не было принято приложением.".into());
    }
    let path = inside(&bridge, &format!("results/{id}.json"))?;
    if path.exists() { return Ok(()); }
    let mut receipt = json!({
        "id": id, "project": active["project"], "projectId":active["projectId"], "status": result["status"],
        "summary": result["summary"], "steps": result["steps"], "turnId": result["turnId"],
    });
    // Bind the receipt to the accepted envelope, never to fields supplied by a model.
    if active["submissionHash"].is_string() {
        receipt["submissionHash"] = active["submissionHash"].clone();
    }
    if !active["action"].is_null() {
        receipt["action"] = active["action"].clone();
        receipt["data"] = result["data"].clone();
    }
    write_json(&path, &receipt)?;
    let active_path = inside(&bridge, &format!("active/{id}.json"))?;
    let _ = std::fs::remove_file(active_path);
    Ok(())
}

fn chat_record(dir: &Path, session: &str, rows: Vec<Value>, expected: Option<String>) -> Result<String, String> {
    if session.trim().is_empty() || session.len() > 512 { return Err("Некорректное имя сессии.".into()); }
    let path = inside(dir, &format!("chats/{}.json", hash(session.as_bytes())))?;
    let current = read_json(&path, Value::Null)?;
    let revision = current["revision"].as_str();
    if revision != expected.as_deref() || (!current.is_null() && current["session"] != session) {
        return Err("Сессия изменилась в другом окне. Сохраните новый текст и откройте историю заново.".into());
    }
    let next = uuid::Uuid::new_v4().to_string();
    write_json(&path, &json!({"session":session,"rows":rows,"revision":next}))?;
    Ok(next)
}

#[tauri::command]
pub fn sx_chat_save(app: tauri::AppHandle, session: String, rows: Vec<Value>, expected: Option<String>) -> Result<String, String> {
    let _guard = STORE_LOCK.lock().map_err(|e| e.to_string())?;
    chat_record(&root(&app)?, &session, rows, expected)
}

#[tauri::command]
pub fn sx_chat_sessions(app: tauri::AppHandle) -> Result<Vec<Value>, String> {
    let _guard = STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let base = root(&app)?;
    let dir = inside(&base, "chats/index")?.parent().ok_or("Нет папки истории")?.to_owned();
    let mut records = Vec::new();
    for item in std::fs::read_dir(dir).map_err(|e| e.to_string())? {
        let item = item.map_err(|e| e.to_string())?;
        if !item.file_type().map_err(|e| e.to_string())?.is_file() || item.path().extension().and_then(|v| v.to_str()) != Some("json") { continue; }
        let record = read_json(&item.path(), Value::Null)?;
        let session = record["session"].as_str().ok_or("В истории отсутствует имя сессии")?;
        if !record["rows"].is_array() || !record["revision"].is_string() || item.file_name().to_string_lossy() != format!("{}.json",hash(session.as_bytes())) {
            return Err("Нарушена структура сохранённой сессии.".into());
        }
        records.push(record);
    }
    Ok(records)
}

pub(crate) fn project_key(value: &str) -> String {
    let normalized = value.replace('\\', "/").trim_end_matches('/').to_lowercase();
    let root_norm = crate::repo_root().to_string_lossy().replace('\\', "/").trim_end_matches('/').to_lowercase();
    if normalized == root_norm { return "streamxr".into(); }
    let release = crate::release_dir_str().replace('\\', "/");
    let main_root = release.rsplit_once('/').map(|(root, _)| root);
    if matches!(normalized.as_str(), "project:streamxr" | "streamxr")
        || main_root.is_some_and(|root| normalized.eq_ignore_ascii_case(root)) {
        "streamxr".into()
    } else { hash(normalized.as_bytes()) }
}

pub(crate) fn check_workspace_write(current: &Value) -> Result<(), String> {
    if current.get("access").is_some() {
        access::allow_content(current, current, &access::identity()?)?;
    }
    Ok(())
}

fn project_path(dir: &Path, project: &str, name: &str) -> Result<PathBuf, String> {
    if project.trim().is_empty() { return Err("Выберите проект.".into()); }
    if !matches!(name, "workspace.json" | "backlog.json" | "backlog_log.json") {
        return Err("Неподдерживаемый файл состояния проекта.".into());
    }
    inside(dir, &format!("projects/{}/{name}", project_key(project)))
}

#[tauri::command]
pub async fn sx_backlog_compare(app: tauri::AppHandle, project: String) -> Result<Value, String> {
    if project_key(&project) != "streamxr" {return Err("Для этой сверки требуется проект StreamXR.".into());}
    tauri::async_runtime::spawn_blocking(move || {
        let source_path = Path::new(crate::release_dir_str()).parent().ok_or("Нет пути к репозиторию")?.join("backlog.json");
        let live_path = project_path(&root(&app)?, &project, "backlog.json")?;
        let live = read_json(&live_path, Value::Null)?;
        let source = read_json(&source_path, Value::Null)?;
        let live_ids = backlog_tasks_by_id(&live)?;
        let source_ids = backlog_tasks_by_id(&source)?;
        let source_rows = source["tasks"].as_array().ok_or("Нет задач репозитория")?;
        let live_rows = live["tasks"].as_array().ok_or("Нет задач профиля")?;
        let mut rows = Vec::new();
        let mut matched = BTreeSet::new();
        for item in live_rows {
            let title = item["title"].as_str().unwrap_or("").trim();
            let matches: Vec<_> = source_rows.iter().filter(|other| !title.is_empty() && other["title"].as_str().is_some_and(|t| t.trim().eq_ignore_ascii_case(title))).collect();
            let repo = if matches.len() == 1 { Some(matches[0]) } else { None };
            if let Some(r) = repo {matched.insert(r["id"].clone().to_string());}
            rows.push(json!({"live":item["id"],"title":title,"status":item["status"],"dependencies":item["deps"],
                "evidence":item["evidence"],"source":repo.map(|r| &r["id"]),"sourceStatus":repo.map(|r| &r["status"]),
                "ambiguous":matches.len()>1}));
        }
        let repository_only:Vec<_> = source_rows.iter().filter(|r| !matched.contains(&r["id"].to_string()))
            .map(|r| json!({"id":r["id"],"title":r["title"],"status":r["status"],"evidence":r["evidence"]})).collect();
        let out=live_path.with_file_name("backlog-reconciliation.json");
        let report=json!({"version":app.package_info().version.to_string(),"liveSource":live_path,"repositorySource":source_path,
            "execution":live["execution"],"live":rows,"unmatchedRepository":repository_only});
        write_json(&out,&report)?;
        if read_json(&out,Value::Null)? != report {return Err("Сохранённая сверка отличается от расчёта.".into());}
        let no_proof=live_rows.iter().filter(|r|r["status"]=="done" && r["evidence"].as_str().unwrap_or("").is_empty()).count();
        Ok(json!({"saved":out,"verified":true,"version":app.package_info().version.to_string(),"liveCount":live_ids.len(),
            "repositoryCount":source_ids.len(),"uniqueTitleMatches":matched.len(),"closedWithoutRecordedEvidence":no_proof,
            "current":live["execution"]["current"],"next":live["execution"]["next"].as_array().and_then(|xs|xs.first()),
            "method":"Сопоставлены обе базы по однозначному полному названию. Статусы, зависимости, доказательства и расхождения сохранены отдельно. Статусы исходных задач не менялись."}))
    }).await.map_err(|e|e.to_string())?
}

#[tauri::command]
pub fn sx_project_read(app: tauri::AppHandle, project_root: String, name: String) -> Result<String, String> {
    initialize(&app)?;
    let _guard = STORE_LOCK.lock().map_err(|error|error.to_string())?;
    std::fs::read_to_string(project_path(&root(&app)?,&project_root,&name)?).map_err(|error| {
        if error.kind() == std::io::ErrorKind::NotFound { format!("os error 2: {error}") }
        else { error.to_string() }
    })
}

fn bind_project_files(dir: &Path, old: &str, new: &str) -> Result<(), String> {
    if old.trim().is_empty() || new.trim().is_empty() { return Err("Нужны исходный проект и папка.".into()); }
    if project_key(old) == project_key(new) { return Ok(()); }
    let target = read_json(&project_path(dir,new,"workspace.json")?,Value::Null)?;
    if target.get("access").is_some() {
        access::allow_content(&target,&target,&access::identity()?)?;
    }
    let mut copies = Vec::new();
    for name in ["backlog.json", "backlog_log.json", "workspace.json"] {
        let from = project_path(dir, old, name)?;
        let to = project_path(dir, new, name)?;
        let data = read_json(&from, Value::Null)?;
        if data.is_null() { continue; }
        if name == "workspace.json" { validate_workspace(&data)?; }
        let existing = read_json(&to, Value::Null)?;
        if existing == data { continue; }
        if !existing.is_null() { return Err(format!("У папки уже есть свой {name}. Сверьте оба проекта перед объединением.")); }
        copies.push((to, data));
    }
    for (path, data) in copies { write_json(&path, &data)?; }
    history::bind(dir, old, new)
}

#[tauri::command]
pub fn sx_project_bind(app: tauri::AppHandle, source: String, destination: String) -> Result<(), String> {
    initialize(&app)?;
    let _guard = STORE_LOCK.lock().map_err(|e| e.to_string())?;
    bind_project_files(&root(&app)?, &source, &destination)
}

fn backlog_tasks_by_id(data: &Value) -> Result<BTreeMap<&str, &Value>, String> {
    let tasks = data["tasks"].as_array().ok_or("Нет массива задач.")?;
    let mut by_id = BTreeMap::new();
    for task in tasks {
        let id = task["id"].as_str().filter(|id| !id.trim().is_empty())
            .ok_or("В бэклоге найдена задача без ID.")?;
        if by_id.insert(id, task).is_some() {
            return Err(format!("В бэклоге повторяется ID {id}."));
        }
    }
    Ok(by_id)
}

fn validate_backlog_write(existing: Option<&str>, expected: Option<&str>, next: &Value, remove_id: Option<&str>) -> Result<(), String> {
    if existing != expected {
        return Err("Бэклог изменился или не был прочитан. Обновите его перед записью.".into());
    }
    let next_tasks = backlog_tasks_by_id(next)?;
    let Some(raw) = existing else {
        return if remove_id.is_none() { Ok(()) } else { Err("Задача для удаления не найдена.".into()) };
    };
    let previous: Value = serde_json::from_str(raw).map_err(|error| error.to_string())?;
    let previous_tasks = backlog_tasks_by_id(&previous)?;
    let mut removed = previous_tasks.keys().copied().filter(|id| !next_tasks.contains_key(id));
    if removed.next() != remove_id || removed.next().is_some()
        || (remove_id.is_some() && next_tasks.keys().any(|id| !previous_tasks.contains_key(id))) {
        return Err("Полная замена бэклога запрещена. Импортируйте изменения по ID задач.".into());
    }
    for (id, saved) in previous_tasks {
        let Some(updated) = next_tasks.get(id) else { continue };
        if saved["status"] != "done" || updated["status"] != "done" { continue; }
        let has_evidence = saved["evidence"].as_str().is_some_and(|text| !text.trim().is_empty());
        if (has_evidence && saved["evidence"] != updated["evidence"])
            || (!saved["verification"].is_null() && saved["verification"] != updated["verification"]) {
            return Err(format!("Для новой приёмки сначала откройте задачу {id} снова."));
        }
    }
    Ok(())
}

#[tauri::command]
pub async fn sx_project_write(
    app: tauri::AppHandle, project_root: String, name: String, content: String,
    expected_content: Option<String>, remove_task_id: Option<String>,
) -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(move || {
        initialize(&app)?;
        write_project_file(&root(&app)?, &project_root, &name, &content, expected_content.as_deref(), remove_task_id.as_deref())
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
pub fn sx_workspace_identity() -> Result<String,String> { access::identity() }

fn update_workspace_editors(dir: &Path, project: &str, editors: Vec<String>, expected: Option<&str>) -> Result<String,String> {
    let _guard = STORE_LOCK.lock().map_err(|error|error.to_string())?;
    let path = project_path(dir,project,"workspace.json")?;
    let existing = match std::fs::read_to_string(&path) {
        Ok(raw) => Some(raw),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => None,
        Err(e) => return Err(e.to_string()),
    };
    if existing.as_deref() != expected { return Err("Конструктор изменился. Обновите проект перед записью.".into()); }
    let current = match &existing {
        Some(raw) => serde_json::from_str(raw).map_err(|e|e.to_string())?,
        None => json!({"schemaVersion":1,"layout":"columns","widgets":[]}),
    };
    validate_workspace(&current)?;
    let updated = access::update(&current,&access::identity()?,editors)?;
    validate_workspace(&updated)?;
    let raw = serde_json::to_string(&updated).map_err(|e|e.to_string())?;
    history::prepare(dir,project,existing.as_deref(),&updated)?;
    atomic(&path,raw.as_bytes())?;
    Ok(raw)
}

#[tauri::command]
pub async fn sx_workspace_set_editors(app: tauri::AppHandle, project_root: String, editors: Vec<String>, expected_content: Option<String>) -> Result<String,String> {
    tauri::async_runtime::spawn_blocking(move || update_workspace_editors(&root(&app)?,&project_root,editors,expected_content.as_deref()))
        .await.map_err(|e|e.to_string())?
}

#[tauri::command]
pub async fn sx_workspace_history(app: tauri::AppHandle, project_root: String) -> Result<Vec<Value>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let dir = root(&app)?;
        let _guard = STORE_LOCK.lock().map_err(|e| e.to_string())?;
        history::summaries(&dir, &project_root)
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
pub async fn sx_workspace_version(app: tauri::AppHandle, project_root: String, id: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let dir = root(&app)?;
        let _guard = STORE_LOCK.lock().map_err(|e| e.to_string())?;
        history::version(&dir, &project_root, &id)
    }).await.map_err(|e| e.to_string())?
}

fn write_project_file(dir: &Path, project: &str, name: &str, content: &str, expected: Option<&str>, remove_task_id: Option<&str>) -> Result<(), String> {
    let _guard = STORE_LOCK.lock().map_err(|error|error.to_string())?;
    let data: Value = serde_json::from_str(content).map_err(|error|error.to_string())?;
    if name == "backlog.json" && !data["tasks"].is_array() { return Err("Нет массива задач.".into()); }
    if name == "backlog_log.json" && !data.is_array() { return Err("Ожидался журнал изменений.".into()); }
    let path = project_path(dir, project, name)?;
    if matches!(name, "workspace.json" | "backlog.json") {
        let existing = match std::fs::read_to_string(&path) {
            Ok(raw) => Some(raw),
            Err(error) if error.kind() == std::io::ErrorKind::NotFound => None,
            Err(error) => return Err(error.to_string()),
        };
        if name == "workspace.json" {
            if existing.as_deref() != expected {
                return Err("Конструктор изменился. Обновите проект перед записью.".into());
            }
            if let Some(raw) = &existing {
                let current:Value = serde_json::from_str(raw).map_err(|e|e.to_string())?;
                validate_workspace(&current)?;
                if current.get("access").is_some() { access::allow_content(&current,&data,&access::identity()?)?; }
            }
            validate_workspace(&data)?;
            history::prepare(dir, project, existing.as_deref(), &data)?;
        } else {
            validate_backlog_write(existing.as_deref(), expected, &data, remove_task_id)?;
        }
    }
    atomic(&path, content.as_bytes())
}

#[tauri::command]
pub async fn sx_verify_restore(app: tauri::AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let source = root(&app)?;
        let snapshot = {
            let _guard = STORE_LOCK.lock().map_err(|e| e.to_string())?;
            export_at(&source, &crate::core_live::live_root())?
        };
        let temporary = tempfile::Builder::new().prefix("streamxr-restore-check-").tempdir().map_err(|e| e.to_string())?;
        let restored = temporary.path().join("stream-core");
        import_data(&restored, &snapshot)?;
        let readback = export_data(&restored)?;
        let mut sections = Vec::new();
        for (key, location) in [("agents","agents.json"), ("skills","skills.json"), ("skillBodies","skills"), ("live","live"),
            ("models","models.json"), ("documents","knowledge"), ("projects","projects"),
            ("journal","../journal.jsonl"), ("decisions","decisions.jsonl")] {
            let items = &snapshot[key];
            let count = items.as_array().map(Vec::len).or_else(|| items.as_object().map(|map| map.len())).unwrap_or(0);
            sections.push(json!({"section":key,"source":source.join(location),"count":count,"matches":items == &readback[key]}));
        }
        temporary.close().map_err(|e| e.to_string())?;
        Ok(json!({"snapshotSchema":snapshot["schemaVersion"],"source":source,"isolated":true,
            "allMatched":sections.iter().all(|s| s["matches"] == true),"sections":sections,
            "scope":"Переносимые знания, навыки, реестры, проекты и журналы. Учётные данные исключены из снимка."}))
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
pub fn sx_knowledge_export(app: tauri::AppHandle, include_snapshot: Option<bool>) -> Result<Value, String> {
    initialize(&app)?;
    let _guard = STORE_LOCK.lock().map_err(|error|error.to_string())?;
    let dir = root(&app)?;
    let data = export_at(&dir, &crate::core_live::live_root())?;
    let path = dir.join("exports").join(format!("stream-knowledge-{}.json",uuid::Uuid::new_v4()));
    write_json(&path,&data)?;
    let mut result = json!({"path":path});
    if include_snapshot.unwrap_or(true) {
        result["snapshot"] = data;
    }
    Ok(result)
}

#[tauri::command]
pub fn sx_knowledge_import(app: tauri::AppHandle, snapshot: Value) -> Result<Value, String> {
    validate_snapshot(&snapshot)?;
    initialize(&app)?;
    let _guard = STORE_LOCK.lock().map_err(|error|error.to_string())?;
    let dir = root(&app)?;
    let backup = dir.join("exports").join(format!("before-import-{}.json",uuid::Uuid::new_v4()));
    let live = crate::core_live::live_root();
    write_json(&backup,&export_at(&dir, &live)?)?;
    import_at(&dir, &live, &snapshot)?;
Ok(json!({"restored":true,"backup":backup.to_string_lossy(),"conflicts":dir.join("conflicts").exists()}))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn project_identity_preserves_main_and_distinguishes_independent_roots() {
        assert_eq!(project_key("project:streamxr"), "streamxr");
        let main = crate::repo_root();
        let main_str = main.to_string_lossy().to_string();
        assert_eq!(project_key(main_str.as_str()), "streamxr", "главный проект сохраняет постоянный ключ");
        let other = main.join("independent-root");
        let k2 = project_key(other.to_string_lossy().as_ref());
        assert_ne!(k2, "streamxr", "независимый корень получает свой ключ");
        assert_eq!(k2.len(), 64, "ключ независимого корня — хеш пути");
        assert_eq!(k2, project_key(other.to_string_lossy().to_lowercase().as_str()), "регистр не меняет ключ");
    }

    #[test]
    fn chat_revisions_and_project_binding_preserve_existing_work() {
        let temp = tempfile::tempdir().unwrap();
        let dir = temp.path();
        let rev = chat_record(dir, "none:dev", vec![json!({"id":"q","content":"Первый вопрос"})], None).unwrap();
        assert!(chat_record(dir, "none:dev", vec![], None).is_err());
        chat_record(dir, "none:dev", vec![], Some(rev.clone())).unwrap();
        assert!(chat_record(dir, "none:dev", vec![], Some(rev)).is_err());
        let from = "project:Демо";
        let to = "D:/Демо";
        let data = json!({"tasks":[{"id":"B01","origin":{"session":"none:dev","message":"q"}}]});
        write_json(&project_path(dir,from,"backlog.json").unwrap(), &data).unwrap();
        bind_project_files(dir,from,to).unwrap();
        bind_project_files(dir,from,to).unwrap();
        let dest = project_path(dir,to,"backlog.json").unwrap();
        assert_eq!(read_json(&dest,Value::Null).unwrap(),data);
        let later = json!({"tasks":[{"id":"B02"}]});
        write_json(&dest,&later).unwrap();
        assert!(bind_project_files(dir,from,to).is_err());
        assert_eq!(read_json(&dest,Value::Null).unwrap(),later);
    }

    fn workspace_fixture() -> Value {
        json!({"schemaVersion":1,"layout":"columns","widgets":[
            {"id":"chart.1","type":"chart","title":"По статусам","tableId":"t1","groupBy":"area"},
            {"id":"t1","type":"table","title":"Задачи","source":"backlog","filter":{"status":"doing"},"groupBy":"status"}
        ]})
    }

    #[test]
    fn csv_tables_preserve_rows_bindings_and_filters_through_snapshot() {
        let dir = tempfile::tempdir().unwrap();
        let project = "project:csv";
        let doc = json!({"schemaVersion":2,"layout":"columns","widgets":[
            {"id":"k","type":"kpi","title":"Количество","tableId":"t"},
            {"id":"g","type":"chart","title":"Статус","tableId":"t","groupBy":"col:1"},
            {"id":"t","type":"table","source":"csv","title":"Поставки","groupBy":"col:0","filter":{"column":1,"value":"Готово"},
             "dataset":{"columns":["Код","Статус"],"rows":[["001","Готово"],["002","В работе"]]}}]});
        let raw = doc.to_string();
        write_project_file(dir.path(),project,"workspace.json",&raw,None,None).unwrap();
        let snapshot = export_data(dir.path()).unwrap();
        let copy = tempfile::tempdir().unwrap();
        import_data(copy.path(), &snapshot).unwrap();
        assert_eq!(read_json(&project_path(copy.path(),project,"workspace.json").unwrap(),Value::Null).unwrap(),doc);
        for (pointer, bad) in [
            ("/widgets/0/tableId", json!("absent")), ("/widgets/1/groupBy", json!("col:2")),
            ("/widgets/2/dataset/rows/0", json!([42,1])), ("/widgets/2/dataset/columns/1", json!("код")),
            ("/widgets/2/filter/column", json!(2)), ("/schemaVersion", json!(1))
        ] {
            let mut invalid = doc.clone();
            *invalid.pointer_mut(pointer).unwrap() = bad;
            assert!(validate_workspace(&invalid).is_err(), "{pointer}");
        }
    }

    #[test]
    fn portable_workspace_roles_keep_the_current_authority_on_edit_and_restore() {
        let owner = format!("win-{}", "a".repeat(64));
        let editor = format!("win-{}", "b".repeat(64));
        let viewer = format!("win-{}", "c".repeat(64));
        let previous = workspace_fixture();
        let managed = access::update(&previous,&owner,vec![editor.clone()]).unwrap();
        assert!(validate_workspace(&managed).is_ok());
        let mut updated = managed.clone(); updated["layout"] = json!("rows");
        assert!(access::allow_content(&managed,&updated,&editor).is_ok());
        assert!(access::allow_content(&managed,&updated,&viewer).is_err());
        assert!(access::allow_content(&managed,&previous,&editor).is_err());
        assert!(access::allow_content(&managed,&previous,&owner).is_err());
        assert!(access::update(&managed,&editor,vec![]).is_err());
        assert!(access::update(&managed,&viewer,vec![]).is_err());
        for bad in [vec![editor.clone(),editor.clone()],vec![owner.clone()],vec!["not-an-account".into()]] {
            assert!(access::update(&managed,&owner,bad).is_err());
        }
        let revoked = access::update(&managed,&owner,vec![]).unwrap();
        assert_eq!(access::role(&revoked["access"],&editor).unwrap(),"viewer");
    }

    #[cfg(windows)]
    #[test]
    fn native_workspace_write_and_snapshot_merge_respect_persisted_owner() {
        let tmp = tempfile::tempdir().unwrap();
        let dir = tmp.path();
        let user = access::identity().unwrap();
        assert!(access::valid_principal(&user));
        let foreign = format!("win-{}", "d".repeat(64));
        assert_ne!(user,foreign);
        let private = workspace_fixture();
        let managed = access::update(&private,&foreign,vec![user.clone()]).unwrap();
        let raw = managed.to_string();
        let filename = "workspace.json";
        let project = "project:grants";
        write_project_file(dir,project,filename,&raw,None,None).unwrap();
        assert!(update_workspace_editors(dir,project,vec![],Some(&raw)).is_err());
        assert!(write_project_file(dir,project,filename,&private.to_string(),Some(&raw),None).is_err());
        let mut changed = managed.clone(); changed["layout"] = json!("rows");
        write_project_file(dir,project,filename,&changed.to_string(),Some(&raw),None).unwrap();
        let snapshot = export_data(dir).unwrap();
        let restored = tempfile::tempdir().unwrap();
        import_data(restored.path(),&snapshot).unwrap();
        assert_eq!(read_json(&project_path(restored.path(),project,filename).unwrap(),Value::Null).unwrap(),changed);
        let viewer = access::update(&private,&foreign,vec![]).unwrap();
        let viewer_raw = viewer.to_string();
        let target = "project:viewer";
        write_project_file(dir,target,filename,&viewer_raw,None,None).unwrap();
        assert!(write_project_file(dir,target,filename,&raw,Some(&viewer_raw),None).is_err());
        assert!(bind_project_files(dir,project,target).is_err());
        let mut incoming = snapshot.clone();
        incoming["projects"][project_key(target)] = json!({"workspace":managed});
        import_data(dir,&incoming).unwrap();
        assert_eq!(read_json(&project_path(dir,target,filename).unwrap(),Value::Null).unwrap(),viewer);
        let local = "project:owner";
        let first = update_workspace_editors(dir,local,vec![],None).unwrap();
        assert!(update_workspace_editors(dir,local,vec![foreign],None).is_err());
        assert_eq!(serde_json::from_str::<Value>(&first).unwrap()["access"]["owner"],user);
    }

    #[test]
    fn chart_interactions_survive_native_export_binding_and_history() {
        let local = tempfile::tempdir().unwrap();
        let copy = tempfile::tempdir().unwrap();
        let dir = local.path();
        let project = "project:charts";
        let mut doc = workspace_fixture();
        let chart_index = doc["widgets"].as_array().unwrap().iter().position(|w| w["type"] == "chart").unwrap();
        let before = doc.to_string();
        write_project_file(dir,project,"workspace.json",&before,None,None).unwrap();
        let rule = json!({"event":"category.select","action":"filterBoundTable","minCount":2});
        doc["widgets"][chart_index]["interaction"] = rule.clone();
        assert!(validate_workspace(&doc).is_err());
        doc["schemaVersion"] = json!(3);
        let after = doc.to_string();
        write_project_file(dir,project,"workspace.json",&after,Some(&before),None).unwrap();
        let snapshot = export_data(dir).unwrap();
        import_data(copy.path(), &snapshot).unwrap();
        assert_eq!(read_json(&project_path(copy.path(),project,"workspace.json").unwrap(),Value::Null).unwrap(),doc);
        let history = history::summaries(dir,project).unwrap();
        let prior = history::version(dir,project,history[0]["id"].as_str().unwrap()).unwrap();
        assert_ne!(prior["schemaVersion"],3);
        for bad in [json!(null),json!({"event":"category.select","action":"filterBoundTable","minCount":0}),
            json!({"event":"category.select","action":"filterBoundTable","minCount":1.9}),
            json!({"event":"category.select","action":"other","minCount":2}),
            json!({"event":"category.select","action":"filterBoundTable","minCount":2,"tableId":"elsewhere"})] {
            doc["widgets"][chart_index]["interaction"] = bad;
            assert!(validate_workspace(&doc).is_err());
        }
    }

    #[test]
    fn workspace_history_recovers_after_interruption_and_stale_writes() {
        let temp = tempfile::tempdir().unwrap();
        let dir = temp.path();
        let project = "project:history";
        let a = workspace_fixture();
        let mut b = a.clone();
        b["layout"] = json!("rows");
        let a_raw = serde_json::to_string_pretty(&a).unwrap();
        let b_raw = b.to_string();
        write_project_file(dir,project,"workspace.json",&a_raw,None,None).unwrap();
        let initial = history::summaries(dir,project).unwrap();
        assert_eq!(initial.len(), 1);
        history::prepare(dir,project,Some(&a_raw),&b).unwrap(); // App stops before workspace write.
        assert_eq!(history::summaries(dir,project).unwrap(),initial);
        assert!(write_project_file(dir,project,"workspace.json",&b_raw,Some("stale"),None).is_err());
        assert_eq!(history::summaries(dir,project).unwrap(),initial);
        write_project_file(dir,project,"workspace.json",&b_raw,Some(&a_raw),None).unwrap();
        let earlier = history::summaries(dir,project).unwrap();
        let id = earlier[0]["id"].as_str().unwrap();
        assert_eq!(history::version(dir,project,id).unwrap(),a);
        assert!(history::version(dir,"project:other",id).is_err());
        bind_project_files(dir,project,"D:/History Test").unwrap();
        assert_eq!(history::version(dir,"D:/History Test",id).unwrap(),a);
        write_project_file(dir,project,"workspace.json",&a_raw,Some(&b_raw),None).unwrap();
        let after = history::summaries(dir,project).unwrap();
        assert_eq!(history::version(dir,project,after[0]["id"].as_str().unwrap()).unwrap(),b);
        assert!(!after.iter().any(|r| r["id"] == id));
    }

    #[test]
    fn workspace_history_caps_previous_versions_and_ignores_same_content() {
        let temp = tempfile::tempdir().unwrap();
        let dir = temp.path();
        let project = "project:bounded";
        let mut doc = workspace_fixture();
        let mut raw = None;
        for i in 0..25 {
            doc["widgets"][0]["title"] = json!(format!("Диаграмма {i}"));
            let next = doc.to_string();
            write_project_file(dir,project,"workspace.json",&next,raw.as_deref(),None).unwrap();
            raw = Some(next);
        }
        let rows = history::summaries(dir,project).unwrap();
        assert_eq!(rows.len(),20);
        assert_eq!(history::version(dir,project,rows[0]["id"].as_str().unwrap()).unwrap()["widgets"][0]["title"],"Диаграмма 23");
        write_project_file(dir,project,"workspace.json",&serde_json::to_string_pretty(&doc).unwrap(),raw.as_deref(),None).unwrap();
        assert_eq!(history::summaries(dir,project).unwrap(),rows);
    }

    #[test]
    fn workspace_validates_schema_identifiers_and_table_references() {
        let doc = workspace_fixture();
        assert!(validate_workspace(&doc).is_ok());
        let mut unicode = doc.clone();
        unicode["widgets"][0]["title"] = json!("🌐".repeat(120));
        assert!(validate_workspace(&unicode).is_ok());
        unicode["widgets"][0]["title"] = json!("🌐".repeat(121));
        assert!(validate_workspace(&unicode).is_err());
        assert!(validate_workspace(&json!({"schemaVersion":1,"layout":"rows","widgets":[]})).is_ok());
        for (pointer, bad) in [
            ("/schemaVersion", json!(4)), ("/layout", json!("free")), ("/widgets", json!({})),
            ("/widgets/0/id", json!("t1")), ("/widgets/1/id", json!("../outside")),
            ("/widgets/0/id", json!("x".repeat(81))), ("/widgets/0/title", json!("я".repeat(121))),
            ("/widgets/0/title", json!(" ")), ("/widgets/0/type", json!("html")), ("/widgets/0/groupBy", json!("bogus")),
            ("/widgets/1/source", json!("files")), ("/widgets/1/filter/status", json!("invalid")),
            ("/widgets/0/tableId", json!("chart.1")), ("/widgets/0/tableId", json!("missing"))
        ] {
            let mut invalid = doc.clone();
            *invalid.pointer_mut(pointer).unwrap() = bad;
            assert!(validate_workspace(&invalid).is_err(), "{pointer}");
        }
        let mut invalid = doc.clone();
        invalid["widgets"][1]["tasks"] = json!([]);
        assert!(validate_workspace(&invalid).is_err());
        let mut many = doc;
        many["widgets"] = json!((0..65).map(|n| json!({"id":n.to_string(),"type":"table","title":"T",
            "source":"backlog","filter":{"status":"all"},"groupBy":"status"})).collect::<Vec<_>>());
        assert!(validate_workspace(&many).is_err());
        many["widgets"].as_array_mut().unwrap().pop();
        assert!(validate_workspace(&many).is_ok());
    }

    #[test]
    fn workspace_concurrent_writers_require_the_original_bytes() {
        let temp = tempfile::tempdir().unwrap();
        let dir = temp.path();
        let file = "workspace.json";
        let project = "project:Constructor";
        let initial = serde_json::to_string_pretty(&workspace_fixture()).unwrap();
        write_project_file(dir, project, file, &initial, None, None).unwrap();
        assert!(write_project_file(dir, project, file, &initial, None, None).is_err());
        assert!(write_project_file(dir, project, file, &initial, Some(&workspace_fixture().to_string()), None).is_err());
        let barrier = std::sync::Barrier::new(2);
        let winners = std::thread::scope(|scope| {
            let threads: Vec<_> = ["А", "Б"].into_iter().map(|title| {
                let mut document = workspace_fixture();
                document["widgets"][1]["title"] = json!(title);
                let text = document.to_string();
                let base = &initial;
                let start = &barrier;
                scope.spawn(move || {
                    start.wait();
                    write_project_file(dir, project, file, &text, Some(base), None).ok().map(|()| text)
                })
            }).collect();
            threads.into_iter().filter_map(|t| t.join().unwrap()).collect::<Vec<_>>()
        });
        assert_eq!(winners.len(), 1);
        let path = project_path(dir, project, file).unwrap();
        assert_eq!(std::fs::read_to_string(&path).unwrap(), winners[0]);
        assert!(write_project_file(dir, project, file, "{}", Some(&winners[0]), None).is_err());
        assert_eq!(std::fs::read_to_string(&path).unwrap(), winners[0]);
    }

    #[test]
    fn workspace_export_redacts_sensitive_ids_without_breaking_charts() {
        let folder = tempfile::tempdir().unwrap();
        let dir = folder.path().join("stream-core");
        let project = "project:redaction";
        let mut doc = workspace_fixture();
        let sensitive_id = format!("sk-{}", "A".repeat(24));
        doc["widgets"][1]["id"] = json!(sensitive_id);
        doc["widgets"][0]["tableId"] = json!(sensitive_id);
        doc["widgets"][0]["id"] = json!("redacted-widget-1");
        write_project_file(&dir,project,"workspace.json",&doc.to_string(),None,None).unwrap();
        let data = export_data(&dir).unwrap();
        let portable = &data["projects"][project_key(project)]["workspace"];
        validate_workspace(portable).unwrap();
        assert!(!portable.to_string().contains(&sensitive_id));
        assert_eq!(portable["widgets"][1]["id"], portable["widgets"][0]["tableId"]);
        assert_ne!(portable["widgets"][0]["id"], portable["widgets"][1]["id"]);
    }

    #[test]
    fn workspace_only_project_restores_binds_and_keeps_local_edits() {
        let temp = tempfile::tempdir().unwrap();
        let first = temp.path().join("first/stream-core");
        let other = temp.path().join("second/stream-core");
        let project = "project:actions";
        let key = project_key(project);
        let incoming = workspace_fixture();
        std::fs::create_dir_all(&first).unwrap();
        write_project_file(&first, project, "workspace.json", &incoming.to_string(), None, None).unwrap();
        let snapshot = export_data(&first).unwrap();
        assert_eq!(snapshot["projects"][&key], json!({"workspace":incoming}));
        import_data(&other, &snapshot).unwrap();
        assert_eq!(export_data(&other).unwrap()["projects"], snapshot["projects"]);
        assert!(!project_path(&other, project, "backlog.json").unwrap().exists());
        let path = project_path(&other, project, "workspace.json").unwrap();
        let raw = std::fs::read_to_string(&path).unwrap();
        let mut local = incoming.clone();
        local["layout"] = json!("rows");
        write_project_file(&other, project, "workspace.json", &local.to_string(), Some(&raw), None).unwrap();
        for _ in 0..2 { import_data(&other, &snapshot).unwrap(); }
        assert_eq!(read_json(&path, Value::Null).unwrap(), local);
        let mut conflicts = std::fs::read_dir(other.join("conflicts/workspaces")).unwrap();
        let saved = conflicts.next().unwrap().unwrap().path();
        assert_eq!(read_json(&saved, Value::Null).unwrap(), incoming);
        assert!(conflicts.next().is_none());
        let destination = "D:/Actions";
        bind_project_files(&other, project, destination).unwrap();
        assert_eq!(read_json(&project_path(&other,destination,"workspace.json").unwrap(),Value::Null).unwrap(),local);
        let before = export_data(&other).unwrap()["projects"].clone();
        let mut invalid = snapshot.clone();
        invalid["projects"][&key]["workspace"]["widgets"][0]["tableId"] = json!("absent");
        assert!(import_data(&other,&invalid).is_err());
        assert_eq!(export_data(&other).unwrap()["projects"], before);
        let mut older = snapshot;
        older["projects"][&key] = json!({"backlog":{"tasks":[]},"log":[]});
        import_data(&other, &older).unwrap();
        assert_eq!(read_json(&path, Value::Null).unwrap(), local);
        assert_eq!(export_data(&other).unwrap()["projects"][&key]["backlog"], json!({"tasks":[]}));
    }

    #[test]
    fn backlog_write_preserves_live_ids_and_revision() {
        let live = json!({"tasks": [{"id": "B181"}, {"id": "B273"}, {"id": "B274"}]});
        let raw = live.to_string();
        let repo = json!({"tasks": [{"id": "B01"}, {"id": "B117"}]});
        assert!(validate_backlog_write(Some(&raw), None, &repo, None).is_err());
        assert!(validate_backlog_write(Some(&raw), Some(&raw), &repo, None).is_err());
        assert!(validate_backlog_write(Some(&raw), Some(&raw), &repo, Some("B181")).is_err());
        assert!(validate_backlog_write(Some(&raw), Some("{}"), &live, None).is_err());
        assert!(validate_backlog_write(Some(&raw), Some(&raw), &live, None).is_ok());
        let updated = json!({"tasks": [{"id": "B181", "status": "doing"}, {"id": "B273"}, {"id": "B274"}, {"id": "B275"}]});
        assert!(validate_backlog_write(Some(&raw), Some(&raw), &updated, None).is_ok());
        let removed = json!({"tasks": [{"id": "B181"}, {"id": "B273"}]});
        assert!(validate_backlog_write(Some(&raw), Some(&raw), &removed, Some("B274")).is_ok());
        assert!(validate_backlog_write(Some(&raw), Some(&raw), &removed, None).is_err());
    }

    #[test]
    fn accepted_backlog_receipt_survives_edits_and_allows_explicit_reopening() {
        let saved = json!({"tasks":[{"id":"B1","status":"done","evidence":"Проверено","verification":{"turn":"t1"}}]});
        let raw = saved.to_string();
        let check = |next: &Value| validate_backlog_write(Some(&raw), Some(&raw), next, None);
        let mut next = saved.clone();
        next["tasks"][0]["title"] = json!("Уточнённое название");
        assert!(check(&next).is_ok());
        next["tasks"][0]["verification"] = Value::Null;
        assert!(check(&next).is_err());
        next["tasks"][0]["status"] = json!("todo");
        assert!(check(&next).is_ok());
    }

    #[test]
    fn roy_imported_defaults_keep_local_notes_settings_and_overrides() {
        let header = "# Role\nOld\n- one\n- two\n";
        let sha = hash(header.as_bytes());
        let notes = "\r\nМой порядок действий.\n\n";
        let old = json!({"id":"roy","name":"roy","zone":"оркестрация","builtin":true,
            "mission":"Old","rules":["one","two"],"prefer":"local","updated":57,
            "connectors":["editor"],"enabled":false,"instruction":header.replace('\n',"\r\n")+notes});
        let migrate = |v:&mut Value| crate::stream_core::upgrade_imported_coordinator(v,"new\n",4,&sha).unwrap();
        let mut row = old.clone();
        migrate(&mut row);
        assert_eq!(row["mission"], crate::core_ontology::coordinator_mission().unwrap());
        assert_eq!(row["instruction"], format!("new\n{notes}"));
        for field in ["name","enabled","updated","prefer","connectors"] {
            assert_eq!(row[field], old[field]);
        }
        let once = row.clone();
        migrate(&mut row);
        assert_eq!(row, once);
        for (k,v) in [("builtin",json!(false)),("mission",json!("owner")),
                      ("instruction",json!("edited")),("rules",json!(["owner"]))] {
            let mut custom = old.clone();
            custom[k]=v;
            let before = custom.clone();
            migrate(&mut custom);
            assert_eq!(custom,before);
        }
    }

    #[test]
    fn roy_coordinator_upgrades_only_the_legacy_defaults() {
        let temp = tempfile::tempdir().unwrap();
        let dir = temp.path().join("stream-core");
        std::fs::create_dir(&dir).unwrap();
        initialize_dir(&dir).unwrap();
        let registry = dir.join("agents.json");
        let marker = dir.join("knowledge_manifest.json");
        let mut rows = read_json(&registry, Value::Null).unwrap();
        let index = rows.as_array().unwrap().iter().position(|a| a["id"] == "roy").unwrap();
        let initial = rows[index].clone();
        assert_eq!(initial["mission"], crate::core_ontology::coordinator_mission().unwrap());
        assert_eq!(initial["prefer"], "any");
        assert_eq!(initial["connectors"], json!([]));
        let old = json!({
            "id":"roy","name":"РОЙ","zone":"подготовка","builtin":true,
            "mission":"Готовит контекст, проверенные решения и инструкции для UX, Figma и проверки.",
            "rules":["Роль — инструкция модели, не отдельный процесс.","Сначала факты из проекта и UI Kit.",
                     "Применяй только дизайн-систему выбранного проекта.","Передать проверяющим критерии сценария и состояния."],
            "connectors":["figma"],"prefer":"local","updated":42,"enabled":false,
            "instruction":"Личное обучение."
        });
        let mut previous = read_json(&marker, Value::Null).unwrap();
        previous.as_object_mut().unwrap().remove("royCoordinatorVersion");
        rows[index] = old.clone();
        write_json(&registry, &rows).unwrap();
        write_json(&marker, &previous).unwrap();
        initialize_dir(&dir).unwrap();
        let after = read_json(&registry, Value::Null).unwrap();
        for field in ["zone", "mission", "rules", "prefer", "connectors"] {
            assert_eq!(after[index][field], initial[field]);
        }
        for field in ["enabled", "instruction", "updated"] {
            assert_eq!(after[index][field], old[field]);
        }
        initialize_dir(&dir).unwrap();
        assert_eq!(read_json(&registry, Value::Null).unwrap(), after);

        rows[index]["mission"] = json!("Моя миссия.");
        write_json(&registry, &rows).unwrap();
        write_json(&marker, &previous).unwrap();
        initialize_dir(&dir).unwrap();
        assert_eq!(read_json(&registry, Value::Null).unwrap()[index], rows[index]);
    }

    #[test]
    fn devops_agent_migrates_once_without_overwriting_a_profile() {
        let root = tempfile::tempdir().unwrap();
        let dir = root.path().join("stream-core");
        std::fs::create_dir(&dir).unwrap();
        initialize_dir(&dir).unwrap();
        let registry = dir.join("agents.json");
        let marker = dir.join("knowledge_manifest.json");
        let mut agents = read_json(&registry, Value::Null).unwrap();
        let expected = agents.as_array().unwrap().iter().find(|agent| agent["id"] == "devops").unwrap().clone();
        assert_eq!(expected["enabled"], true);
        assert_eq!(expected["name"], "DevOps");
        assert!(expected["instruction"].as_str().unwrap().contains("ui.installation_report"));
        agents.as_array_mut().unwrap().retain(|agent| agent["id"] != "devops");
        write_json(&registry, &agents).unwrap();
        let mut older = read_json(&marker, Value::Null).unwrap();
        older.as_object_mut().unwrap().remove("devopsAgentVersion");
        write_json(&marker, &older).unwrap();
        initialize_dir(&dir).unwrap();
        let mut upgraded = read_json(&registry, Value::Null).unwrap();
        assert_eq!(upgraded.as_array().unwrap().last(), Some(&expected));
        let custom = upgraded.as_array_mut().unwrap().last_mut().unwrap();
        custom["enabled"] = json!(false);
        custom["instruction"] = json!("Проверено на моей установке.");
        write_json(&registry, &upgraded).unwrap();
        write_json(&marker, &older).unwrap();
        initialize_dir(&dir).unwrap();
        assert_eq!(read_json(&registry, Value::Null).unwrap(), upgraded);
    }

    #[test]
    fn live_equipment_survives_merge_and_legacy_import() {
        let temp = tempfile::tempdir().unwrap();
        let dir = temp.path().join("profile/stream-core");
        let local = "Первый метод проверяет состояние образца по результату повторного открытия.";
        let other = "Второй метод проверяет состояние образца после изменения входных значений.";
        atomic(&dir.join("live/skills/measure.md"), local.as_bytes()).unwrap();
        let mut snapshot = export_data(&dir).unwrap();
        assert_eq!(snapshot["live"]["skills/measure"], local);
        snapshot["live"]["skills/measure"] = json!(other);
        import_data(&dir, &snapshot).unwrap();
        assert_eq!(export_data(&dir).unwrap()["live"]["skills/measure"], local);
        assert!(dir.join("conflicts/live").is_dir());
        snapshot.as_object_mut().unwrap().remove("live");
        import_data(&dir, &snapshot).unwrap();
        assert_eq!(export_data(&dir).unwrap()["live"]["skills/measure"], local);
    }

    #[test]
    fn portable_store_preserves_local_changes_and_restores() {
        let workspace = std::env::temp_dir().join(format!("stream-store-test-{}", uuid::Uuid::new_v4()));
        let first = workspace.join("one").join("stream-core");
        std::fs::create_dir_all(&first).unwrap();
        initialize_dir(&first).unwrap();
        let before = read_json(&first.join("agents.json"), json!([])).unwrap();
        assert!(!before.as_array().unwrap().is_empty());
        let skill_count = read_json(&first.join("skills.json"), json!([])).unwrap().as_array().unwrap().len();
        assert!(skill_count >= 24);
        let mut local = before.clone();
        local[0]["instruction"] = json!("Проверенное местное обучение");
        local[0]["updated"] = json!(9999999999999u64);
        write_json(&first.join("agents.json"), &local).unwrap();
        atomic(&first.join("knowledge").join("local-lesson.md"), b"verified-local-lesson").unwrap();
        // Смена версии сохраняет даже намеренно удалённые задачи и пользовательские поля навыка.
        let backlog = first.join("projects/streamxr/backlog.json");
        atomic(&backlog, br#"{"tasks":[],"local":true}"#).unwrap();
        let method = first.join("skills/figma-use.md");
        atomic(&method, b"personal practice").unwrap();
        let old_skill = read_json(&first.join("skills.json"), json!([])).unwrap();
        let mut edited = old_skill.clone();
        let local_skill = edited.as_array_mut().unwrap().iter_mut().find(|row| row["id"] == "figma-use").unwrap();
        local_skill["enabled"] = json!(false);
        local_skill["custom"] = json!("local");
        write_json(&first.join("skills.json"), &edited).unwrap();
        let mut manifest = read_json(&first.join("knowledge_manifest.json"), json!({})).unwrap();
        manifest["version"] = json!("previous");
        write_json(&first.join("knowledge_manifest.json"), &manifest).unwrap();
        initialize_dir(&first).unwrap();
        assert_eq!(read_json(&first.join("agents.json"), json!([])).unwrap()[0]["instruction"], "Проверенное местное обучение");
        assert_eq!(std::fs::read(&backlog).unwrap(), br#"{"tasks":[],"local":true}"#);
        assert_eq!(std::fs::read(&method).unwrap(), b"personal practice");
        assert_eq!(read_json(&first.join("skills.json"), json!([])).unwrap(), edited);
        let snapshot = export_data(&first).unwrap();
        validate_snapshot(&snapshot).unwrap();
        let second = workspace.join("two").join("stream-core");
        import_data(&second, &snapshot).unwrap();
        import_data(&second, &snapshot).unwrap();
        let restored = export_data(&second).unwrap();
        assert_eq!(restored["agents"], snapshot["agents"]);
        assert_eq!(restored["skills"], snapshot["skills"]);
        assert_eq!(restored["skillBodies"], snapshot["skillBodies"]);
        assert_eq!(restored["projects"], snapshot["projects"]);
        assert_eq!(restored["journal"], snapshot["journal"]);
        assert_eq!(restored["documents"]["local-lesson.md"]["content"], "verified-local-lesson");
        assert!(relative("../outside.md").is_err());
        assert!(relative("C:/outside.md").is_err());
        let mut invalid = snapshot.clone();
        invalid["documents"]["../outside.md"] = json!({"content":"bad","encoding":"text"});
        assert!(import_data(&second, &invalid).is_err());
        assert!(!workspace.join("two").join("outside.md").exists());
        std::fs::remove_dir_all(&workspace).unwrap();
    }
}
