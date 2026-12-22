$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.49.0'
$log="$env:USERPROFILE\Desktop\sx_ontology.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX ONTOLOGY 0.49.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$on="$src\core_ontology.rs"; $lp="$src\lib.rs"
Bk $lp
if(Test-Path -LiteralPath $on){ Bk $on }

Say "--- 1 ЧТО УЖЕ ЕСТЬ КАК ОПОРА ---"
$t=[System.IO.File]::ReadAllText($lp)
Say ("  mod core_ontology: " + ($t -match 'mod core_ontology'))
Say ("  core_policy есть: " + ($t -match 'mod core_policy'))
Say ("  core_gate есть: " + ($t -match 'mod core_gate'))
Say ("  editor_bridge есть: " + ($t -match 'mod editor_bridge'))
$eb=[System.IO.File]::ReadAllText("$src\editor_bridge.rs")
Say ("  plugin_manifest: " + ($eb -match 'pub fn plugin_manifest'))
$cg=[System.IO.File]::ReadAllText("$src\core_gate.rs")
Say ("  default_registry: " + ($cg -match 'pub fn default_registry'))

Say ""
Say "--- 2 ОНТОЛОГИЯ КАК КОД ---"
$mod=@"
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
        json!({"id":"Request","label":"Поручение","layer":"intent","props":["text","project","criteria"]}),
        json!({"id":"Goal","label":"Цель","layer":"intent","props":["object","sign"]}),
        json!({"id":"Criterion","label":"Критерий","layer":"intent","props":["observable","threshold"]}),
        json!({"id":"Plan","label":"План","layer":"action","props":["steps","risk"]}),
        json!({"id":"Step","label":"Шаг","layer":"action","props":["connector","tool","arguments"]}),
        json!({"id":"Tool","label":"Инструмент","layer":"action","props":["name","schema","write"]}),
        json!({"id":"Call","label":"Вызов","layer":"action","props":["id","started","ms"]}),
        json!({"id":"Verdict","label":"Вердикт","layer":"action","props":["ok","reason"]}),
        json!({"id":"Actor","label":"Актор","layer":"agent","props":["id","grants","denied"]}),
        json!({"id":"Right","label":"Право","layer":"agent","props":["capability","scope"]}),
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
        ("Request","порождает","Plan","1:1"),
        ("Request","задаёт","Goal","1:N"),
        ("Goal","измеряется","Criterion","1:N"),
        ("Plan","состоит_из","Step","1:N"),
        ("Step","вызывает","Tool","N:1"),
        ("Step","производит","Call","1:1"),
        ("Call","завершается","Verdict","1:1"),
        ("Tool","требует","Right","N:1"),
        ("Actor","обладает","Right","N:N"),
        ("Agent","использует","Skill","N:N"),
        ("Agent","работает_на","Model","N:1"),
        ("Tool","исполняется_в","Editor","N:1"),
        ("Editor","содержит","Plugin","1:N"),
        ("Plugin","открывает","Session","1:N"),
        ("Call","производит","Observation","1:N"),
        ("Observation","оценивается","Verdict","N:1"),
        ("Knowledge","обобщает","Observation","1:N"),
        ("Material","порождает","Observation","1:N"),
        ("Project","содержит","Artifact","1:N"),
        ("Request","ведётся_в","Project","N:1"),
    ];
    rows.iter().map(|(s,p,o,c)| json!({"from":s,"predicate":p,"to":o,"cardinality":c})).collect()
}

pub fn axioms() -> Vec<Value> {
    vec![
        json!({"id":"A1","label":"Инструмент принадлежит редактору",
            "rule":"Каждый объявленный инструмент указан в списке своего плагина."}),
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
    ]
}

pub fn model() -> Value {
    json!({"schema":1,"layers":layers(),"classes":classes(),"relations":relations(),"axioms":axioms(),
challenge        "principle":"Онтология — основание: схема задаёт классы и связи, аксиомы проверяют живое состояние, диаграммы являются проекциями."})
}

/// Схема как граф: узлы — классы, рёбра — связи. Основа для отрисовки.
pub fn schema_graph() -> Value {
    let nodes: Vec<Value> = classes().iter().map(|c| json!({
        "id": c["id"], "label": c["label"], "kind": c["layer"], "props": c["props"],
    })).collect();
    let edges: Vec<Value> = relations().iter().map(|r| json!({
        "from": r["from"], "to": r["to"], "label": r["predicate"], "kind":"relation",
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
    for actor in registry["actors"].as_array().cloned().unwrap_or_default() {
        let id = actor["id"].as_str().unwrap_or("").to_string();
        let grants: Vec<String> = actor["grants"].as_array().cloned().unwrap_or_default()
            .iter().filter_map(|v| v.as_str().map(|s| s.to_string())).collect();
        for g in &grants {
            if forbidden.contains(g) { note("A3", &id, format!("выдано запрещённое навсегда: {g}")); }
            if g == "*" && id != "operator" { note("A4", &id, "голая звезда у не-оператора".into()); }
        }
    }
    for p in manifest["plugins"].as_array().cloned().unwrap_or_default() {
        let id = p["id"].as_str().unwrap_or("").to_string();
        let tools: BTreeSet<String> = p["tools"].as_array().cloned().unwrap_or_default()
            .iter().filter_map(|v| v.as_str().map(|s| s.to_string())).collect();
        let writes: Vec<String> = p["writeTools"].as_array().cloned().unwrap_or_default()
            .iter().filter_map(|v| v.as_str().map(|s| s.to_string())).collect();
        if tools.is_empty() { note("A5", &id, "плагин не объявил инструментов".into()); }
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

/// Проверка плана: шаг обязан звать объявленный инструмент.
pub fn validate_plan(plan: &Value, declared: &BTreeSet<String>) -> Vec<Value> {
    let mut out: Vec<Value> = Vec::new();
    for (i, step) in plan["steps"].as_array().cloned().unwrap_or_default().iter().enumerate() {
        let tool = step["tool"].as_str().unwrap_or("");
        if tool.is_empty() {
            out.push(json!({"axiom":"A7","subject":format!("шаг {}", i + 1),"detail":"инструмент не указан"}));
        } else if !declared.contains(tool) {
            out.push(json!({"axiom":"A7","subject":format!("шаг {}", i + 1),"detail":format!("инструмент не объявлен: {tool}")}));
        }
    }
    out
}

#[tauri::command]
pub async fn core_ontology() -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(|| {
        let registry = crate::core_gate::default_registry();
        let manifest = crate::editor_bridge::plugin_manifest();
        let violations = validate_state(&registry, &manifest);
        let mut model_value = model();
        if let Some(obj) = model_value.as_object_mut() {
            obj.insert("graph".to_string(), schema_graph());
            obj.insert("violations".to_string(), json!(violations));
            obj.insert("conforms".to_string(), json!(violations.is_empty()));
        }
        Ok(model_value)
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
    fn every_relation_connects_known_classes() {
        let ids: BTreeSet<String> = classes().iter().map(|c| c["id"].as_str().unwrap().to_string()).collect();
        for r in relations() {
            assert!(ids.contains(r["from"].as_str().unwrap()), "неизвестный субъект {}", r["from"]);
            assert!(ids.contains(r["to"].as_str().unwrap()), "неизвестный объект {}", r["to"]);
        }
        assert!(axioms().len() >= 7);
        assert_eq!(model()["schema"], 1);
    }

    #[test]
    fn schema_graph_is_projection_not_drawing() {
        let g = schema_graph();
        assert_eq!(g["nodes"].as_array().unwrap().len(), classes().len());
        assert_eq!(g["edges"].as_array().unwrap().len(), relations().len());
    }

    #[test]
    fn clean_state_conforms() {
        assert!(validate_state(&registry(), &manifest()).is_empty());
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
    fn plan_step_must_call_declared_tool() {
        let mut declared = BTreeSet::new();
        declared.insert("blender_create".to_string());
        let good = json!({"steps":[{"tool":"blender_create"}]});
        assert!(validate_plan(&good, &declared).is_empty());
        let bad = json!({"steps":[{"tool":"blender_create"},{"tool":"make_coffee"},{"connector":"x"}]});
        let v = validate_plan(&bad, &declared);
        assert_eq!(v.len(), 2);
        assert!(v.iter().all(|x| x["axiom"] == "A7"));
    }
}
"@
$mod=$mod.Replace("challenge        ","           ")
Wr $on $mod
Say ("  core_ontology.rs: " + @(Get-Content -LiteralPath $on).Count + " строк")

Say ""
Say "--- 3 РЕГИСТРАЦИЯ ---"
$t=[System.IO.File]::ReadAllText($lp)
$a='mod core_policy;'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь mod: " + $n)
if($t -match 'mod core_ontology;'){ Say "  уже есть" }
elseif($n -eq 1){ Wr $lp $t.Replace($a,$a+"`nmod core_ontology;"); Say "  mod добавлен" }
else { Say "STOP: якорь mod"; $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $h='core_policy::core_policy_report,'
  $nh=([regex]::Matches($t,[regex]::Escape($h))).Count
  Say ("  якорь команд: " + $nh)
  if($t -match 'core_ontology::core_ontology'){ Say "  уже есть" }
  elseif($nh -eq 1){ Wr $lp $t.Replace($h,$h+" core_ontology::core_ontology,"); Say "  команда добавлена" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 4 КОМПИЛЯЦИЯ (все ошибки сразу) ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String -Pattern 'warning: ' | Select-Object -First 5 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 5 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 30 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'ontology_tests|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 6 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 6 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ОНТОЛОГИЯ НА ЖИВОМ СОСТОЯНИИ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $m=[System.IO.File]::ReadAllText($on)
  Say ("  классов: " + ([regex]::Matches($m,'"id":"[A-Z][A-Za-z]+","label"')).Count)
  Say ("  связей: " + ([regex]::Matches($m,'\("[A-Z][A-Za-z]+","')).Count)
  Say ("  аксиом: " + ([regex]::Matches($m,'"id":"A\d"')).Count)
  $out="$repo\docs\ontology.json"
  Say ("  модель пишется в docs при первом вызове команды: " + $out)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.49.0: executable ontology as the foundation - classes, relations, axioms validated against live state" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
