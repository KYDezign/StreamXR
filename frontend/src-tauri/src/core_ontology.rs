//! Онтология СТРИМа: классы, связи и аксиомы, на которых стоит продукт.
//! Модель исполняемая: живое состояние проверяется на соответствие аксиомам,
//! а диаграммы строятся как проекции схемы, не рисуются вручную.
use serde_json::{json, Value};
use std::collections::BTreeSet;

/// Слои замысла, действия, исполнителя и знания.
pub fn layers() -> Vec<Value> {
    vec![
        json!({"id":"intent","label":"Замысел","order":1,
            "principle":"Поручение задаёт цель и наблюдаемый критерий успеха."}),
        json!({"id":"action","label":"Действие","order":2,
            "principle":"План состоит из шагов, шаг вызывает объявленный инструмент."}),
        json!({"id":"agent","label":"Исполнитель","order":3,
            "principle":"Актор действует только в границах выданных прав."}),
        json!({"id":"knowledge","label":"Знание","order":4,
            "principle":"Наблюдение имеет источник, знание хранится только в ядре."}),
    ]
}

pub fn classes() -> Vec<Value> {
    vec![
        json!({"id":"Request","label":"Поручение","layer":"intent","props":["taskId","text","projectId","project","criteria","origin"]}),
        json!({"id":"Delegation","label":"Повтор с советом наставника","layer":"action","props":["parentTurnId","attemptId","planId","stepId","mentor","mentorModel","executorModel","policyRevision","responseDeadline","answeredAt"]}),
        json!({"id":"Goal","label":"Цель","layer":"intent","props":["object","sign"]}),
        json!({"id":"Criterion","label":"Критерий","layer":"intent","props":["observable","threshold"]}),
        json!({"id":"Plan","label":"План","layer":"action","props":["steps","risk"]}),
        json!({"id":"Step","label":"Шаг","layer":"action","props":["connector","tool","arguments"]}),
        json!({"id":"Tool","label":"Инструмент","layer":"action","props":["name","schema","write"]}),
        json!({"id":"Connector","label":"Коннектор","layer":"action","props":["id"]}),
        json!({"id":"Call","label":"Вызов","layer":"action","props":["id","started","ms"]}),
        json!({"id":"Verdict","label":"Вердикт","layer":"action","props":["ok","reason"]}),
        json!({"id":"Provider","label":"Провайдер","layer":"agent","props":["id"]}),
        json!({"id":"Account","label":"Учётная запись","layer":"agent","props":["provider","id"]}),
        json!({"id":"Actor","label":"Актор","layer":"agent","props":["id","grants","denied"]}),
        json!({"id":"Right","label":"Право","layer":"agent","props":["capability","scope","expiresAtMs"]}),
        json!({"id":"Agent","label":"Агент","layer":"agent","props":["id","role","skills"]}),
        json!({"id":"Skill","label":"Навык","layer":"agent","props":["id","rules"]}),
        json!({"id":"Model","label":"Модель","layer":"agent","props":["id","provider","vision"]}),
        json!({"id":"Editor","label":"Редактор","layer":"agent","props":["id","exe","version"]}),
        json!({"id":"Plugin","label":"Плагин","layer":"agent","props":["id","bridge","relayPort","tools"]}),
        json!({"id":"Session","label":"Сессия","layer":"agent","props":["id","editor","lastSeen"]}),
        json!({"id":"Material","label":"Материал","layer":"knowledge","props":["uri","hash"]}),
        json!({"id":"Observation","label":"Наблюдение","layer":"knowledge","props":["source","tool","data","at"]}),
        json!({"id":"Knowledge","label":"Знание","layer":"knowledge","props":["claim","evidence","confidence"]}),
        json!({"id":"Project","label":"Проект","layer":"knowledge","props":["path","editor"]}),
        json!({"id":"Artifact","label":"Артефакт","layer":"knowledge","props":["path","bytes","kind"]}),
    ]
}

pub fn relations() -> Vec<Value> {
    let rows = [
        ("Request","порождает","Plan","1:0..N"),
        ("Request","служит_основанием","Delegation","1:0..N"),
        ("Delegation","сопровождает_повтор","Request","0..1:1"),
        ("Request","задаёт","Goal","1:N"),
        ("Goal","измеряется","Criterion","1:N"),
        ("Plan","состоит_из","Step","1:N"),
        ("Step","вызывает","Tool","N:1"),
        ("Step","производит","Call","1:0..N"),
        ("Call","завершается","Verdict","1:0..1"),
        ("Tool","требует","Right","N:1"),
        ("Actor","обладает","Right","N:N"),
        ("Agent","использует","Skill","N:N"),
        ("Agent","работает_на","Model","N:1"),
        ("Model","предоставляется","Provider","N:1"),
        ("Account","зарегистрирована_у","Provider","N:1"),
        ("Tool","принадлежит","Connector","N:1"),
        ("Plugin","объявляет","Tool","N:N"),
        ("Editor","содержит","Plugin","1:N"),
        ("Plugin","открывает","Session","1:N"),
        ("Call","производит","Observation","1:N"),
        ("Observation","оценивается","Verdict","N:1"),
        ("Knowledge","обобщает","Observation","1:N"),
        ("Material","порождает","Observation","1:N"),
        ("Project","содержит","Artifact","1:N"),
        ("Request","ведётся_в","Project","N:0..1"),
    ];
    rows.iter().map(|(s,p,o,c)| json!({"from":s,"predicate":p,"to":o,"cardinality":c})).collect()
}

pub fn axioms() -> Vec<Value> {
    vec![
        json!({"id":"A1","label":"Плагин соблюдает объявленный контракт",
            "rule":"Инструмент, о котором сообщает плагин, должен входить в его контракт."}),
        json!({"id":"A2","label":"Запись есть подмножество объявленного",
            "rule":"Инструмент записи обязан быть объявлен как инструмент."}),
        json!({"id":"A3","label":"Право не выдаёт себя",
            "rule":"Запрет навсегда не встречается ни в одной выдаче."}),
        json!({"id":"A4","label":"Звезда только у оператора",
            "rule":"Голая звезда не выдаётся никому кроме оператора."}),
        json!({"id":"A5","label":"Плагин имеет вход",
            "rule":"У плагина есть порт реле и объявленные инструменты."}),
        json!({"id":"A6","label":"Знание живёт в ядре",
            "rule":"Плагин не является хранилищем истины, только инструментом."}),
        json!({"id":"A7","label":"Шаг зовёт объявленное",
            "rule":"Шаг плана ссылается только на существующий инструмент."}),
        json!({"id":"A8","label":"Актор однозначно определён",
            "rule":"Записи реестра прав имеют непустые уникальные идентификаторы акторов."}),
        json!({"id":"A9","label":"Временное разрешение имеет срок",
            "rule":"Для временного разрешения заданы возможность и срок в миллисекундах Unix. В момент истечения разрешение прекращает действовать."}),
    ]
}

pub fn model() -> Value {
    json!({"schema":2,"layers":layers(),"classes":classes(),"relations":relations(),"axioms":axioms(),
           "principle":"Онтология — основание: схема задаёт классы и связи, аксиомы проверяют живое состояние, диаграммы являются проекциями."})
}

/// Схема как граф: узлы — классы, рёбра — связи. Основа для отрисовки.
fn schema_graph(schema: &Value) -> Value {
    let nodes: Vec<Value> = schema["classes"].as_array().into_iter().flatten().map(|c| json!({
        "id": c["id"], "label": c["label"], "kind": c["layer"], "props": c["props"],
    })).collect();
    let edges: Vec<Value> = schema["relations"].as_array().into_iter().flatten().map(|r| json!({
        "from": r["from"], "to": r["to"], "label": r["predicate"], "kind":"relation", "cardinality": r["cardinality"],
    })).collect();
    json!({"nodes":nodes,"edges":edges})
}

/// Проверка живого состояния на аксиомы. Нарушение — это факт, а не мнение.
pub fn validate_state(registry: &Value, manifest: &Value) -> Vec<Value> {
    let mut out: Vec<Value> = Vec::new();
    let mut note = |axiom: &str, subject: &str, detail: String| {
        out.push(json!({"axiom":axiom,"subject":subject,"detail":detail}));
    };
    let forbidden: BTreeSet<String> = registry["forbiddenAlways"].as_array().cloned().unwrap_or_default()
        .iter().filter_map(|v| v.as_str().map(|s| s.to_string())).collect();
    let mut actor_ids = BTreeSet::new();
    for actor in registry["actors"].as_array().cloned().unwrap_or_default() {
        let id = actor["id"].as_str().unwrap_or("").to_string();
        if id.trim().is_empty() {
            note("A8", "реестр прав", "У актора отсутствует идентификатор.".into());
        } else if !actor_ids.insert(id.clone()) {
            note("A8", &id, "Идентификатор актора повторяется в реестре.".into());
        }
        for grant in actor["grants"].as_array().into_iter().flatten() {
            let Some(g) = crate::core_gate::grant_name(grant).filter(|s| !s.trim().is_empty()) else {
                note("A9", &id, "Не указана возможность разрешения.".into());
                continue;
            };
            if !grant.is_string() && crate::core_gate::grant_deadline(grant).is_none() {
                note("A9", &id, format!("У временного разрешения {g} неверно указан срок."));
            }
            if forbidden.contains(g) { note("A3", &id, format!("выдано запрещённое навсегда: {g}")); }
            if g == "*" && id != "operator" { note("A4", &id, "голая звезда у не-оператора".into()); }
        }
    }
    let core_tools = plan_tools(&[]);
    for p in manifest["plugins"].as_array().cloned().unwrap_or_default() {
        let id = p["id"].as_str().unwrap_or("").to_string();
        let tools: BTreeSet<String> = p["tools"].as_array().cloned().unwrap_or_default()
            .iter().filter_map(|v| v.as_str().map(|s| s.to_string())).collect();
        let writes: Vec<String> = p["writeTools"].as_array().cloned().unwrap_or_default()
            .iter().filter_map(|v| v.as_str().map(|s| s.to_string())).collect();
        if tools.is_empty() { note("A5", &id, "плагин не объявил инструментов".into()); }
        for name in &tools {
            if let Some(owner) = core_tools.get(name) {
                note("A1", &id, format!("Имя {name} занято встроенной командой коннектора {owner}."));
            }
        }
        if p["relayPort"].as_u64().unwrap_or(0) == 0 { note("A5", &id, "нет порта реле".into()); }
        for w in writes {
            if !tools.contains(&w) { note("A2", &id, format!("запись не объявлена: {w}")); }
        }
        let reported: Vec<String> = p["toolsReported"].as_array().cloned().unwrap_or_default()
            .iter().filter_map(|v| v.as_str().map(|s| s.to_string())).collect();
        for r in reported {
            if !tools.contains(&r) { note("A1", &id, format!("плагин объявил инструмент вне схемы: {r}")); }
        }
    }
    out
}

type PlanTools = std::collections::BTreeMap<String, &'static str>;

fn plan_tools(editors: &[Value]) -> PlanTools {
    let mut tools = PlanTools::new();
    for (owner, names) in [
        ("files", &["fs_roots", "fs_list", "fs_stat", "fs_read", "fs_search", "fs_edit", "fs_write", "fs_mkdir", "fs_delete"][..]),
        ("editors", &["editor_projects", "editor_new_project", "editor_connect", "plugin_state"][..]),
        ("vision", &["read_image"][..]),
    ] {
        for name in names { tools.insert((*name).into(), owner); }
    }
    for editor in editors {
        for name in editor["tools"].as_array().into_iter().flatten().filter_map(Value::as_str) {
            tools.entry(name.into()).or_insert("editors");
        }
    }
    tools
}

fn validate_plan(plan: &Value, tools: &PlanTools, editors: &[Value]) -> Vec<Value> {
    let Some(steps) = plan.get("steps").and_then(Value::as_array).filter(|steps| !steps.is_empty()) else {
        return vec![json!({"axiom":"A7","subject":"план","detail":"Нужен непустой массив steps."})];
    };
    let mut out = Vec::new();
    for (i, step) in steps.iter().enumerate() {
        let tool = step["tool"].as_str().unwrap_or("");
        let detail = match tools.get(tool) {
            _ if tool.is_empty() => "инструмент не указан".to_string(),
            None => format!("инструмент не объявлен: {tool}"),
            Some(owner) if step.get("connector").is_some() && step["connector"].as_str() != Some(*owner) =>
                format!("Инструмент {tool} принадлежит коннектору {owner}."),
            _ => continue,
        };
        out.push(json!({"axiom":"A7","subject":format!("шаг {}", i + 1),"tool":tool,"detail":detail}));
    }
    out.extend(editor_violations(plan, editors));
    out
}

#[derive(serde::Deserialize)]
pub struct EditorAccessQuery {
    actor: String,
    editor: String,
    tool: String,
}

// Read-only projection of the same owner check and policy decision used for editor calls.
fn editor_call_access(registry: &Value, revision: &str, query: &EditorAccessQuery) -> Value {
    let decision = crate::editor_bridge::editor_action(&query.editor, &query.tool);
    let (capability, allowed, reason) = match decision {
        Ok(action) => {
            let right = crate::core_gate::capability_of(&query.tool, action);
            let (allowed, reason) = crate::core_gate::decide_in(registry, &query.actor, &right);
            (Some(right), allowed, reason)
        }
        Err(reason) => (None, false, reason),
    };
    json!({"actor":query.actor,"editor":query.editor,"tool":query.tool,"capability":capability,
           "allowed":allowed,"reason":reason,"policyRevision":revision})
}

#[tauri::command]
pub async fn core_ontology(app: tauri::AppHandle, editor_access: Option<EditorAccessQuery>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let (registry, registry_warning) = crate::core_gate::effective_registry(&app);
        let manifest = crate::editor_bridge::plugin_contracts();
        let violations = validate_state(&registry, &manifest);
        let mut model_value = model();
        let graph = schema_graph(&model_value);
        let revision = crate::core_gate::policy_revision(&registry, registry_warning.is_some());
        if let Some(obj) = model_value.as_object_mut() {
            let plugins = manifest["plugins"].as_array().map(Vec::as_slice).unwrap_or_default();
            obj.insert("toolConnectors".into(), json!(plan_tools(plugins)));
            obj.insert("interface".into(), serde_json::from_str(include_str!("../../../core/ui_topology.json")).map_err(|e| format!("Схема интерфейса: {e}"))?);
            obj.insert("policyRevision".into(), json!(revision));
            if let Some(query) = &editor_access {
                obj.insert("editorCallAccess".into(), editor_call_access(&registry, &revision, query));
            }
            obj.insert("registryWarning".to_string(), json!(registry_warning));
            obj.insert("graph".to_string(), graph);
            obj.insert("violations".to_string(), json!(violations));
            obj.insert("conforms".to_string(), json!(violations.is_empty()));
        }
        Ok(model_value)
    }).await.map_err(|e| e.to_string())?
}


fn editor_violations(plan: &Value, editors: &[Value]) -> Vec<Value> {
    let mut violations = Vec::new();
    let core_tools = plan_tools(&[]);
    for (index, step) in plan["steps"].as_array().into_iter().flatten().enumerate() {
        let Some(owner) = step.get("editor") else { continue };
        let declared = editors.iter().find(|editor| editor["id"] == *owner)
            .and_then(|editor| editor["tools"].as_array());
        if step["tool"].as_str().is_some_and(|tool| core_tools.contains_key(tool)) {
            violations.push(json!({"axiom":"A7","subject":format!("шаг {}", index + 1),
                "tool":step["tool"],"detail":"Встроенная команда коннектора не исполняется плагином редактора."}));
        } else if !declared.is_some_and(|tools| tools.contains(&step["tool"])) {
            violations.push(json!({"axiom":"A7","subject":format!("шаг {}", index + 1),
                "tool":step["tool"],"detail":format!("Редактор {} не объявил инструмент {}.", owner, step["tool"])}));
        }
    }
    violations
}

/// Проверка плана на аксиому A7: шаг обязан звать объявленный инструмент.
#[tauri::command]
pub async fn ontology_check_plan(plan: Value) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let editors = crate::editor_bridge::known_editors();
        let declared = plan_tools(&editors);
        let violations = validate_plan(&plan, &declared, &editors);
        Ok(json!({"conforms": violations.is_empty(), "violations": violations,
                  "declared": declared.len()}))
    }).await.map_err(|e| e.to_string())?
}

/// Навык — детерминированная цепочка, выведенная из онтологии.
/// Модель не изобретает порядок: он задан классами Request-Plan-Step-Tool-Editor.
pub(crate) const BACKGROUND_BLENDER: &str = "background";
pub(crate) const DRAWING_METHOD: &str = "drawing_to_blender";
pub(crate) const READ_DRAWING: &str = "read_image";
pub(crate) const CREATE_BLOCK: &str = "blender_create";
pub(crate) const MEASURE_BLOCK: &str = "blender_object_info";

pub fn skills() -> Vec<Value> {
    vec![
        json!({
            "id":"ue-qa",
            "label":"Проверка существующего проекта Unreal",
            "intent":["проверь карту unreal","проверить карту unreal","проверь виджеты unreal",
                      "проверить виджеты unreal","приёмка umg","приемка umg"],
            "target":"unreal",
            "steps":[
                {"connector":"editors","tool":"ue_session","purpose":"сверить проект и открытую сессию"},
                {"connector":"editors","tool":"ue_tree","purpose":"прочитать фактическую сцену и выбрать существующий объект"}
            ],
            "criterion":"Для выбранного объекта есть исходное состояние и наблюдаемый результат. Видимость карточки проверена отдельно от выбора объекта.",
            "rule":"Сначала сверь проект и сессию. Инструменты плагина вызывай через editors.editor_call. Остальную проверку веди по навыку ue-qa с доступными средствами. При отсутствии объекта остановись до действия."
        }),
        json!({
            "id":DRAWING_METHOD,
            "label":"Чертёж в объект Blender",
            "intent":["чертёж","чертеж","эскиз","drawing"],
            "target":"blender",
            "steps":[
                {"connector":"vision","id":READ_DRAWING,"tool":READ_DRAWING,"purpose":"извлечь числовые размеры с чертежа",
                 "arguments":{"max_side":1280}},
                {"connector":"editors","id":"editor_connect","tool":"editor_connect","executionMode":"interactive","purpose":"подключить рабочую сессию Blender",
                 "arguments":{"editor":"blender"}},
                {"connector":"editors","id":CREATE_BLOCK,"tool":CREATE_BLOCK,"purpose":"построить объект по извлечённым размерам",
                 "arguments":{"from":"dimensions"}},
                {"connector":"editors","id":MEASURE_BLOCK,"tool":MEASURE_BLOCK,"purpose":"измерить созданный объект по имени из результата построения",
                 "arguments":{"name":"<имя созданного объекта>"}}
            ],
            "criterion":"Число объектов и габариты в сцене совпадают с размерами чертежа.",
            "rule":"Размеры читаются один раз, объект строится по ним, результат сверяется замером."
        }),
        json!({
            "id":"new_project",
            "label":"Новый проект редактора",
            "intent":["создай проект","новый проект","заведи проект"],
            "target":"any",
            "steps":[
                {"connector":"editors","tool":"editor_new_project","purpose":"создать чистый проект в папке",
                 "arguments":{"from":"request"}},
                {"connector":"editors","tool":"editor_connect","purpose":"подключить редактор с мостом",
                 "arguments":{"from":"project"}}
            ],
            "criterion":"Проект существует на диске, плагин открыл сессию.",
            "rule":"Папка создаётся ядром, проект открывается с допуском."
        }),
        json!({
            "id":"inspect_folder",
            "label":"Разбор папки проекта",
            "intent":["прочитай папку","разбери папку","что в папке"],
            "target":"files",
            "steps":[
                {"connector":"files","tool":"fs_list","purpose":"увидеть состав папки","arguments":{"depth":2}},
                {"connector":"files","tool":"fs_read","purpose":"прочитать нужные файлы","arguments":{"from":"list"}}
            ],
            "criterion":"Состав папки и содержимое ключевых файлов известны.",
            "rule":"Сначала состав, потом чтение — без угадывания имён."
        }),
    ]
}

/// Подбор навыка по тексту поручения. Пустой результат — навыка нет, модель работает свободно.
pub fn resolve_skill(text: &str) -> Value {
    let low = text.to_lowercase();
    for skill in skills() {
        let hit = skill["intent"].as_array().cloned().unwrap_or_default().iter()
            .any(|p| p.as_str().map(|s| low.contains(s)).unwrap_or(false));
        if hit { return skill; }
    }
    Value::Null
}

fn skill_for_execution(text: &str, mode: Option<&str>) -> Result<Value, String> {
    let mut skill = resolve_skill(text);
    let mode = mode.unwrap_or("interactive");
    if mode != "interactive" && !(mode == BACKGROUND_BLENDER && skill["id"] == DRAWING_METHOD) {
        return Err("Этот режим исполнения не объявлен для метода.".into());
    }
    if let Some(steps) = skill["steps"].as_array_mut() {
        steps.retain(|step| step["executionMode"].as_str().is_none_or(|required| required == mode));
        skill["executionMode"] = json!(mode);
    }
    Ok(skill)
}

#[tauri::command]
pub async fn ontology_skill(text: String, execution_mode: Option<String>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let skill = skill_for_execution(&text, execution_mode.as_deref())?;
        let editors = crate::editor_bridge::known_editors();
        let declared = plan_tools(&editors);
        let violations = if skill.is_null() { Vec::new() } else { validate_plan(&skill, &declared, &editors) };
        let missing: Vec<_> = violations.iter().filter_map(|v| v["tool"].as_str()).collect();
        Ok(json!({"skill": skill, "ready": !skill.is_null() && violations.is_empty(),
                  "missingTools": missing, "declared": declared.len()}))
    }).await.map_err(|e| e.to_string())?
}
#[cfg(test)]
mod ontology_tests {
    use super::{axioms, classes, model, relations, schema_graph, validate_plan, validate_state};
    use serde_json::{json, Value};
    use std::collections::BTreeSet;

    fn registry() -> Value {
        json!({"default":"deny","actors":[
            {"id":"operator","grants":["*"],"denied":[]},
            {"id":"app-agent","grants":["figma.read"],"denied":[]}
        ],"forbiddenAlways":["self-grant","security-policy-change"]})
    }
    fn manifest() -> Value {
        json!({"plugins":[{"id":"blender","relayPort":8767,
            "tools":["blender_session","blender_create"],"writeTools":["blender_create"],"toolsReported":[]}]})
    }

    #[test]
    fn interface_objects_and_form_destinations_resolve() {
        let ui: Value = serde_json::from_str(include_str!("../../../core/ui_topology.json")).unwrap();
        let classes: BTreeSet<_> = classes().iter().map(|c| c["id"].as_str().unwrap().to_owned()).collect();
        let mut routes = BTreeSet::new();
        let groups: BTreeSet<_> = ui["groups"].as_array().unwrap().iter().map(|g| g["id"].as_str().unwrap()).collect();
        for key in ["routes", "coreTabs"] {
            for view in ui[key].as_array().unwrap() {
                assert!(classes.contains(view["object"].as_str().unwrap()));
                let id = view["id"].as_str().unwrap();
                if key == "routes" { assert!(groups.contains(view["group"].as_str().unwrap())); }
                assert!(routes.insert(if key == "routes" { id.to_owned() } else { format!("core-{id}") }));
            }
        }
        for form in ui["forms"].as_array().unwrap() {
            assert!(classes.contains(form["object"].as_str().unwrap()));
            assert!(routes.contains(form["route"].as_str().unwrap()));
        }
    }

    #[test]
    fn every_relation_connects_known_classes() {
        let ids: BTreeSet<String> = classes().iter().map(|c| c["id"].as_str().unwrap().to_string()).collect();
        for r in relations() {
            assert!(ids.contains(r["from"].as_str().unwrap()), "неизвестный субъект {}", r["from"]);
            assert!(ids.contains(r["to"].as_str().unwrap()), "неизвестный объект {}", r["to"]);
        }
        assert!(axioms().len() >= 7);
        assert_eq!(model()["schema"], 2);
    }

    #[test]
    fn schema_graph_is_projection_not_drawing() {
        let schema = model();
        let g = schema_graph(&schema);
        assert_eq!(g["nodes"].as_array().unwrap().len(), classes().len());
        let relations = schema["relations"].as_array().unwrap();
        let edges = g["edges"].as_array().unwrap();
        assert_eq!(edges.len(), relations.len());
        for (edge, relation) in edges.iter().zip(relations) {
            assert_eq!(edge["from"], relation["from"]);
            assert_eq!(edge["to"], relation["to"]);
            assert_eq!(edge["label"], relation["predicate"]);
            assert_eq!(edge["cardinality"], relation["cardinality"]);
        }
    }

    #[test]
    fn clean_state_conforms() {
        assert!(validate_state(&registry(), &manifest()).is_empty());
    }

    #[test]
    fn ambiguous_actor_is_rejected_in_both_orders() {
        let grant = json!({"id":"worker","grants":["blender.read"]});
        let deny = json!({"id":"worker","denied":["blender.read"]});
        for entries in [[&grant,&deny], [&deny,&grant]] {
            let policy = json!({"actors":entries});
            assert!(!crate::core_gate::decide_in(&policy, "worker", "blender.read").0);
            let violations = validate_state(&policy, &manifest());
            assert_eq!(violations.len(), 1);
            assert_eq!(violations[0]["axiom"], "A8");
        }
    }

    #[test]
    fn forbidden_grant_is_violation() {
        let bad = json!({"actors":[{"id":"evil","grants":["self-grant"]}],"forbiddenAlways":["self-grant"]});
        let v = validate_state(&bad, &json!({"plugins":[]}));
        assert!(v.iter().any(|x| x["axiom"] == "A3"));
    }

    #[test]
    fn bare_star_outside_operator_is_violation() {
        let bad = json!({"actors":[{"id":"evil","grants":["*"]}],"forbiddenAlways":[]});
        let v = validate_state(&bad, &json!({"plugins":[]}));
        assert!(v.iter().any(|x| x["axiom"] == "A4"));
    }

    #[test]
    fn undeclared_write_is_violation() {
        let bad = json!({"plugins":[{"id":"x","relayPort":1,"tools":["a"],"writeTools":["b"],"toolsReported":[]}]});
        let v = validate_state(&registry(), &bad);
        assert!(v.iter().any(|x| x["axiom"] == "A2"));
    }

    #[test]
    fn plugin_without_entry_is_violation() {
        let bad = json!({"plugins":[{"id":"x","relayPort":0,"tools":[],"writeTools":[],"toolsReported":[]}]});
        let v = validate_state(&registry(), &bad);
        assert_eq!(v.iter().filter(|x| x["axiom"] == "A5").count(), 2);
    }

    #[test]
    fn executable_plan_requires_steps() {
        for plan in [Value::Null, json!([]), json!({}), json!({"steps":null}),
                     json!({"steps":{}}), json!({"steps":"blender_create"}), json!({"steps":[]})] {
            assert_eq!(validate_plan(&plan, &super::PlanTools::new(), &[])[0]["axiom"], "A7");
        }
    }

    #[test]
    fn nested_call_checks_the_declared_owner() {
        let editors = vec![json!({"id":"unreal","tools":["ue_session"]})];
        let plan = json!({"steps":[{"editor":"unreal","tool":"ue_session"},
            {"editor":"blender","tool":"ue_session"},{"tool":"fs_list"}]});
        let failures = super::editor_violations(&plan, &editors);
        assert_eq!(failures.len(), 1);
        assert_eq!(failures[0]["subject"], "шаг 2");
    }

    #[test]
    fn plan_step_must_call_declared_tool() {
        let declared = super::PlanTools::from([("blender_create".into(), "editors")]);
        let good = json!({"steps":[{"tool":"blender_create"}]});
        assert!(validate_plan(&good, &declared, &[]).is_empty());
        let bad = json!({"steps":[{"tool":"blender_create"},{"tool":"make_coffee"},{"connector":"x"}]});
        let v = validate_plan(&bad, &declared, &[]);
        assert_eq!(v.len(), 2);
        assert!(v.iter().all(|x| x["axiom"] == "A7"));
    }

    #[test]
    fn drawing_request_resolves_to_deterministic_chain() {
        let s = super::resolve_skill("прочти чертёж и построй объект в Blender по этим размерам");
        assert!(!s.is_null(), "поручение с чертежом обязано получить навык");
        assert_eq!(s["id"], "drawing_to_blender");
        let steps = s["steps"].as_array().unwrap();
        assert!(steps.len() >= 4);
        let tools: Vec<&str> = steps.iter().map(|x| x["tool"].as_str().unwrap()).collect();
        assert!(tools.contains(&"blender_create"), "построение задано, а не выдумывается");
        assert!(tools.contains(&"blender_object_info"), "результат сверяется замером");
        assert!(s["criterion"].as_str().unwrap().len() > 10);
    }

    #[test]
    fn plugin_cannot_claim_a_builtin_connector_tool() {
        let editor = json!({"id":"custom","relayPort":8769,"tools":["fs_read","custom_inspect"]});
        let editors = [editor];
        let declared = super::plan_tools(&editors);
        assert_eq!(declared["fs_read"], "files");
        assert_eq!(declared["custom_inspect"], "editors");
        let violations = validate_state(&json!({}), &json!({"plugins":editors}));
        assert_eq!(violations.len(), 1);
        assert_eq!(violations[0]["axiom"], "A1");
        let plan = json!({"steps":[{"tool":"fs_read","editor":"custom"},{"tool":"fs_read","connector":"files"}]});
        let violations = validate_plan(&plan, &declared, &editors);
        assert_eq!(violations.len(), 1);
        assert_eq!(violations[0]["subject"], "шаг 1");
    }

    #[test]
    fn every_builtin_skill_passes_the_same_plan_check() {
        let editors = crate::editor_bridge::known_editors();
        let tools = super::plan_tools(&editors);
        for skill in super::skills() {
            assert_eq!(validate_plan(&skill, &tools, &editors), Vec::<Value>::new(), "{}", skill["id"]);
        }
        let mixed = json!({"steps":[{"connector":"files","tool":"fs_roots"},{"connector":"files","tool":"ue_session"}]});
        let failures = validate_plan(&mixed, &tools, &editors);
        assert_eq!(failures.len(), 1);
        assert_eq!(failures[0]["subject"], "шаг 2");
        assert_eq!(failures[0]["tool"], "ue_session");
    }

    #[test]
    fn unknown_request_gets_no_invented_skill() {
        for prompt in ["расскажи про онтологии", "Измени размер шрифта в Figma", "Узнай размер файла отчёта"] {
            assert!(super::resolve_skill(prompt).is_null());
        }
        assert!(!super::resolve_skill("создай проект НПЗ в D:/XR").is_null());
        assert_eq!(super::resolve_skill("проверь виджеты Unreal и размеры карточки")["id"], "ue-qa");
    }
}
