//! Исполнитель задач: предполётная проверка, самоустранение блокеров, проверка критерием.
//! Принцип: отказ проверки останавливает, а не подменяет путь. Задача не считается
//! выполненной без наблюдаемого доказательства.
use serde_json::{json, Value};

/// Семь проверок до первого действия. Каждая знает, чем себя починить.
pub fn preflight(task: &Value, env: &Value) -> Value {
    let mut blockers: Vec<Value> = Vec::new();
    let mut add = |id: &str, what: &str, repair: &str, auto: bool| {
        blockers.push(json!({"check": id, "missing": what, "repair": repair, "automatic": auto}));
    };

    if env["appReady"].as_bool() != Some(true) {
        add("P0", "приложение не готово", "дождаться готовности ядра и повторить проверку", true);
    }
    let project = task["project"].as_str().unwrap_or("");
    if project.is_empty() {
        add("P1", "проект не указан", "уточнить проект у оператора", false);
    } else if !env["projects"].as_array().cloned().unwrap_or_default().iter().any(|p| p.as_str() == Some(project)) {
        add("P1", "проект не найден на диске", "создать проект в разрешённой папке", true);
    }
    let input = task["input"].as_str().unwrap_or("");
    if !input.is_empty() && !env["inputs"].as_array().cloned().unwrap_or_default().iter().any(|p| p.as_str() == Some(input)) {
        add("P2", "исходный файл недоступен", "запросить файл у оператора", false);
    }
    let editor = task["editor"].as_str().unwrap_or("");
    if editor.is_empty() {
        add("P3", "редактор не указан", "выбрать редактор по навыку", true);
    } else if !env["editors"].as_array().cloned().unwrap_or_default().iter().any(|e| e["id"].as_str() == Some(editor)) {
        add("P3", "редактор не обнаружен", "обновить обнаружение редакторов", true);
    } else {
        let alive = env["sessions"].as_array().cloned().unwrap_or_default().iter()
            .any(|s| s["editor"].as_str() == Some(editor) && s["alive"].as_bool() == Some(true));
        if !alive {
            add("P4", "нет живой сессии редактора", "подключить редактор с мостом", true);
        }
    }
    let capability = task["capability"].as_str().unwrap_or("");
    if !capability.is_empty() {
        let granted = env["grants"].as_array().cloned().unwrap_or_default().iter()
            .any(|g| g.as_str() == Some(capability) || g.as_str() == Some("*"));
        if !granted {
            add("P5", "право не выдано актору", "создать заявку владельцу правил", false);
        }
    }
    let declared: Vec<String> = env["declared"].as_array().cloned().unwrap_or_default()
        .iter().filter_map(|v| v.as_str().map(|s| s.to_string())).collect();
    for step in task["steps"].as_array().cloned().unwrap_or_default() {
        let tool = step["tool"].as_str().unwrap_or("");
        if tool.is_empty() {
            add("P6", "шаг без инструмента", "пересобрать план по навыку", true);
        } else if !declared.iter().any(|d| d == tool) {
            add("P6", "инструмент не объявлен", "обновить каталог инструментов", true);
        }
    }
    json!({"ready": blockers.is_empty(), "blockers": blockers,
           "automatic": blockers.iter().all(|b| b["automatic"].as_bool() == Some(true))})
}

/// План самоустройства: только автоматические действия, права не выдаются себе.
pub fn repair_plan(preflight: &Value) -> Value {
    let blockers = preflight["blockers"].as_array().cloned().unwrap_or_default();
    let steps: Vec<Value> = blockers.iter().filter(|b| b["automatic"].as_bool() == Some(true))
        .map(|b| json!({"check": b["check"], "action": b["repair"]})).collect();
    let manual: Vec<Value> = blockers.iter().filter(|b| b["automatic"].as_bool() != Some(true))
        .map(|b| json!({"check": b["check"], "ask": b["repair"]})).collect();
    json!({"steps": steps, "manual": manual, "canProceed": !steps.is_empty() && manual.is_empty()})
}

/// Вердикт только по наблюдению. Отсутствие показания — не успех.
pub fn verdict(task: &Value, observation: &Value) -> Value {
    let expected = task["criteria"].as_object().cloned().unwrap_or_default();
    if expected.is_empty() {
        return json!({"done": false, "reason": "критерий не задан", "observed": false});
    }
    if observation.is_null() || observation.get("ok").and_then(|v| v.as_bool()) != Some(true) {
        return json!({"done": false, "reason": "наблюдение отсутствует или неуспешно", "observed": false});
    }
    let measured = observation["measured"].as_object().cloned().unwrap_or_default();
    let mut mismatch: Vec<Value> = Vec::new();
    for (key, want) in &expected {
        match measured.get(key) {
            Some(got) if got == want => {},
            Some(got) => mismatch.push(json!({"key": key, "expected": want, "actual": got})),
            None => mismatch.push(json!({"key": key, "expected": want, "actual": Value::Null})),
        }
    }
    json!({"done": mismatch.is_empty(), "observed": true, "mismatch": mismatch,
           "reason": if mismatch.is_empty() { "критерий подтверждён наблюдением" } else { "измерение расходится с критерием" }})
}

#[tauri::command]
pub async fn task_preflight(task: Value, env: Value) -> Result<Value, String> {
    Ok(preflight(&task, &env))
}

#[tauri::command]
pub async fn task_repair_plan(preflight: Value) -> Result<Value, String> {
    Ok(repair_plan(&preflight))
}

#[tauri::command]
pub async fn task_verdict(task: Value, observation: Value) -> Result<Value, String> {
    Ok(verdict(&task, &observation))
}

#[cfg(test)]
mod runner_tests {
    use super::{preflight, repair_plan, verdict};
    use serde_json::{json, Value};

    fn env() -> Value {
        json!({"appReady": true, "projects": ["D:/XR/NPZ"], "inputs": ["D:/XR/drawing.png"],
               "editors": [{"id": "blender"}], "sessions": [{"editor": "blender", "alive": true}],
               "grants": ["blender.write"], "declared": ["blender_create", "blender_stats"]})
    }
    fn task() -> Value {
        json!({"project": "D:/XR/NPZ", "input": "D:/XR/drawing.png", "editor": "blender",
               "capability": "blender.write",
               "steps": [{"tool": "blender_create"}, {"tool": "blender_stats"}],
               "criteria": {"width": 80, "depth": 40, "height": 20}})
    }

    #[test]
    fn clean_task_passes_preflight() {
        let p = preflight(&task(), &env());
        assert_eq!(p["ready"], true, "чистая задача обязана пройти: {}", p);
    }

    #[test]
    fn app_not_ready_stops_everything() {
        let mut e = env();
        e["appReady"] = json!(false);
        let p = preflight(&task(), &e);
        assert_eq!(p["ready"], false);
        assert!(p["blockers"].as_array().unwrap().iter().any(|b| b["check"] == "P0"));
    }

    #[test]
    fn missing_session_asks_to_connect_not_to_skip() {
        let mut e = env();
        e["sessions"] = json!([{"editor": "blender", "alive": false}]);
        let p = preflight(&task(), &e);
        let b = p["blockers"].as_array().unwrap().iter().find(|b| b["check"] == "P4").unwrap();
        assert_eq!(b["automatic"], true);
        assert!(b["repair"].as_str().unwrap().contains("подключить"));
    }

    #[test]
    fn missing_right_is_a_request_never_self_grant() {
        let mut e = env();
        e["grants"] = json!(["blender.read"]);
        let p = preflight(&task(), &e);
        let b = p["blockers"].as_array().unwrap().iter().find(|b| b["check"] == "P5").unwrap();
        assert_eq!(b["automatic"], false, "право не выдаётся себе");
        let plan = repair_plan(&p);
        assert_eq!(plan["canProceed"], false);
        assert!(plan["manual"].as_array().unwrap().len() >= 1);
    }

    #[test]
    fn undeclared_tool_blocks_before_first_write() {
        let mut t = task();
        t["steps"] = json!([{"tool": "blender_create"}, {"tool": "make_coffee"}]);
        let p = preflight(&t, &env());
        assert_eq!(p["ready"], false);
        assert!(p["blockers"].as_array().unwrap().iter().any(|b| b["check"] == "P6"));
    }

    #[test]
    fn absent_input_is_asked_not_invented() {
        let mut e = env();
        e["inputs"] = json!([]);
        let p = preflight(&task(), &e);
        let b = p["blockers"].as_array().unwrap().iter().find(|b| b["check"] == "P2").unwrap();
        assert_eq!(b["automatic"], false);
    }

    #[test]
    fn done_requires_matching_measurement() {
        let good = json!({"ok": true, "measured": {"width": 80, "depth": 40, "height": 20}});
        assert_eq!(verdict(&task(), &good)["done"], true);
        let bad = json!({"ok": true, "measured": {"width": 81, "depth": 40, "height": 20}});
        let v = verdict(&task(), &bad);
        assert_eq!(v["done"], false);
        assert_eq!(v["mismatch"][0]["key"], "width");
    }

    #[test]
    fn no_observation_is_not_success() {
        assert_eq!(verdict(&task(), &Value::Null)["done"], false);
        assert_eq!(verdict(&task(), &json!({"ok": false}))["done"], false);
        assert_eq!(verdict(&task(), &json!({"ok": true}))["done"], false);
    }

    #[test]
    fn task_without_criteria_cannot_be_done() {
        let mut t = task();
        t["criteria"] = json!({});
        assert_eq!(verdict(&t, &json!({"ok": true, "measured": {}}))["done"], false);
    }

    #[test]
    fn automatic_blockers_produce_a_repair_plan() {
        let mut e = env();
        e["sessions"] = json!([]);
        e["editors"] = json!([]);
        let p = preflight(&task(), &e);
        let plan = repair_plan(&p);
        assert!(plan["steps"].as_array().unwrap().len() >= 1);
        assert_eq!(plan["canProceed"], true);
    }
}