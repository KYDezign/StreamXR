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
    // Файловые шаги не требуют сессии редактора: P3/P4 проверяются только для редакторных задач.
    let steps_need_editor = task["steps"].as_array().cloned().unwrap_or_default().iter()
        .any(|s| s["editor"].as_str().is_some_and(|e| !e.is_empty()));
    if editor.is_empty() {
        if steps_need_editor {
            add("P3", "редактор не указан", "выбрать редактор по навыку", true);
        }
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


fn norm(p: &str) -> String {
    p.trim().replace('\\', "/").trim_end_matches('/').to_lowercase()
}

/// Конверт поручения: границы, в которых разрешено действовать.
pub fn envelope(task: &Value, env: &Value, ttl_ms: u64) -> Value {
    let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_millis() as u64).unwrap_or(0);
    let tools: Vec<String> = task["steps"].as_array().cloned().unwrap_or_default().iter()
        .filter_map(|s| s["tool"].as_str().map(|v| v.to_string())).collect();
    json!({
        "project": task["project"].as_str().unwrap_or(""),
        "inputs": task["inputs"].clone(),
        "actor": env["actor"].as_str().unwrap_or("app-agent"),
        "tools": tools,
        "revision": env["revision"].as_str().unwrap_or(""),
        "issuedAt": now,
        "expiresAt": now + ttl_ms,
    })
}

/// Проверка границы. Отсутствие конверта не меняет прежнего поведения.
pub fn envelope_allows(envlp: &Value, target: &str, now_ms: u64) -> Value {
    if envlp.is_null() { return json!({"allowed": true, "reason": "конверт не задан"}); }
    if now_ms > envlp["expiresAt"].as_u64().unwrap_or(0) {
        return json!({"allowed": false, "reason": "срок конверта истёк"});
    }
    let project = norm(envlp["project"].as_str().unwrap_or(""));
    if project.is_empty() { return json!({"allowed": false, "reason": "в конверте нет проекта"}); }
    let path = norm(target);
    let inside = path == project || path.starts_with(&(project.clone() + "/"));
    if !inside {
        return json!({"allowed": false, "reason": "цель вне проекта конверта",
                      "project": project, "target": path});
    }
    json!({"allowed": true, "reason": "цель внутри конверта"})
}

/// Попытка имеет собственный идентификатор: шаг может повторяться.
pub fn attempt_id(step: &str, n: u32) -> String { format!("{}#{}", step, n) }

pub fn receipt(step: &str, attempt: &str, observation: &Value) -> Value {
    json!({"step": step, "attempt": attempt, "observation": observation,
           "observed": observation.get("ok").and_then(|v| v.as_bool()).unwrap_or(false)})
}

/// Контраст: где успешный и проваленный путь разошлись.
pub fn contrast(success: &[Value], failure: &[Value]) -> Value {
    let tools = |rows: &[Value]| -> Vec<String> {
        rows.iter().filter_map(|r| r["tool"].as_str().map(|v| v.to_string())).collect()
    };
    let a = tools(success);
    let b = tools(failure);
    let mut at = usize::MAX;
    for i in 0..a.len().max(b.len()) {
        if a.get(i) != b.get(i) { at = i; break; }
    }
    if at == usize::MAX {
        return json!({"diverged": false, "reason": "пути совпадают по инструментам"});
    }
    let good = a.get(at).cloned().unwrap_or_default();
    let bad = b.get(at).cloned().unwrap_or_default();
    json!({"diverged": true, "step": at + 1,
           "success": good.clone(), "failure": bad.clone(),
           "negativeExample": {"avoid": bad, "prefer": good},
           "rule": "Различие шагов даёт отрицательный пример, а не только запись ошибки."})
}

/// Продвижение навыка: только после независимого повтора и отрицательного примера.
pub fn promote(candidate: &Value, holdout: &Value) -> Value {
    let mut missing: Vec<String> = Vec::new();
    if candidate["id"].as_str().unwrap_or("").is_empty() { missing.push("идентификатор".to_string()); }
    if candidate["revision"].as_u64().is_none() { missing.push("ревизия".to_string()); }
    if candidate["negativeExample"].is_null() { missing.push("отрицательный пример".to_string()); }
    if holdout["ok"].as_bool() != Some(true) { missing.push("независимый повтор".to_string()); }
    if holdout["task"].as_str() == candidate["task"].as_str() { missing.push("другое задание".to_string()); }
    if holdout["independent"].as_bool() != Some(true) { missing.push("независимые данные".to_string()); }
    json!({"promoted": missing.is_empty(), "missing": missing,
           "rule": "Навык сохраняется только после подтверждённого изменения на других данных."})
}

#[tauri::command]
pub async fn task_envelope(task: Value, env: Value, ttl_ms: Option<u64>) -> Result<Value, String> {
    Ok(envelope(&task, &env, ttl_ms.unwrap_or(900000)))
}

#[tauri::command]
pub async fn task_envelope_check(envelope: Value, target: String) -> Result<Value, String> {
    let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_millis() as u64).unwrap_or(0);
    Ok(envelope_allows(&envelope, &target, now))
}

#[tauri::command]
pub async fn task_contrast(success: Value, failure: Value) -> Result<Value, String> {
    let a = success.as_array().cloned().unwrap_or_default();
    let b = failure.as_array().cloned().unwrap_or_default();
    Ok(contrast(&a, &b))
}

#[tauri::command]
pub async fn task_promote(candidate: Value, holdout: Value) -> Result<Value, String> {
    Ok(promote(&candidate, &holdout))
}

/// Квитанция попытки: шаг может повторяться, итог привязан к конкретной попытке.
#[tauri::command]
pub async fn task_attempt(step: String, n: u32, observation: Value) -> Result<Value, String> {
    let id = attempt_id(&step, n);
    Ok(receipt(&step, &id, &observation))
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
    fn file_write_passes_preflight_when_fs_tools_are_declared() {
        let t = json!({"project": "D:/XR/NPZ", "input": "", "editor": "", "capability": "",
                       "steps": [{"tool": "fs_write"}], "criteria": {}});
        let mut e = env();
        e["declared"] = json!(["fs_read", "fs_write", "fs_edit", "fs_mkdir", "fs_delete"]);
        let p = preflight(&t, &e);
        assert_eq!(p["ready"], true, "запись файла с объявленными fs_tools обязана пройти: {}", p);
        let mut bare = env();
        bare["declared"] = json!(["blender_create", "blender_stats"]);
        let p6 = preflight(&t, &bare);
        assert_eq!(p6["ready"], false, "без объявления fs_tools аксиома P6 останавливает запись");
        assert!(p6["blockers"].as_array().unwrap().iter().any(|b| b["check"] == "P6"));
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

    #[test]
    fn envelope_keeps_work_inside_its_project() {
        let e = super::envelope(&task(), &json!({"actor": "app-agent", "revision": "r1"}), 60000);
        let now = e["issuedAt"].as_u64().unwrap();
        assert_eq!(super::envelope_allows(&e, "D:/XR/NPZ/scene.blend", now)["allowed"], true);
        assert_eq!(super::envelope_allows(&e, "D:/XR/OTHER/scene.blend", now)["allowed"], false);
        assert_eq!(super::envelope_allows(&e, "D:/XR/NPZevil/x.blend", now)["allowed"], false,
            "похожее имя не проходит за границу проекта");
    }

    #[test]
    fn expired_envelope_stops_the_work() {
        let e = super::envelope(&task(), &json!({}), 1000);
        let later = e["expiresAt"].as_u64().unwrap() + 1;
        assert_eq!(super::envelope_allows(&e, "D:/XR/NPZ/a.blend", later)["allowed"], false);
    }

    #[test]
    fn absent_envelope_keeps_previous_behaviour() {
        assert_eq!(super::envelope_allows(&Value::Null, "D:/any/path", 0)["allowed"], true);
    }

    #[test]
    fn attempts_are_distinct_and_receipt_binds_one() {
        let a1 = super::attempt_id("S1", 1);
        let a2 = super::attempt_id("S1", 2);
        assert_ne!(a1, a2);
        let r = super::receipt("S1", &a2, &json!({"ok": true}));
        assert_eq!(r["attempt"], a2);
        assert_eq!(r["observed"], true);
    }

    #[test]
    fn contrast_finds_the_diverging_step() {
        let ok = vec![json!({"tool": "fs_read"}), json!({"tool": "blender_create"}), json!({"tool": "blender_stats"})];
        let bad = vec![json!({"tool": "fs_read"}), json!({"tool": "blender_create"}), json!({"tool": "blender_render"})];
        let c = super::contrast(&ok, &bad);
        assert_eq!(c["diverged"], true);
        assert_eq!(c["step"], 3);
        assert_eq!(c["negativeExample"]["avoid"], "blender_render");
        assert_eq!(c["negativeExample"]["prefer"], "blender_stats");
    }

    #[test]
    fn identical_paths_give_no_invented_lesson() {
        let same = vec![json!({"tool": "fs_read"})];
        assert_eq!(super::contrast(&same, &same)["diverged"], false);
    }

    #[test]
    fn skill_needs_independent_holdout_and_negative_example() {
        let cand = json!({"id": "drawing", "revision": 2, "task": "T1",
                          "negativeExample": {"avoid": "render"}});
        let good = json!({"ok": true, "task": "T2", "independent": true});
        assert_eq!(super::promote(&cand, &good)["promoted"], true);
        let sameTask = json!({"ok": true, "task": "T1", "independent": true});
        assert_eq!(super::promote(&cand, &sameTask)["promoted"], false);
        let noNeg = json!({"id": "drawing", "revision": 2, "task": "T1"});
        assert_eq!(super::promote(&noNeg, &good)["promoted"], false);
    }
}