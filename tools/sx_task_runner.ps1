$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.54.63'
$log="$env:USERPROFILE\Desktop\sx_task_runner.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX TASK RUNNER " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$tr="$src\task_runner.rs"; $lp="$src\lib.rs"
Bk $lp
if(Test-Path -LiteralPath $tr){ Bk $tr }

Say "--- 1 ЧТО УЖЕ ЕСТЬ ДЛЯ ЗАДАЧ (чтобы не дублировать) ---"
$t=[System.IO.File]::ReadAllText($lp)
foreach($n in 'sx_jobs','sx_equip','core_store','stream_core','backlog'){ Say ("  mod/команда " + $n + " : " + ($t -match $n)) }
Say "  --- состояния задач в core_store ---"
$cs="$src\core_store.rs"
if(Test-Path -LiteralPath $cs){
  $l=Get-Content -LiteralPath $cs -Encoding UTF8
  $hits=0
  for($i=0;$i -lt $l.Count;$i++){
    if($l[$i] -match '"todo"|"doing"|"done"|"blocked"|status'){
      $s=$l[$i].Trim(); if($s.Length -gt 130){$s=$s.Substring(0,130)}
      Say ("  " + ($i+1) + ": " + $s); $hits++
      if($hits -ge 12){ break }
    }
  }
}
Say "  --- где ставится done во фронте ---"
$bl="$repo\frontend\src\backlogLive.js"
if(Test-Path -LiteralPath $bl){
  $l=Get-Content -LiteralPath $bl -Encoding UTF8
  for($i=0;$i -lt $l.Count;$i++){
    if($l[$i] -match "done|proof|receipt|verdict"){
      $s=$l[$i].Trim(); if($s.Length -gt 130){$s=$s.Substring(0,130)}
      Say ("  " + ($i+1) + ": " + $s)
    }
  }
}
Say ("  task_runner уже есть: " + ($t -match 'mod task_runner'))

Say ""
Say "--- 2 ПРЕДПОЛЁТНЫЙ ШЛЮЗ И САМОУСТРАНЕНИЕ ---"
$mod=@"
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
"@
Wr $tr $mod
Say ("  task_runner.rs: " + @(Get-Content -LiteralPath $tr).Count + " строк")

Say ""
Say "--- 3 РЕГИСТРАЦИЯ ---"
$t=[System.IO.File]::ReadAllText($lp)
$a='mod model_trace;'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь mod: " + $n)
if($t -match 'mod task_runner;'){ Say "  уже есть" }
elseif($n -eq 1){ Wr $lp $t.Replace($a,$a+"`nmod task_runner;"); Say "  mod добавлен" }
else { Say "STOP: якорь mod"; $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $h='model_trace::model_learn,'
  $nh=([regex]::Matches($t,[regex]::Escape($h))).Count
  Say ("  якорь команд: " + $nh)
  if($t -match 'task_runner::task_preflight'){ Say "  уже есть" }
  elseif($nh -eq 1){
    Wr $lp $t.Replace($h,$h+' task_runner::task_preflight, task_runner::task_repair_plan, task_runner::task_verdict,')
    Say "  три команды добавлены"
  } else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 4 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location "$repo\frontend\src-tauri"
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 5 ТЕСТЫ ---"
if($ok){
  Push-Location "$repo\frontend\src-tauri"
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 30 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'runner_tests|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  тесты exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 6 ПРОВЕРКА НА ЖИВОМ СОСТОЯНИИ ---"
if($ok){
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    $ids=@($j.editors | ForEach-Object { $_.id })
    Say ("  редакторы для env: " + ($ids -join ', '))
  }
  Say ("  приложение запущено: " + (@(Get-Process -Name streamxr -EA SilentlyContinue).Count -gt 0))
  Say "  env для preflight собирается из: registry.json + plugin_state + core_gate_registry + editor_tools"
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git push 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  Say ("  behind/ahead: " + (git rev-list --left-right --count 'origin/main...HEAD' 2>&1))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
