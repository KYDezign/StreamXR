// core_self.rs — СТРИМ описывает себя замером, а не предметными знаниями о Figma.
use serde_json::{json, Value};
use std::path::PathBuf;
use std::time::Duration;
use tauri::{AppHandle, Manager};

fn profile(app: &AppHandle) -> Result<PathBuf, String> {
    match crate::data_dir_override() {
        Some(dir) => Ok(dir),
        None => app.path().app_data_dir().map_err(|e| e.to_string()),
    }
}

fn port_open(port: u16) -> bool {
    let addr = std::net::SocketAddr::from(([127, 0, 0, 1], port));
    std::net::TcpStream::connect_timeout(&addr, Duration::from_millis(400)).is_ok()
}

fn figma_processes() -> usize {
    let mut cmd = std::process::Command::new("tasklist");
    cmd.args(["/FI", "IMAGENAME eq Figma.exe", "/FO", "CSV", "/NH"]);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    match cmd.output() {
        Ok(o) => String::from_utf8_lossy(&o.stdout).matches("Figma.exe").count(),
        Err(_) => 0,
    }
}

pub fn inventory() -> Vec<Value> {
    crate::core_inventory::MODULES.iter()
        .map(|(name, lines)| json!({"module": name, "lines": lines}))
        .collect()
}

pub fn total_lines() -> usize {
    crate::core_inventory::MODULES.iter().map(|(_, l)| l).sum()
}

pub fn measure(app: &AppHandle) -> Result<Value, String> {
    let base = profile(app)?;
    let db = base.join("stream-core/learning/figma-community/catalog.sqlite3");
    let counts = if db.is_file() {
        crate::core_db::report(&db).ok()
            .and_then(|v| v.get("counts").cloned())
            .unwrap_or_else(|| json!({}))
    } else { json!({}) };
    let arch = std::fs::read_to_string(base.join("stream-core/core/architecture.json"))
        .ok().and_then(|t| serde_json::from_str::<Value>(&t).ok())
        .unwrap_or_else(|| json!({"note": "модель архитектуры не найдена в профиле"}));
    let modules = inventory();
    Ok(json!({
        "product": "СТРИМ",
        "version": env!("CARGO_PKG_VERSION"),
        "shell": "Tauri v2: ядро на Rust, интерфейс на React, один исполняемый файл",
        "language": "Rust (ядро), TypeScript/React (интерфейс)",
        "moduleCount": modules.len(),
        "totalLines": total_lines(),
        "modules": modules,
        "transports": {
            "mcp": {"port": 8766, "listening": port_open(8766), "role": "хост инструментов для агентов"},
            "relay": {"port": 8765, "listening": port_open(8765), "role": "очередь команд плагина Figma"}
        },
        "editors": {"figma": {"processes": figma_processes(), "role": "инструмент интеграции, не состав системы"}},
        "storage": {"engine": "SQLite через rusqlite", "path": "stream-core/learning/figma-community/catalog.sqlite3", "counts": counts},
        "architecture": arch,
        "selfNotSubject": {
            "self": "модули Rust, транспорты, каталог, шлюз прав, оценщик урока",
            "subject": "knowledge/figma_ref — предметные знания о дизайне, к составу системы отношения не имеют"
        }
    }))
}

#[tauri::command]
pub(crate) fn core_self(app: AppHandle) -> Result<Value, String> {
    measure(&app)
}

#[cfg(test)]
mod self_tests {
    use super::{inventory, total_lines};

    #[test]
    fn inventory_is_measured_not_empty() {
        let inv = inventory();
        assert!(inv.len() >= 10, "модулей слишком мало: {}", inv.len());
        assert!(total_lines() > 1000);
    }

    #[test]
    fn inventory_contains_core_modules() {
        let names: Vec<String> = inventory().iter()
            .filter_map(|v| v.get("module").and_then(|m| m.as_str()).map(|s| s.to_string()))
            .collect();
        for expected in ["core_db", "core_gate", "lesson_score", "figma_bridge", "figma_course"] {
            assert!(names.iter().any(|n| n == expected), "нет модуля {}", expected);
        }
    }

    #[test]
    fn every_module_has_positive_size() {
        for m in inventory() {
            assert!(m.get("lines").and_then(|l| l.as_u64()).unwrap_or(0) > 0);
        }
    }
}
fn abilities_section(a: Option<&Value>) -> String {
    let Some(a) = a else { return String::new() };
    let domains = a.get("domains").and_then(|d| d.as_object());
    let Some(list) = a.get("abilities").and_then(|x| x.as_array()) else { return String::new() };
    let mut by: std::collections::BTreeMap<String, Vec<String>> = std::collections::BTreeMap::new();
    for ab in list {
        let id = ab.get("id").and_then(|x| x.as_str()).unwrap_or("");
        let title = ab.get("title").and_then(|x| x.as_str()).unwrap_or("");
        let scope = ab.get("scope").and_then(|x| x.as_str()).unwrap_or("active");
        if scope != "active" || title.is_empty() { continue; }
        let letter: String = id.chars().take_while(|c| c.is_alphabetic()).collect();
        let name = domains.and_then(|d| d.get(&letter)).and_then(|x| x.as_str()).unwrap_or(letter.as_str()).to_string();
        by.entry(name).or_default().push(title.to_string());
    }
    if by.is_empty() { return String::new(); }
    let mut s = String::from("\n## Что умею по арсеналу\n");
    for (name, items) in by { s.push_str(&format!("• **{}**: {}.\n", name, items.join(", "))); }
    s
}

pub fn render_report(v: &Value, arsenal: Option<&Value>) -> String {
    let s_of = |k: &str| v.get(k).and_then(|x| x.as_str()).unwrap_or("").to_string();
    let n_of = |k: &str| v.get(k).and_then(|x| x.as_u64()).unwrap_or(0);
    let mods: Vec<(String, u64)> = v.get("modules").and_then(|x| x.as_array()).map(|a| {
        a.iter().filter_map(|m| Some((m.get("module").and_then(|x| x.as_str())?.to_string(),
                                     m.get("lines").and_then(|x| x.as_u64()).unwrap_or(0)))).collect()
    }).unwrap_or_default();
    let has = |n: &str| mods.iter().any(|(m, _)| m == n);
    let port = |k: &str| v.get("transports").and_then(|t| t.get(k)).and_then(|x| x.get("listening")).and_then(|x| x.as_bool()).unwrap_or(false);
    let mut top = mods.clone();
    top.sort_by(|a, b| b.1.cmp(&a.1));
    let biggest: Vec<String> = top.iter().take(5).map(|(n, l)| format!("{} — {}", n, l)).collect();
    let counts = v.get("storage").and_then(|x| x.get("counts")).or_else(|| v.get("catalogCounts")).map(|x| x.to_string()).unwrap_or_else(|| String::from("{}"));

    let mut s = String::new();
    s.push_str(&format!("Я — {}, версия {}. Оболочка: Tauri v2 — ядро на Rust, интерфейс на React, один исполняемый файл. Внешний интерпретатор в пути данных не участвует.\n\n", s_of("product"), s_of("version")));
    s.push_str(&format!("## Состав ядра\n{} модулей Rust, {} строк. Крупнейшие: {}.\n\nПо ролям:\n", n_of("moduleCount"), n_of("totalLines"), biggest.join("; ")));
    if has("core_db") { s.push_str("• **Данные** — core_db.rs читает и пишет каталог обучения через rusqlite напрямую, SQLite вкомпилирован в исполняемый файл.\n"); }
    if has("core_gate") { s.push_str("• **Права** — core_gate.rs выдаёт доступ акторам по deny-by-default и журналирует каждое решение. Никто не расширяет себе права сам.\n"); }
    if has("lesson_score") { s.push_str("• **Оценка** — lesson_score.rs сравнивает фактические измерения с заданием. Языковая модель в оценке не участвует, приёмка только при 100 процентах.\n"); }
    if has("learning_nav") { s.push_str("• **Навигация** — learning_nav.rs ведёт ссылку через плагин в Figma Desktop, затем deep-link, браузер только с согласия оператора.\n"); }
    if has("learning_view") { s.push_str("• **Представление** — learning_view.rs классифицирует источники по редакторам, отбирает и группирует. Фронт только отображает.\n"); }
    if has("course_research") { s.push_str("• **Исследование** — course_research.rs читает источники на reqwest и выделяет темы из заголовков, без Python и PowerShell.\n"); }
    if has("study_intake") { s.push_str("• **Задания** — study_intake.rs разбирает материал на темы, сравнивает с освоенными навыками, составляет бэклог уроков.\n"); }
    if has("core_self") { s.push_str("• **Самоописание** — core_self.rs меряет состав при вызове, поэтому эти цифры не могут устареть.\n"); }
    s.push_str(&format!("\n## Транспорты\n• MCP-хост 127.0.0.1:8766 — {}.\n• Relay 127.0.0.1:8765 (очередь команд плагина Figma) — {}.\n",
        if port("mcp") { "слушает" } else { "не слушает" }, if port("relay") { "слушает" } else { "не слушает" }));
    s.push_str(&format!("\n## Хранилище\nSQLite через rusqlite, каталог обучения в профиле. Счётчики: {}.\n", counts));
    s.push_str(&abilities_section(arsenal));
    s.push_str("\n## Приёмка\nНаставник на внешнем Codex CLI удалён: урок принимает само ядро при полном совпадении критериев.\n");
    s.push_str("\n##Editors\nFigma, Blender, Unreal — это инструменты, с которыми я работаю через адаптеры, а не моя архитектура. Figma подключена плагином StreamXR Bridge.\n");
    s.push_str("\n## Ограничения честно\nРаспознавание приёмов пока на 4 шаблонах; механических экзаменов 4, остальные приёмы ждут вердикта человека; воркеры курса ещё на Python и ходят в Figma через MCP-круг — это нарушение смежности уровней, переносится в Rust.\n");
    s
}

#[tauri::command]
pub(crate) fn core_self_report(app: AppHandle, arsenal: Option<Value>) -> Result<String, String> {
    let v = measure(&app)?;
    Ok(render_report(&v, arsenal.as_ref()))
}

#[cfg(test)]
mod report_tests {
    use super::render_report;
    use serde_json::json;

    fn sample() -> serde_json::Value {
        json!({
            "product":"СТРИМ","version":"0.25.3","moduleCount":32,"totalLines":12424,
            "modules":[{"module":"core_db","lines":300},{"module":"core_gate","lines":333},
                       {"module":"lesson_score","lines":250},{"module":"learning_view","lines":120},
                       {"module":"course_research","lines":180},{"module":"core_self","lines":140},
                       {"module":"lib","lines":2135}],
            "transports":{"mcp":{"listening":true},"relay":{"listening":false}},
            "catalogCounts":{"sources":243,"notes":32}
        })
    }

    #[test]
    fn report_has_measured_numbers_and_roles() {
        let r = render_report(&sample(), None);
        assert!(r.contains("32 модулей"));
        assert!(r.contains("12424 строк"));
        assert!(r.contains("rusqlite"));
        assert!(r.contains("deny-by-default"));
    }

    #[test]
    fn report_states_live_ports() {
        let r = render_report(&sample(), None);
        assert!(r.contains("8766 — слушает"));
        assert!(r.contains("8765"));
        assert!(r.contains("не слушает"));
    }

    #[test]
    fn abilities_grouped_by_domain() {
        let a = json!({"domains":{"B":"Figma и инженерия"},
            "abilities":[{"id":"B1","title":"Компоненты Figma","scope":"active"},
                         {"id":"B2","title":"Токены","scope":"active"},
                         {"id":"N1","title":"Добыча","scope":"deferred"}]});
        let r = render_report(&sample(), Some(&a));
        assert!(r.contains("Figma и инженерия"));
        assert!(r.contains("Компоненты Figma, Токены"));
        assert!(!r.contains("Добыча"));
    }

    #[test]
    fn editors_are_not_architecture() {
        let r = render_report(&sample(), None);
        assert!(r.contains("а не моя архитектура"));
    }
}
pub fn facts(v: &Value) -> String {
    let n = |k: &str| v.get(k).and_then(|x| x.as_u64()).unwrap_or(0);
    let s = |k: &str| v.get(k).and_then(|x| x.as_str()).unwrap_or("").to_string();
    let mut mods: Vec<(String, u64)> = v.get("modules").and_then(|x| x.as_array()).map(|a| {
        a.iter().filter_map(|m| Some((m.get("module").and_then(|x| x.as_str())?.to_string(),
                                     m.get("lines").and_then(|x| x.as_u64()).unwrap_or(0)))).collect()
    }).unwrap_or_default();
    mods.sort_by(|a, b| b.1.cmp(&a.1));
    let top: Vec<String> = mods.iter().take(8).map(|(m, l)| format!("{}={}", m, l)).collect();
    let port = |k: &str| v.get("transports").and_then(|t| t.get(k)).and_then(|x| x.get("listening")).and_then(|x| x.as_bool()).unwrap_or(false);
    let counts = v.get("storage").and_then(|x| x.get("counts")).or_else(|| v.get("catalogCounts")).map(|x| x.to_string()).unwrap_or_else(|| String::from("{}"));
    let viol = v.get("architecture").and_then(|a| a.get("openViolations")).and_then(|x| x.as_array()).map(|a| a.len()).unwrap_or(0);
    let engine = v.get("storage").and_then(|x| x.get("engine")).and_then(|x| x.as_str()).unwrap_or("неизвестно");
    format!(
        "ЗАМЕР ЯДРА (факты, не готовый ответ). продукт={} версия={} оболочка={}. модулейRust={} строк={}. крупные: {}. MCP8766={} relay8765={}. хранилище={}. каталог={} процессовFigma={} открытыхНарушений={} примечание=Figma/Blender/Unreal это адаптеры инструментов, не состав ядра; наставникCodex удалён, приёмка детерминированная.",
        s("product"), s("version"), s("shell"), n("moduleCount"), n("totalLines"),
        top.join(" "),
        if port("mcp") { "слушает" } else { "не_слушает" },
        if port("relay") { "слушает" } else { "не_слушает" },
        engine, counts, n("figmaProcesses"), viol
    )
}

#[tauri::command]
pub(crate) fn core_self_facts(app: AppHandle) -> Result<String, String> {
    let v = measure(&app)?;
    Ok(facts_full(&v))
}

#[cfg(test)]
mod facts_tests {
    use super::facts;
    use serde_json::json;

    fn sample() -> serde_json::Value {
        json!({
            "product":"СТРИМ","version":"0.25.3","shell":"Tauri v2",
            "moduleCount":32,"totalLines":12424,"figmaProcesses":14,
            "modules":[{"module":"lib","lines":2135},{"module":"core_store","lines":1658},
                       {"module":"figma_course","lines":905},{"module":"core_db","lines":300}],
            "transports":{"mcp":{"listening":true},"relay":{"listening":false}},
            "storage":{"engine":"SQLite через rusqlite"},
            "catalogCounts":{"sources":243,"notes":32},
            "architecture":{"openViolations":[1,2,3],"rustModules":[]}
        })
    }

    #[test]
    fn facts_carry_all_measured_numbers() {
        let f = facts(&sample());
        assert!(f.contains("модулейRust=32"));
        assert!(f.contains("строк=12424"));
        assert!(f.contains("MCP8766=слушает"));
        assert!(f.contains("relay8765=не_слушает"));
        assert!(f.contains("rusqlite"));
        assert!(f.contains("243"));
        assert!(f.contains("открытыхНарушений=3"));
    }

    #[test]
    fn facts_fit_the_injection_window() {
        let f = facts(&sample());
        assert!(f.chars().count() < 1200, "факты слишком длинные: {}", f.chars().count());
    }

    #[test]
    fn facts_are_not_a_ready_answer() {
        let f = facts(&sample());
        assert!(f.contains("не готовый ответ"));
        assert!(!f.contains("Я — ИИ-помощник"));
    }
}
pub fn facts_full(v: &Value) -> String {
    let mut s = facts(v);
    let mods: Vec<String> = v.get("modules").and_then(|x| x.as_array()).map(|a| {
        a.iter().filter_map(|m| m.get("module").and_then(|x| x.as_str()).map(|t| t.to_string())).collect()
    }).unwrap_or_default();
    let has = |n: &str| mods.iter().any(|m| m == n);
    let mut roles: Vec<&str> = Vec::new();
    if has("core_db") { roles.push("core_db=каталог обучения через rusqlite без интерпретатора"); }
    if has("core_gate") { roles.push("core_gate=шлюз прав deny-by-default с журналом решений"); }
    if has("lesson_score") { roles.push("lesson_score=детерминированная оценка урока, приёмка при 100 процентах"); }
    if has("learning_nav") { roles.push("learning_nav=ссылка через плагин в Desktop, браузер по согласию"); }
    if has("learning_view") { roles.push("learning_view=классификация и отбор источников, фронт только рисует"); }
    if has("course_research") { roles.push("course_research=чтение источников на reqwest, темы из заголовков"); }
    if has("study_intake") { roles.push("study_intake=разбор материала, сравнение с освоенным, бэклог"); }
    if has("mcp") { roles.push("mcp=хост инструментов для агентов"); }
    if has("figma_bridge") { roles.push("figma_bridge=relay и очередь команд плагина"); }
    if has("work_observer") { roles.push("work_observer=наблюдение за ходом работы"); }
    if has("core_self") { roles.push("core_self=самоописание замером при вызове"); }
    if !roles.is_empty() {
        s.push_str(" ролиМодулей: ");
        s.push_str(&roles.join("; "));
        s.push('.');
    }
    s
}

#[cfg(test)]
mod facts_full_tests {
    use super::facts_full;
    use serde_json::json;

    fn sample() -> serde_json::Value {
        json!({
            "product":"СТРИМ","version":"0.25.4","shell":"Tauri v2",
            "moduleCount":32,"totalLines":12609,"figmaProcesses":0,
            "modules":[{"module":"core_db","lines":300},{"module":"core_gate","lines":333},
                       {"module":"lesson_score","lines":250},{"module":"lib","lines":2142}],
            "transports":{"mcp":{"listening":true},"relay":{"listening":true}},
            "storage":{"engine":"SQLite через rusqlite","counts":{"sources":243,"notes":32,"practice_attempts":8}},
            "architecture":{"openViolations":[1,2,3]}
        })
    }

    #[test]
    fn counts_come_from_storage_and_are_not_empty() {
        let f = facts_full(&sample());
        assert!(f.contains("243"), "нет счётчика: {}", f);
        assert!(!f.contains("каталог={}"), "пустой счётчик: {}", f);
    }

    #[test]
    fn counts_appear_exactly_once() {
        let f = facts_full(&sample());
        assert_eq!(f.matches("каталог=").count(), 1, "дубль: {}", f);
    }

    #[test]
    fn roles_are_present() {
        let f = facts_full(&sample());
        assert!(f.contains("core_gate=шлюз прав"));
        assert!(f.contains("lesson_score=детерминированная оценка"));
    }

    #[test]
    fn still_facts_not_ready_answer() {
        let f = facts_full(&sample());
        assert!(f.contains("не готовый ответ"));
        assert!(!f.contains("Я — ИИ-помощник"));
    }
}