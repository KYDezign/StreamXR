use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    fs::{self, OpenOptions},
    io::ErrorKind,
    path::{Component, Path, PathBuf},
    process::{Command, Stdio},
    sync::Mutex,
};
use tauri::{AppHandle, Manager};

static CONTROL: Mutex<()> = Mutex::new(());
const WORKERS: [(&str, &str); 3] = [
    ("worker", "streamxr.runtime.figma_community_course"),
    ("progress", "streamxr.runtime.figma_course_progress"),
    ("practice", "streamxr.runtime.figma_course_practice"),
];
const MANIFEST: &str = "course-files.json";
const UPDATE_PAUSE: &[u8] = b"streamxr:finish-current-step-for-update";

#[derive(PartialEq, Eq)]
enum Pause {
    None,
    User,
    Update,
}

fn pause(dir: &Path) -> Result<Pause, String> {
    match fs::read(dir.join("pause")) {
        Ok(marker) if marker == UPDATE_PAUSE => Ok(Pause::Update),
        Ok(_) => Ok(Pause::User),
        Err(e) if e.kind() == ErrorKind::NotFound => Ok(Pause::None),
        Err(e) => Err(e.to_string()),
    }
}
const FINGERPRINT: &str = env!("STREAMXR_COURSE_SHA256");

#[derive(Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct Settings {
    enabled: bool,
    file_url: String,
    model: String,
}

fn profile(app: &AppHandle) -> Result<PathBuf, String> {
    match crate::data_dir_override() {
        Some(dir) => Ok(dir),
        None => app.path().app_data_dir().map_err(|e| e.to_string()),
    }
}

fn folder(profile: &Path) -> PathBuf {
    profile.join("stream-core/learning/figma-community")
}

pub(crate) fn activity_folder(app: &AppHandle) -> Result<PathBuf,String> {
    Ok(folder(&profile(app)?))
}

pub(crate) fn activity_paused(dir: &Path) -> Result<bool,String> {
    pause(dir).map(|state| state==Pause::User)
}

fn read_json(path: &Path) -> Result<Option<Value>, String> {
    match fs::read(path) {
        Ok(data) => serde_json::from_slice(&data)
            .map(Some)
            .map_err(|e| format!("{}: {e}", path.display())),
        Err(e) if e.kind() == ErrorKind::NotFound => Ok(None),
        Err(e) => Err(format!("{}: {e}", path.display())),
    }
}

fn settings(dir: &Path) -> Result<Settings, String> {
    if let Some(config) = read_json(&dir.join("runtime-config.json"))? {
        return serde_json::from_value(config).map_err(|e| format!("Настройки курса: {e}"));
    }
    let previous = read_json(&dir.join("status.json"))?;
    let status = previous.as_ref();
    Ok(Settings {
        enabled: status.is_some() && pause(dir)? != Pause::User,
        file_url: status
            .and_then(|v| v["figmaFileUrl"].as_str())
            .unwrap_or_default()
            .to_string(),
        model: status
            .and_then(|v| v["model"].as_str())
            .unwrap_or("qwen3.5:9b")
            .to_string(),
    })
}

pub(crate) fn background_exam_allowed(app: &AppHandle, action: &str, args: &Value) -> bool {
    if !matches!(action, "figma_exam_capabilities" | "figma_exam_apply" | "figma_exam_resize" | "figma_exam_update_variable" | "figma_exam_observe") {
        return false;
    }
    let Ok(dir) = activity_folder(app) else { return false };
    let Ok(config) = settings(&dir) else { return false };
    config.enabled && matches!(pause(&dir), Ok(Pause::None)) && exam_matches_course(&config.file_url, args)
}

fn exam_matches_course(url: &str, args: &Value) -> bool {
    let Ok(key) = file_key(url) else { return false };
    args["file_key"].as_str() == Some(key)
        && args["attempt_id"].as_str().is_some_and(|id| !id.trim().is_empty())
}

fn save(dir: &Path, settings: &Settings) -> Result<(), String> {
    crate::core_store::atomic(
        &dir.join("runtime-config.json"),
        &serde_json::to_vec(settings).map_err(|e| e.to_string())?,
    )
}

fn file_key(input: &str) -> Result<&str, String> {
    let tail = input
        .strip_prefix("https://www.figma.com/design/")
        .or_else(|| input.strip_prefix("https://figma.com/design/"))
        .ok_or("Укажите ссылку на учебный файл Figma Design.")?;
    let key = tail.split(['/', '?', '#']).next().unwrap_or("");
    if !(8..=128).contains(&key.len()) || !key.bytes().all(|c| c.is_ascii_alphanumeric()) {
        return Err("В ссылке отсутствует ключ файла Figma.".into());
    }
    if key == "V64z9Zu1WugTBDLAkgxilK" {
        return Err(
            "Для упражнений нужен отдельный учебный файл. Этот файл содержит Stream DS.".into(),
        );
    }
    Ok(key)
}

fn held(dir: &Path, worker: &str) -> Result<bool, String> {
    let file = match OpenOptions::new()
        .read(true)
        .write(true)
        .open(dir.join(format!("{worker}.lock")))
    {
        Ok(file) => file,
        Err(e) if e.kind() == ErrorKind::NotFound => return Ok(false),
        Err(e) => return Err(e.to_string()),
    };
    match file.try_lock() {
        Ok(()) => Ok(false),
        Err(std::fs::TryLockError::WouldBlock) => Ok(true),
        Err(std::fs::TryLockError::Error(e)) => Err(e.to_string()),
    }
}

fn state(dir: &Path, config: &Settings) -> Result<Value, String> {
    let status = read_json(&dir.join("status.json"))?.unwrap_or(Value::Null);
    let flow = read_json(&dir.join("live-activity.json"))?.unwrap_or(Value::Null);
    let pause = pause(dir)?;
    let enabled = config.enabled && pause != Pause::User;
    let worker = held(dir, "worker")?;
    let practice = held(dir, "practice")?;
    let progress = held(dir, "progress")?;
    let mentor = held(dir, "mentor")?;
    let problem = fs::read_to_string(dir.join("runtime-error.txt")).unwrap_or_default();
    let message = if enabled && pause == Pause::Update {
        "Учебная служба завершает текущий шаг перед переходом на новую версию"
    } else if !problem.is_empty() && enabled {
        problem.as_str()
    } else if !enabled {
        if dir.join("pause").exists() {
            "Обучение приостановлено"
        } else {
            "Курс готов к запуску"
        }
    } else if status["state"] == "blocked" {
        status["lastEvent"]
            .as_str()
            .unwrap_or("Учебная служба ожидает локальную модель")
    } else if worker || practice || progress {
        status["lastEvent"]
            .as_str()
            .unwrap_or("Учебная служба запущена")
    } else {
        "Ожидание запуска учебной службы"
    };
    Ok(
        json!({"activity":flow,"enabled":enabled,"fileUrl":config.file_url,"model":config.model,"message":message,
        "workers":{"study":worker,"practice":practice,"projection":progress,"mentor":false}}),
    )
}

fn hash(bytes: &[u8]) -> String {
    format!("{:x}", Sha256::digest(bytes))
}

fn course_package(app: &AppHandle, profile: &Path) -> Result<PathBuf, String> {
    let source = app
        .path()
        .resource_dir()
        .map_err(|e| e.to_string())?
        .join("resources/figma-course");
    let manifest =
        fs::read(source.join(MANIFEST)).map_err(|e| format!("Комплект учебной службы: {e}"))?;
    if hash(&manifest) != FINGERPRINT {
        return Err("Состав учебной службы не соответствует установленному релизу.".into());
    }
    let expected: BTreeMap<String, String> =
        serde_json::from_slice(&manifest).map_err(|e| e.to_string())?;
    // Child processes may outlive this window. A running interpreter must never lock an installer resource.
    let base = profile.join("runtime/figma-course");
    fs::create_dir_all(&base).map_err(|e| e.to_string())?;
    let target = base.join(FINGERPRINT);
    let scratch = if target.is_dir() {
        None
    } else {
        Some(
            tempfile::Builder::new()
                .prefix(".prepare-")
                .tempdir_in(&base)
                .map_err(|e| e.to_string())?,
        )
    };
    let read_from = if scratch.is_some() { &source } else { &target };
    for (relative, digest) in &expected {
        let relative = Path::new(relative);
        if !relative
            .components()
            .all(|part| matches!(part, Component::Normal(_)))
        {
            return Err("Недопустимое имя файла в комплекте курса.".into());
        }
        let bytes = fs::read(read_from.join(relative))
            .map_err(|e| format!("{}: {e}", relative.display()))?;
        if hash(&bytes) != *digest {
            return Err(format!(
                "Контрольная сумма учебной службы не совпала: {}",
                relative.display()
            ));
        }
        if let Some(dir) = &scratch {
            let path = dir.path().join(relative);
            fs::create_dir_all(path.parent().ok_or("Пустой путь курса")?)
                .map_err(|e| e.to_string())?;
            fs::write(path, bytes).map_err(|e| e.to_string())?;
        }
    }
    if let Some(dir) = scratch {
        fs::rename(dir.path(), &target)
            .map_err(|e| format!("Не удалось подготовить среду курса: {e}"))?;
    }
    Ok(target)
}

fn ensure(app: &AppHandle, profile: &Path, dir: &Path, config: &Settings) -> Result<(), String> {
    if !config.file_url.is_empty() {
        file_key(&config.file_url)?;
    }
    let mut missing = Vec::new();
    for (role, module) in WORKERS {
        if !held(dir, role)? {
            missing.push((role, module));
        }
    }
    if missing.is_empty() {
        return Ok(());
    }
    fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    let runtime = course_package(app, profile)?;
    for (role, module) in missing {
        let log =
            fs::File::create(dir.join(format!("{role}-launch.log"))).map_err(|e| e.to_string())?;
        let mut cmd = Command::new(runtime.join("python/python.exe"));
        cmd.current_dir(&runtime).env("STREAMXR_COURSE_GENERATION", FINGERPRINT).args(["-B", "-m", module]);
        if role == "mentor" {
            cmd.arg(dir);
        } else if role == "progress" {
            cmd.arg(dir).arg("--watch");
        } else {
            cmd.arg("--profile")
                .arg(profile)
                .arg("--file")
                .arg(&config.file_url)
                .arg("--model")
                .arg(&config.model);
            if role == "practice" {
                cmd.arg("--watch");
            }
        }
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            cmd.creation_flags(0x08000000);
        }
        cmd.stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(log)
            .spawn()
            .map_err(|e| format!("Запуск {module}: {e}"))?;
    }
    Ok(())
}

// Only pre-generation workers use the historical neutral signal. New workers release
// their own lock between operations when the desired generation changes.
fn reconcile_generation(dir: &Path) -> Result<bool, String> {
    let signal = pause(dir)?;
    if signal == Pause::User { return Ok(false); }
    let target = dir.join("runtime-generation");
    let changed = fs::read(&target).unwrap_or_default() != FINGERPRINT.as_bytes();
    let mut legacy = false;
    for (role, _) in WORKERS {
        if held(dir, role)? && !dir.join(format!("{role}.generation")).is_file() {
            legacy = true;
        }
    }
    if legacy && signal == Pause::None {
        crate::core_store::atomic(&dir.join("pause"), UPDATE_PAUSE)?;
    }
    if changed { crate::core_store::atomic(&target, FINGERPRINT.as_bytes())?; }
    if !legacy && signal == Pause::Update {
        fs::remove_file(dir.join("pause")).map_err(|e| e.to_string())?;
    }
    Ok(true)
}

fn launch(app: &AppHandle, profile: &Path, dir: &Path, config: &Settings) -> Result<(), String> {
    let result = (|| {
        if fs::read(dir.join("runtime-generation")).unwrap_or_default() != FINGERPRINT.as_bytes() {
            // Verify and stage all incoming bytes before asking any previous worker to yield.
            course_package(app, profile)?;
        }
        if reconcile_generation(dir)? { ensure(app, profile, dir, config)?; }
        Ok::<(), String>(())
    })();
    let path = dir.join("runtime-error.txt");
    if let Err(error) = &result {
        let _ = crate::core_store::atomic(&path, error.as_bytes());
    } else if path.exists() {
        let _ = fs::remove_file(path);
    }
    result
}

pub(crate) fn selected(app: &AppHandle) -> Result<bool, String> {
    let dir = folder(&profile(app)?);
    Ok(settings(&dir)?.enabled && pause(&dir)? != Pause::User)
}

pub(crate) fn resume(app: &AppHandle) {
    static SUPERVISOR: std::sync::Once = std::sync::Once::new();
    SUPERVISOR.call_once(|| {
        let app = app.clone();
        std::thread::spawn(move || loop {
            let check = (|| -> Result<u64, String> {
                let _guard = CONTROL.lock().map_err(|e| e.to_string())?;
                let base = profile(&app)?;
                let dir = folder(&base);
                let config = settings(&dir)?;
                if !config.enabled || pause(&dir)? == Pause::User {
                    return Ok(30);
                }
                launch(&app, &base, &dir, &config)?;
                for (role, _) in WORKERS {
                    if fs::read(dir.join(format!("{role}.generation"))).unwrap_or_default() != FINGERPRINT.as_bytes() {
                        return Ok(1);
                    }
                }
                Ok(30)
            })();
            let delay = check.unwrap_or_else(|error| {
                eprintln!("Курс Figma: {error}");
                60
            });
            std::thread::sleep(std::time::Duration::from_secs(delay));
        });
    });
}

#[tauri::command]
pub(crate) fn figma_course_runtime(app: AppHandle) -> Result<Value, String> {
    let dir = folder(&profile(&app)?);
    state(&dir, &settings(&dir)?)
}

#[tauri::command]
pub(crate) async fn figma_course_start(
    app: AppHandle,
    file_url: Option<String>,
    model: Option<String>,
) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let _guard = CONTROL.lock().map_err(|e| e.to_string())?;
        let base = profile(&app)?;
        let dir = folder(&base);
        let mut config = settings(&dir)?;
        let url = match file_url.as_deref().map(str::trim).filter(|value| !value.is_empty()) {
            Some(value) => format!("https://www.figma.com/design/{}", file_key(value)?),
            None => config.file_url.clone(),
        };
        let model = model.unwrap_or_else(|| config.model.clone());
        if model.is_empty() || model.len() > 128 || model.chars().any(char::is_whitespace) {
            return Err("Неверное имя локальной модели.".into());
        }
        if (config.file_url != url || config.model != model) && (held(&dir, "worker")? || held(&dir, "practice")?) {
            return Err("Приостановите курс и дождитесь окончания текущего шага перед сменой файла или модели.".into());
        }
        config = Settings { enabled: true, file_url: url, model };
        save(&dir, &config)?;
        if pause(&dir)? == Pause::User {
            fs::remove_file(dir.join("pause")).map_err(|e| e.to_string())?;
        }
        launch(&app, &base, &dir, &config)?;
        resume(&app);
        state(&dir, &config)
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
pub(crate) fn figma_course_pause(app: AppHandle) -> Result<Value, String> {
    let _guard = CONTROL.lock().map_err(|e| e.to_string())?;
    let dir = folder(&profile(&app)?);
    let mut config = settings(&dir)?;
    crate::core_store::atomic(&dir.join("pause"), b"paused")?;
    config.enabled = false;
    save(&dir, &config)?;
    state(&dir, &config)
}

fn desktop_url(url: &str, practice: Option<&Value>) -> Result<String, String> {
    let key = file_key(url)?;
    let mut target = format!("figma://file/{key}");
    if let Some(proof) = practice.filter(|v| v["fileKey"] == key && v["verifiedNode"] == true) {
        if let Some(id) = proof["nodeId"].as_str() {
            let valid = id.split_once(':').is_some_and(|(a, b)| {
                [a, b]
                    .iter()
                    .all(|s| !s.is_empty() && s.bytes().all(|c| c.is_ascii_digit()))
            });
            if valid {
                target.push_str(&format!("?node-id={}", id.replace(':', "-")));
            }
        }
    }
    Ok(target)
}

#[tauri::command]
pub(crate) fn figma_course_show(app: AppHandle, attempt_id: Option<String>) -> Result<(), String> {
    let dir = folder(&profile(&app)?);
    let current = settings(&dir)?;
    let practice = if let Some(id) = attempt_id {
        let path = dir.parent().and_then(Path::parent).ok_or("Учебный профиль не найден")?
            .join("knowledge/learning/figma-course-input.json");
        let report = read_json(&path)?.ok_or("Журнал занятий ещё не обновился")?;
        let lesson = report["lessons"].as_array().and_then(|lessons| lessons.iter().find(|v| v["id"] == id))
            .filter(|v| v["fileKey"] == file_key(&current.file_url).unwrap_or("") && v["verifiedNode"] == true)
            .ok_or("Для этого занятия ещё нет проверенного объекта Figma")?;
        Some(lesson.clone())
    } else {
        read_json(&dir.join("practice-status.json"))?
    };
    let target = desktop_url(&current.file_url, practice.as_ref())?;
    open_course_target(target)
}

#[tauri::command]
pub(crate) fn figma_course_retry_review(app: AppHandle, attempt_id: String, revision: u32) -> Result<(), String> {
    if revision == 0 || attempt_id.is_empty() || attempt_id.len() > 64
        || !attempt_id.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-') {
        return Err("Недопустимая учебная попытка".into());
    }
    let profile_dir = profile(&app)?;
    let dir = folder(&profile_dir);
    let runtime = course_package(&app, &profile_dir)?;
    let mut cmd = Command::new(runtime.join("python/python.exe"));
    cmd.current_dir(&runtime).args(["-B","-m","streamxr.runtime.figma_course_reviewer"])
        .arg(&dir).arg("--retry").arg(attempt_id).arg(revision.to_string());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    let result = cmd.output().map_err(|err| err.to_string())?;
    if !result.status.success() {
        return Err("Учебная попытка уже изменилась или её очередь недоступна. Обновите журнал.".into());
    }
    Ok(())
}

#[tauri::command]
pub(crate) fn figma_course_open_source(url: String) -> Result<(), String> {
    let parsed = tauri::Url::parse(&url).map_err(|_| "Некорректная ссылка на источник")?;
    let supported = match parsed.host_str() {
        Some("help.figma.com") => parsed.path().starts_with("/hc/"),
        Some("www.figma.com") | Some("figma.com") => parsed.path().starts_with("/community/"),
        _ => false,
    };
    if !supported || parsed.scheme() != "https" || parsed.port().is_some()
        || !parsed.username().is_empty() || parsed.password().is_some() {
        return Err("Допускаются ссылки на Figma Learn и Figma Community".into());
    }
    open_course_target(parsed.to_string())
}

fn open_course_target(target: String) -> Result<(), String> {
    #[cfg(windows)]
    {
        use windows::{
            core::{w, HSTRING},
            Win32::UI::{Shell::ShellExecuteW, WindowsAndMessaging::SW_SHOWNORMAL},
        };
        let value = unsafe {
            ShellExecuteW(
                None,
                w!("open"),
                &HSTRING::from(target),
                None,
                None,
                SW_SHOWNORMAL,
            )
        };
        if value.0 as isize <= 32 {
            return Err(
                "Не удалось открыть ссылку курса. Проверьте приложение, связанное с этим типом ссылки."
                    .into(),
            );
        }
        Ok(())
    }
    #[cfg(not(windows))]
    {
        let _ = target;
        Err("Переход в Figma Desktop поддерживается в версии для Windows.".into())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn concurrent_exam_is_bound_to_the_configured_training_file_and_attempt() {
        let url = "https://www.figma.com/design/ExampleTrainingFile";
        assert!(exam_matches_course(url, &json!({"file_key":"ExampleTrainingFile","attempt_id":"grid-1"})));
        assert!(!exam_matches_course(url, &json!({"file_key":"AnotherFile","attempt_id":"grid-1"})));
        assert!(!exam_matches_course(url, &json!({"file_key":"ExampleTrainingFile"})));
        assert!(!exam_matches_course("https://www.figma.com/design/V64z9Zu1WugTBDLAkgxilK",&json!({"file_key":"V64z9Zu1WugTBDLAkgxilK","attempt_id":"x"})));
    }
    #[test]
    fn update_hands_off_roles_independently_and_honours_user_pause() {
        let root = tempfile::tempdir().unwrap();
        let dir = root.path();
        let old = fs::File::create(dir.join("worker.lock")).unwrap();
        old.lock().unwrap();
        assert!(reconcile_generation(dir).unwrap());
        assert!(pause(dir).unwrap() == Pause::Update);
        assert_eq!(fs::read(dir.join("runtime-generation")).unwrap(), FINGERPRINT.as_bytes());
        let next = fs::File::create(dir.join("progress.lock")).unwrap();
        next.lock().unwrap();
        fs::write(dir.join("progress.generation"), FINGERPRINT).unwrap();
        assert!(reconcile_generation(dir).unwrap()); // New projection can already own its role.
        assert!(pause(dir).unwrap() == Pause::Update);
        drop(old);
        assert!(reconcile_generation(dir).unwrap());
        assert!(pause(dir).unwrap() == Pause::None);
        fs::write(dir.join("runtime-generation"), "previous").unwrap();
        assert!(reconcile_generation(dir).unwrap());
        assert!(pause(dir).unwrap() == Pause::None);
        fs::write(dir.join("pause"), b"paused").unwrap();
        assert!(!reconcile_generation(dir).unwrap());
        assert_eq!(fs::read(dir.join("pause")).unwrap(), b"paused");
    }
    #[test]
    fn only_open_own_bound_verified_node() {
        let url = "https://www.figma.com/design/Testing123";
        assert_eq!(
            desktop_url(
                url,
                Some(&json!({"fileKey":"Different9","verifiedNode":true,"nodeId":"2:3"}))
            )
            .unwrap(),
            "figma://file/Testing123"
        );
        assert_eq!(
            desktop_url(
                url,
                Some(&json!({"fileKey":"Testing123","verifiedNode":true,"nodeId":"2:3"}))
            )
            .unwrap(),
            "figma://file/Testing123?node-id=2-3"
        );
        assert!(file_key("https://www.figma.com.example/design/Testing123").is_err());
        assert!(file_key("https://www.figma.com/design/V64z9Zu1WugTBDLAkgxilK").is_err());
    }
    #[test]
    fn fresh_profile_is_idle_existing_profile_resumes_and_honors_pause() {
        let root = tempfile::tempdir().unwrap();
        assert!(!settings(root.path()).unwrap().enabled);
        fs::write(
            root.path().join("status.json"),
            br#"{"model":"from-profile","figmaFileUrl":"https://www.figma.com/design/Testing123"}"#,
        )
        .unwrap();
        assert_eq!(settings(root.path()).unwrap().model, "from-profile");
        assert!(settings(root.path()).unwrap().enabled);
        fs::write(root.path().join("pause"), "").unwrap();
        assert!(!settings(root.path()).unwrap().enabled);
    }
}


const SOURCES_REPORT_PY: &str = r##"
import json,sqlite3,sys
p=sys.argv[1]
db=sqlite3.connect("file:"+p.replace("\\","/")+"?mode=ro",uri=True)
db.row_factory=sqlite3.Row
names={r[0] for r in db.execute("select name from sqlite_master where type='table'")}
def rows(q):
    try: return [dict(r) for r in db.execute(q)]
    except Exception: return []
out={}
out["sources"]=rows("select url,kind,discovered_from,title,state,diagnostic,attempts from sources order by rowid desc limit 400")
out["notes"]=rows("select source,skill,evidence,exercise,criterion,level,created_at from notes order by created_at desc limit 200")
out["attempts"]=rows("select id,source,technique,state,verdict,diagnostic,updated_at,revision,node_id,spec,observe_receipt,explanation from practice_attempts order by updated_at desc limit 60")
out["experience"]=rows("select technique,finding,confirmations,last_source,last_verified_at from course_experience order by confirmations desc limit 60")
out["counts"]={}
for t in ["sources","notes","practice_attempts","practice_targets","course_experience","course_verifications"]:
    out["counts"][t]=db.execute("select count(*) from "+t).fetchone()[0] if t in names else 0
out["requests"]=rows("select source,skill,exercise,criterion,created_at from practice_capability_requests order by created_at desc limit 40")
out["reviews"]=rows("select source,skill,decision,note,decided_at from human_reviews")
print(json.dumps(out,ensure_ascii=False))
"##;

const SOURCE_ADD_PY: &str = r##"
import json,sqlite3,sys
p,url=sys.argv[1],sys.argv[2]
db=sqlite3.connect(p,timeout=20)
db.execute("insert or ignore into sources(url,kind,discovered_from,title,state,diagnostic,attempts) values(?,?,?,?,?,?,0)",(url,"index","пользователь",None,"queued",""))
db.commit()
r=db.execute("select url,state,attempts from sources where url=?",(url,)).fetchone()
print(json.dumps({"url":r[0],"state":r[1],"attempts":r[2]},ensure_ascii=False))
"##;

fn course_python(app: &AppHandle, base: &Path) -> Result<std::path::PathBuf, String> {
    let mut exe = base.join("runtime/figma-course").join(FINGERPRINT).join("python/python.exe");
    if !exe.is_file() {
        let runtime = course_package(app, base)?;
        exe = runtime.join("python/python.exe");
    }
    if !exe.is_file() { return Err("Runtime курса не развёрнут.".into()); }
    Ok(exe)
}

fn course_py(app: &AppHandle, code: &str, db: &Path, extra: Option<&str>) -> Result<Value, String> {
    let base = profile(app)?;
    let exe = course_python(app, &base)?;
    let mut cmd = Command::new(exe);
    cmd.arg("-B").arg("-c").arg(code).arg(db);
    if let Some(v) = extra { cmd.arg(v); }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    let out = cmd.output().map_err(|e| format!("python: {}", e))?;
    if !out.status.success() {
        let err = String::from_utf8_lossy(&out.stderr).trim().to_string();
        return Err(if err.is_empty() { "пустой ответ каталога обучения".into() } else { err });
    }
    serde_json::from_slice(&out.stdout).map_err(|e| e.to_string())
}

#[tauri::command]
pub(crate) async fn study_sources_report(app: AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения ещё не создан.".into()); }
        crate::core_db::report(&db)
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
pub(crate) async fn study_source_add(app: AppHandle, url: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let trimmed = url.trim();
        if trimmed.len() > 500 { return Err("Ссылка слишком длинная.".into()); }
        let parsed = tauri::Url::parse(trimmed).map_err(|_| "Некорректная ссылка")?;
        if parsed.scheme() != "https" { return Err("Нужна ссылка https://".into()); }
        if !parsed.username().is_empty() || parsed.password().is_some() || parsed.port().is_some() {
            return Err("Ссылка не должна содержать учётные данные или порт.".into());
        }
        let host = parsed.host_str().ok_or("Не разобран адрес сайта")?.to_ascii_lowercase();
        let base = profile(&app)?;
        let hosts_path = base.join("stream-core/learning/allowed-hosts.json");
        let mut hosts: Vec<String> = std::fs::read_to_string(&hosts_path).ok()
            .and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_default();
        if !hosts.iter().any(|h| h == &host) { hosts.push(host.clone()); }
        if hosts.len() > 64 { return Err("Достигнут лимит разрешённых сайтов: 64.".into()); }
        std::fs::create_dir_all(hosts_path.parent().ok_or("Пустой путь списка сайтов")?).map_err(|e| e.to_string())?;
        let text = serde_json::to_string_pretty(&hosts).map_err(|e| e.to_string())?;
        crate::core_store::atomic(&hosts_path, text.as_bytes())?;
        let db = folder(&base).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения ещё не создан.".into()); }
        crate::core_db::add_source(&db, trimmed)
    }).await.map_err(|e| e.to_string())?
}
#[tauri::command]
pub(crate) async fn lesson_report(app: AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        let data = crate::core_db::report(&db)?;
        let mut lessons = Vec::new();
        for a in data.get("attempts").and_then(|v| v.as_array()).cloned().unwrap_or_default() {
            let p = |k: &str| a.get(k).and_then(|v| v.as_str()).and_then(|s| serde_json::from_str::<Value>(s).ok());
            let sc = match (p("spec"), p("observe_receipt")) {
                (Some(s), Some(o)) => crate::lesson_score::score(&s, &o),
                _ => json!({"percent":0,"complete":false,"criteria":[],"todo":[],"total":0,"passed":0}),
            };
            let mut state = a.get("state").and_then(|v| v.as_str()).unwrap_or("").to_string();
            if sc["complete"].as_bool() == Some(true) && state != "passed" {
                if let Some(id) = a.get("id").and_then(|v| v.as_str()) {
                    if crate::core_db::accept(&db, id).is_ok() { state = String::from("passed"); }
                }
            }
            lessons.push(json!({"id":a.get("id"),"technique":a.get("technique"),"state":state,"source":a.get("source"),"updatedAt":a.get("updated_at"),"score":sc}));
        }
        let accepted = lessons.iter().filter(|l| l["score"]["complete"].as_bool() == Some(true)).count();
        Ok(json!({"lessons":lessons,"accepted":accepted,"total":lessons.len(),"experience":data.get("experience"),"counts":data.get("counts"),"requests":data.get("requests"),"reviews":data.get("reviews")}))
    }).await.map_err(|e| e.to_string())?
}
const LESSON_ACCEPT_PY: &str = r##"
import json,sqlite3,sys,datetime
p,aid=sys.argv[1],sys.argv[2]
db=sqlite3.connect(p,timeout=20)
now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
db.execute("update practice_attempts set state=?,diagnostic=?,verdict=?,updated_at=? where id=?",("passed","Принято ядром: все критерии урока совпали","verified",now,aid))
db.execute("insert into practice_events(attempt_id,state,detail,created_at) values(?,?,?,?)",(aid,"passed","Принято ядром по детерминированной оценке",now))
db.commit()
r=db.execute("select id,state from practice_attempts where id=?",(aid,)).fetchone()
print(json.dumps({"id":r[0],"state":r[1]},ensure_ascii=False))
"##;

#[tauri::command]
pub(crate) async fn lesson_accept(app: AppHandle, attempt_id: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        if attempt_id.trim().is_empty() || attempt_id.len() > 80 { return Err("Некорректный ID попытки.".into()); }
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        let data = crate::core_db::report(&db)?;
        let attempts = data.get("attempts").and_then(|v| v.as_array()).cloned().unwrap_or_default();
        let found = attempts.iter().find(|a| a.get("id").and_then(|v| v.as_str()) == Some(attempt_id.as_str()))
            .ok_or("Попытка не найдена в каталоге.")?;
        let parse = |k: &str| found.get(k).and_then(|v| v.as_str()).and_then(|s| serde_json::from_str::<Value>(s).ok());
        let score = match (parse("spec"), parse("observe_receipt")) {
            (Some(s), Some(o)) => crate::lesson_score::score(&s, &o),
            _ => return Err("Нет измерений для оценки урока.".into()),
        };
        if score["complete"].as_bool() != Some(true) {
            return Err(format!("Ядро не принимает: пройдено {}% критериев.", score["percent"]));
        }
        crate::core_db::accept(&db, &attempt_id)
    }).await.map_err(|e| e.to_string())?
}
const LESSON_REVIEW_PY: &str = r##"
import json,sqlite3,sys,datetime
p,src,skill,dec,note=sys.argv[1:6]
db=sqlite3.connect(p,timeout=20)
db.execute("create table if not exists human_reviews(source text primary key, skill text not null, decision text not null, note text not null default '', decided_at text not null)")
now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
db.execute("insert or replace into human_reviews(source,skill,decision,note,decided_at) values(?,?,?,?,?)",(src,skill,dec,note,now))
db.commit()
r=db.execute("select source,decision from human_reviews where source=?",(src,)).fetchone()
print(json.dumps({"source":r[0],"decision":r[1]},ensure_ascii=False))
"##;

fn course_py_args(app: &AppHandle, code: &str, db: &Path, extra: &[&str]) -> Result<Value, String> {
    let base = profile(app)?;
    let mut exe = base.join("runtime/figma-course").join(FINGERPRINT).join("python/python.exe");
    if !exe.is_file() {
        let runtime = course_package(app, &base)?;
        exe = runtime.join("python/python.exe");
    }
    if !exe.is_file() { return Err("Runtime курса не развёрнут.".into()); }
    let mut cmd = Command::new(exe);
    cmd.arg("-B").arg("-c").arg(code).arg(db);
    for a in extra { cmd.arg(a); }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    let out = cmd.output().map_err(|e| format!("python: {}", e))?;
    if !out.status.success() {
        let err = String::from_utf8_lossy(&out.stderr).trim().to_string();
        return Err(if err.is_empty() { "пустой ответ каталога".into() } else { err });
    }
    serde_json::from_slice(&out.stdout).map_err(|e| e.to_string())
}

#[tauri::command]
pub(crate) async fn lesson_review(app: AppHandle, source: String, skill: String, decision: String, note: Option<String>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        if source.trim().is_empty() || source.len() > 500 { return Err("Некорректный источник.".into()); }
        if skill.len() > 240 { return Err("Слишком длинное имя приёма.".into()); }
        if decision != "approved" && decision != "rejected" { return Err("Решение должно быть approved или rejected.".into()); }
        let note = note.unwrap_or_default();
        if note.len() > 2000 { return Err("Слишком длинная заметка.".into()); }
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        crate::core_db::review(&db, &source, &skill, &decision, &note)
    }).await.map_err(|e| e.to_string())?
}
#[tauri::command]
pub(crate) async fn learning_kickstart(app: AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        crate::core_db::kickstart(&db)
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
pub(crate) async fn learning_trace(app: AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        crate::core_db::trace(&db)
    }).await.map_err(|e| e.to_string())?
}
#[tauri::command]
pub(crate) async fn learning_context(app: AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        crate::core_db::context(&db)
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
pub(crate) fn core_architecture(app: AppHandle) -> Result<Value, String> {
    let base = profile(&app)?;
    let path = base.join("stream-core/core/architecture.json");
    let text = std::fs::read_to_string(&path).map_err(|e| format!("Модель архитектуры недоступна: {}", e))?;
    serde_json::from_str(&text).map_err(|e| e.to_string())
}
#[tauri::command]
pub(crate) async fn study_plan_create(app: AppHandle, url: String) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_intake::create(&db, &url).await
}

#[tauri::command]
pub(crate) async fn study_plan_list(app: AppHandle) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_intake::list(&db)
}

#[tauri::command]
pub(crate) async fn study_plan_start(app: AppHandle, plan_id: String) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_intake::start(&db, &plan_id)
}

#[tauri::command]
pub(crate) async fn study_subscribe(app: AppHandle, url: String) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_intake::subscribe(&db, &url)
}

#[tauri::command]
pub(crate) async fn study_check_updates(app: AppHandle) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_intake::check(&db).await
}
#[tauri::command]
pub(crate) async fn study_brief_create(app: AppHandle, title: String, url: String, material: String) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_brief::create(&db, &title, &url, &material)
}

#[tauri::command]
pub(crate) async fn study_brief_list(app: AppHandle) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_brief::list(&db)
}

#[tauri::command]
pub(crate) async fn study_brief_place(app: AppHandle, brief_id: String, file_key: String, page_id: String, page_name: String, ds_key: String, ds_name: String) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_brief::place(&db, &brief_id, &file_key, &page_id, &page_name, &ds_key, &ds_name)
}

#[tauri::command]
pub(crate) async fn study_brief_start(app: AppHandle, brief_id: String) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    crate::study_brief::start(&db, &brief_id)
}

#[tauri::command]
pub(crate) async fn study_place_options(app: AppHandle, file_key: String) -> Result<Value, String> {
    let key = file_key.trim().to_string();
    if key.is_empty() { return Err("Укажите ключ файла Figma.".into()); }
    let pick = |s: String| serde_json::from_str::<Value>(&s).ok();
    let pages = crate::figma_bridge::figma_call(app.clone(), "figma_page".into(), json!({"action":"list"}), None, None, None, Some(key.clone())).await.ok().and_then(pick);
    let vars = crate::figma_bridge::figma_call(app.clone(), "figma_vars".into(), json!({"action":"list"}), None, None, None, Some(key.clone())).await.ok().and_then(pick);
    let styles = crate::figma_bridge::figma_call(app.clone(), "figma_styles".into(), json!({"action":"list"}), None, None, None, Some(key.clone())).await.ok().and_then(pick);
    Ok(json!({"fileKey": key, "pages": pages, "variables": vars, "styles": styles}))
}
#[tauri::command]
pub(crate) async fn learning_view(app: AppHandle, filter: Option<String>, query: Option<String>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        let data = crate::core_db::report(&db)?;
        let blank = Value::Null;
        Ok(crate::learning_view::build(
            data.get("sources").unwrap_or(&blank),
            data.get("notes").unwrap_or(&blank),
            filter.as_deref().unwrap_or("all"),
            query.as_deref().unwrap_or(""),
        ))
    }).await.map_err(|e| e.to_string())?
}
#[tauri::command]
pub(crate) async fn course_research_step(app: AppHandle) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
    crate::course_research::step(&db).await
}
#[tauri::command]
pub(crate) async fn learning_promote_targets(app: AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        crate::core_db::promote_targets(&db)
    }).await.map_err(|e| e.to_string())?
}