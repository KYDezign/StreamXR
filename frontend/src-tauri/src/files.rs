// Файловый коннектор StreamXR: доступ облачной модели к выбранным папкам.
// Работает внутри приложения (без сервера и открытых портов).
// Правила:
//  - доступ только к папкам, добавленным пользователем; у каждой свой режим: только чтение или чтение и запись;
//  - путь проверяется после canonicalize, выход за папку через «..» и ссылки невозможен;
//  - файлы с секретами (.env, ключи, сертификаты) не читаются и не пишутся;
//  - перед изменением файла копия кладётся в папку резервных копий приложения;
//  - удаление = перенос в корзину приложения, папки не удаляются;
//  - все изменения пишутся в аудит fs_audit.log.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::fs;
use std::io::{Read, Write};
use std::path::{Component, Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};
use tauri::{AppHandle, Manager};

#[derive(Serialize, Deserialize, Clone)]
pub struct Root {
    pub path: String,
    pub write: bool,
}

const SKIP_DIRS: &[&str] = &[
    ".git",
    "node_modules",
    "target",
    "__pycache__",
    ".venv",
    "venv",
    "dist",
    "build",
];
const MAX_READ_BYTES: u64 = 1_000_000;
const MAX_WRITE_BYTES: usize = 1_000_000;
const MAX_SEARCH_FILE: u64 = 1_000_000;
const MAX_LIST: usize = 500;
const MAX_OUT_CHARS: usize = 60_000;

// ---------- служебное ----------

fn now_secs() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

fn data_dir(app: &AppHandle) -> Result<PathBuf, String> {
    if let Some(d) = crate::data_dir_override() {
        fs::create_dir_all(&d).map_err(|e| format!("Не удалось создать папку данных: {e}"))?;
        return Ok(d);
    }
    let dir = app
        .path()
        .app_data_dir()
        .map_err(|e| format!("Не найдена папка данных приложения: {e}"))?;
    fs::create_dir_all(&dir).map_err(|e| format!("Не удалось создать папку данных: {e}"))?;
    Ok(dir)
}

pub(crate) fn shown(p: &Path) -> String {
    let s = p.to_string_lossy().to_string();
    if let Some(rest) = s.strip_prefix(r"\\?\UNC\") {
        return format!(r"\\{}", rest);
    }
    match s.strip_prefix(r"\\?\") {
        Some(rest) => rest.to_string(),
        None => s.clone(),
    }
}

fn norm_key(s: &str) -> String {
    let t = s.trim().replace('/', "\\").to_lowercase();
    let t = t.strip_prefix(r"\\?\").unwrap_or(&t).to_string();
    t.trim_end_matches('\\').to_string()
}

fn human(n: u64) -> String {
    if n < 1024 {
        format!("{n} Б")
    } else if n < 1024 * 1024 {
        format!("{:.1} КБ", n as f64 / 1024.0)
    } else {
        format!("{:.1} МБ", n as f64 / 1024.0 / 1024.0)
    }
}

fn audit(app: &AppHandle, line: &str) {
    if let Ok(dir) = data_dir(app) {
        if let Ok(mut f) = fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(dir.join("fs_audit.log"))
        {
            let _ = writeln!(f, "{} {}", now_secs(), line);
        }
    }
}

fn is_sensitive(p: &Path) -> bool {
    let n = p
        .file_name()
        .map(|s| s.to_string_lossy().to_lowercase())
        .unwrap_or_default();
    n == ".env"
        || n.starts_with(".env.")
        || [".pem", ".key", ".pfx", ".p12", ".p8", ".jks", ".keystore", ".kdbx", ".ppk"]
            .iter()
            .any(|x| n.ends_with(x))
        || ["id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"]
            .iter()
            .any(|x| n.starts_with(x))
        || [".npmrc", ".netrc", ".pgpass", ".htpasswd", ".git-credentials"].contains(&n.as_str())
        || ["credentials", "secret", "password", "passwd", "apikey", "api_key"]
            .iter()
            .any(|x| n.contains(x))
}

/// Папки с ключами пользователя: не читаются, не перечисляются, в них не ищем.
fn in_secret_dir(p: &Path) -> bool {
    p.components().any(|c| match c {
        Component::Normal(s) => matches!(
            s.to_string_lossy().to_lowercase().as_str(),
            ".ssh" | ".aws" | ".gnupg" | ".azure" | ".kube" | ".docker"
        ),
        _ => false,
    })
}

/// Недоступно даже внутри разрешённой папки: ключи пользователя и папка данных приложения (ключи API, журнал, список папок).
fn is_protected_path(app: &AppHandle, p: &Path) -> bool {
    if in_secret_dir(p) {
        return true;
    }
    if let Ok(d) = data_dir(app) {
        if let Ok(dc) = fs::canonicalize(&d) {
            if p.starts_with(&dc) {
                return true;
            }
        }
    }
    false
}

// ---------- список разрешённых папок ----------

fn roots_file(app: &AppHandle) -> Result<PathBuf, String> {
    Ok(data_dir(app)?.join("fs_roots.json"))
}

fn load_roots(app: &AppHandle) -> Result<Vec<Root>, String> {
    let path = roots_file(app)?;
    match fs::read_to_string(&path) {
        Ok(t) => {
            serde_json::from_str(&t).map_err(|e| format!("Файл настроек доступа повреждён: {e}"))
        }
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(vec![]),
        Err(e) => Err(format!("Не удалось прочитать настройки доступа: {e}")),
    }
}

fn save_roots(app: &AppHandle, roots: &[Root]) -> Result<(), String> {
    let text = serde_json::to_string_pretty(roots).map_err(|e| e.to_string())?;
    fs::write(roots_file(app)?, text)
        .map_err(|e| format!("Не удалось сохранить настройки доступа: {e}"))
}

#[tauri::command]
pub async fn fs_roots_get(app: AppHandle) -> Result<Vec<Root>, String> {
    load_roots(&app)
}

#[tauri::command]
pub async fn fs_root_add(app: AppHandle, path: String, write: bool) -> Result<Vec<Root>, String> {
    let raw = path.trim().trim_matches('"').to_string();
    if raw.is_empty() {
        return Err("Укажите путь к папке.".into());
    }
    let canon = fs::canonicalize(&raw).map_err(|e| format!("Папка не найдена: {e}"))?;
    if !canon.is_dir() {
        return Err("Это не папка.".into());
    }
    if canon.parent().is_none() {
        return Err("Корень диска слишком широкий. Выберите конкретную папку проекта.".into());
    }
    let mut roots = load_roots(&app)?;
    let key = norm_key(&shown(&canon));
    roots.retain(|r| norm_key(&r.path) != key);
    roots.push(Root {
        path: shown(&canon),
        write,
    });
    save_roots(&app, &roots)?;
    audit(&app, &format!("root_add {} write={}", shown(&canon), write));
    Ok(roots)
}

#[tauri::command]
pub async fn fs_root_remove(app: AppHandle, path: String) -> Result<Vec<Root>, String> {
    let key = norm_key(&path);
    let mut roots = load_roots(&app)?;
    roots.retain(|r| norm_key(&r.path) != key);
    save_roots(&app, &roots)?;
    audit(&app, &format!("root_remove {}", path));
    Ok(roots)
}

#[tauri::command]
pub async fn fs_root_set_write(
    app: AppHandle,
    path: String,
    write: bool,
) -> Result<Vec<Root>, String> {
    let key = norm_key(&path);
    let mut roots = load_roots(&app)?;
    for r in roots.iter_mut() {
        if norm_key(&r.path) == key {
            r.write = write;
        }
    }
    save_roots(&app, &roots)?;
    audit(&app, &format!("root_write {} {}", path, write));
    Ok(roots)
}

// ---------- проверка пути ----------

pub(crate) fn project_png_dir(app: &AppHandle, project: &str, create: bool) -> Result<PathBuf, String> {
    if !std::path::Path::new(project).is_absolute() { return Err("У проекта нет выбранной рабочей папки.".into()); }
    let access = resolve(app, project, true)?;
    if !access.path.is_dir() || (create && !access.write) { return Err("Для PNG нужна доступная рабочая папка проекта.".into()); }
    png_export_dir(access.path, create)
}

pub(crate) fn reference_png_dir(app: &AppHandle, project: &str, create: bool) -> Result<PathBuf, String> {
    if !project.is_empty() {
        return project_png_dir(app, project, create);
    }
    let profile = data_dir(app)?.canonicalize().map_err(|e| e.to_string())?;
    png_export_dir(profile, create)
}

fn png_export_dir(mut dir: PathBuf, create: bool) -> Result<PathBuf, String> {
    for part in ["artifacts", "streamxr", "figma"] {
        let next = dir.join(part);
        if create {
            match fs::create_dir(&next) {
                Ok(()) => (),
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => (),
                Err(e) => return Err(e.to_string()),
            }
        }
        let canonical = fs::canonicalize(&next).map_err(|e| e.to_string())?;
        if canonical != next || !canonical.is_dir() { return Err("Каталог артефактов выходит за пределы папки проекта.".into()); }
        dir = canonical;
    }
    Ok(dir)
}

struct Resolved {
    path: PathBuf,
    root_path: PathBuf,
    write: bool,
}

fn resolve(app: &AppHandle, input: &str, must_exist: bool) -> Result<Resolved, String> {
    let roots = load_roots(app)?;
    if roots.is_empty() {
        return Err(
            "Доступ к файлам не выдан. Добавьте папку в «Персонализация → Коннекторы → Доступ к файлам»."
                .into(),
        );
    }
    let raw = input.trim().trim_matches('"');
    if raw.is_empty() {
        return Err("Путь не указан.".into());
    }
    let mut p = PathBuf::from(raw);
    if p.components().any(|c| matches!(c, Component::ParentDir)) {
        return Err("Путь с «..» не допускается.".into());
    }
    if p.is_relative() {
        if roots.len() == 1 {
            p = PathBuf::from(&roots[0].path).join(&p);
        } else {
            return Err(
                "Укажите полный путь внутри разрешённой папки (список папок: fs_roots).".into(),
            );
        }
    }

    let canon = if must_exist {
        fs::canonicalize(&p).map_err(|e| format!("Путь не найден или недоступен: {e}"))?
    } else {
        let parent = p.parent().ok_or_else(|| "Некорректный путь.".to_string())?;
        let name = p
            .file_name()
            .ok_or_else(|| "Некорректное имя.".to_string())?;
        if name.to_string_lossy().contains(':') {
            return Err("Недопустимое имя файла.".into());
        }
        let cp = fs::canonicalize(parent).map_err(|e| format!("Папка не найдена: {e}"))?;
        let full = cp.join(name);
        if let Ok(md) = fs::symlink_metadata(&full) {
            if md.file_type().is_symlink() {
                return Err("Запись через символическую ссылку не допускается.".into());
            }
        }
        full
    };

    if is_protected_path(app, &canon) {
        return Err("Путь защищён: папка данных приложения и ключи (.ssh, .aws и подобные) недоступны.".into());
    }
    for r in roots.iter() {
        if let Ok(rc) = fs::canonicalize(&r.path) {
            if canon.starts_with(&rc) {
                return Ok(Resolved {
                    path: canon,
                    root_path: rc,
                    write: r.write,
                });
            }
        }
    }
    Err("Путь вне разрешённых папок.".into())
}

pub(crate) fn verify_project_folder(app: &AppHandle, folder: &str, write: bool) -> Result<(), String> {
    let resolved = resolve(app, folder, true)?;
    if !resolved.path.is_dir() || norm_key(&shown(&resolved.path)) != norm_key(folder) {
        return Err("Папка проекта не совпадает с зарегистрированным путём.".into());
    }
    if write { need_write(&resolved)?; }
    Ok(())
}

fn need_write(r: &Resolved) -> Result<(), String> {
    if r.write {
        Ok(())
    } else {
        Err(
            "Эта папка открыта только для чтения. Включите «чтение и запись» в настройках доступа."
                .into(),
        )
    }
}

fn arg_s(a: &Value, k: &str) -> Result<String, String> {
    a.get(k)
        .and_then(|v| v.as_str())
        .map(|s| s.to_string())
        .ok_or_else(|| format!("Не указан аргумент «{k}»."))
}

fn arg_opt(a: &Value, k: &str) -> Option<String> {
    a.get(k).and_then(|v| v.as_str()).map(|s| s.to_string())
}

fn arg_u(a: &Value, k: &str, default: u64) -> u64 {
    a.get(k).and_then(|v| v.as_u64()).unwrap_or(default)
}

fn arg_b(a: &Value, k: &str) -> bool {
    a.get(k).and_then(|v| v.as_bool()).unwrap_or(false)
}

fn cut_chars(s: String, max: usize) -> String {
    if s.chars().count() <= max {
        return s;
    }
    let head: String = s.chars().take(max).collect();
    format!("{head}\n… (вывод обрезан)")
}

// ---------- описание инструментов ----------

pub fn tool(name: &str, description: &str, props: Value, required: &[&str]) -> Value {
    json!({
        "name": name,
        "description": description,
        "inputSchema": { "type": "object", "properties": props, "required": required }
    })
}

#[tauri::command]
pub async fn fs_tools() -> Result<Vec<Value>, String> {
    Ok(vec![
        tool(
            "fs_roots",
            "Чтение: список разрешённых папок и режим доступа к каждой.",
            json!({}),
            &[],
        ),
        tool(
            "fs_list",
            "Чтение: содержимое папки (depth 1-3). Служебные папки (.git, node_modules, target) пропускаются.",
            json!({ "path": {"type": "string"}, "depth": {"type": "number"} }),
            &["path"],
        ),
        tool(
            "fs_stat",
            "Чтение: размер и тип файла или папки.",
            json!({ "path": {"type": "string"} }),
            &["path"],
        ),
        tool(
            "fs_read",
            "Чтение: текст файла с номерами строк. start_line с 1, max_lines по умолчанию 400.",
            json!({ "path": {"type": "string"}, "start_line": {"type": "number"}, "max_lines": {"type": "number"} }),
            &["path"],
        ),
        tool(
            "fs_search",
            "Чтение: поиск в папке. mode=content ищет текст в файлах, mode=name ищет по имени. ext (например .py) сужает поиск.",
            json!({ "path": {"type": "string"}, "query": {"type": "string"}, "mode": {"type": "string"}, "ext": {"type": "string"}, "max_results": {"type": "number"} }),
            &["path", "query"],
        ),
        tool(
            "fs_edit",
            "Изменение: заменить фрагмент old на new в файле. old должен встречаться ровно один раз. Перед правкой делается резервная копия.",
            json!({ "path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"} }),
            &["path", "old", "new"],
        ),
        tool(
            "fs_write",
            "Изменение: создать файл или перезаписать целиком (для существующего нужен overwrite=true; копия сохраняется).",
            json!({ "path": {"type": "string"}, "content": {"type": "string"}, "overwrite": {"type": "boolean"} }),
            &["path", "content"],
        ),
        tool(
            "fs_mkdir",
            "Изменение: создать папку (родительская должна существовать).",
            json!({ "path": {"type": "string"} }),
            &["path"],
        ),
        tool(
            "fs_delete",
            "Удаление: перенести файл в корзину приложения (папки не удаляются).",
            json!({ "path": {"type": "string"} }),
            &["path"],
        ),
    ])
}

// ---------- выполнение ----------

// Narrow grants are issued by the owner for a single folder. The key is
// independent of display names and of the project-knowledge store.
fn folder_key(folder: &str) -> String {
    crate::core_store::hash(norm_key(folder).as_bytes())
}

fn regular_entry(meta:&fs::Metadata) -> bool {
    if meta.file_type().is_symlink() { return false; }
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if meta.file_attributes() & 0x400 != 0 { return false; } // junction, symlink, other reparse point
    }
    meta.is_file() || meta.is_dir()
}

fn single_link(path:&Path) -> bool {
    #[cfg(windows)]
    {
        use std::os::windows::io::AsRawHandle;
        use windows::Win32::{Foundation::HANDLE, Storage::FileSystem::{GetFileInformationByHandle, BY_HANDLE_FILE_INFORMATION}};
        let Ok(file)=fs::File::open(path) else { return false };
        let mut info=BY_HANDLE_FILE_INFORMATION::default();
        // SAFETY: this file owns the live handle and info is an initialized output buffer.
        unsafe { GetFileInformationByHandle(HANDLE(file.as_raw_handle()), &mut info) }.is_ok()
            && info.nNumberOfLinks==1
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        fs::symlink_metadata(path).is_ok_and(|m|m.nlink()==1)
    }
    #[cfg(not(any(windows,unix)))]
    { false }
}

fn inside_workspace(folder:&Path, input:&Path, create:bool) -> Result<PathBuf,String> {
    let bad=||"Нужен обычный путь внутри рабочей папки без ссылок и переходов.".to_string();
    if !folder.is_absolute() || folder.parent().is_none() || !input.is_absolute()
        || input.components().chain(folder.components()).any(|c|matches!(c,Component::ParentDir)) {
        return Err(bad());
    }
    let base=fs::canonicalize(folder).map_err(|_|bad())?;
    if !base.is_dir() || norm_key(&shown(&base))!=norm_key(&folder.to_string_lossy()) { return Err(bad()); }
    let relative=input.strip_prefix(folder).map_err(|_|bad())?;
    let mut at=base.clone();
    let mut components=relative.components().peekable();
    while let Some(c)=components.next() {
        let Component::Normal(name)=c else {return Err(bad())};
        let raw=name.to_str().ok_or_else(bad)?;
        if raw.contains(':') || raw.ends_with(['.',' ']) {return Err(bad());}
        at.push(name);
        match fs::symlink_metadata(&at) {
            Ok(m) if regular_entry(&m) && (!m.is_file() || single_link(&at)) => (),
            Err(e) if create && components.peek().is_none() && e.kind()==std::io::ErrorKind::NotFound => (),
            _ => return Err(bad()),
        }
    }
    if at==base && create {return Err(bad());}
    Ok(at)
}

#[cfg(test)]
#[test]
fn project_folder_confines_new_and_existing_files() {
    let temp=tempfile::tempdir().unwrap();
    let temp_path=fs::canonicalize(temp.path()).unwrap();
    let root=temp_path.join("project");
    fs::create_dir(&root).unwrap();
    let other=temp_path.join("project-two");
    fs::create_dir(&other).unwrap();
    let file=root.join("readme.txt");
    assert!(inside_workspace(&root,&file,true).is_ok());
    fs::write(&file,b"local").unwrap();
    assert!(inside_workspace(&root,&file,false).is_ok());
    assert!(inside_workspace(&root,&root,false).is_ok());
    assert!(inside_workspace(&root,&other.join("other.txt"),true).is_err());
    assert!(inside_workspace(&root,&root.join("../other.txt"),true).is_err());
    assert!(inside_workspace(&root,&root.join("file:secret"),true).is_err());
    assert!(inside_workspace(&root,&root,true).is_err());
    fs::hard_link(&file,other.join("other.txt")).unwrap();
    assert!(inside_workspace(&root,&file,false).is_err());
    assert_eq!(folder_key("D:/Area/Example"),folder_key(r"d:\Area\Example\"));
    assert_ne!(folder_key("D:/Area/Example"),folder_key("D:/Area"));
}

#[tauri::command]
pub async fn fs_call(
    app: AppHandle,
    tool: String,
    arguments: Option<Value>,
    project_root: Option<String>,
    workspace_root: Option<String>,
) -> Result<String, String> {
    if !tool.starts_with("fs_") {
        crate::core_gate::authorize(&app, "app-agent", "fs_unknown", None)?;
        return Err("Неизвестный файловый инструмент.".into());
    }
    let mut a = arguments.unwrap_or_else(|| json!({}));
    if let Some(ref workspace)=workspace_root {
        if project_root.is_some() || !matches!(tool.as_str(),"fs_stat"|"fs_list"|"fs_read"|"fs_search"|"fs_edit"|"fs_write"|"fs_mkdir") {
            return Err("Эта операция недоступна для папки проекта.".into());
        }
        crate::core_gate::authorize_folder(&app,&tool,&folder_key(workspace))?;
        let write=matches!(tool.as_str(),"fs_edit"|"fs_write"|"fs_mkdir");
        verify_project_folder(&app,workspace,write)?;
        let target=inside_workspace(Path::new(workspace),Path::new(&arg_s(&a,"path")?),
            matches!(tool.as_str(),"fs_write"|"fs_mkdir"))?;
        if is_protected_path(&app,&target) || is_sensitive(&target) {return Err("Путь защищён.".into());}
        a["path"]=json!(shown(&target));
    } else {
        crate::core_gate::authorize(&app, "app-agent", &tool, None)?;
    }
    if let Some(project) = project_root {
        if !matches!(tool.as_str(), "fs_stat" | "fs_read") {
            return Err("В фоновом проекте доступны проверка пути и чтение файла.".into());
        }
        let folder = fs::canonicalize(project).map_err(|e| format!("Папка исходного проекта недоступна: {e}"))?;
        let file = resolve(&app, &arg_s(&a, "path")?, true)?;
        if !folder.is_dir() || !file.path.starts_with(&folder) {
            return Err("Путь находится вне папки исходного проекта.".into());
        }
        a["path"] = json!(shown(&file.path));
    }
    // Автономность продукта: файловые инструменты не меняют ядро, права, сборку и плагины самого СТРИМа.
    if matches!(tool.as_str(), "fs_edit" | "fs_write" | "fs_delete" | "fs_mkdir") {
        if let Some(path) = a.get("path").and_then(|v| v.as_str()) {
{
        let envlp = a.get("envelope").cloned().unwrap_or(Value::Null);
        if !envlp.is_null() {
            if let Some(p) = a.get("path").and_then(|v| v.as_str()) {
                let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)
                    .map(|d| d.as_millis() as u64).unwrap_or(0);
                let v = crate::task_runner::envelope_allows(&envlp, p, now);
                if v["allowed"].as_bool() != Some(true) {
                    return Err(format!("Конверт остановил запись: {}", v["reason"].as_str().unwrap_or("причина не указана")));
                }
            }
        }
    }
            if crate::core_policy::guards_self(path) {
                audit(&app, &format!("policy_deny {} {}", tool, path));
                return Err(format!(
                    "Файл защищён политикой автономности: {path}. Ядро, права и сборку меняет только оператор через релизный процесс."
                ));
            }
        }
    }
    match tool.as_str() {
        "fs_roots" => t_roots(&app),
        "fs_list" => t_list(&app, &a),
        "fs_stat" => t_stat(&app, &a),
        "fs_read" => t_read(&app, &a),
        "fs_search" => t_search(&app, &a),
        "fs_edit" => t_edit(&app, &a),
        "fs_write" => t_write(&app, &a),
        "fs_mkdir" => t_mkdir(&app, &a),
        "fs_delete" => t_delete(&app, &a),
        other => Err(format!("Неизвестный инструмент: {other}")),
    }
}

/// Разрешённые папки для поиска проектов редакторов.
pub fn granted_roots(app: &AppHandle) -> Vec<String> {
    load_roots(app).map(|list| list.into_iter().map(|r| r.path).collect()).unwrap_or_default()
}
fn t_roots(app: &AppHandle) -> Result<String, String> {
    let roots = load_roots(app)?;
    if roots.is_empty() {
        return Ok("Разрешённых папок нет.".into());
    }
    Ok(roots
        .iter()
        .map(|r| {
            format!(
                "{} — {}",
                r.path,
                if r.write {
                    "чтение и запись"
                } else {
                    "только чтение"
                }
            )
        })
        .collect::<Vec<_>>()
        .join("\n"))
}

fn list_rec(dir: &Path, base: &Path, depth: u64, out: &mut Vec<String>) {
    if out.len() >= MAX_LIST {
        return;
    }
    let mut entries: Vec<fs::DirEntry> = match fs::read_dir(dir) {
        Ok(rd) => rd.filter_map(|e| e.ok()).collect(),
        Err(_) => return,
    };
    entries.sort_by_key(|e| e.file_name());
    for e in entries {
        if out.len() >= MAX_LIST {
            out.push("… список обрезан".to_string());
            return;
        }
        let name = e.file_name().to_string_lossy().to_string();
        let path = e.path();
        let md = match e.metadata() {
            Ok(m) => m,
            Err(_) => continue,
        };
        if !regular_entry(&md) || in_secret_dir(&path) || is_sensitive(&path) {continue;}
        let rel = path
            .strip_prefix(base)
            .unwrap_or(&path)
            .to_string_lossy()
            .replace('\\', "/");
        if md.is_dir() {
            let skipped = SKIP_DIRS.contains(&name.as_str());
            out.push(format!(
                "{}/{}",
                rel,
                if skipped {
                    "  (пропущена)"
                } else {
                    ""
                }
            ));
            if !skipped && depth > 1 {
                list_rec(&path, base, depth - 1, out);
            }
        } else {
            out.push(format!("{}  {}", rel, human(md.len())));
        }
    }
}

fn t_list(app: &AppHandle, a: &Value) -> Result<String, String> {
    let path = arg_opt(a, "path").unwrap_or_else(|| ".".to_string());
    let r = resolve(app, &path, true)?;
    if !r.path.is_dir() {
        return Err("Это не папка.".into());
    }
    let depth = arg_u(a, "depth", 1).clamp(1, 3);
    let mut out = Vec::new();
    list_rec(&r.path, &r.path, depth, &mut out);
    if out.is_empty() {
        return Ok("Папка пуста.".into());
    }
    Ok(format!("{}\n{}", shown(&r.path), out.join("\n")))
}

fn t_stat(app: &AppHandle, a: &Value) -> Result<String, String> {
    let r = resolve(app, &arg_s(a, "path")?, true)?;
    let md = fs::metadata(&r.path).map_err(|e| format!("Не удалось получить сведения: {e}"))?;
    let age = md
        .modified()
        .ok()
        .and_then(|m| SystemTime::now().duration_since(m).ok())
        .map(|d| format!("{} ч назад", d.as_secs() / 3600))
        .unwrap_or_else(|| "неизвестно".to_string());
    Ok(format!(
        "{}\nтип: {}\nразмер: {}\nизменён: {}\nтолько чтение: {}",
        shown(&r.path),
        if md.is_dir() {
            "папка"
        } else {
            "файл"
        },
        human(md.len()),
        age,
        md.permissions().readonly()
    ))
}

fn t_read(app: &AppHandle, a: &Value) -> Result<String, String> {
    let r = resolve(app, &arg_s(a, "path")?, true)?;
    if !r.path.is_file() {
        return Err("Это не файл.".into());
    }
    if is_sensitive(&r.path) {
        return Err("Файлы с секретами (.env, ключи, сертификаты) не читаются.".into());
    }
    let mut f = fs::File::open(&r.path).map_err(|e| {
        #[cfg(windows)]
        if matches!(e.raw_os_error(), Some(32 | 33)) {
            return format!("STREAMXR_FILE_BUSY: файл занят другим процессом. {e}");
        }
        format!("Не удалось открыть файл: {e}")
    })?;
    let mut buf = Vec::new();
    (&mut f)
        .take(MAX_READ_BYTES)
        .read_to_end(&mut buf)
        .map_err(|e| format!("Не удалось прочитать файл: {e}"))?;
    if buf.iter().take(8000).any(|b| *b == 0) {
        return Err("Двоичный файл: чтение текста невозможно.".into());
    }
    let total_size = fs::metadata(&r.path).map(|m| m.len()).unwrap_or(0);
    let text = String::from_utf8_lossy(&buf).to_string();
    let lines: Vec<&str> = text.lines().collect();
    let start = arg_u(a, "start_line", 1).max(1) as usize;
    let max = arg_u(a, "max_lines", 400).clamp(1, 2000) as usize;
    if start > lines.len() && !lines.is_empty() {
        return Err(format!("В файле только {} строк.", lines.len()));
    }
    let end = (start - 1 + max).min(lines.len());
    let mut out = String::new();
    for (i, line) in lines.iter().enumerate().take(end).skip(start - 1) {
        out.push_str(&format!("{}| {}\n", i + 1, line));
    }
    out.push_str(&format!(
        "— строки {}–{} из {}{}",
        start.min(lines.len().max(1)),
        end,
        lines.len(),
        if total_size > MAX_READ_BYTES {
            " (файл больше 1 МБ, прочитано начало)"
        } else {
            ""
        }
    ));
    Ok(cut_chars(out, MAX_OUT_CHARS))
}

fn t_search(app: &AppHandle, a: &Value) -> Result<String, String> {
    let r = resolve(app, &arg_s(a, "path")?, true)?;
    if !r.path.is_dir() {
        return Err("Для поиска укажите папку.".into());
    }
    let query = arg_s(a, "query")?.to_lowercase();
    if query.trim().is_empty() {
        return Err("Пустой запрос.".into());
    }
    let by_name = arg_opt(a, "mode").map(|m| m == "name").unwrap_or(false);
    let ext = arg_opt(a, "ext").map(|e| e.to_lowercase());
    let max_results = arg_u(a, "max_results", 50).clamp(1, 200) as usize;

    let mut results: Vec<String> = Vec::new();
    let mut stack = vec![r.path.clone()];
    let mut scanned = 0usize;
    'outer: while let Some(dir) = stack.pop() {
        let rd = match fs::read_dir(&dir) {
            Ok(rd) => rd,
            Err(_) => continue,
        };
        for e in rd.filter_map(|e| e.ok()) {
            let md = match e.metadata() {
                Ok(m) => m,
                Err(_) => continue,
            };
            let name = e.file_name().to_string_lossy().to_string();
            let p = e.path();
            if !regular_entry(&md) || is_protected_path(app,&p)
                || (md.is_file() && !by_name && !single_link(&p)) {continue;}
            if md.is_dir() {
                if !SKIP_DIRS.contains(&name.as_str()) && !in_secret_dir(&p) {
                    stack.push(p);
                }
                continue;
            }
            if is_sensitive(&p) {
                continue;
            }
            if let Some(x) = &ext {
                if !name.to_lowercase().ends_with(x.as_str()) {
                    continue;
                }
            }
            scanned += 1;
            if scanned > 20_000 {
                results.push("… остановлено: просмотрено 20000 файлов".to_string());
                break 'outer;
            }
            let rel = p
                .strip_prefix(&r.path)
                .unwrap_or(&p)
                .to_string_lossy()
                .replace('\\', "/");
            if by_name {
                if name.to_lowercase().contains(&query) {
                    results.push(format!("{}  {}", rel, human(md.len())));
                }
            } else {
                if md.len() > MAX_SEARCH_FILE {
                    continue;
                }
                let bytes = match fs::read(&p) {
                    Ok(b) => b,
                    Err(_) => continue,
                };
                if bytes.iter().take(8000).any(|b| *b == 0) {
                    continue;
                }
                let text = String::from_utf8_lossy(&bytes);
                for (i, line) in text.lines().enumerate() {
                    if line.to_lowercase().contains(&query) {
                        let t: String = line.trim().chars().take(200).collect();
                        results.push(format!("{}:{}: {}", rel, i + 1, t));
                        if results.len() >= max_results {
                            break;
                        }
                    }
                }
            }
            if results.len() >= max_results {
                results.push("… достигнут предел результатов".to_string());
                break 'outer;
            }
        }
    }
    if results.is_empty() {
        return Ok("Ничего не найдено.".into());
    }
    Ok(cut_chars(results.join("\n"), MAX_OUT_CHARS))
}

// ---------- изменения ----------

fn backup(app: &AppHandle, path: &Path) -> Result<(), String> {
    let dir = data_dir(app)?.join("fs_backups");
    fs::create_dir_all(&dir).map_err(|e| format!("Не удалось создать папку копий: {e}"))?;
    let name = path
        .file_name()
        .map(|s| s.to_string_lossy().to_string())
        .unwrap_or_else(|| "file".to_string());
    fs::copy(path, dir.join(format!("{}_{}", now_secs(), name)))
        .map_err(|e| format!("Не удалось сделать резервную копию: {e}"))?;
    Ok(())
}

fn write_atomic(path: &Path, content: &str, replace: bool) -> Result<(), String> {
    let parent = path.parent().ok_or("Некорректный путь.")?;
    let mut pending = tempfile::NamedTempFile::new_in(parent).map_err(|e| e.to_string())?;
    pending.write_all(content.as_bytes()).map_err(|e| e.to_string())?;
    pending.as_file().sync_all().map_err(|e| e.to_string())?;
    if replace { pending.persist(path) } else { pending.persist_noclobber(path) }
        .map_err(|e| format!("Не удалось сохранить файл: {e}"))?;
    verify_file_content(path, content.as_bytes()).map_err(|e| format!("Файл записан, нужна сверка текущего содержимого: {e}"))
}

fn verify_file_content(path: &Path, expected: &[u8]) -> std::io::Result<()> {
    let mut file = fs::File::open(path)?;
    let mut buffer = [0u8; 32 * 1024];
    let mismatch = || std::io::Error::new(std::io::ErrorKind::InvalidData, "Содержимое файла изменилось");
    for chunk in expected.chunks(buffer.len()) {
        file.read_exact(&mut buffer[..chunk.len()])?;
        if &buffer[..chunk.len()] != chunk { return Err(mismatch()); }
    }
    if file.read(&mut buffer[..1])? != 0 { return Err(mismatch()); }
    Ok(())
}

#[cfg(test)]
mod verified_file_tests {
    use super::*;
    #[test]
    fn readback_matches_disk_and_concurrent_create_preserves_first_file() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("result.txt");
        let data = "й".repeat(40000);
        write_atomic(&path, &data, false).unwrap();
        assert!(write_atomic(&path, "other", false).is_err());
        verify_file_content(&path, data.as_bytes()).unwrap();
        assert!(verify_file_content(&path, &data.as_bytes()[..32]).is_err());
        assert!(verify_file_content(&path, b"other").is_err());
        write_atomic(&path, "", true).unwrap();
        verify_file_content(&path, b"").unwrap();
    }
}

fn t_edit(app: &AppHandle, a: &Value) -> Result<String, String> {
    let r = resolve(app, &arg_s(a, "path")?, true)?;
    need_write(&r)?;
    if !r.path.is_file() {
        return Err("Это не файл.".into());
    }
    if is_sensitive(&r.path) {
        return Err("Файлы с секретами не изменяются.".into());
    }
    let old = arg_s(a, "old")?;
    let new = arg_s(a, "new")?;
    if old.is_empty() {
        return Err("Фрагмент old не должен быть пустым.".into());
    }
    let text = fs::read_to_string(&r.path)
        .map_err(|e| format!("Файл не читается как текст UTF-8: {e}"))?;
    let count = text.matches(old.as_str()).count();
    if count == 0 {
        return Err(
            "Фрагмент old не найден. Прочитайте файл заново и скопируйте текст точно.".into(),
        );
    }
    if count > 1 {
        return Err(format!(
            "Фрагмент old встречается {count} раз. Добавьте окружающий текст, чтобы он был уникальным."
        ));
    }
    backup(app, &r.path)?;
    write_atomic(&r.path, &text.replacen(old.as_str(), new.as_str(), 1), true)?;
    audit(app, &format!("edit {}", shown(&r.path)));
    Ok(format!("Изменён {}. Копия сохранена.", shown(&r.path)))
}

fn t_write(app: &AppHandle, a: &Value) -> Result<String, String> {
    let r = resolve(app, &arg_s(a, "path")?, false)?;
    need_write(&r)?;
    if is_sensitive(&r.path) {
        return Err("Файлы с секретами не создаются и не изменяются.".into());
    }
    if r.path == r.root_path {
        return Err("Нельзя записывать в саму папку.".into());
    }
    let content = arg_s(a, "content")?;
    if content.len() > MAX_WRITE_BYTES {
        return Err("Содержимое больше 1 МБ.".into());
    }
    let exists = r.path.exists();
    if exists {
        if !r.path.is_file() {
            return Err("По этому пути находится папка.".into());
        }
        if !arg_b(a, "overwrite") {
            return Err("Файл уже существует. Для замены передайте overwrite=true.".into());
        }
        backup(app, &r.path)?;
    }
    write_atomic(&r.path, &content, exists)?;
    audit(app, &format!("write {} exists={}", shown(&r.path), exists));
    Ok(format!(
        "{} {} ({}).",
        if exists {
            "Перезаписан"
        } else {
            "Создан"
        },
        shown(&r.path),
        human(content.len() as u64)
    ))
}

fn t_mkdir(app: &AppHandle, a: &Value) -> Result<String, String> {
    let r = resolve(app, &arg_s(a, "path")?, false)?;
    need_write(&r)?;
    fs::create_dir(&r.path).map_err(|e| format!("Не удалось создать папку: {e}"))?;
    audit(app, &format!("mkdir {}", shown(&r.path)));
    Ok(format!("Создана папка {}.", shown(&r.path)))
}

fn t_delete(app: &AppHandle, a: &Value) -> Result<String, String> {
    let r = resolve(app, &arg_s(a, "path")?, true)?;
    need_write(&r)?;
    if r.path == r.root_path {
        return Err("Нельзя удалить саму разрешённую папку.".into());
    }
    if is_sensitive(&r.path) {
        return Err("Файлы с секретами не удаляются через приложение.".into());
    }
    if !r.path.is_file() {
        return Err("Удаляются только файлы. Папки удалите вручную.".into());
    }
    let dir = data_dir(app)?.join("fs_trash");
    fs::create_dir_all(&dir).map_err(|e| format!("Не удалось создать корзину: {e}"))?;
    let name = r
        .path
        .file_name()
        .map(|s| s.to_string_lossy().to_string())
        .unwrap_or_else(|| "file".to_string());
    let target = dir.join(format!("{}_{}", now_secs(), name));
    if fs::rename(&r.path, &target).is_err() {
        fs::copy(&r.path, &target).map_err(|e| format!("Не удалось переместить в корзину: {e}"))?;
        fs::remove_file(&r.path).map_err(|e| format!("Не удалось удалить файл: {e}"))?;
    }
    audit(app, &format!("delete {}", shown(&r.path)));
    Ok(format!(
        "Файл {} перенесён в корзину приложения ({}).",
        shown(&r.path),
        shown(&dir)
    ))
}
pub(crate) fn drawing_directory(app: &AppHandle, project: &str) -> Result<PathBuf, String> {
    if !Path::new(project).is_absolute() { return Err("Выберите папку проекта.".into()); }
    let dir = resolve(app, project, true)?;
    need_write(&dir)?;
    if !dir.path.is_dir() || crate::core_policy::guards_self(project) {
        return Err("Укажите доступную рабочую папку проекта.".into());
    }
    Ok(dir.path)
}
