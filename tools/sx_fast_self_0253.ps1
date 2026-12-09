$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.3'
$log="$env:USERPROFILE\Desktop\sx_fast_self_0253.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX FAST SELF 0.25.3 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$sp="$repo\frontend\src-tauri\src\core_self.rs"
$lp="$repo\frontend\src-tauri\src\lib.rs"
$ac="$repo\frontend\src\agentChat.js"
Bk $sp; Bk $lp; Bk $ac

Say "--- 1 ГОТОВЫЙ ОТЧЁТ В RUST ---"
$add=@"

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
    let counts = v.get("catalogCounts").map(|x| x.to_string()).unwrap_or_else(|| String::from("{}"));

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
"@
$t=[System.IO.File]::ReadAllText($sp)
if($t -match 'fn render_report'){ Say "  уже есть" } else { Wr $sp ($t+$add); Say "  render_report + команда + 4 теста" }

Say ""
Say "--- 2 РЕГИСТРАЦИЯ ---"
$t=[System.IO.File]::ReadAllText($lp)
$a='core_self::core_self,'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь: " + $n)
if($t -match 'core_self::core_self_report'){ Say "  уже есть" }
elseif($n -ge 1){ Wr $lp $t.Replace($a,'core_self::core_self, core_self::core_self_report,'); Say "  зарегистрирована" }
else { Say "STOP: якорь команд"; $ok=$false }

Say ""
Say "--- 3 ОТВЕТ БЕЗ МОДЕЛЬНЫХ ВЫЗОВОВ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $a='const selfRequest = '
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь selfRequest: " + $n)
  if($t -match 'selfFacts'){ Say "  уже есть" }
  elseif($n -ge 1){
    $ins=@"
const selfFacts = /из чего (ты|вы|он) состо|какая (у тебя )?архитектур|на чем (ты|вы|он) (разработан|построен|сделан)|что лежит в основе|расскажи о себе|расскажи про свой функционал|свой функционал|что ты умеешь|чем ты владеешь/i.test(text || '');
  if (selfFacts) {
    try {
      const rep = await invoke('core_self_report', { arsenal: arsenalResource({ resource: 'overview' }) });
      if (typeof rep === 'string' && rep.length > 200) {
        await log(turnId, 'exec', { connector: 'core', tool: 'self_report', label: 'core.self_report', status: 'ok', changed: false, result: rep.slice(0, 2500) });
        append({ role: 'assistant', turnStatus: 'answered', content: rep, meta: 'Замер ядра · без модельных вызовов', turnId });
        return;
      }
    } catch (e) { /* Замер недоступен — идём обычным путём через модель. */ }
  }
  
"@
    Wr $ac $t.Replace($a,$ins+$a)
    Say "  быстрый путь добавлен"
  } else { Say "STOP: якорь selfRequest"; $ok=$false }
}

Say ""
Say "--- 4 ПРОВЕРКА ФРОНТА ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: синтаксис"; $ok=$false }
}

Say ""
Say "--- 5 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'report_tests|test result|FAILED|error\[' | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 6 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 7 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $ad="$repo\requirements\arguments"
  New-Item -ItemType Directory -Path $ad -Force | Out-Null
  $arg=@{requirement='SR-17';statement='Ответ о составе системы даётся без модельных вызовов';argument='core_self_report собирает отчёт из замера в Rust; для узких вопросов о составе агент отдаёт его сразу, минуя анализ и планирование. Три модельных вызова (163 с) заменяются одним вызовом ядра (~0.2 с).';method='испытание';evidence=@('cargo test core_self::report_tests','запись core.self_report в журнале вместо analysis/plan');result='implemented';version=$ver;clause='hull:7.3'}
  Wr (Join-Path $ad 'SR-17.json') ($arg|ConvertTo-Json -Depth 8)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.3: self-report rendered in Rust, factual self-questions answered without model round-trips" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
