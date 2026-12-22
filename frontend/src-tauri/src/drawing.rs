use crate::core_ontology::{BACKGROUND_BLENDER, CREATE_BLOCK, DRAWING_METHOD, MEASURE_BLOCK, READ_DRAWING};
use serde_json::{json, Value};
use std::{
    path::Path,
    time::{Duration, Instant},
};
use tauri::AppHandle;

fn ext_error(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// Decode saved-scene receipts, including historical receipts without a file digest.
pub(crate) fn measured_scene(event: &Value) -> Option<Value> {
    if event["type"] != "practice_verified" || event["status"] != "ok" || event["tool"] != MEASURE_BLOCK {
        return None;
    }
    let path = event["artifact"].as_str().filter(|p| !p.is_empty())?;
    let actual: [f64; 3] = serde_json::from_value(event["actualMm"].clone()).ok()?;
    if !actual.iter().all(|n| n.is_finite() && *n > 0.0) {
        return None;
    }
    let digest = event["sha256"].as_str().filter(|s| s.len() == 64 && s.bytes().all(|b| b.is_ascii_hexdigit()));
    Some(json!({"path":path, "sha256":digest, "actualMm":actual}))
}

fn step_preflight<T>(app: &AppHandle, ticket: &str, tool: &str, result: Result<T, String>) -> Result<T, String> {
    if let Err(error) = &result {
        crate::journal_append(app.clone(), json!({
            "t":crate::now_ms(), "eventId":uuid::Uuid::new_v4().to_string(), "taskId":ticket,
            "type":"preflight_reject", "skill":DRAWING_METHOD, "executionMode":BACKGROUND_BLENDER, "methodStep":tool, "tool":tool,
            "actor":"app-agent", "connector":if tool == READ_DRAWING {"vision"} else {"editors"},
            "status":"error", "result":error
        }))?;
    }
    result
}

struct DrawingAttempt<'a> {
    app: &'a AppHandle,
    identity: Value,
    started: Instant,
}

impl<'a> DrawingAttempt<'a> {
    fn begin(app: &'a AppHandle, ticket: &str, tool: &str, call: &str, session: Option<&str>, model: Option<&str>) -> Result<Self, String> {
        let attempt = Self { app, started: Instant::now(), identity: json!({
            "taskId":ticket, "skill":DRAWING_METHOD, "executionMode":BACKGROUND_BLENDER, "methodStep":tool, "tool":tool,
            "actor":"app-agent", "connector":if model.is_some() {"vision"} else {"editors"},
            "callId":call, "session":session, "model":model
        }) };
        attempt.record("work_call_start", "running", None)?;
        Ok(attempt)
    }

    fn record(&self, kind: &str, status: &str, error: Option<&str>) -> Result<(), String> {
        let mut event = self.identity.clone();
        event["t"] = json!(crate::now_ms());
        event["eventId"] = json!(uuid::Uuid::new_v4().to_string());
        event["type"] = json!(kind);
        event["status"] = json!(status);
        if kind == "work_call_finish" {
            event["ms"] = json!(self.started.elapsed().as_millis());
        }
        if let Some(error) = error { event["result"] = json!(error); }
        crate::journal_append(self.app.clone(), event)
    }

    fn finish<T>(&self, result: Result<T, String>) -> Result<T, String> {
        let error = result.as_ref().err().map(String::as_str);
        self.record("work_call_finish", if error.is_some() { "error" } else { "ok" }, error)?;
        result
    }
}

#[tauri::command]
pub async fn drawing_read(app: AppHandle, image: String, model: String, ticket: String) -> Result<Value, String> {
    uuid::Uuid::parse_str(&ticket).map_err(ext_error)?;
    let started = Instant::now();
    if image.is_empty() || image.len() > 12_000_000 {
        return step_preflight(&app, &ticket, READ_DRAWING, Err("Недопустимый размер изображения.".into()));
    }
    let call = uuid::Uuid::new_v4().to_string();
    let attempt = DrawingAttempt::begin(&app, &ticket, READ_DRAWING, &call, None, Some(&model))?;
    let result = attempt.finish(read_dimensions(image, &model).await);
    let trace = json!({"taskId":ticket,"phase":"vision","skill":DRAWING_METHOD, "executionMode":BACKGROUND_BLENDER,"methodStep":READ_DRAWING,"callId":call,"verdict":if result.is_ok() {"ok"} else {"error"},"ms":started.elapsed().as_millis(),"tools":[]});
    let logged = crate::model_trace::model_trace_record(model, trace).await;
    let mut read = result?;
    read["callId"] = json!(call);
    if let Err(error) = logged {
        read["traceError"] = json!(error);
    }
    Ok(read)
}

async fn read_dimensions(image: String, model: &str) -> Result<Value, String> {
    let start = Instant::now();
    crate::local_policy::check(model, "vision").await?;
    let body = json!({"model":model, "stream":false, "think":false, "keep_alive":"3m",
        "format":{"type":"object","properties":{"mm":{"anyOf":[{"type":"null"},{"type":"array","minItems":3,"maxItems":3,"items":{"type":"number"}}]}},"required":["mm"]},
        "options":{"temperature":0,"num_predict":512},
        "messages":[{"role":"user","images":[image],"content":"Read this technical drawing. Only support one solid plain rectangular block. Return JSON with mm: [X,Y,Z] in millimeters if all three dimensions and units are explicit and no additional features are present. Otherwise return mm: null. Do not guess or infer missing dimensions."}]});
    let response = reqwest::Client::builder()
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .timeout(Duration::from_secs(120))
        .build()
        .map_err(ext_error)?
        .post("http://127.0.0.1:11434/api/chat")
        .json(&body)
        .send()
        .await
        .map_err(ext_error)?
        .error_for_status()
        .map_err(ext_error)?
        .json::<Value>()
        .await
        .map_err(ext_error)?;
    let answer: Value = serde_json::from_str(response["message"]["content"].as_str().unwrap_or(""))
        .map_err(|_| "Модель не вернула размеры. Проверьте читаемость чертежа или выберите другую модель зрения.")?;
    let mm: [f64; 3] = serde_json::from_value(answer["mm"].clone()).map_err(|_| {
        "Не удалось прочитать три размера прямоугольного блока с единицами.".to_string()
    })?;
    validate(mm)?;
    Ok(json!({"mm":mm,"readMs":start.elapsed().as_millis(),"model":model}))
}

fn validate(mm: [f64; 3]) -> Result<(), String> {
    if mm
        .iter()
        .any(|n| !n.is_finite() || *n < 0.001 || *n > 1_000_000.)
    {
        return Err("Размеры должны быть от 0,001 до 1 000 000 мм.".into());
    }
    Ok(())
}

async fn blender(
    exe: &Path,
    args: &[&str],
    job: &crate::editor_bridge::BlenderJob,
) -> Result<(), String> {
    let mut command = tokio::process::Command::new(exe);
    command
        .env("STREAMXR_JOB_SESSION", &job.sid)
        .env("STREAMXR_RELAY_TOKEN", job.token())
        .env("STREAMXR_JOB_PORT", job.port.to_string());
    command
        .args([
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "--python-exit-code",
            "1",
        ])
        .args(args)
        .kill_on_drop(true);
    #[cfg(windows)]
    command.creation_flags(0x08000000);
    let out = tokio::time::timeout(Duration::from_secs(90), command.output())
        .await
        .map_err(|_| "Blender не завершил шаг за 90 секунд.")?
        .map_err(ext_error)?;
    let log = String::from_utf8_lossy(&out.stdout);
    if !out.status.success() {
        return Err(format!(
            "Blender: {} {}",
            log.lines().rev().take(4).collect::<Vec<_>>().join(" "),
            String::from_utf8_lossy(&out.stderr)
                .chars()
                .take(300)
                .collect::<String>()
        ));
    }
    Ok(())
}

fn scene_digest(path: &Path) -> Result<String, String> {
    use sha2::{Digest, Sha256};
    let mut hash = Sha256::new();
    let mut file = std::fs::File::open(path).map_err(ext_error)?;
    std::io::copy(&mut file, &mut hash).map_err(ext_error)?;
    Ok(format!("{:x}", hash.finalize()))
}

#[tauri::command]
pub async fn drawing_build(
    app: AppHandle,
    project: String,
    ticket: String,
    mm: [f64; 3],
    existing_only: Option<bool>,
) -> Result<Value, String> {
    validate(mm)?;
    let id = uuid::Uuid::parse_str(&ticket).map_err(ext_error)?;
    let dir = crate::files::drawing_directory(&app, &project)?;

    let dest = dir.join(format!("Block-{id}.blend"));
    let locating = Instant::now();
    let exe = tauri::async_runtime::spawn_blocking(|| {
        crate::editor_bridge::discover()
            .into_iter()
            .find(|e| e.editor == "blender")
            .map(|e| e.exe)
    })
    .await
    .map_err(ext_error)?
    .ok_or("Blender не найден.")?;
    let locate_ms = locating.elapsed().as_millis();
    let staging = tempfile::tempdir_in(&dir).map_err(ext_error)?;
    let scene = staging.path().join("Block.blend");
    // Адаптер и каталог инструментов входят в тот же бинарник, что и ядро.
    let runtime = tempfile::tempdir().map_err(ext_error)?;
    let addon = runtime.path().join("streamxr_blender.py");
    let adapter = runtime.path().join("drawing_job.py");
    std::fs::write(
        &addon,
        include_bytes!("../../../blender-bridge/streamxr_blender.py"),
    )
    .map_err(ext_error)?;
    std::fs::write(
        &adapter,
        include_bytes!("../../../blender-bridge/drawing_job.py"),
    )
    .map_err(ext_error)?;
    let addon = addon.to_str().ok_or("Некорректный путь")?;
    let adapter = adapter.to_str().ok_or("Некорректный путь")?;
    let started = Instant::now();
    let exists = dest.try_exists().map_err(ext_error)?;
    if !exists && existing_only == Some(true) {
        return step_preflight(&app, &ticket, MEASURE_BLOCK, Err("Сохранённая сцена отсутствует в папке проекта.".into()));
    }
    step_preflight(&app, &ticket, MEASURE_BLOCK, crate::core_gate::authorize(&app, "app-agent", MEASURE_BLOCK, None))?;
    if !exists {
        let job = step_preflight(&app, &ticket, CREATE_BLOCK, crate::editor_bridge::BlenderJob::enqueue(
            &app,
            CREATE_BLOCK,
            json!({"kind":"cube","name":"Block","scale":mm.map(|n|n/2000.)}),
        ))?;
        let attempt = DrawingAttempt::begin(&app, &ticket, CREATE_BLOCK, &job.id, Some(&job.sid), None)?;
        let result = async {
            blender(
                &exe,
                &[
                    "--python",
                    adapter,
                    "--",
                    addon,
                    scene.to_str().ok_or("Некорректный путь")?,
                    CREATE_BLOCK,
                ],
                &job,
            )
            .await?;
            let created = job.result()?;
            if created["created"][0]["name"] != "Block" {
                return Err("Плагин не подтвердил создание Block.".into());
            }
            Ok(())
        }.await;
        attempt.finish(result)?;
    }
    let save_ms = started.elapsed().as_millis();
    let measured = Instant::now();
    let source = if exists { &dest } else { &scene };
    if std::fs::canonicalize(source).map_err(ext_error)? != *source {
        return Err("Недопустимая ссылка на сцену.".into());
    }
    let job = step_preflight(&app, &ticket, MEASURE_BLOCK, crate::editor_bridge::BlenderJob::enqueue(
        &app,
        MEASURE_BLOCK,
        json!({"name":"Block"}),
    ))?;
    let attempt = DrawingAttempt::begin(&app, &ticket, MEASURE_BLOCK, &job.id, Some(&job.sid), None)?;
    let measurement = async {
        let digest = scene_digest(source)?;
        let file = source.to_str().ok_or("Некорректный путь")?;
        blender(
            &exe,
            &[
                file,
                "--python",
                adapter,
                "--",
                addon,
                file,
                MEASURE_BLOCK,
            ],
            &job,
        )
        .await?;
        let actual: [f64; 3] =
            serde_json::from_value(job.result()?["mm"].clone()).map_err(ext_error)?;
        if actual
            .iter()
            .zip(mm)
            .any(|(a, b)| !a.is_finite() || (a - b).abs() > 0.00001_f64.max(b * 1e-6))
        {
            return Err(format!(
                "Размеры в сцене расходятся с заданием: {actual:?} мм."
            ));
        }
        if scene_digest(source)? != digest {
            return Err("Файл сцены изменился во время измерения. Повторите проверку.".into());
        }
        // Rendering and readback run in separate processes. Recheck the current profile at publication.
        if crate::files::drawing_directory(&app, &project)? != dir {
            return Err("Рабочая папка изменилась во время проверки сцены.".into());
        }
        crate::core_gate::authorize(&app, "app-agent", MEASURE_BLOCK, None)?;
        if !exists {
            crate::core_gate::authorize(&app, "app-agent", CREATE_BLOCK, Some("write"))?;
            std::fs::hard_link(&scene, &dest).map_err(ext_error)?;
        }
        Ok((actual, digest))
    }.await;
    let (actual, digest) = match measurement {
        Ok(result) => result,
        Err(error) => return attempt.finish(Err(error)),
    };
    let label = format!("Blender · проверено повторным открытием: {:.2} × {:.2} × {:.2} мм", actual[0], actual[1], actual[2]);
    let observation_id = uuid::Uuid::new_v4().to_string();
    crate::journal_append(app.clone(), json!({
        "t":crate::now_ms(), "type":"practice_verified", "actor":"app-agent",
        "taskId":ticket, "eventId":observation_id, "callId":job.id, "session":job.sid, "status":"ok",
        "label":label, "connector":"editors", "tool":MEASURE_BLOCK, "skill":DRAWING_METHOD, "executionMode":BACKGROUND_BLENDER, "methodStep":MEASURE_BLOCK, "ms":measured.elapsed().as_millis(), "expectedMm":mm, "actualMm":actual,
        "artifact":crate::files::shown(&dest), "created":!exists, "sha256":digest
    }))?;
    Ok(
        json!({"path":crate::files::shown(&dest),"sha256":digest,"callId":job.id,"observationId":observation_id,"locateMs":locate_ms,"actual":actual,"expected":mm,"saveMs":save_ms,"verifyMs":measured.elapsed().as_millis()}),
    )
}
#[tauri::command]
pub async fn drawing_open(app: AppHandle, project: String, ticket: String, expected_sha256: Option<String>) -> Result<(), String> {
    let id = uuid::Uuid::parse_str(&ticket).map_err(ext_error)?;
    let file = crate::files::drawing_directory(&app, &project)?.join(format!("Block-{id}.blend"));
    if std::fs::canonicalize(&file).map_err(ext_error)? != file {
        return Err("Недопустимый путь сцены.".into());
    }
    tauri::async_runtime::spawn_blocking(move || {
        let exe = crate::editor_bridge::discover()
            .into_iter()
            .find(|e| e.editor == "blender")
            .ok_or("Blender не найден.")?
            .exe;
        if let Some(expected) = expected_sha256 {
            if !scene_digest(&file)?.eq_ignore_ascii_case(&expected) {
                return Err("Файл сцены изменился после измерения. Проверьте его заново.".into());
            }
        }
        std::process::Command::new(exe)
            .arg("--disable-autoexec")
            .arg(file)
            .spawn()
            .map_err(ext_error)?;
        Ok(())
    })
    .await
    .map_err(ext_error)?
}
