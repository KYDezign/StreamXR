//! Project overlays are data. Only the main window supplies the current selection.
//! No knowledge operation accepts a root, actor, grant, or storage key.
use crate::{
    core_gate,
    core_store::{self, atomic, hash, project_id_text, project_key},
};
use base64::Engine;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::{
    collections::BTreeSet,
    fs,
    io::Read,
    path::{Path, PathBuf},
    sync::{Mutex, OnceLock},
};
use tauri::{AppHandle, State, WebviewWindow};

const MAX_FILE: usize = 4 * 1024 * 1024;
const MAX_TOTAL: usize = 32 * 1024 * 1024;
const MAX_FILES: usize = 2048;

#[derive(Default)]
pub(crate) struct Selection(Mutex<Option<Project>>);

struct Project {
    id: String,
    key: String,
    folder: Option<String>,
    workspace_key: String,
}

fn select(id: &Value, projects: &[Value]) -> Result<Option<Project>, String> {
    if id.is_null() {
        return Ok(None);
    }
    let wanted = project_id_text(id).ok_or("Не указан ID проекта.")?;
    let mut ids = BTreeSet::new();
    let mut keys = BTreeSet::new();
    let mut selected = None;
    for row in projects {
        let id = project_id_text(&row["id"]).ok_or("В реестре отсутствует ID проекта.")?;
        if !matches!(row["path"], Value::Null | Value::String(_)) {
            return Err("Некорректная привязка проекта.".into());
        }
        let folder = row["path"].as_str().filter(|s| !s.is_empty());
        let source = if let Some(path) = folder {
            if !Path::new(path).is_absolute() || path.trim() != path {
                return Err("Не подтверждён путь проекта.".into());
            }
            path.to_owned()
        } else {
            let name = row["name"]
                .as_str()
                .filter(|s| !s.trim().is_empty())
                .ok_or("Нет имени проекта.")?;
            format!("project:{name}")
        };
        // Existing workspaces use the display name for unbound projects.
        // Knowledge must survive renames without inheriting a reused name.
        let workspace_key = project_key(&source);
        let key = if folder.is_some() {
            workspace_key.clone()
        } else {
            project_key(&format!("project-id:{id}"))
        };
        if !ids.insert(id.clone()) || !keys.insert(key.clone()) {
            return Err("Проект неоднозначно определён в реестре.".into());
        }
        if id == wanted {
            selected = Some(Project {
                id,
                key,
                folder: folder.map(String::from),
                workspace_key,
            });
        }
    }
    selected
        .map(Some)
        .ok_or_else(|| "Выбранный проект отсутствует в реестре.".into())
}

#[tauri::command]
pub(crate) fn knowledge_select_project(
    window: WebviewWindow,
    state: State<'_, Selection>,
    project_id: Value,
    projects: Vec<Value>,
) -> Result<(), String> {
    if window.label() != "main" {
        return Err("Проект выбирается в основном окне.".into());
    }
    let mut active = state.0.lock().map_err(|e| e.to_string())?;
    *active = None;
    *active = select(&project_id, &projects)?;
    Ok(())
}

fn selected<'a>(active: Option<&'a Project>, id: &Value) -> Result<&'a Project, String> {
    let wanted = project_id_text(id).ok_or("Не указан ID проекта.")?;
    active
        .filter(|p| p.id == wanted)
        .ok_or_else(|| "Активный проект изменился. Обновите контекст.".into())
}

#[derive(Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Entry {
    path: String,
    sha256: String,
    size: usize,
}

#[derive(Serialize, Deserialize)]
#[serde(rename_all = "camelCase", deny_unknown_fields)]
struct Manifest {
    schema_version: u32,
    project_key: String,
    files: Vec<Entry>,
}

fn valid_digest(s: &str) -> bool {
    s.len() == 64
        && s.bytes()
            .all(|b| b.is_ascii_hexdigit() && !b.is_ascii_uppercase())
}

fn document_path(path: &str) -> Result<(), String> {
    let invalid = |part: &str| {
        let stem = part
            .split('.')
            .next()
            .unwrap_or("")
            .trim_end()
            .to_ascii_uppercase();
        part.is_empty()
            || part.ends_with(['.', ' '])
            || part.trim() != part
            || part.contains(['\\', ':', '*', '?', '"', '<', '>', '|', '~'])
            || part.chars().any(char::is_control)
            || matches!(
                stem.as_str(),
                "CON" | "NUL" | "AUX" | "PRN" | "CONIN$" | "CONOUT$"
            )
            || (stem.starts_with("COM") || stem.starts_with("LPT"))
                && stem[3..].chars().all(char::is_numeric)
    };
    if path.len() > 512
        || path.split('/').any(invalid)
        || matches!(
            path.split('/')
                .next()
                .unwrap()
                .to_ascii_lowercase()
                .as_str(),
            "projects" | "objects" | "manifest.json" | "pending-review"
        )
    {
        return Err("Недопустимый путь документа знаний.".into());
    }
    Ok(())
}

impl Manifest {
    fn validate(&self, key: &str) -> Result<(), String> {
        if self.schema_version != 1 || self.project_key != key || self.files.len() > MAX_FILES {
            return Err("Манифест не соответствует проекту или формату.".into());
        }
        let mut paths = BTreeSet::new();
        let mut total = 0;
        for entry in &self.files {
            document_path(&entry.path)?;
            if !valid_digest(&entry.sha256)
                || entry.size > MAX_FILE
                || !paths.insert(entry.path.to_lowercase())
            {
                return Err("Некорректный документ в манифесте.".into());
            }
            total += entry.size;
            if total > MAX_TOTAL {
                return Err("Превышен размер базы знаний проекта.".into());
            }
        }
        Ok(())
    }
}

fn linked(meta: &fs::Metadata) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if meta.file_attributes() & 0x400 != 0 {
            return true;
        }
    }
    meta.file_type().is_symlink()
}

// Check every component *before* creating its child. A canonical prefix alone
// would allow a junction to a sibling project within stream-core.
fn checked(root: &Path, relative: &str, create_parents: bool) -> Result<PathBuf, String> {
    let mut path = root.to_path_buf();
    let root_meta = fs::symlink_metadata(root).map_err(|e| e.to_string())?;
    if linked(&root_meta) || !root_meta.is_dir() {
        return Err("Недопустимая папка ядра.".into());
    }
    let mut parts = relative.split('/').peekable();
    while let Some(part) = parts.next() {
        if matches!(part, "" | "." | "..") || part.contains(['\\', ':']) {
            return Err("Недопустимый путь.".into());
        }
        path.push(part);
        let dir = parts.peek().is_some();
        let meta = match fs::symlink_metadata(&path) {
            Ok(meta) => meta,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound && dir && create_parents => {
                fs::create_dir(&path).map_err(|e| e.to_string())?;
                fs::symlink_metadata(&path).map_err(|e| e.to_string())?
            }
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => continue,
            Err(e) => return Err(e.to_string()),
        };
        if linked(&meta) || (dir && !meta.is_dir()) || (!dir && !meta.is_file()) {
            return Err("Ссылки и специальные файлы в знаниях запрещены.".into());
        }
    }
    Ok(path)
}

fn read_optional(path: &Path, limit: usize) -> Result<Option<Vec<u8>>, String> {
    let mut options = fs::OpenOptions::new();
    options.read(true);
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;
        options.custom_flags(0x00200000); // FILE_FLAG_OPEN_REPARSE_POINT
    }
    let file = match options.open(path) {
        Ok(file) => file,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(e) => return Err(e.to_string()),
    };
    let meta = file.metadata().map_err(|e| e.to_string())?;
    if !meta.is_file() || linked(&meta) || meta.len() > limit as u64 {
        return Err("Недопустимый файл знаний.".into());
    }
    let mut bytes = vec![];
    file.take(limit as u64 + 1)
        .read_to_end(&mut bytes)
        .map_err(|e| e.to_string())?;
    if bytes.len() > limit {
        return Err("Размер документа превышен.".into());
    }
    Ok(Some(bytes))
}

struct Overlay<'a> {
    root: &'a Path,
    base: String,
    manifest: Manifest,
    compat: bool,
}

impl<'a> Overlay<'a> {
    fn open(root: &'a Path, key: &str, compat: bool) -> Result<Self, String> {
        if key != project_key(&crate::repo_root().to_string_lossy()) && !valid_digest(key) {
            return Err("Неверный ключ проекта.".into());
        }
        let base = format!("projects/{key}/knowledge");
        let path = checked(root, &format!("{base}/manifest.json"), false)?;
        let manifest = match read_optional(&path, MAX_FILE)? {
            Some(data) => serde_json::from_slice(&data)
                .map_err(|e| format!("Повреждён манифест знаний: {e}"))?,
            None => Manifest {
                schema_version: 1,
                project_key: key.to_owned(),
                files: vec![],
            },
        };
        manifest.validate(key)?;
        Ok(Self {
            root,
            base,
            manifest,
            compat,
        })
    }

    fn content(&self, entry: &Entry) -> Result<Vec<u8>, String> {
        let object = format!("{}/objects/{}", self.base, entry.sha256);
        let mut data = read_optional(&checked(self.root, &object, false)?, entry.size)?;
        if data.is_none() && self.compat {
            let old = format!("{}/{}", self.base, entry.path);
            data = read_optional(&checked(self.root, &old, false)?, entry.size)?;
        }
        let data = data.ok_or("В проекте отсутствует документ из манифеста.")?;
        if data.len() != entry.size || hash(&data) != entry.sha256 {
            return Err("Не совпадает SHA-256 документа проекта.".into());
        }
        Ok(data)
    }

    fn write(mut self, path: String, data: &[u8]) -> Result<Value, String> {
        document_path(&path)?;
        if data.len() > MAX_FILE {
            return Err("Документ слишком большой.".into());
        }
        let sha = hash(data);
        self.manifest.files.retain(|e| e.path != path);
        self.manifest.files.push(Entry {
            path: path.clone(),
            sha256: sha.clone(),
            size: data.len(),
        });
        self.manifest.files.sort_by(|a, b| a.path.cmp(&b.path));
        self.manifest.validate(&self.manifest.project_key)?;
        let object = checked(self.root, &format!("{}/objects/{sha}", self.base), true)?;
        match read_optional(&object, data.len())? {
            Some(old) if old != data => return Err("Повреждён объект знаний.".into()),
            Some(_) => (),
            None => atomic(&object, data)?,
        }
        let target = checked(self.root, &format!("{}/manifest.json", self.base), true)?;
        atomic(
            &target,
            &serde_json::to_vec_pretty(&self.manifest).map_err(|e| e.to_string())?,
        )?;
        Ok(
            json!({"path": path, "sha256": sha, "size": data.len(), "projectKey": self.manifest.project_key}),
        )
    }

    fn export(&self) -> Result<Value, String> {
        let mut documents = serde_json::Map::new();
        for entry in &self.manifest.files {
            let bytes = self.content(entry)?;
            documents.insert(
                entry.path.clone(),
                document(&entry.path, bytes, "project", None, None),
            );
        }
        Ok(json!({"manifest": self.manifest, "documents": documents}))
    }
}

fn tool_seed() -> Result<&'static Value, String> {
    static SEED: OnceLock<Result<Value, String>> = OnceLock::new();
    SEED.get_or_init(|| serde_json::from_str(core_store::SEED).map_err(|e| e.to_string()))
        .as_ref()
        .map_err(Clone::clone)
}

fn tool_entry<'a>(seed: &'a Value, path: &'a str) -> Option<(&'a str, &'a Value)> {
    let key = seed["aliases"][path].as_str().unwrap_or(path);
    seed["files"].get(key).map(|file| (key, file))
}

fn document(
    path: &str,
    data: Vec<u8>,
    scope: &str,
    start: Option<usize>,
    max: Option<usize>,
) -> Value {
    let sha = hash(&data);
    match String::from_utf8(data) {
        Ok(full) => {
            let from = start.unwrap_or(1).max(1) - 1;
            let lines = full.lines().count();
            let content = match max {
                Some(limit) => full
                    .lines()
                    .skip(from)
                    .take(limit.min(1000))
                    .collect::<Vec<_>>()
                    .join("\n"),
                None => full, // Lossless export, including CRLF and trailing newline.
            };
            json!({"path":path,"scope":scope,"sourceKind":"knowledge_document","sha256":sha,
                   "encoding":"text","content":content,"lines":lines,"startLine":from+1})
        }
        Err(e) => json!({"path":path,"scope":scope,"sourceKind":"knowledge_document","sha256":sha,
            "encoding":"base64","content":base64::engine::general_purpose::STANDARD.encode(e.as_bytes())}),
    }
}

fn read(
    root: &Path,
    overlay: Option<&Overlay>,
    path: &str,
    start: Option<usize>,
    max: Option<usize>,
    compat: bool,
) -> Result<Value, String> {
    document_path(path)?;
    if let Some((key, file)) = tool_entry(tool_seed()?, path) {
        document_path(key)?;
        let mut bytes = core_store::bytes(file)?;
        if compat {
            // A legacy global file is eligible only when identical to the approved seed.
            let legacy = checked(root, &format!("knowledge/{key}"), false)?;
            if let Some(data) = read_optional(&legacy, MAX_FILE)? {
                if hash(&data) == hash(&bytes) {
                    bytes = data;
                }
            }
        }
        return Ok(document(key, bytes, "tool", start, max));
    }
    let project = overlay.ok_or("Документ инструмента не найден.")?;
    let entry = project
        .manifest
        .files
        .iter()
        .find(|f| f.path == path)
        .ok_or("Документ проекта не найден.")?;
    Ok(document(
        path,
        project.content(entry)?,
        "project",
        start,
        max,
    ))
}

fn list(overlay: Option<&Overlay>, query: Option<String>) -> Result<Value, String> {
    let query = query.unwrap_or_default().to_lowercase();
    let seed = tool_seed()?;
    let mut result = vec![];
    for (path, file) in seed["files"]
        .as_object()
        .ok_or("Нет материалов инструмента.")?
    {
        if path.to_lowercase().contains(&query) {
            result.push(json!({"path":path, "encoding":file["encoding"], "scope":"tool"}));
        }
    }
    if let Some(project) = overlay {
        for entry in &project.manifest.files {
            if tool_entry(seed, &entry.path).is_some() {
                return Err("Документ проекта перекрывает знания инструмента.".into());
            }
            if entry.path.to_lowercase().contains(&query) {
                result.push(json!({"path":entry.path, "sha256":entry.sha256, "size":entry.size, "scope":"project"}));
            }
        }
    }
    Ok(Value::Array(result))
}

fn with_knowledge(
    app: &AppHandle,
    state: &Selection,
    project_id: Option<Value>,
    write: bool,
    operation: impl FnOnce(&Path, Option<Overlay>, bool) -> Result<Value, String>,
) -> Result<Value, String> {
    let active = state.0.lock().map_err(|e| e.to_string())?;
    let project = project_id
        .as_ref()
        .map(|id| selected(active.as_ref(), id))
        .transpose()?;
    let key = project.map(|p| p.key.as_str()).unwrap_or("tool");
    core_gate::authorize(app, "app-agent", "knowledge_read", Some(key))?;
    if write {
        core_gate::authorize(app, "app-agent", "knowledge_write", Some(key))?;
    }
    if let Some(folder) = project.and_then(|p| p.folder.as_deref()) {
        crate::files::verify_project_folder(app, folder, write)?;
    }
    let _guard = core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let root = core_store::root(app)?;
    if write {
        let project = project.ok_or("Выберите проект.")?;
        let workspace = format!("projects/{}/workspace.json", project.workspace_key);
        if let Some(raw) = read_optional(&checked(&root, &workspace, false)?, MAX_FILE)? {
            let current: Value = serde_json::from_slice(&raw).map_err(|e| e.to_string())?;
            core_store::check_workspace_write(&current)?;
        }
    }
    let compat = std::env::var("STREAMXR_KNOWLEDGE_COMPAT").as_deref() == Ok("1");
    let overlay = project
        .map(|p| Overlay::open(&root, &p.key, compat))
        .transpose()?;
    operation(&root, overlay, compat)
}

#[tauri::command]
pub(crate) fn knowledge_read(
    app: AppHandle,
    state: State<'_, Selection>,
    project_id: Option<Value>,
    path: String,
    start_line: Option<usize>,
    max_lines: Option<usize>,
) -> Result<Value, String> {
    with_knowledge(&app, &state, project_id, false, |root, overlay, compat| {
        read(
            root,
            overlay.as_ref(),
            &path,
            start_line,
            Some(max_lines.unwrap_or(100)),
            compat,
        )
    })
}

#[tauri::command]
pub(crate) fn knowledge_list(
    app: AppHandle,
    state: State<'_, Selection>,
    project_id: Option<Value>,
    query: Option<String>,
) -> Result<Value, String> {
    with_knowledge(&app, &state, project_id, false, |_, overlay, _| {
        list(overlay.as_ref(), query)
    })
}

#[tauri::command]
pub(crate) fn knowledge_write(
    app: AppHandle,
    state: State<'_, Selection>,
    project_id: Value,
    path: String,
    content: String,
) -> Result<Value, String> {
    with_knowledge(&app, &state, Some(project_id), true, |_, overlay, _| {
        if tool_entry(tool_seed()?, &path).is_some() {
            return Err("Общие знания доступны только для чтения.".into());
        }
        overlay
            .ok_or("Выберите проект.")?
            .write(path, content.as_bytes())
    })
}

#[tauri::command]
pub(crate) fn knowledge_export(
    app: AppHandle,
    state: State<'_, Selection>,
    project_id: Value,
) -> Result<Value, String> {
    with_knowledge(&app, &state, Some(project_id), false, |_, overlay, _| {
        overlay.ok_or("Выберите проект.")?.export()
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    const NAME: &str = "figma_ref/common.md";

    #[test]
    fn selection_is_unique_and_tracks_the_current_project_only() {
        let path = crate::repo_root();
        let other = path.join("fixture-other");
        let catalog = [
            json!({"id":7,"name":"A","path":path}),
            json!({"id":"b","name":"A","path":other}),
        ];
        let main = select(&json!(7), &catalog).unwrap();
        assert_eq!(
            main.as_ref().unwrap().key,
            project_key(&path.to_string_lossy())
        );
        assert!(selected(main.as_ref(), &json!("7")).is_ok());
        let next = select(&json!("b"), &catalog).unwrap();
        assert!(selected(next.as_ref(), &json!(7)).is_err());
        assert_ne!(main.unwrap().key, next.unwrap().key);
        assert!(select(&json!("missing"), &catalog).is_err());
        assert!(select(
            &json!(7),
            &[catalog[0].clone(), json!({"id":"7","path":other})]
        )
        .is_err());
        assert!(select(
            &json!(7),
            &[catalog[0].clone(), json!({"id":"no","path":path})]
        )
        .is_err());
        assert!(selected(None, &json!("missing")).is_err());
    }

    #[test]
    fn unbound_project_cannot_inherit_a_reused_name() {
        let key = |id: &str, name: &str| {
            select(&json!(id), &[json!({"id":id, "name":name})])
                .unwrap()
                .unwrap()
                .key
        };
        assert_eq!(key("a", "One"), key("a", "Two"));
        assert_ne!(key("a", "One"), key("b", "One"));
        assert!(select(&json!("a"), &[json!({"id":"a","name":"One","path":false})]).is_err());
    }

    #[test]
    fn two_projects_and_an_unknown_key_never_share_overlay_or_export() {
        let tmp = tempfile::tempdir().unwrap();
        let root = tmp.path();
        let first = project_key(&crate::repo_root().to_string_lossy());
        let second = project_key("project:sample-b");
        let unknown = project_key("project:sample-c");
        for (key, body) in [(&first, "first\r\n"), (&second, "second\n")] {
            Overlay::open(root, key, false)
                .unwrap()
                .write(NAME.into(), body.as_bytes())
                .unwrap();
        }
        for compat in [false, true] {
            for (key, body) in [(&first, "first\r\n"), (&second, "second\n")] {
                let overlay = Overlay::open(root, key, compat).unwrap();
                let doc = read(root, Some(&overlay), NAME, None, None, compat).unwrap();
                assert_eq!(doc["content"], body);
                assert_eq!(doc["scope"], "project");
                let export = overlay.export().unwrap();
                assert_eq!(export["manifest"]["projectKey"], *key);
                assert_eq!(export["documents"][NAME]["content"], body);
                assert_eq!(
                    export["manifest"]["files"][0]["sha256"],
                    hash(body.as_bytes())
                );
                assert_eq!(export["documents"].as_object().unwrap().len(), 1);
                assert_eq!(
                    list(Some(&overlay), Some(NAME.into()))
                        .unwrap()
                        .as_array()
                        .unwrap()
                        .len(),
                    1
                );
            }
            let foreign = Overlay::open(root, &unknown, compat).unwrap();
            assert!(read(root, Some(&foreign), NAME, None, None, compat).is_err());
            assert!(read(root, None, NAME, None, None, compat).is_err());
            assert!(foreign.manifest.files.is_empty());
            assert!(!root.join("projects").join(&unknown).exists());
        }
    }

    #[test]
    fn tool_seed_is_authoritative_even_with_legacy_global_files() {
        let tmp = tempfile::tempdir().unwrap();
        let root = tmp.path();
        let seed = tool_seed().unwrap();
        let (key, file) = seed["files"].as_object().unwrap().iter().next().unwrap();
        let legacy = checked(root, &format!("knowledge/{key}"), true).unwrap();
        fs::write(&legacy, b"private").unwrap();
        let doc = read(root, None, key, None, None, true).unwrap();
        assert_eq!(doc["scope"], "tool");
        assert_eq!(doc["sha256"], hash(&core_store::bytes(file).unwrap()));
        let other = checked(root, &format!("knowledge/{NAME}"), true).unwrap();
        fs::write(&other, b"private").unwrap();
        assert!(read(root, None, NAME, None, None, true).is_err());
        assert!(list(None, None)
            .unwrap()
            .as_array()
            .unwrap()
            .iter()
            .all(|i| i["path"] != NAME));
    }

    #[test]
    fn compatibility_requires_same_key_and_exact_manifest_digest() {
        let tmp = tempfile::tempdir().unwrap();
        let root = tmp.path();
        let key = project_key("project:sample-a");
        let base = format!("projects/{key}/knowledge");
        let manifest = checked(root, &format!("{base}/manifest.json"), true).unwrap();
        let old = checked(root, &format!("{base}/{NAME}"), true).unwrap();
        fs::write(&old, b"old").unwrap();
        let mut meta = json!({"schemaVersion":1,"projectKey":key,"files":[{"path":NAME,"sha256":hash(b"old"),"size":3}]});
        fs::write(&manifest, meta.to_string()).unwrap();
        assert!(Overlay::open(root, &key, false).unwrap().export().is_err());
        assert!(Overlay::open(root, &key, true).unwrap().export().is_ok());
        fs::write(&old, b"bad").unwrap();
        assert!(Overlay::open(root, &key, true).unwrap().export().is_err());
        fs::write(&old, b"old").unwrap();
        let object = checked(root, &format!("{base}/objects/{}", hash(b"old")), true).unwrap();
        fs::write(object, b"bad").unwrap();
        assert!(Overlay::open(root, &key, true).unwrap().export().is_err());
        meta["projectKey"] = json!(project_key("project:sample-b"));
        fs::write(&manifest, meta.to_string()).unwrap();
        assert!(Overlay::open(root, &key, true).is_err());
        meta["projectKey"] = json!(key);
        meta["files"][0]["path"] = json!("../another.md");
        fs::write(&manifest, meta.to_string()).unwrap();
        assert!(Overlay::open(root, &key, true).is_err());
    }

    #[test]
    fn rejects_external_and_special_paths() {
        for name in [
            "",
            "../doc",
            "foo/../x",
            "/absolute",
            r"C:\a",
            r"\\host\share",
            "a:stream",
            "CON.txt",
            "PRN",
            "AUX",
            "LPT1.md",
            "doc.",
            "a//b",
            "manifest.json",
            "projects/foreign",
            "objects/abc",
        ] {
            assert!(document_path(name).is_err(), "{name}");
        }
        assert!(document_path("figma_ref/é тест.md").is_ok());
    }

    #[test]
    fn directory_link_to_another_project_cannot_be_followed() {
        let tmp = tempfile::tempdir().unwrap();
        let root = tmp.path();
        let key = project_key("project:sample-a");
        let link = root.join("projects").join(key.clone());
        let target = root.join("projects").join(project_key("project:sample-b"));
        fs::create_dir_all(&target).unwrap();
        #[cfg(unix)]
        std::os::unix::fs::symlink(&target, &link).unwrap();
        #[cfg(windows)]
        {
            let status = std::process::Command::new("powershell.exe")
                .args(["-NonInteractive","-NoProfile","-Command",
                    "New-Item -ItemType Junction -Path $env:SX_LINK -Target $env:SX_TARGET -ErrorAction Stop | Out-Null"])
                .env("SX_LINK",&link).env("SX_TARGET",&target).status().unwrap();
            assert!(status.success());
        }
        assert!(Overlay::open(root, &key, true).is_err());
        assert!(!target.join("knowledge").exists());
    }
}
