use super::{atomic, hash, inside, project_key, project_path, validate_workspace};
use flate2::{read::GzDecoder, write::GzEncoder, Compression};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{fs::File, io::{Read, Write}, path::{Path, PathBuf}, time::{SystemTime, UNIX_EPOCH}};

const MAX_VERSIONS: usize = 20;
const CONTENT_BUDGET: usize = 8 * 1024 * 1024;
const DECODE_LIMIT: usize = CONTENT_BUDGET + 3 * 1024 * 1024;

#[derive(Serialize, Deserialize)]
struct Revision {
    id: String,
    at: u64,
    doc: Value,
}

#[derive(Serialize, Deserialize)]
struct Pending {
    next: String,
    before: Revision,
}

#[derive(Default, Serialize, Deserialize)]
struct Journal {
    entries: Vec<Revision>,
    pending: Option<Pending>,
}

fn path(dir: &Path, project: &str) -> Result<PathBuf, String> {
    if project.trim().is_empty() { return Err("Выберите проект.".into()); }
    inside(dir, &format!("projects/{}/workspace-history-v1.json.gz", project_key(project)))
}

fn empty() -> Value { json!({"schemaVersion":1,"layout":"columns","widgets":[]}) }

fn digest(doc: &Value) -> Result<String, String> {
    let mut sorted = doc.clone();
    sorted.sort_all_objects();
    Ok(hash(&serde_json::to_vec(&sorted).map_err(|e| e.to_string())?))
}

fn read(path: &Path) -> Result<Journal, String> {
    let file = match File::open(path) {
        Ok(f) => f,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(Journal::default()),
        Err(e) => return Err(e.to_string()),
    };
    let mut raw = Vec::new();
    GzDecoder::new(file).take((DECODE_LIMIT + 1) as u64).read_to_end(&mut raw)
        .map_err(|e| format!("Ошибка чтения истории проекта: {e}"))?;
    if raw.len() > DECODE_LIMIT { return Err("Превышен размер локальной истории.".into()); }
    let journal: Journal = serde_json::from_slice(&raw).map_err(|e| format!("Повреждена история проекта: {e}"))?;
    if journal.entries.len() > MAX_VERSIONS { return Err("Некорректное число версий в истории.".into()); }
    Ok(journal)
}

fn save(path: &Path, journal: &Journal) -> Result<(), String> {
    let mut gzip = GzEncoder::new(Vec::new(), Compression::fast());
    serde_json::to_writer(&mut gzip, journal).map_err(|e| e.to_string())?;
    gzip.flush().map_err(|e| e.to_string())?;
    atomic(path, &gzip.finish().map_err(|e| e.to_string())?)
}

// The journal is written first. Materialize the previous version only if the
// subsequent atomic workspace write actually reached disk, even after a restart.
fn committed(path: &Path, current: &str) -> Result<Vec<Revision>, String> {
    let Journal { mut entries, pending } = read(path)?;
    if let Some(pending) = pending.filter(|p| p.next == current) {
        entries.retain(|r| r.id != pending.before.id);
        entries.insert(0, pending.before);
    }
    entries.retain(|r| r.id != current);
    trim(&mut entries)?;
    Ok(entries)
}

fn trim(entries: &mut Vec<Revision>) -> Result<(), String> {
    entries.truncate(MAX_VERSIONS);
    let mut size = 0;
    for (index, revision) in entries.iter().enumerate() {
        size += serde_json::to_vec(&revision.doc).map_err(|e| e.to_string())?.len();
        if size > CONTENT_BUDGET { entries.truncate(index); break; }
    }
    Ok(())
}

pub(super) fn prepare(dir: &Path, project: &str, old: Option<&str>, next: &Value) -> Result<(), String> {
    let before = match old {
        Some(raw) => serde_json::from_str(raw).map_err(|e| e.to_string())?,
        None => empty(),
    };
    if before == *next { return Ok(()); }
    validate_workspace(&before)?;
    let path = path(dir, project)?;
    let id = digest(&before)?;
    let entries = committed(&path, &id)?;
    let at = SystemTime::now().duration_since(UNIX_EPOCH).map_err(|e| e.to_string())?.as_millis() as u64;
    let pending = Pending {next:digest(next)?, before:Revision {id, at, doc:before}};
    save(&path, &Journal {entries, pending:Some(pending)})
}

fn versions(dir: &Path, project: &str) -> Result<Vec<Revision>, String> {
    let doc = super::read_json(&project_path(dir,project,"workspace.json")?, empty())?;
    committed(&path(dir,project)?, &digest(&doc)?)
}

pub(super) fn summaries(dir: &Path, project: &str) -> Result<Vec<Value>, String> {
    Ok(versions(dir,project)?.into_iter().map(|revision| json!({
        "id":revision.id, "at":revision.at, "layout":revision.doc["layout"],
        "widgets":revision.doc["widgets"].as_array().map_or(0,Vec::len)
    })).collect())
}

pub(super) fn version(dir: &Path, project: &str, id: &str) -> Result<Value, String> {
    let revision = versions(dir,project)?.into_iter().find(|r| r.id == id)
        .ok_or("Версия недоступна. Обновите историю проекта.")?;
    validate_workspace(&revision.doc)?;
    if digest(&revision.doc)? != id { return Err("Содержимое версии не прошло проверку.".into()); }
    Ok(revision.doc)
}

pub(super) fn bind(dir: &Path, old: &str, new: &str) -> Result<(), String> {
    let mut history = versions(dir, old)?;
    if history.is_empty() { return Ok(()); }
    history.extend(versions(dir, new)?);
    history.sort_by_key(|r| std::cmp::Reverse(r.at));
    let mut used = std::collections::BTreeSet::new();
    history.retain(|r| used.insert(r.id.clone()));
    trim(&mut history)?;
    save(&path(dir,new)?, &Journal {entries:history, pending:None})
}
