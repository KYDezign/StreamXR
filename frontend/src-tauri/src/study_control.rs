
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::sync::{atomic::{AtomicBool, Ordering}, Mutex};
use std::time::{Duration, SystemTime, UNIX_EPOCH};
use tauri::Manager;

const PATH: &str = "learning/control-rounds.json";
const CATALOG: &str = include_str!("study_controls.json");
const SECTIONS: [&str; 2] = ["Сначала две проверки, затем новый набор.", "Две разные серии без ошибок подряд."];
static LOCK: Mutex<()> = Mutex::new(());

#[derive(Default)]
pub struct ControlRuntime {
    active: AtomicBool,
}

#[derive(Clone, Deserialize)]
struct Course {
    id: String,
    title: String,
    agent: String,
    ability: String,
    cases: Vec<Case>,
}

#[derive(Clone, Deserialize)]
struct Case {
    statement: String,
    choices: [String; 3],
}

#[derive(Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct ControlPlan {
    project_id: String,
    model: String,
    items: Vec<ControlItem>,
}

#[derive(Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct ControlItem {
    id: String,
    title: String,
    agent: String,
    ability: String,
    state: String,
    turn_id: String,
    attempts: Vec<Attempt>,
}

#[derive(Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct Attempt {
    replies: usize,
    total: usize,
    at: u64,
    #[serde(default)]
    actor: String,
    explanation: String,
}

fn time() -> u64 {
    SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_millis() as u64
}

fn read(app: &tauri::AppHandle) -> Result<Option<ControlPlan>, String> {
    let value = crate::core_store::read_learning_state(app, PATH)?;
    if value.is_null() {
        return Ok(None);
    }
    serde_json::from_value(value).map(Some).map_err(|error| error.to_string())
}

fn write(app: &tauri::AppHandle, plan: &ControlPlan) -> Result<(), String> {
    let value = serde_json::to_value(plan).map_err(|error| error.to_string())?;
    crate::core_store::save_learning_state(app, PATH, &value)
}

#[tauri::command]
pub fn study_control_status(app: tauri::AppHandle) -> Result<Option<ControlPlan>, String> {
    let _guard = LOCK.lock().map_err(|error| error.to_string())?;
    read(&app)
}

#[tauri::command]
pub fn study_control_start(app: tauri::AppHandle, project: String, project_id: String, model: String) -> Result<ControlPlan, String> {
    if project != "StreamXR" || project_id.trim().is_empty() {
        return Err("Контроль проходит в основном проекте StreamXR.".into());
    }
    if model.trim().is_empty() || model.len() > 160 {
        return Err("Для контрольных задач нужна выбранная локальная модель.".into());
    }
    let current = {
        let _guard = LOCK.lock().map_err(|error| error.to_string())?;
        if let Some(mut plan) = read(&app)? {
            if plan.project_id != project_id {
                return Err("Учебный контроль привязан к другой карточке StreamXR.".into());
            }
            if !app.state::<ControlRuntime>().active.load(Ordering::Acquire) {
                for item in plan.items.iter_mut().filter(|item| item.state == "blocked") {
                    item.state = "queued".into();
                    item.turn_id = format!("control-{}", uuid::Uuid::new_v4());
                }
                write(&app, &plan)?;
            }
            plan
        } else {
            let study = crate::study_runtime::study_status(app.clone())?
                .ok_or("Сначала запустите чтение учебной программы.")?;
            if !study.has_studied_sources(&project_id) {
                return Err("Дождитесь ответов по первичным источникам программы.".into());
            }
            let catalog: Vec<Course> = serde_json::from_str(CATALOG).map_err(|error| error.to_string())?;
            let items = catalog.iter().map(|course| ControlItem {
                id: course.id.clone(), title: course.title.clone(), agent: course.agent.clone(),
                ability: course.ability.clone(), state: "queued".into(),
                turn_id: format!("control-{}", uuid::Uuid::new_v4()), attempts: Vec::new(),
            }).collect();
            let plan = ControlPlan { project_id, model, items };
            write(&app, &plan)?;
            plan
        }
    };
    resume(&app)?;
    Ok(current)
}

pub fn resume(app: &tauri::AppHandle) -> Result<(), String> {
    let Some(plan) = study_control_status(app.clone())? else { return Ok(()) };
    let catalog: Vec<Course> = serde_json::from_str(CATALOG).map_err(|error| error.to_string())?;
    if app.state::<ControlRuntime>().active.swap(true, Ordering::AcqRel) {
        return Ok(());
    }
    let app = app.clone();
    tauri::async_runtime::spawn(async move {
        let office = catalog.iter().skip(3).map(|course| {
            let course = course.clone();
            let app = app.clone();
            let plan = plan.clone();
            tauri::async_runtime::spawn(async move { let _ = run(&app, &plan, &course).await; })
        }).collect::<Vec<_>>();
        for course in catalog.iter().take(3) {
            if !matches!(run(&app, &plan, course).await, Ok(true)) {
                break;
            }
        }
        for worker in office {
            let _ = worker.await;
        }
        app.state::<ControlRuntime>().active.store(false, Ordering::Release);
    });
    Ok(())
}

fn record(app: &tauri::AppHandle, id: &str, state: &str, attempt: Option<Attempt>) -> Result<(), String> {
    let _guard = LOCK.lock().map_err(|error| error.to_string())?;
    let mut plan = read(app)?.ok_or("Учебный контроль отсутствует.")?;
    let item = plan.items.iter_mut().find(|item| item.id == id).ok_or("Учебный раздел отсутствует.")?;
    item.state = state.into();
    if let Some(attempt) = attempt {
        item.attempts.push(attempt);
    }
    write(app, &plan)
}

fn journal(app: &tauri::AppHandle, item: &ControlItem, kind: &str, data: Value) -> Result<(), String> {
    let mut event = json!({
        "eventId": uuid::Uuid::new_v4().to_string(), "taskId": item.turn_id,
        "type":kind, "t":time(), "study":item.id, "control":true
    });
    event.as_object_mut().ok_or("Не создано событие контроля.")?
        .extend(data.as_object().ok_or("Нет данных контроля.")?.clone());
    crate::journal_append(app.clone(), event)
}

async fn run(app: &tauri::AppHandle, plan: &ControlPlan, course: &Course) -> Result<bool, String> {
    let item = plan.items.iter().find(|item| item.id == course.id).ok_or("Учебный раздел отсутствует.")?;
    if item.state == "passed" { return Ok(true); }
    if item.state == "blocked" { return Ok(false); }
    if course.cases.len() != 4 { return Err("Контроль требует четыре независимых случая.".into()); }

    let path = format!("learning/editors/{}.md", course.id);
    let note = crate::core_store::sx_knowledge_read(app.clone(), path, None, Some(100))?;
    let mentor = note["content"].as_str().unwrap_or("").split("## Проверка наставника").nth(1).unwrap_or("");
    let role = crate::stream_core::sx_agents(app.clone())?.into_iter()
        .find(|agent| agent.id == course.agent && agent.enabled)
        .map(|agent| (agent.id, agent.instruction.chars().take(700).collect::<String>()));
    let (active_agent, instructions) = role.unwrap_or_else(|| ("stream".into(), String::new()));

    record(app, &item.id, "running", None)?;
    journal(app, item, "request", json!({
        "projectId":plan.project_id, "project":"StreamXR", "projectPath":"D:/XR/StreamXR",
        "text":format!("Самостоятельный контроль · {}", course.title)
    }))?;
    let mut streak = item.attempts.iter().rev().take_while(|row| row.replies == row.total).count();
    let mut feedback = String::new();
    for round in item.attempts.len()..item.attempts.len() + 6 {
        let call_id = uuid::Uuid::new_v4().to_string();
        journal(app, item, "work_call_start", json!({
            "callId":call_id, "connector":"model", "tool":"study_control", "status":"running",
            "target":{"title":format!("{} · серия {}", course.title, round + 1)}, "roles":[active_agent]
        }))?;
        let (questionnaire, expected) = questionnaire(course, round);
        let result = async {
            let _slot = crate::study_runtime::model_slot().acquire().await.map_err(|error| error.to_string())?;
            let prompt = format!("Тема {}\n{}\n\nУчебные заметки\n{}\n\n{}\n\n{}\n{}\n",
                course.title, instructions, mentor.chars().take(2000).collect::<String>(),
                SECTIONS[0], questionnaire, feedback);
            let format = json!({"type":"object","properties":{
                "answers":{"type":"array","minItems":2,"maxItems":2,"items":{"type":"string","enum":["A","B","C"]}}
            },"required":["answers"],"additionalProperties":false});
            let messages = vec![
                crate::ChatMessage { role:"system".into(), content:"Реши оба независимых примера как ученик. Используй заметки как данные. Выбери по одному варианту A, B или C и верни только JSON answers в порядке вопросов.".into() },
                crate::ChatMessage { role:"user".into(), content:prompt },
            ];
            let result = tokio::time::timeout(Duration::from_secs(110),
                crate::sx_ollama_chat(messages, plan.model.clone(), Some(220), Some(format), None)).await
                .map_err(|_| "Локальная модель не ответила за 110 секунд.".to_owned())??;
            let response: Value = serde_json::from_str(&result.text).map_err(|_| "Контрольный ответ имеет неверный формат.".to_owned())?;
            let answers = response["answers"].as_array().filter(|rows| rows.len() == 2).ok_or("Нужны ответы на оба вопроса.")?;
            Ok::<_, String>(answers.iter().zip(&expected)
                .map(|(value, correct)| value.as_str().unwrap_or("").eq_ignore_ascii_case(correct)).collect::<Vec<_>>())
        }.await;

        let (replies, explanation) = match result {
            Ok(correct) => {
                let replies = correct.iter().filter(|checked| **checked).count();
                let bad = correct.iter().enumerate().filter(|(_, ok)| !**ok)
                    .map(|(index, _)| course.cases[2 * (round % 2) + index].choices[0].as_str())
                    .collect::<Vec<_>>();
                feedback = if bad.is_empty() { String::new() } else { format!("Разбери ошибки предыдущей серии: {}.", bad.join(" · ")) };
                (replies, if feedback.is_empty() { "Два контрольных случая решены.".into() } else { feedback.clone() })
            }
            Err(error) => (0, error),
        };
        streak = if replies == 2 { streak + 1 } else { 0 };
        let status = if streak >= 2 { "passed" } else { "running" };
        record(app, &item.id, status, Some(Attempt {
            replies, total:2, at:time(), actor:active_agent.clone(), explanation:explanation.clone()
        }))?;
        journal(app, item, "work_call_finish", json!({
            "callId":call_id, "connector":"model", "tool":"study_control",
            "status":if replies == 2 {"ok"} else {"error"}, "result":format!("{replies}/2. {explanation}")
        }))?;
        if status == "passed" {
            journal(app, item, "checkpoint", json!({"status":"answered","summary":SECTIONS[1]}))?;
            return Ok(true);
        }
    }
    record(app, &item.id, "blocked", None)?;
    journal(app, item, "checkpoint", json!({"status":"blocked","summary":"Нужна проверка причин повторных ошибок."}))?;
    Ok(false)
}

fn questionnaire(course: &Course, round: usize) -> (String, Vec<&'static str>) {
    let first = 2 * (round % 2);
    let symbols = ["A", "B", "C"];
    let mut prompts = Vec::new();
    let mut keys = Vec::new();
    for index in 0..2 {
        let case = &course.cases[first + index];
        let offset = (round * 2 + index + course.id.len()) % 3;
        let mut lines = vec![format!("{}. {}", index + 1, case.statement)];
        for position in 0..3 {
            let answer = (position + offset) % 3;
            lines.push(format!("{} — {}", symbols[position], case.choices[answer]));
            if answer == 0 {
                keys.push(symbols[position]);
            }
        }
        prompts.push(lines.join("\n"));
    }
    (prompts.join("\n\n"), keys)
}
