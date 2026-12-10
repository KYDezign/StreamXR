use rusqlite::{params, Connection, OptionalExtension};
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::fs::{self, File};
use std::io::{Read, Seek, SeekFrom};
use std::path::{Path, PathBuf};
use tauri::Manager;

fn optional_json(path: &Path) -> Result<Option<Value>, String> {
    match fs::read(path) {
        Ok(bytes) => serde_json::from_slice(&bytes)
            .map(Some)
            .map_err(|e| format!("{}: {e}", path.display())),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(format!("{}: {e}", path.display())),
    }
}

fn registry(dir: &Path, name: &str) -> Result<Vec<Value>, String> {
    let Some(value) = optional_json(&dir.join(name))? else {
        return Ok(vec![]);
    };
    let rows = value
        .as_array()
        .ok_or_else(|| format!("Неверный формат {name}"))?;
    Ok(rows
        .iter()
        .map(|r| {
            json!({"id":r["id"],"name":r["name"],"provider":r["provider"],
        "zone":r["zone"],"enabled":r["enabled"],"updated":r["updated"]})
        })
        .collect())
}

// Limit reads by byte count even when a single historical request contains a large attachment.
fn tail(path: &Path) -> Result<Vec<Value>, String> {
    let mut file = match File::open(path) {
        Ok(f) => f,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(vec![]),
        Err(e) => return Err(e.to_string()),
    };
    let end = file.metadata().map_err(|e| e.to_string())?.len();
    let offset = end.saturating_sub(192 * 1024);
    file.seek(SeekFrom::Start(offset))
        .map_err(|e| e.to_string())?;
    let mut bytes = Vec::new();
    file.take(end - offset)
        .read_to_end(&mut bytes)
        .map_err(|e| e.to_string())?;
    let lines: Vec<_> = bytes.split(|c| *c == b'\n').collect();
    let mut out = Vec::new();
    for line in lines
        .into_iter()
        .skip(usize::from(offset > 0))
        .rev()
        .filter(|l| !l.is_empty())
        .take(100)
    {
        if let Ok(row) = serde_json::from_slice::<Value>(line) {
            out.push(row);
        }
    }
    Ok(out)
}

fn record_counts(path: &Path, at: i64, counts: &Value) -> Result<Vec<Value>, String> {
    let read = || -> rusqlite::Result<Vec<Value>> {
        let mut db = Connection::open(path)?;
        db.busy_timeout(std::time::Duration::from_secs(2))?;
        let tx = db.transaction_with_behavior(rusqlite::TransactionBehavior::Immediate)?;
        tx.execute(
            "CREATE TABLE IF NOT EXISTS counts (at INTEGER PRIMARY KEY, body TEXT NOT NULL)",
            [],
        )?;
        let last: Option<(i64, String)> = tx
            .query_row(
                "SELECT at,body FROM counts ORDER BY at DESC LIMIT 1",
                [],
                |r| Ok((r.get(0)?, r.get(1)?)),
            )
            .optional()?;
        let body = counts.to_string();
        const DAY: i64 = 86_400_000;
        if !last.is_some_and(|(t, ref s)| t / DAY == at / DAY && s == &body) {
            tx.execute(
                "INSERT OR REPLACE INTO counts VALUES (?1,?2)",
                params![at, body],
            )?;
            tx.execute("DELETE FROM counts WHERE at < ?1", [at - 91 * DAY])?;
        }
        // Keep first and last observations per UTC day for the 90-day view.
        let history = {
            let mut q=tx.prepare("SELECT at,body FROM counts WHERE at IN (SELECT min(at) FROM counts GROUP BY at/86400000 UNION SELECT max(at) FROM counts GROUP BY at/86400000) ORDER BY at")?;
            let rows = q.query_map([], |r| Ok((r.get::<_, i64>(0)?, r.get::<_, String>(1)?)))?;
            let mut history = vec![];
            for row in rows {
                let (t, s) = row?;
                let v = serde_json::from_str::<Value>(&s).map_err(|e| {
                    rusqlite::Error::FromSqlConversionFailure(
                        1,
                        rusqlite::types::Type::Text,
                        Box::new(e),
                    )
                })?;
                history.push(json!({"at":t,"counts":v}));
            }
            history
        };
        tx.commit()?;
        Ok(history)
    };
    read().map_err(|e| format!("История наблюдений: {e}"))
}

fn files_in(base: &Path, dir: &Path, out: &mut Vec<PathBuf>) -> Result<(), String> {
    if !dir.exists() {
        return Ok(());
    }
    for item in fs::read_dir(dir).map_err(|e| e.to_string())? {
        let item = item.map_err(|e| e.to_string())?;
        let meta = fs::symlink_metadata(item.path()).map_err(|e| e.to_string())?;
        #[cfg(windows)]
        {
            use std::os::windows::fs::MetadataExt;
            if meta.file_attributes() & 0x400 != 0 {
                continue;
            }
        }
        if meta.is_dir() {
            files_in(base, &item.path(), out)?;
        } else if meta.is_file() {
            out.push(
                item.path()
                    .strip_prefix(base)
                    .map_err(|e| e.to_string())?
                    .to_owned(),
            );
        }
    }
    Ok(())
}

fn snapshot(profile: &Path) -> Result<Value, String> {
    let dir = profile.join("stream-core");
    if !dir.is_dir() {
        return Err("Профиль ядра ещё не создан".into());
    }
    let agents = registry(&dir, "agents.json")?;
    let skills = registry(&dir, "skills.json")?;
    let models = registry(&dir, "models.json")?;
    let ontology = crate::core_ontology::model();
    let knowledge = dir.join("knowledge");
    let mut paths = vec![];
    for section in ["kb", "knowledge", "docs"] {
        files_in(&knowledge, &knowledge.join(section), &mut paths)?;
    }
    let mut references: Vec<_> = paths
        .into_iter()
        .filter(|p| {
            matches!(
                p.extension().and_then(|s| s.to_str()),
                Some("md" | "txt" | "json")
            )
        })
        .map(|p| p.to_string_lossy().replace('\\', "/"))
        .collect();
    references.sort();
    let at = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_err(|e| e.to_string())?
        .as_millis() as i64;
    let counts = json!({"agents":agents.len(),"skills":skills.len(),"models":models.len(),"ontology":ontology["classes"].as_array().map(Vec::len),"references":references.len()});
    let learn = dir.join("learning");
    fs::create_dir_all(&learn).map_err(|e| e.to_string())?;
    let history = record_counts(&learn.join("dashboard.sqlite3"), at, &counts)?;
    let events = tail(&profile.join("journal.jsonl"))?;
    let course =
        optional_json(&knowledge.join("learning/figma-course-input.json"))?.unwrap_or(Value::Null);
    let assessments = optional_json(&knowledge.join("learning/arsenal-assessments.json"))?
        .unwrap_or_else(|| json!([]));
    let control = optional_json(&learn.join("control-rounds.json"))?;
    let mut feed = vec![];
    for r in events {
        if !r["type"].is_string() {
            continue;
        }
        feed.push(json!({"at":r["t"],"id":r["eventId"],"task":r["taskId"],"kind":r["type"],"actor":r["actor"].as_str().or(r["model"].as_str()).or(r["worker"].as_str()),"label":r["label"].as_str().or(r["tool"].as_str()).or(r["summary"].as_str()).map(|s|s.chars().take(180).collect::<String>()),"status":r["status"]}));
    }
    let trace_dir = dir.join("models");
    if trace_dir.is_dir() {
        for entry in fs::read_dir(&trace_dir).map_err(|e| e.to_string())? {
            let entry = entry.map_err(|e| e.to_string())?;
            if !entry.file_type().map_err(|e| e.to_string())?.is_file()
                || entry.path().extension().and_then(|s| s.to_str()) != Some("jsonl")
            {
                continue;
            }
            for r in tail(&entry.path())?.into_iter().take(8) {
                feed.push(json!({"at":r["at"],"kind":"model_trace","actor":r["model"],
                    "label":r["skill"].as_str().filter(|s|!s.is_empty()).unwrap_or("Ход модели"),"status":r["verdict"]}));
            }
        }
    }
    for (kind, rows) in [("skill_update", &skills), ("agent_update", &agents)] {
        for row in rows {
            if let Some(n) = row["updated"].as_u64().filter(|n| *n > 0) {
                feed.push(json!({"at":if n<10_000_000_000 {n*1000}else{n},"kind":kind,"label":row["name"]}));
            }
        }
    }
    feed.sort_by_key(|e| std::cmp::Reverse(e["at"].as_u64().unwrap_or(0)));
    feed.truncate(100);
    let flow = optional_json(&learn.join("figma-community/live-activity.json"))?;
    Ok(
        json!({"at":at,"counts":counts,"history":history,"agents":agents,"skills":skills,"models":models,
        "ontology":ontology,"methods":crate::core_ontology::skills(),"references":references,"feed":feed,
        "flow":flow,"activity":course["learningActivity"],"records":assessments,"control":control}),
    )
}

#[tauri::command]
pub async fn learning_dashboard_snapshot(app: tauri::AppHandle) -> Result<Value, String> {
    let profile = crate::journal_path(&app)?
        .parent()
        .ok_or("Нет папки профиля")?
        .to_owned();
    tauri::async_runtime::spawn_blocking(move || snapshot(&profile))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
pub async fn learning_dashboard_diagrams(app: tauri::AppHandle) -> Result<Value, String> {
    let base = crate::journal_path(&app)?
        .parent()
        .ok_or("Нет профиля")?
        .join("stream-core/knowledge");
    tauri::async_runtime::spawn_blocking(move || {
        let mut paths = vec![];
        files_in(&base, &base, &mut paths)?;
        let mut diagrams = BTreeMap::new();
        for path in paths {
            let ext = path
                .extension()
                .and_then(|e| e.to_str())
                .unwrap_or("")
                .to_ascii_lowercase();
            if !matches!(ext.as_str(), "md" | "mmd" | "mermaid" | "puml" | "plantuml") {
                continue;
            }
            let file = base.join(&path);
            let src = fs::read_to_string(file).map_err(|e| format!("{}: {e}", path.display()))?;
            let key = path.to_string_lossy().replace('\\', "/");
            if ext != "md" {
                diagrams.insert(key, json!({"format":ext,"source":src}));
                continue;
            }
            let mut lines = src.lines();
            let mut index = 0;
            while let Some(line) = lines.next() {
                let line = line.trim();
                if let Some(format) = line
                    .strip_prefix("```")
                    .filter(|f| matches!(*f, "mermaid" | "plantuml" | "puml"))
                {
                    let body = lines
                        .by_ref()
                        .take_while(|l| l.trim() != "```")
                        .collect::<Vec<_>>()
                        .join("\n");
                    index += 1;
                    diagrams.insert(
                        format!("{key} · {index}"),
                        json!({"format":format,"source":body}),
                    );
                }
            }
        }
        Ok(json!(diagrams))
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
pub async fn learning_dashboard_open(app: tauri::AppHandle) -> Result<(), String> {
    if let Some(window) = app.get_webview_window("learning-dashboard") {
        window.unminimize().map_err(|e| e.to_string())?;
        return window.set_focus().map_err(|e| e.to_string());
    }
    tauri::WebviewWindowBuilder::new(
        &app,
        "learning-dashboard",
        tauri::WebviewUrl::App("index.html".into()),
    )
    .title("Обучение ядра · СТРИМ")
    .inner_size(1000., 760.)
    .min_inner_size(480., 400.)
    .build()
    .map(|_| ())
    .map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn learning_dashboard_development() -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(|| {
        let root = crate::repo_root();
        if !root.join(".git").exists() || !root.join("frontend/src-tauri").is_dir() {
            return Ok(Value::Null);
        }
        let run = |args: &[&str]| -> Result<String, String> {
            let mut command = std::process::Command::new("git");
            command
                .current_dir(&root)
                .env("GIT_OPTIONAL_LOCKS", "0")
                .args(["-c", "core.quotepath=false"])
                .args(args);
            #[cfg(windows)]
            {
                use std::os::windows::process::CommandExt;
                command.creation_flags(0x08000000);
            }
            let out = command.output().map_err(|e| e.to_string())?;
            if !out.status.success() {
                return Err("Git не вернул состояние репозитория".into());
            }
            Ok(String::from_utf8_lossy(&out.stdout).into_owned())
        };
        let commit = run(&["log", "-1", "--format=%h %s"])?;
        let changes = run(&[
            "status",
            "--porcelain=v1",
            "--untracked-files=normal",
            "--",
            "frontend/src",
            "frontend/src-tauri/src",
            "skills",
            "agents",
            "core",
            "knowledge",
            "docs",
        ])?;
        Ok(json!({"commit":commit.trim(),"files":changes.lines().collect::<Vec<_>>()}))
    })
    .await
    .map_err(|e| e.to_string())?
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn counts_survive_reopen_and_multiple_views() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("dashboard.sqlite3");
        let first = json!({"skills":47});
        assert_eq!(record_counts(&path, 1000, &first).unwrap().len(), 1);
        assert_eq!(record_counts(&path, 2000, &first).unwrap().len(), 1);
        let rows = record_counts(&path, 3000, &json!({"skills":46})).unwrap();
        assert_eq!(rows[0]["counts"]["skills"], 47);
        assert_eq!(rows[1]["counts"]["skills"], 46);
        assert_eq!(
            record_counts(&path, 86_401_000, &json!({"skills":46}))
                .unwrap()
                .len(),
            3
        );
    }

    #[test]
    fn large_journal_reads_recent_complete_events() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("journal.jsonl");
        let mut bytes = serde_json::to_vec(&json!({"blob":"z".repeat(600000)})).unwrap();
        bytes.extend_from_slice(b"\n{\"type\":\"checkpoint\"}\n");
        fs::write(&path, bytes).unwrap();
        let rows = tail(&path).unwrap();
        assert_eq!(rows, vec![json!({"type":"checkpoint"})]);
    }
}

#[tauri::command]
pub async fn learning_dashboard_reference(
    app: tauri::AppHandle,
    path: String,
) -> Result<String, String> {
    let base = crate::journal_path(&app)?
        .parent()
        .ok_or("Нет профиля")?
        .join("stream-core/knowledge");
    tauri::async_runtime::spawn_blocking(move || {
        if !matches!(path.split('/').next(), Some("kb" | "knowledge" | "docs")) {
            return Err("Выберите материал из справочника".into());
        }
        if !base.join(&path).is_file() {
            return Err("Материал не найден".into());
        }
        let file = crate::core_store::inside(&base, &path)?
            .canonicalize()
            .map_err(|e| e.to_string())?;
        if !file.starts_with(base.canonicalize().map_err(|e| e.to_string())?)
            || !matches!(
                file.extension().and_then(|e| e.to_str()),
                Some("md" | "txt" | "json")
            )
        {
            return Err("Недоступный материал".into());
        }
        let mut bytes = Vec::new();
        File::open(file)
            .map_err(|e| e.to_string())?
            .take(32769)
            .read_to_end(&mut bytes)
            .map_err(|e| e.to_string())?;
        let truncated = bytes.len() > 32768;
        bytes.truncate(32768);
        let mut preview = String::from_utf8_lossy(&bytes).into_owned();
        if truncated {
            preview.push_str("\n… Показано начало документа.")
        }
        Ok(preview)
    })
    .await
    .map_err(|e| e.to_string())?
}
