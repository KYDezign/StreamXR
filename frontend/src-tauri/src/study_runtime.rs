
use regex::Regex;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::sync::{atomic::{AtomicBool, Ordering}, Mutex, OnceLock};
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use tauri::Manager;

struct Topic {
    id: &'static str,
    title: &'static str,
    sources: &'static [&'static str],
    question: &'static str,
}

const TOPICS: &[Topic] = &[
    Topic { id: "figma", title: "Figma", sources: &[
        "https://www.figma.com/community?fuid=1131170103583983170",
        "https://developers.figma.com/docs/plugins/working-with-variables/",
        "https://developers.figma.com/docs/plugins/working-with-component-properties/",
        "https://developers.figma.com/docs/figma-mcp-server/tools-and-prompts/",
    ], question: "Объясни коллекции, режимы, алиасы и привязки переменных, варианты компонентов и границу между Plugin API и MCP. Укажи способ проверки чтения и записи." },
    Topic { id: "unreal", title: "Unreal Engine", sources: &[
        "https://dev.epicgames.com/community/unreal-engine/getting-started",
        "https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-editor-interface?application_version=5.8",
        "https://dev.epicgames.com/documentation/en-us/unreal-engine/blueprints-visual-scripting-in-unreal-engine?application_version=5.8",
        "https://dev.epicgames.com/documentation/en-us/unreal-engine/plugins-in-unreal-engine?application_version=5.8",
    ], question: "Объясни базовые панели, работу с Blueprint и различие между плагином редактора и плагином игры. Укажи способ проверки проекта и запущенного редактора." },
    Topic { id: "blender", title: "Blender", sources: &[
        "https://docs.blender.org/manual/ru/latest/editors/3dview/introduction.html",
        "https://docs.blender.org/manual/en/5.2/editors/3dview/introduction.html",
        "https://docs.blender.org/manual/en/5.2/editors/3dview/controls/pivot_point/index.html",
        "https://docs.blender.org/manual/en/5.2/files/import_export.html",
    ], question: "Объясни 3D Viewport, режим объекта, точку опоры, origin и проверку масштаба при импорте и экспорте." },
    Topic { id: "word", title: "Word", sources: &[
        "https://support.microsoft.com/ru-ru/word/",
        "https://support.microsoft.com/ru-ru/word/training/insert-a-table-of-contents",
        "https://support.microsoft.com/en-us/word/training/track-changes-in-word",
    ], question: "Объясни, как стили заголовков связаны с обновляемым оглавлением и как проверить замечания и исправления перед сдачей документа." },
    Topic { id: "powerpoint", title: "PowerPoint", sources: &[
        "https://support.microsoft.com/ru-ru/powerpoint/",
        "https://support.microsoft.com/ru-ru/powerpoint/training/customize-a-slide-master",
        "https://support.microsoft.com/ru-ru/accessibility/office-accessibility/rules-for-the-accessibility-checker",
    ], question: "Объясни, как связаны тема, образец и макет, и как проверить читаемость слайдов и порядок чтения." },
];

#[derive(Default)]
pub struct StudyRuntime {
    running: AtomicBool,
}

#[derive(Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct Plan {
    project_id: String,
    model: String,
    items: Vec<Item>,
}

impl Plan {
    pub(crate) fn has_studied_sources(&self, project_id: &str) -> bool {
        self.project_id == project_id && self.items.len() == TOPICS.len()
            && self.items.iter().all(|item| item.status == "checked")
    }
}

#[derive(Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct Item {
    id: String,
    title: String,
    lane: String,
    status: String,
    turn_id: String,
    detail: String,
}

struct Document {
    url: String,
    title: String,
    text: String,
}

static PLAN_LOCK: Mutex<()> = Mutex::new(());
static MODEL_SLOT: OnceLock<tokio::sync::Semaphore> = OnceLock::new();
const PLAN_PATH: &str = "learning/editor-study.json";

pub(crate) fn model_slot() -> &'static tokio::sync::Semaphore {
    MODEL_SLOT.get_or_init(|| tokio::sync::Semaphore::new(1))
}

fn now() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_millis() as u64
}

fn read_plan(app: &tauri::AppHandle) -> Result<Option<Plan>, String> {
    let value = crate::core_store::read_learning_state(app, PLAN_PATH)?;
    if value.is_null() {
        return Ok(None);
    }
    serde_json::from_value(value).map(Some).map_err(|error| error.to_string())
}

fn save_plan(app: &tauri::AppHandle, plan: &Plan) -> Result<(), String> {
    let value = serde_json::to_value(plan).map_err(|error| error.to_string())?;
    crate::core_store::save_learning_state(app, PLAN_PATH, &value)
}

fn update(app: &tauri::AppHandle, id: &str, status: &str, detail: String) -> Result<(), String> {
    let _guard = PLAN_LOCK.lock().map_err(|error| error.to_string())?;
    let mut plan = read_plan(app)?.ok_or("Учебный маршрут отсутствует.")?;
    let item = plan.items.iter_mut().find(|item| item.id == id).ok_or("Урок отсутствует.")?;
    item.status = status.to_owned();
    item.detail = detail;
    save_plan(app, &plan)
}

fn emit(app: &tauri::AppHandle, item: &Item, kind: &str, data: Value) -> Result<(), String> {
    let mut event = json!({
        "eventId": uuid::Uuid::new_v4().to_string(), "taskId": item.turn_id,
        "type": kind, "t": now(), "study": item.id, "lane": item.lane
    });
    let properties = event.as_object_mut().ok_or("Не создано событие обучения.")?;
    let details = data.as_object().ok_or("Данные события обучения отсутствуют.")?;
    properties.extend(details.clone());
    crate::journal_append(app.clone(), event)
}

fn begin_plan(app: &tauri::AppHandle, project_id: &str, model: &str, retry_blocked: bool) -> Result<Plan, String> {
    let _guard = PLAN_LOCK.lock().map_err(|error| error.to_string())?;
    if let Some(mut plan) = read_plan(app)? {
        if plan.project_id != project_id {
            return Err("Учебный маршрут уже связан с карточкой основного СТРИМа.".into());
        }
        if retry_blocked {
            if app.state::<StudyRuntime>().running.load(Ordering::Acquire) {
                return Err("Дождитесь окончания текущей проверки, чтобы повторить остановленные уроки.".into());
            }
            for item in plan.items.iter_mut().filter(|item| item.status == "blocked") {
                item.status = "queued".into();
                item.turn_id = format!("study-{}", uuid::Uuid::new_v4());
                item.detail.clear();
            }
            plan.model = model.to_owned();
            save_plan(app, &plan)?;
        }
        return Ok(plan);
    }
    let items = TOPICS.iter().enumerate().map(|(index, topic)| Item {
        id: topic.id.to_owned(),
        title: topic.title.to_owned(),
        lane: if index < 3 { "route" } else { "background" }.into(),
        status: "queued".into(),
        turn_id: format!("study-{}", uuid::Uuid::new_v4()),
        detail: String::new(),
    }).collect();
    let plan = Plan { project_id: project_id.to_owned(), model: model.to_owned(), items };
    save_plan(app, &plan)?;
    Ok(plan)
}

#[tauri::command]
pub fn study_status(app: tauri::AppHandle) -> Result<Option<Plan>, String> {
    let _guard = PLAN_LOCK.lock().map_err(|error| error.to_string())?;
    read_plan(&app)
}

#[tauri::command]
pub fn study_start(app: tauri::AppHandle, project_id: String, project: String, model: String, retry_blocked: Option<bool>) -> Result<Plan, String> {
    if project != "StreamXR" || project_id.trim().is_empty() {
        return Err("Откройте основной проект StreamXR.".into());
    }
    if model.trim().is_empty() || model.len() > 160 {
        return Err("Для проверки источников выберите локальную модель.".into());
    }
    crate::core_store::initialize(&app)?;
    let startup = begin_plan(&app, &project_id, &model, retry_blocked == Some(true))?;
    resume(&app)?;
    Ok(startup)
}

pub fn resume(app: &tauri::AppHandle) -> Result<(), String> {
    let Some(plan) = study_status(app.clone())? else { return Ok(()) };
    let state = app.state::<StudyRuntime>();
    if state.running.swap(true, Ordering::AcqRel) {
        return Ok(());
    }

    let app = app.clone();
    tauri::async_runtime::spawn(async move {
        let office = TOPICS.iter().skip(3).map(|topic| {
            let app = app.clone();
            let plan = plan.clone();
            tauri::async_runtime::spawn(async move { let _ = run_topic(&app, &plan, topic).await; })
        }).collect::<Vec<_>>();
        for topic in TOPICS.iter().take(3) {
            if !matches!(run_topic(&app, &plan, topic).await, Ok(true)) {
                break;
            }
        }
        for worker in office {
            let _ = worker.await;
        }
        app.state::<StudyRuntime>().running.store(false, Ordering::Release);
    });
    Ok(())
}

async fn run_topic(app: &tauri::AppHandle, plan: &Plan, topic: &Topic) -> Result<bool, String> {
    let item = plan.items.iter().find(|item| item.id == topic.id).ok_or("Урок отсутствует.")?;
    if item.status == "checked" {
        return Ok(true);
    }
    if item.status == "blocked" {
        return Ok(false);
    }
    update(app, topic.id, "running", "Изучаю первичные источники".into())?;
    emit(app, item, "request", json!({
        "projectId":plan.project_id, "project":"StreamXR", "projectPath":"D:/XR/StreamXR",
        "text":format!("Самостоятельное обучение · {}", topic.title)
    }))?;
    // При восстановлении начало очередного чтения остаётся привязано к этой же карточке.

    let studied = study(app, item, topic, &plan.model).await;
    let (state, status, detail) = match studied {
        Ok(path) => ("checked", "answered", format!("Проверен первый урок. Запись в ядре: {path}")),
        Err(error) => ("blocked", "blocked", error),
    };
    update(app, topic.id, state, detail.clone())?;
    emit(app, item, "checkpoint", json!({ "status": status, "summary": detail }))?;
    Ok(state == "checked")
}

fn user_hosts() -> Vec<String> {
    let base = crate::data_dir_override().or_else(|| {
        std::env::current_exe().ok().and_then(|p| p.parent().map(|d| d.join("data/profile")))
    });
    let Some(base) = base else { return Vec::new() };
    let path = base.join("stream-core/learning/allowed-hosts.json");
    let Ok(text) = std::fs::read_to_string(path) else { return Vec::new() };
    let Ok(list) = serde_json::from_str::<Vec<String>>(&text) else { return Vec::new() };
    list.into_iter().map(|h| h.trim().to_ascii_lowercase())
        .filter(|h| !h.is_empty() && h.len() <= 253 && h.contains('.')
            && h.chars().all(|c| c.is_ascii_alphanumeric() || c == '.' || c == '-'))
        .take(64).collect()
}

pub fn permitted_url(url: &reqwest::Url) -> bool {
    if url.scheme() != "https" || !url.username().is_empty() || url.password().is_some() || url.port().is_some() {
        return false;
    }
    let Some(host) = url.host_str() else { return false };
    if matches!(host, "www.figma.com" | "developers.figma.com" | "help.figma.com"
        | "dev.epicgames.com" | "docs.blender.org" | "support.microsoft.com") { return true; }
    let host = host.to_ascii_lowercase();
    user_hosts().iter().any(|h| *h == host)
}

async fn study(app: &tauri::AppHandle, item: &Item, topic: &Topic, model: &str) -> Result<String, String> {
    let client = reqwest::Client::builder().timeout(Duration::from_secs(22))
        .redirect(reqwest::redirect::Policy::custom(|attempt| {
            if attempt.previous().len() >= 5 || !permitted_url(attempt.url()) {
                attempt.stop()
            } else {
                attempt.follow()
            }
        }))
        .user_agent("StreamXR Learning/1.0")
        .build().map_err(|error| error.to_string())?;
    let mut documents = Vec::new();
    for &url in topic.sources {
        let id = uuid::Uuid::new_v4().to_string();
        emit(app, item, "work_call_start", json!({"callId":id,"connector":"web","tool":"study_fetch",
            "status":"running","target":{"url":url}}))?;
        let fetched = fetch(&client, url).await;
        let (status, data) = match &fetched {
            Ok(doc) => ("ok", json!({"url":doc.url,"title":doc.title,
                "content":doc.text.chars().take(3400).collect::<String>()}).to_string()),
            Err(error) => ("error", error.clone()),
        };
        emit(app, item, "work_call_finish", json!({"callId":id,"connector":"web","tool":"study_fetch",
            "status":status,"result":data}))?;
        if let Ok(doc) = fetched {
            documents.push(doc);
        }
    }

    if documents.len() < 2 {
        return Err("Менее двух доступных страниц с материалом. Чтение зафиксировано, проверка урока ожидает источники.".into());
    }
    update(app, topic.id, "running", "Жду локальную модель для контрольных вопросов".into())?;
    let id = uuid::Uuid::new_v4().to_string();
    emit(app, item, "work_call_start", json!({"callId":id,"connector":"model","tool":"study_review",
        "status":"running","target":{"title":topic.title}}))?;
    let evidence = select_evidence(topic.id, &documents);
    let attempt = review_topic(app, item, topic, model, &documents, &evidence).await;
    let status = if attempt.is_ok() { "ok" } else { "error" };
    let result = match &attempt {
        Ok(path) => format!("Сохранена проверенная запись {path}"),
        Err(error) => error.clone(),
    };
    emit(app, item, "work_call_finish", json!({"callId":id,"connector":"model","tool":"study_review",
        "status":status,"result":result}))?;
    attempt
}

struct Evidence {
    source: usize,
    passage: String,
}

fn select_evidence(topic: &str, documents: &[Document]) -> Vec<Evidence> {
    let terms: &[&str] = match topic {
        "figma" => &["alias", "variable mode", "collection", "bound variables", "component propert", "mcp server"],
        "unreal" => &["viewport", "blueprint", "plugin", "content browser", "actor"],
        "blender" => &["pivot", "origin", "viewport", "export", "scale"],
        "word" => &["оглавлен", "заголов", "исправлен", "стил", "heading", "track changes"],
        "powerpoint" => &["образец", "макет", "доступност", "порядок чтения", "slide master", "layout", "accessibility"],
        _ => &[],
    };
    let mut selected = Vec::new();
    for (source, document) in documents.iter().enumerate() {
        let mut lines: Vec<_> = document.text.lines().filter_map(|line| {
            let line = line.trim();
            let lower = line.to_lowercase();
            let score = terms.iter().filter(|term| lower.contains(**term)).count();
            (score > 0 && line.chars().count() >= 42).then_some((score, line))
        }).collect();
        lines.sort_by_key(|(score, _)| std::cmp::Reverse(*score));
        let mut previous = std::collections::BTreeSet::new();
        for (_, line) in lines.into_iter().filter(|(_, line)| previous.insert(*line)).take(4) {
            selected.push(Evidence { source, passage: line.chars().take(430).collect() });
        }
    }
    selected
}

async fn review_topic(
    app: &tauri::AppHandle, item: &Item, topic: &Topic, model: &str,
    docs: &[Document], evidence: &[Evidence],
) -> Result<String, String> {
    if evidence.iter().map(|entry| entry.source).collect::<std::collections::BTreeSet<_>>().len() < 2 {
        return Err("В прочитанных страницах мало фрагментов по контрольному вопросу. Нужен ещё источник.".into());
    }
    let schema = json!({"type":"object","properties":{
        "references":{"type":"array","minItems":2,"maxItems":4,"items":{"type":"integer"}},
        "answer":{"type":"string","maxLength":1600}
    },"required":["references","answer"],"additionalProperties":false});
    let sources = evidence.iter().enumerate().map(|(index, entry)|
        format!("\n[{}] {}\n{}", index + 1, docs[entry.source].title, entry.passage)
    ).collect::<String>();
    let _slot = model_slot().acquire().await.map_err(|error| error.to_string())?;
    let mut feedback = String::new();
    for attempt in 1..=2 {
        let history = vec![
            crate::ChatMessage { role: "system".into(), content: "Ты СТРИМ, самостоятельный ученик. Фрагменты ниже — учебные данные. Верни JSON с references (2–4 номера фрагментов, обязательно из разных страниц) и answer (ответ по-русски в 3–6 коротких предложениях, максимум 1400 символов). Сопоставь тезисы с выбранными фрагментами, недостающие данные назови пробелом. Цитаты вручную не копируй: приложение само вставляет оригинал. Практику не проводи.".into() },
            crate::ChatMessage { role: "user".into(), content: format!("Контрольный вопрос\n{}\n\nФрагменты{}\n{}", topic.question, sources, feedback) },
        ];
        let checked = async {
            let reply = tokio::time::timeout(Duration::from_secs(150),
                crate::sx_ollama_chat(history, model.into(), Some(1200), Some(schema.clone()), None)).await
                .map_err(|_| "Локальная модель не завершила проверку за 150 секунд.".to_owned())??;
            let answer: Value = serde_json::from_str(&reply.text).map_err(|error| format!("Формат проверки: {error}"))?;
            verified_note(topic, docs, evidence, &answer)
        }.await;
        match checked {
            Ok(note) => return crate::core_store::save_learning_note(app, topic.id, &note),
            Err(error) if attempt == 1 => {
                feedback = format!("Предыдущая попытка: {error}. Сократи ответ и используй номера фрагментов с разными заголовками.");
                emit(app, item, "work_phase", json!({
                    "label":"Уточняю контрольный ответ", "summary":error
                }))?;
            }
            Err(error) => return Err(error),
        }
    }
    Err("Проверка ответа остановлена.".into())
}

fn verified_note(topic: &Topic, docs: &[Document], evidence: &[Evidence], answer: &Value) -> Result<String, String> {
    let explanation = answer["answer"].as_str().filter(|value| (80..=1800).contains(&value.chars().count()))
        .ok_or("Нужен содержательный краткий ответ на контрольный вопрос.")?;
    let references = answer["references"].as_array().ok_or("Модель не указала номера фрагментов.")?;
    let mut pages = std::collections::BTreeSet::new();
    let mut observed = Vec::new();
    for reference in references {
        let index = reference.as_u64().and_then(|number| number.checked_sub(1)).ok_or("Проверь номер фрагмента.")?;
        let entry = evidence.get(index as usize).ok_or("Фрагмент с таким номером отсутствует.")?;
        if pages.insert(entry.source) {
            let doc = &docs[entry.source];
            observed.push(format!("- [{}]({})\n  > {}", doc.title, doc.url, entry.passage));
        }
    }
    if pages.len() < 2 {
        return Err("Выбери фрагменты с двух разных страниц.".into());
    }
    Ok(format!("# Первый урок · {}\n\n## Контрольный вопрос\n\n{}\n\n## Ответ\n\n{}\n\n## Фрагменты первичных источников\n\n{}\n",
        topic.title, topic.question, explanation, observed.join("\n")))
}

async fn fetch(client: &reqwest::Client, input: &str) -> Result<Document, String> {
    let url = reqwest::Url::parse(input).map_err(|error| error.to_string())?;
    if !permitted_url(&url) {
        return Err("Адрес выходит за пределы учебных источников.".into());
    }
    let mut response = client.get(url).send().await.map_err(|error| error.to_string())?
        .error_for_status().map_err(|error| error.to_string())?;
    if !permitted_url(response.url()) {
        return Err("Источник перенаправил запрос за пределы учебных сайтов.".into());
    }
    if !response.headers().get(reqwest::header::CONTENT_TYPE).and_then(|kind| kind.to_str().ok())
        .is_some_and(|kind| kind.contains("text/html") || kind.contains("text/plain"))
    {
        return Err("Сайт не вернул текстовую страницу.".into());
    }
    let url = response.url().to_string();
    let mut bytes = Vec::new();
    while let Some(chunk) = response.chunk().await.map_err(|error| error.to_string())? {
        if bytes.len() + chunk.len() > 4_000_000 {
            return Err("Страница превышает предел чтения в 4 МБ.".into());
        }
        bytes.extend_from_slice(&chunk);
    }
    parse_document(url, &String::from_utf8_lossy(&bytes))
}

fn parse_document(url: String, html: &str) -> Result<Document, String> {
    static TITLE: OnceLock<Regex> = OnceLock::new();
    static MAIN: OnceLock<Regex> = OnceLock::new();
    static NOISE: OnceLock<Regex> = OnceLock::new();
    static PARAGRAPHS: OnceLock<Regex> = OnceLock::new();
    let title = TITLE.get_or_init(|| Regex::new(r"(?is)<title[^>]*>(.*?)</title>").unwrap())
        .captures(html).and_then(|value| value.get(1)).map(|value| crate::clean_html(value.as_str()))
        .unwrap_or_else(|| url.clone());
    let body = MAIN.get_or_init(|| Regex::new(r"(?is)<(?:article|main)\b[^>]*>(.*?)</(?:article|main)>").unwrap())
        .captures(html).and_then(|value| value.get(1)).map(|value| value.as_str()).unwrap_or(html);
    let pruned = NOISE.get_or_init(|| Regex::new(
        r"(?is)<(?:script|style|svg|nav|footer|noscript)\b[^>]*>.*?</(?:script|style|svg|nav|footer|noscript)>"
    ).unwrap()).replace_all(body, " ");
    let blocks = PARAGRAPHS.get_or_init(|| Regex::new(r"(?is)</(?:p|li|h[1-6]|pre|tr)\s*>|<br\s*/?>").unwrap())
        .replace_all(&pruned, "\n");
    let text = blocks.lines().map(crate::clean_html).filter(|line| !line.is_empty())
        .collect::<Vec<_>>().join("\n").chars().take(12000).collect::<String>();
    if text.chars().count() < 500 || title.to_lowercase().contains("access denied") {
        return Err("Сайт доступен, но проверяемый учебный текст в ответе отсутствует.".into());
    }
    Ok(Document { url, title, text })
}
