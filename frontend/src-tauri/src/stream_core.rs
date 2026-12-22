// Ядро СТРИМ: реестр агентов, моделей, навыков и решений внутри приложения.
use serde::{Deserialize, Serialize};
use std::io::Write;
use tauri::Manager;

#[derive(Serialize, Deserialize, Clone)]
#[serde(rename_all = "camelCase", default)]
pub struct SxAgent {
    pub id: String,
    pub name: String,
    pub zone: String,
    pub mission: String,
    pub rules: Vec<String>,
    pub instruction: String,
    pub prefer: String,
    pub connectors: Vec<String>,
    pub enabled: bool,
    pub builtin: bool,
    pub updated: u64,
}

impl Default for SxAgent {
    fn default() -> Self {
        SxAgent {
            id: String::new(),
            name: String::new(),
            zone: String::new(),
            mission: String::new(),
            rules: Vec::new(),
            instruction: String::new(),
            prefer: "any".into(),
            connectors: Vec::new(),
            enabled: true,
            builtin: false,
            updated: 0,
        }
    }
}

#[derive(Serialize, Deserialize, Clone)]
#[serde(rename_all = "camelCase", default)]
pub struct SxSkill {
    pub id: String,
    pub name: String,
    pub triggers: Vec<String>,
    pub enabled: bool,
    pub source: String,
    pub updated: u64,
}

impl Default for SxSkill {
    fn default() -> Self {
        SxSkill {
            id: String::new(),
            name: String::new(),
            triggers: Vec::new(),
            enabled: true,
            source: "manual".into(),
            updated: 0,
        }
    }
}

#[derive(Serialize, Deserialize, Clone)]
#[serde(rename_all = "camelCase", default)]
pub struct SxModel {
    pub id: String,
    pub provider: String,
    pub role: String,
    pub ctx: u32,
    pub note: String,
    pub local: bool,
    pub available: bool,
}

impl Default for SxModel {
    fn default() -> Self {
        SxModel {
            id: String::new(),
            provider: String::new(),
            role: "worker".into(),
            ctx: 8192,
            note: String::new(),
            local: false,
            available: false,
        }
    }
}

fn sx_now() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

fn sx_root(app: &tauri::AppHandle) -> Result<std::path::PathBuf, String> {
    let base = match crate::data_dir_override() {
        Some(dir) => dir,
        None => app.path().app_data_dir().map_err(|e| e.to_string())?,
    };
    let dir = base.join("stream-core");
    std::fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    Ok(dir)
}

fn sx_read<T: serde::de::DeserializeOwned>(p: &std::path::Path) -> Vec<T> {
    match std::fs::read_to_string(p) {
        Ok(t) => serde_json::from_str(&t).unwrap_or_default(),
        Err(_) => Vec::new(),
    }
}

fn read_registry<T: serde::de::DeserializeOwned>(path: &std::path::Path) -> Result<Vec<T>, String> {
    match std::fs::read(path) {
        Ok(bytes) => serde_json::from_slice(&bytes).map_err(|e| format!("{}: {e}", path.display())),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(Vec::new()),
        Err(e) => Err(e.to_string()),
    }
}

fn sx_write<T: Serialize>(p: &std::path::Path, v: &T) -> Result<(), String> {
    let t = serde_json::to_string_pretty(v).map_err(|e| e.to_string())?;
    crate::core_store::atomic(p, t.as_bytes())
}

const SEED: &[(&str, &str, &str, &str, &str, &str, &str)] = &[
    ("stream", "СТРИМ — ядро", "оркестрация", "Единая точка входа. Разбирает задачу, выбирает агентов и модель, выдаёт правила и доступы, проверяет итог и учится.", "Пользователь общается только с ядром.|Рабочая модель отвечает через ядро и по его правилам.|Не выдумывать результаты и доступы.|Каждое решение записывать в журнал.", "any", ""),
    ("architect", "Архитектор", "разработка", "Проектирует изменения до кода: границы, связи, риски.", "Сначала читать текущий код.|Одно изменение — одна цель.|Не ломать публичные интерфейсы.", "cloud", ""),
    ("coder", "Кодер", "разработка", "Вносит точечные правки по плану архитектора.", "Читать файл перед правкой.|Править точным фрагментом, не переписывать целиком.|Не оставлять заглушек.", "any", "files"),
    ("reviewer", "Ревьюер", "качество", "Ищет дефекты, риски и нарушения правил.", "Проверять факты по коду, а не по названиям.|Отделять блокирующее от желательного.", "cloud", "files"),
    ("verifier", "Верификатор", "качество", "Запускает проверки и отделяет новый дефект от старого долга.", "Сравнивать ошибки до и после правки.|Не заявлять о сборке без запуска.", "local", "files,shell"),
    ("builder", "Сборщик", "сборка", "Собирает фронтенд и установщик, читает лог ошибок.", "Ошибки читать из лога сборки.|Версию поднимает скрипт сборки.", "local", "shell"),
    ("release", "Релиз-инженер", "выпуск", "Готовит релиз, установку и откат.", "Установка только с подтверждения.|Сохранять копию перед изменением.", "local", "files,shell"),
    ("providers", "Провайдеры", "модели", "Ведёт облачные и локальные модели, ключи и лимиты.", "Ключи только в хранилище системы.|Не переключать провайдера молча.", "any", ""),
    ("react-ui", "Интерфейс", "интерфейс", "Правит React-часть: компоненты, состояния, разметку.", "Проверять якоря перед вставкой.|Не ломать прокрутку и раскладку.", "any", "files"),
    ("rust-tauri", "Системный слой", "система", "Правит Rust: команды, сеть, файлы, процессы.", "Новая команда требует регистрации.|Никаких unwrap на внешних данных.", "cloud", "files,shell"),
    ("mcp-connectors", "Коннекторы", "интеграции", "Подключает редакторы по MCP и следит за инструментами.", "Сначала список инструментов, потом вызов.|Вызывать только существующий инструмент.", "any", "unreal,blender,figma"),
    ("stream-model", "Модель СТРИМ", "обучение", "Ведёт журнал опыта, поиск похожих случаев и навыки.", "Секреты вырезать до записи.|Оценка пользователя важнее догадки.", "local", "files"),
    ("unreal", "Unreal Engine", "редактор", "Работает со сценой и ассетами через MCP.", "Остановить PIE перед записью.|Записи по одной.|Копия карты перед удалением.", "cloud", "unreal"),
    ("blender", "Blender", "редактор", "Работает со сценой Blender через MCP.", "Проверить загрузку аддона.|Записи по одной с проверкой результата.", "any", "blender"),
    ("figma", "Figma", "дизайн", "Читает макеты, переменные и компоненты.", "Чтение свободно, запись с разрешения.|Не выдумывать имена компонентов.", "any", "figma"),
    ("office", "Документы", "офис", "Готовит документы и презентации.", "PowerPoint подключается последним.|Двоичные форматы через профильный инструмент.", "any", "office"),
    ("backlog", "Бэклог", "план", "Ведёт задачи, приоритеты и точку продолжения.", "Одна группа задач за раз.|Не начинать новое до подтверждения.", "local", "files"),
    ("repo-hygiene", "Чистота", "гигиена", "Убирает мусор в карантин, ничего не удаляет навсегда.", "Сомнительное не трогать.|Всегда оставлять манифест.", "local", "files,shell"),
    ("ux-ui", "UX", "интерфейс", "Отвечает за понятность и обратную связь.", "Каждое действие показывает результат.|Пустые состояния объясняют следующий шаг.", "any", ""),
    ("researcher", "Исследователь", "поиск", "Ищет и проверяет информацию, отделяет факт от оценки.", "Указывать источник.|Не выдавать предположение за факт.", "cloud", "web"),
    ("analyst", "Аналитик", "анализ", "Разбирает проект и данные, даёт сухие выводы.", "Выводы только по прочитанным файлам.|Не судить по названиям папок.", "any", "files"),
    ("montage", "Монтаж", "медиа", "Собирает проморолики и раскадровки.", "Сначала сценарий, потом сборка.", "any", "files"),
];

fn coordinator() -> Result<SxAgent, String> {
    Ok(SxAgent {
        id: "roy".into(),
        name: "РОЙ".into(),
        zone: "координация".into(),
        mission: crate::core_ontology::coordinator_mission()?.into(),
        rules: vec![
            "Сначала определить проект, предмет, тип результата и критерий проверки.".into(),
            "Для каждого шага выбрать компетенцию и отдельную проверку. Профиль не выдаёт прав.".into(),
            "Сохранить выбор модели и глубины владельца на всех этапах.".into(),
            "Отличать план, выполненное действие и подтверждённый результат.".into(),
        ],
        prefer: "any".into(),
        connectors: Vec::new(),
        builtin: true,
        enabled: true,
        updated: sx_now(),
        ..Default::default()
    })
}

// An older installer imported the first 20 lines of the factory role and
// appended local engineering notes. Match only that known prefix, including
// the mission and rules derived from it. Keep the original suffix byte-for-byte.
pub(crate) fn upgrade_imported_coordinator(
    agent: &mut serde_json::Value, body: &str, lines: usize, digest: &str,
) -> Result<(), String> {
    if agent["id"] != "roy" || agent["name"] != "roy" || agent["builtin"] != true
        || agent["zone"] != "оркестрация" || lines == 0 || body.trim().is_empty() {
        return Ok(());
    }
    let raw = agent["instruction"].as_str().unwrap_or("");
    let offset: usize = raw.split_inclusive('\n').take(lines).map(str::len).sum();
    let (prefix, notes) = raw.split_at(offset);
    let canonical = prefix.replace("\r\n", "\n");
    if crate::core_store::hash(canonical.as_bytes()) != digest {
        return Ok(());
    }
    let mission = canonical.lines().nth(1).unwrap_or("").trim();
    let rules: Vec<_> = canonical.lines().filter_map(|s| s.trim().strip_prefix("- ")).map(str::trim).collect();
    if agent["mission"] != mission || agent["rules"] != serde_json::json!(rules) {
        return Ok(());
    }
    let updated = format!("{}\n{}", body.trim_end_matches(['\r', '\n']), notes);
    let defaults = serde_json::to_value(coordinator()?).map_err(|e| e.to_string())?;
    for field in ["zone", "mission", "rules"] {
        agent[field] = defaults[field].clone();
    }
    agent["instruction"] = serde_json::json!(updated);
    Ok(())
}

// Update only untouched factory fields. Never replace a user's instructions,
// enabled flag, revision time, extra fields or a custom profile with the same ID.
pub(crate) fn upgrade_coordinator(agent: &mut serde_json::Value) -> Result<(), String> {
    if agent["id"] == "roy" && agent["builtin"] == true && agent["name"] == "РОЙ"
        && agent["zone"] == "подготовка"
        && agent["mission"] == "Готовит контекст, проверенные решения и инструкции для UX, Figma и проверки."
        && agent["rules"] == serde_json::json!([
            "Роль — инструкция модели, не отдельный процесс.",
            "Сначала факты из проекта и UI Kit.",
            "Применяй только дизайн-систему выбранного проекта.",
            "Передать проверяющим критерии сценария и состояния."
        ]) && agent["prefer"] == "local" && agent["connectors"] == serde_json::json!(["figma"])
    {
        let defaults = serde_json::to_value(coordinator()?).map_err(|e| e.to_string())?;
        for field in ["zone", "mission", "rules", "prefer", "connectors"] {
            agent[field] = defaults[field].clone();
        }
    }
    Ok(())
}

pub(crate) fn sx_seed(dir: &std::path::Path) -> Result<(), String> {
    let marker = dir.join(".seeded");
    if marker.exists() {
        let mut existing: Vec<SxAgent> = read_registry(&dir.join("agents.json"))?;
        if !existing.iter().any(|agent| agent.id == "roy") {
            existing.push(coordinator()?);
            sx_write(&dir.join("agents.json"), &existing)?;
        }
        return Ok(());
    }
    let mut list: Vec<SxAgent> = Vec::new();
    for (id, name, zone, mission, rules, prefer, conns) in SEED {
        list.push(SxAgent {
            id: (*id).into(),
            name: (*name).into(),
            zone: (*zone).into(),
            mission: (*mission).into(),
            rules: rules.split('|').map(|s| s.to_string()).collect(),
            instruction: String::new(),
            prefer: (*prefer).into(),
            connectors: conns.split(',').filter(|s| !s.is_empty()).map(|s| s.to_string()).collect(),
            enabled: true,
            builtin: true,
            updated: sx_now(),
        });
    }
    list.push(coordinator()?);
    sx_write(&dir.join("agents.json"), &list)?;
    std::fs::write(&marker, b"1").map_err(|e| e.to_string())?;
    Ok(())
}

#[tauri::command]
pub fn sx_agents(app: tauri::AppHandle) -> Result<Vec<SxAgent>, String> {
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let dir = sx_root(&app)?;
    sx_seed(&dir)?;
    read_registry(&dir.join("agents.json"))
}

#[tauri::command]
pub fn sx_agent_save(app: tauri::AppHandle, agent: SxAgent, create_only: Option<bool>) -> Result<Vec<SxAgent>, String> {
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let dir = sx_root(&app)?;
    sx_seed(&dir)?;
    let mut list: Vec<SxAgent> = read_registry(&dir.join("agents.json"))?;
    let mut a = agent;
    if a.id.trim().is_empty() {
        return Err("Не задан идентификатор агента.".into());
    }
    a.id = a.id.trim().to_string();
    let exists = list.iter().any(|x| x.id == a.id);
    if create_only == Some(true) && exists { return Err("Агент с этим идентификатором уже существует.".into()); }
    if create_only == Some(false) && !exists { return Err("Агент был удалён. Обновите список.".into()); }
    if create_only == Some(true) { a.builtin = false; }
    a.updated = sx_now();
    match list.iter_mut().find(|x| x.id == a.id) {
        Some(x) => {
            a.builtin = x.builtin;
            *x = a;
        }
        None => list.push(a),
    }
    sx_write(&dir.join("agents.json"), &list)?;
    Ok(list)
}

#[tauri::command]
pub fn sx_agent_toggle(app: tauri::AppHandle, id: String, enabled: bool) -> Result<Vec<SxAgent>, String> {
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let dir = sx_root(&app)?;
    let mut list: Vec<SxAgent> = read_registry(&dir.join("agents.json"))?;
    if let Some(a) = list.iter_mut().find(|x| x.id == id) {
        a.enabled = enabled;
        a.updated = sx_now();
    }
    sx_write(&dir.join("agents.json"), &list)?;
    Ok(list)
}

#[tauri::command]
pub fn sx_agent_remove(app: tauri::AppHandle, id: String) -> Result<Vec<SxAgent>, String> {
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let dir = sx_root(&app)?;
    let mut list: Vec<SxAgent> = read_registry(&dir.join("agents.json"))?;
    if let Some(a) = list.iter().find(|x| x.id == id) {
        if a.builtin {
            return Err("Штатного агента нельзя удалить, его можно выключить.".into());
        }
    }
    list.retain(|x| x.id != id);
    sx_write(&dir.join("agents.json"), &list)?;
    Ok(list)
}

#[tauri::command]
pub fn sx_agents_reset(app: tauri::AppHandle) -> Result<Vec<SxAgent>, String> {
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let dir = sx_root(&app)?;
    let _ = std::fs::remove_file(dir.join(".seeded"));
    sx_seed(&dir)?;
    read_registry(&dir.join("agents.json"))
}

#[tauri::command]
pub fn sx_agent_import(app: tauri::AppHandle, id: String, name: String, text: String) -> Result<Vec<SxAgent>, String> {
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let dir = sx_root(&app)?;
    sx_seed(&dir)?;
    let mut list: Vec<SxAgent> = read_registry(&dir.join("agents.json"))?;
    let key = id.trim().trim_end_matches(".md").to_string();
    if key.is_empty() {
        return Err("Пустой идентификатор.".into());
    }
    let mut rules: Vec<String> = Vec::new();
    let mut mission = String::new();
    for line in text.lines() {
        let t = line.trim();
        if t.starts_with("- ") && t.len() > 3 {
            rules.push(t[2..].trim().to_string());
        } else if mission.is_empty() && !t.is_empty() && !t.starts_with('#') {
            mission = t.to_string();
        }
    }
    if rules.len() > 12 {
        rules.truncate(12);
    }
    let agent = SxAgent {
        id: key.clone(),
        name: if name.trim().is_empty() { key.clone() } else { name.trim().to_string() },
        zone: "импорт".into(),
        mission,
        rules,
        instruction: text,
        prefer: "any".into(),
        connectors: Vec::new(),
        enabled: true,
        builtin: false,
        updated: sx_now(),
    };
    match list.iter_mut().find(|x| x.id == key) {
        Some(x) => *x = agent,
        None => list.push(agent),
    }
    sx_write(&dir.join("agents.json"), &list)?;
    Ok(list)
}

#[tauri::command]
pub fn sx_models(app: tauri::AppHandle, ollama: Option<Vec<String>>) -> Result<Vec<SxModel>, String> {
    let dir = sx_root(&app)?;
    let saved: Vec<SxModel> = read_registry(&dir.join("models.json"))?;
    let local: Vec<String> = ollama.unwrap_or_default();
    let mut out: Vec<SxModel> = vec![
        SxModel { id: "GigaChat-3-Ultra".into(), provider: "gigachat".into(), role: "worker".into(), ctx: 32768, note: "Облако Сбера, сложные задачи".into(), local: false, available: true },
        SxModel { id: "GigaChat-2-Max".into(), provider: "gigachat".into(), role: "worker".into(), ctx: 32768, note: "Облако Сбера, основной режим".into(), local: false, available: true },
        SxModel { id: "router".into(), provider: "router".into(), role: "worker".into(), ctx: 32768, note: "RouterAPI, каталог моделей".into(), local: false, available: true },
    ];
    for name in local.iter() {
        let embed = name.contains("embed") || name.contains("bge");
        out.push(SxModel {
            id: name.clone(),
            provider: "ollama".into(),
            role: if embed { "embed".into() } else { "worker".into() },
            ctx: 16384,
            note: if embed { "Эмбеддинги для поиска по опыту" } else { "Локальная модель Ollama" }.into(),
            local: true,
            available: true,
        });
    }
    if !local.iter().any(|n| n.contains("bge")) {
        out.push(SxModel { id: "embed-any".into(), provider: "ollama".into(), role: "embed".into(), ctx: 8192, note: "Нужна для поиска по опыту СТРИМ".into(), local: true, available: false });
    }
    for m in out.iter_mut() {
        if let Some(s) = saved.iter().find(|x| x.id == m.id && x.provider == m.provider) {
            m.role = s.role.clone();
            m.ctx = s.ctx;
            if !s.note.is_empty() {
                m.note = s.note.clone();
            }
        }
    }
    for mut profile in saved {
        if !out.iter().any(|m| m.id == profile.id && m.provider == profile.provider) {
            profile.available = false;
            out.push(profile);
        }
    }
    Ok(out)
}

#[tauri::command]
pub fn sx_model_save(app: tauri::AppHandle, mut model: SxModel, create_only: Option<bool>) -> Result<(), String> {
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let dir = sx_root(&app)?;
    let mut list: Vec<SxModel> = read_registry(&dir.join("models.json"))?;
    model.id = model.id.trim().to_owned();
    model.provider = model.provider.trim().to_owned();
    if model.id.is_empty() || model.provider.is_empty() || model.ctx == 0 {
        return Err("Заполните провайдера, идентификатор и положительный размер контекста.".into());
    }
    if create_only == Some(true) && sx_models(app, None)?.iter().any(|x| x.id == model.id && x.provider == model.provider) {
        return Err("Профиль этой модели уже существует у выбранного провайдера.".into());
    }
    match list.iter_mut().find(|x| x.id == model.id && x.provider == model.provider) {
        Some(x) => *x = model,
        None => list.push(model),
    }
    sx_write(&dir.join("models.json"), &list)
}

#[tauri::command]
pub fn sx_skills(app: tauri::AppHandle) -> Result<Vec<SxSkill>, String> {
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let dir = sx_root(&app)?;
    let index = dir.join("skills.json");
    let mut skills: Vec<SxSkill> = if index.exists() {
        let json = std::fs::read_to_string(&index).map_err(|e| e.to_string())?;
        serde_json::from_str(&json).map_err(|e| e.to_string())?
    } else {
        Vec::new()
    };
    let marker = dir.join(".seeded-figma-skill");
    if !marker.exists() {
        if !skills.iter().any(|s| s.id == "figma-spektr") {
            let folder = dir.join("skills");
            std::fs::create_dir_all(&folder).map_err(|e| e.to_string())?;
            let body = folder.join("figma-spektr.md");
            if !body.exists() {
                std::fs::write(body, include_str!("../../../skills/figma-spektr/SKILL.md"))
                    .map_err(|e| e.to_string())?;
            }
            skills.push(SxSkill {
                id: "figma-spektr".into(),
                name: "Figma и UX/UI".into(),
                triggers: ["figma", "фигм", "макет", "ux/ui", "редизайн"].map(str::to_owned).to_vec(),
                source: "встроенный".into(),
                ..SxSkill::default()
            });
            sx_write(&index, &skills)?;
        }
        std::fs::write(marker, b"1").map_err(|e| e.to_string())?;
    }
    Ok(skills)
}

#[tauri::command]
pub fn sx_skill_get(app: tauri::AppHandle, id: String) -> Result<String, String> {
    let dir = sx_root(&app)?;
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    read_skill(&skill_path(&dir, &id)?, &id)
}

fn read_skill(path: &std::path::Path, id: &str) -> Result<String, String> {
    std::fs::read_to_string(path).map_err(|e| format!("Не удалось прочитать текст навыка «{id}»: {e}"))
}

fn skill_path(dir: &std::path::Path, id: &str) -> Result<std::path::PathBuf, String> {
    if id.is_empty() || id.len() > 120 || id.starts_with('.')
        || id.contains("..") || !id.chars().all(|c| c.is_alphanumeric() || matches!(c, '-' | '_' | '.'))
    {
        return Err("Некорректный идентификатор навыка.".into());
    }
    Ok(dir.join("skills").join(format!("{id}.md")))
}

fn candidate(source: &str) -> bool {
    matches!(source, "journal-candidate" | "shared-candidate")
}

fn independent_control(id: &str, shared: bool, control: &str, events: &[serde_json::Value]) -> bool {
    let origin = ["learn-", "exp-", "mentor-"].iter().find_map(|p| id.strip_prefix(*p)).unwrap_or("");
    if control.trim().is_empty() || control == origin { return false; }
    let rows = |task: &str| events.iter().filter(|e| e["taskId"].as_str() == Some(task)).collect::<Vec<_>>();
    let source = rows(origin);
    let test = rows(control);
    let text = |items: &[&serde_json::Value]| items.iter().find(|e| e["type"] == "request")
        .and_then(|e| e["text"].as_str()).unwrap_or("").trim().to_lowercase();
    if text(&test).is_empty() || (!shared && (text(&source).is_empty() || text(&source) == text(&test))) { return false; }
    let success = |e: &serde_json::Value| e["type"] == "exec" && e["status"] == "ok"
        && e["tool"].as_str().is_some_and(|tool| !tool.is_empty()) && e["connector"].is_string();
    let rated = test.iter().rev().find(|e| e["type"] == "outcome").is_some_and(|e|
        e["outcome"] == "ok" && e["note"].as_str().is_some_and(|v| !v.trim().is_empty()));
    rated && test.iter().any(|e| success(e) && (shared || source.iter().any(|s|
        success(s) && s["connector"] == e["connector"] && s["tool"] == e["tool"])))
}

#[test]
fn candidate_checks_real_journal_and_last_rating() {
    use serde_json::json;
    let mut events = vec![
        json!({"taskId":"a","type":"request","text":"one"}),
        json!({"taskId":"a","type":"exec","status":"ok","tool":"read","connector":"files"}),
        json!({"taskId":"b","type":"request","text":"two"}),
        json!({"taskId":"b","type":"exec","status":"ok","tool":"read","connector":"files"}),
        json!({"taskId":"b","type":"outcome","outcome":"ok","note":"verified"}),
    ];
    assert!(!independent_control("learn-a",false,"a",&events));
    assert!(!independent_control("learn-a",false,"b",&events[..4]));
    assert!(independent_control("learn-a",false,"b",&events));
    events.push(json!({"taskId":"b","type":"outcome","outcome":"error","note":"failed"}));
    assert!(!independent_control("learn-a",false,"b",&events));
}

#[tauri::command]
pub fn sx_skill_save(app: tauri::AppHandle, mut skill: SxSkill, body: String, create_only: Option<bool>, expected_body: Option<String>, control_id: Option<String>, evidence: Option<String>) -> Result<Vec<SxSkill>, String> {
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let dir = sx_root(&app)?;
    let index = dir.join("skills.json");
    let mut list: Vec<SxSkill> = read_registry(&index)?;
    skill.id = skill.id.trim().to_owned();
    let generated = skill.id.is_empty();
    if generated {
        skill.id = format!("skill-{}", uuid::Uuid::new_v4());
    }
    let id = skill.id.clone();
    let path = skill_path(&dir, &id)?;
    let existing = list.iter().position(|item| item.id == id);
    if (existing.is_none() && path.try_exists().map_err(|e| e.to_string())?)
        || (generated || create_only == Some(true)) && existing.is_some() {
        return Err(format!("Навык «{id}» уже сохранён. Существующая версия доступна в ядре."));
    }
    if create_only == Some(false) && existing.is_none() {
        return Err("Навык удалён. Обновите список.".into());
    }
    if skill.enabled && skill.source == "experience" {
        crate::core_live::check_project_scope(&format!("{}\n{}\n{}", skill.name, skill.triggers.join(" "), body))?;
    }
    if candidate(&skill.source) && skill.enabled {
        return Err("Урок должен пройти независимую проверку в ядре.".into());
    }
    if let Some(old) = existing.map(|pos| &list[pos]).filter(|s| candidate(&s.source)) {
        if old.source != skill.source && (skill.source != "experience" || !skill.enabled
            || evidence.as_deref().unwrap_or("").trim().is_empty()
            || !independent_control(&id, old.source == "shared-candidate",
                control_id.as_deref().unwrap_or(""), &crate::journal_read(app.clone(), None)?)) {
            return Err("Нужен успешный контроль на другой задаче с оценкой и наблюдаемым результатом.".into());
        }
    }
    let previous = existing.map(|_| read_skill(&path, &id)).transpose()?;
    if expected_body.is_some() && expected_body.as_ref() != previous.as_ref() {
        return Err("Текст навыка изменился. Откройте его заново, чтобы сверить изменения.".into());
    }
    skill.updated = sx_now();
    if let Some(position) = existing { list[position] = skill; } else { list.push(skill); }
    crate::core_store::atomic(&path, body.as_bytes())?;
    if let Err(error) = sx_write(&index, &list) {
        let rollback = match previous {
            Some(text) => crate::core_store::atomic(&path, text.as_bytes()),
            None => std::fs::remove_file(&path).map_err(|e| e.to_string()),
        };
        rollback.map_err(|cause| format!("{error}. Ошибка восстановления текста «{id}»: {cause}"))?;
        return Err(error);
    }
    Ok(list)
}

#[tauri::command]
pub fn sx_skill_remove(app: tauri::AppHandle, id: String) -> Result<Vec<SxSkill>, String> {
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let dir = sx_root(&app)?;
    let path = skill_path(&dir, &id)?;
    let mut list: Vec<SxSkill> = sx_read(&dir.join("skills.json"));
    list.retain(|x| x.id != id);
    if path.exists() {
        std::fs::remove_file(path).map_err(|e| e.to_string())?;
    }
    sx_write(&dir.join("skills.json"), &list)?;
    Ok(list)
}

#[tauri::command]
pub fn sx_decision_log(app: tauri::AppHandle, entry: serde_json::Value) -> Result<(), String> {
    let dir = sx_root(&app)?;
    let p = dir.join("decisions.jsonl");
    let line = serde_json::to_string(&entry).map_err(|e| e.to_string())?;
    let mut f = std::fs::OpenOptions::new().create(true).append(true).open(&p).map_err(|e| e.to_string())?;
    writeln!(f, "{line}").map_err(|e| e.to_string())
}

#[tauri::command]
pub fn sx_decisions(app: tauri::AppHandle, limit: Option<usize>) -> Result<Vec<serde_json::Value>, String> {
    let dir = sx_root(&app)?;
    let text = std::fs::read_to_string(dir.join("decisions.jsonl")).unwrap_or_default();
    let n = limit.unwrap_or(40);
    let mut out: Vec<serde_json::Value> = Vec::new();
    for line in text.lines().rev().take(n) {
        if let Ok(v) = serde_json::from_str::<serde_json::Value>(line) {
            out.push(v);
        }
    }
    Ok(out)
}

#[tauri::command]
pub fn sx_core_info(app: tauri::AppHandle) -> Result<serde_json::Value, String> {
    let _guard = crate::core_store::STORE_LOCK.lock().map_err(|e| e.to_string())?;
    let dir = sx_root(&app)?;
    sx_seed(&dir)?;
    let agents: Vec<SxAgent> = read_registry(&dir.join("agents.json"))?;
    let skills: Vec<SxSkill> = sx_read(&dir.join("skills.json"));
    let decisions = std::fs::read_to_string(dir.join("decisions.jsonl")).unwrap_or_default();
    let executable = std::env::current_exe().map_err(|e| e.to_string())?;
    Ok(serde_json::json!({
        "path": dir.to_string_lossy(),
        "version": app.package_info().version.to_string(),
        "executable": executable.to_string_lossy(),
        "agentsPath": dir.join("agents.json").to_string_lossy(),
        "skillsPath": dir.join("skills").to_string_lossy(),
        "journalPath": crate::journal_path(&app)?.to_string_lossy(),
        "decisionsPath": dir.join("decisions.jsonl").to_string_lossy(),
        "agents": agents.len(),
        "agentsOn": agents.iter().filter(|a| a.enabled).count(),
        "skills": skills.len(),
        "decisions": decisions.lines().count(),
    }))
}
