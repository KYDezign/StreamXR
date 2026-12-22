use serde_json::{json, Value};
use std::fs::File;
use std::io::{BufRead, BufReader, Seek, SeekFrom};
use std::path::{Path, PathBuf};
use std::sync::{Mutex, OnceLock};

#[derive(Default)]
struct Index {
    path: PathBuf,
    start: u64,
    offset: u64,
    rows: Vec<Value>,
}

fn brief(value: &Value, limit: usize) -> Option<String> {
    value
        .as_str()
        .map(|s| s.chars().take(limit).collect())
        .filter(|s: &String| !s.is_empty())
}

fn observation(event: &Value, start: u64, end: u64) -> Option<Value> {
    let at = event["t"].as_u64()?;
    if !(start..end).contains(&at) {
        return None;
    }
    let kind = event["type"].as_str()?;
    if !matches!(
        kind,
        "request"
            | "work_phase"
            | "work_call_start"
            | "work_call_finish"
            | "checkpoint"
            | "practice_verified"
            | "editor_observation"
            | "verification"
            | "external_work"
            | "preflight_reject"
            | "provider_stop"
            | "skill_update"
            | "review"
            | "exec"
    ) {
        return None;
    }
    let external = kind == "external_work";
    let label = brief(&event["label"], 210).or_else(|| brief(&event["tool"], 100));
    let actor = if external {
        Some("external-ai")
    } else {
        event["actor"]
            .as_str()
            .or(event["worker"].as_str())
            .or(event["model"].as_str())
    };
    let scene = crate::drawing::measured_scene(event);
    let readback = scene.is_some();
    let source = if external {
        brief(&event["source"], 400)
    } else if readback {
        brief(&event["artifact"], 400)
    } else {
        brief(&event["target"]["path"], 400).or_else(|| brief(&event["editorProject"], 400))
    };
    let detail = if external {
        brief(&event["outcome"], 650)
    } else {
        brief(&event["level"], 250).or_else(|| brief(&event["summary"], 400))
    };
    Some(
        json!({"at":at, "id":event["eventId"], "kind":kind, "task":event["taskId"], "label":label,
        "actor":actor, "status":brief(&event["status"],40), "stage":brief(&event["stage"],40),
        "author":brief(&event["author"],80), "source":source, "detail":detail, "call":event["callId"], "session":event["session"], "planId":event["planId"], "workTask":event["workTask"],
        "executionMode":event["executionMode"],"skill":event["skill"], "methodStep":event["methodStep"], "scene":scene, "editorReadback":readback}),
    )
}

impl Index {
    fn read(&mut self, path: &Path, start: u64, end: u64) -> Result<Value, String> {
        let mut file = match File::open(path) {
            Ok(f) => f,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(json!([])),
            Err(e) => return Err(e.to_string()),
        };
        let size = file.metadata().map_err(|e| e.to_string())?.len();
        if self.start != start || self.path != path || self.offset > size {
            *self = Self {
                path: path.into(),
                start,
                ..Default::default()
            };
        }
        file.seek(SeekFrom::Start(self.offset))
            .map_err(|e| e.to_string())?;
        let mut reader = BufReader::new(file);
        let mut bytes = Vec::new();
        loop {
            bytes.clear();
            let len = reader
                .read_until(b'\n', &mut bytes)
                .map_err(|e| e.to_string())?;
            if len == 0 || bytes.last() != Some(&b'\n') {
                break;
            }
            self.offset += len as u64;
            if let Ok(event) = serde_json::from_slice::<Value>(&bytes) {
                if let Some(row) = observation(&event, start, end) {
                    self.rows.push(row);
                }
            }
        }
        Ok(json!(self.rows))
    }
}

#[tauri::command]
pub async fn learning_dashboard_day(
    app: tauri::AppHandle,
    start: u64,
    end: u64,
) -> Result<Value, String> {
    let span = end.saturating_sub(start);
    if !(23 * 3600000..=25 * 3600000).contains(&span) {
        return Err("Ожидались границы местного дня".into());
    }
    let path = crate::journal_path(&app)?;
    static INDEX: OnceLock<Mutex<Index>> = OnceLock::new();
    tauri::async_runtime::spawn_blocking(move || {
        INDEX
            .get_or_init(|| Mutex::new(Index::default()))
            .lock()
            .map_err(|e| e.to_string())?
            .read(&path, start, end)
    })
    .await
    .map_err(|e| e.to_string())?
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    #[test]
    fn a_saved_scene_readback_identifies_the_tool_reply_and_file() {
        let mut event = json!({"type":"practice_verified", "t":130, "status":"ok",
            "tool":"blender_object_info", "artifact":"Block.blend", "actualMm":[80,40,20]});
        let row = observation(&event, 100, 200).unwrap();
        assert_eq!(row["editorReadback"], true);
        assert_eq!(row["source"], "Block.blend");
        assert!(row["scene"]["sha256"].is_null());
        let digest = "ab".repeat(32);
        event["sha256"] = json!(digest);
        event["callId"] = json!("read");
        let row = observation(&event, 100, 200).unwrap();
        assert_eq!(row["scene"]["sha256"], digest);
        assert_eq!(row["call"], "read");
        assert_eq!(row["scene"]["actualMm"][1].as_f64(), Some(40.0));
        event["actualMm"] = json!([]);
        assert_eq!(observation(&event, 100, 200).unwrap()["editorReadback"], false);
    }

    #[test]
    fn midnight_and_appends_do_not_duplicate_or_lose_a_partial_event() {
        let path = std::env::temp_dir().join(format!("day-{}", uuid::Uuid::new_v4()));
        let mut f = File::create(&path).unwrap();
        writeln!(f, "{}", json!({"type":"external_work","t":99})).unwrap();
        write!(
            f,
            "{}",
            json!({"type":"external_work","t":100,"label":"тест","private":"private"})
        )
        .unwrap();
        let mut index = Index::default();
        assert_eq!(index.read(&path, 100, 200).unwrap(), json!([]));
        writeln!(f).unwrap();
        writeln!(f, "{}", json!({"type":"verification","t":199})).unwrap();
        writeln!(f, "{}", json!({"type":"verification","t":200})).unwrap();
        let rows = index.read(&path, 100, 200).unwrap();
        assert_eq!(rows.as_array().unwrap().len(), 2);
        assert!(rows[0].get("private").is_none());
        assert_eq!(index.read(&path, 100, 200).unwrap(), rows);
        drop(f);
        std::fs::remove_file(path).unwrap();
    }
}
