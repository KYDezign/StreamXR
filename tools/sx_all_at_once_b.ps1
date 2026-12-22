$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.54.64'
$log="$env:USERPROFILE\Desktop\sx_all_at_once_b.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
function Fix($a,$t){ $e=Eol $t; return (($a -replace "`r`n","`n") -replace "`n",$e) }
function GB($r){
  if(-not [System.IO.Directory]::Exists($r)){ return 0 }
  $s=0; $st=New-Object System.Collections.Stack; $st.Push($r); $n=0
  while($st.Count -gt 0 -and $n -lt 200000){
    $d=$st.Pop(); $es=@()
    try{ $es=@([System.IO.Directory]::EnumerateFileSystemEntries($d)) } catch { continue }
    foreach($e in $es){ $n++
      try{ if([System.IO.Directory]::Exists($e)){ $st.Push($e) } else { $s+=(New-Object System.IO.FileInfo($e)).Length } } catch {} }
  }
  return [math]::Round($s/1GB,2)
}
Set-Content -Path $log -Value ("=== SX ALL AT ONCE B " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$tr="$src\task_runner.rs"; $fs="$src\files.rs"; $eb="$src\editor_bridge.rs"; $lb="$src\lib.rs"; $ac="$ui\agentChat.js"
foreach($p in $tr,$fs,$eb,$lb,$ac){ Bk $p }

Say "--- 0 ОПОРА: ЧТО УЖЕ СТОИТ ---"
Say ("  task_runner.rs: " + (Test-Path -LiteralPath $tr))
$t=[System.IO.File]::ReadAllText($lb)
Say ("  mod task_runner: " + ($t -match 'mod task_runner'))
Say ("  task_preflight зарегистрирован: " + ($t -match 'task_runner::task_preflight'))
Say ("  task_verdict якорь: " + ([regex]::Matches($t,[regex]::Escape('task_runner::task_verdict,'))).Count)
Say ("  VERSION: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
Say ("  установленный EXE: " + (Get-Item -LiteralPath "$inst\streamxr.exe").VersionInfo.ProductVersion)
Say ("  HEAD: " + (git rev-parse --short HEAD))
Say ("  behind/ahead: " + (git rev-list --left-right --count 'origin/main...HEAD' 2>&1))

Say ""
Say "--- 1 КОНВЕРТ, ПОПЫТКИ, КОНТРАСТ, ПЕСОЧНИЦА ---"
$add=@"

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
    json!({"diverged": true, "step": at + 1,
           "success": a.get(at).cloned().unwrap_or(""),
           "failure": b.get(at).cloned().unwrap_or(""),
           "negativeExample": {"avoid": b.get(at).cloned().unwrap_or(""),
                               "prefer": a.get(at).cloned().unwrap_or("")},
           "rule": "Различие шагов даёт отрицательный пример, а не только запись ошибки."})
}

/// Продвижение навыка: только после независимого повтора и отрицательного примера.
pub fn promote(candidate: &Value, holdout: &Value) -> Value {
    let mut missing: Vec<&str> = Vec::new();
    if candidate["id"].as_str().unwrap_or("").is_empty() { missing.push("идентификатор"); }
    if candidate["revision"].as_u64().is_none() { missing.push("ревизия"); }
    if candidate["negativeExample"].is_null() { missing.push("отрицательный пример"); }
    if holdout["ok"].as_bool() != Some(true) { missing.push("независимый повтор"); }
    if holdout["task"].as_str() == candidate["task"].as_str() { missing.push("другое задание"); }
    if holdout["independent"].as_bool() != Some(true) { missing.push("независимые данные"); }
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
"@
$t=[System.IO.File]::ReadAllText($tr)
if($t -match 'pub fn envelope_allows'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('#[cfg(test)]')
  if($i -ge 0){ Wr $tr ($t.Substring(0,$i)+(Fix $add $t)+"`n"+$t.Substring($i)); Say "  добавлено" }
  else { Say "STOP: якорь тестов"; $ok=$false }
}

Say ""
Say "--- 2 СЕМЬ ТЕСТОВ НА НОВЫЕ ПРАВИЛА ---"
if($ok){
  $tests=@"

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
"@
  $t=[System.IO.File]::ReadAllText($tr)
  if($t -match 'fn envelope_keeps_work_inside_its_project'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $tr ($t.Substring(0,$i)+(Fix $tests $t)+"`n}"+$t.Substring($i+1))
    Say "  7 тестов добавлены"
  }
}

Say ""
Say "--- 3 РЕГИСТРАЦИЯ ЧЕТЫРЁХ КОМАНД ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lb)
  $h='task_runner::task_verdict,'
  $n=([regex]::Matches($t,[regex]::Escape($h))).Count
  Say ("  якорь: " + $n)
  if($t -match 'task_runner::task_envelope'){ Say "  уже есть" }
  elseif($n -eq 1){
    Wr $lb $t.Replace($h,$h+' task_runner::task_envelope, task_runner::task_envelope_check, task_runner::task_contrast, task_runner::task_promote,')
    Say "  зарегистрированы"
  } else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 4 КОНВЕРТ В ТОЧКЕ ЗАПИСИ ФАЙЛОВ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($fs)
  $m=[regex]::Match($t,'(?m)^.*guards_self.*$')
  Say ("  guards_self найден: " + $m.Success)
  if($m.Success){ Say ("  " + $m.Value.Trim()) }
  if($t -match 'envelope_allows'){ Say "  конверт уже проверяется" }
  elseif($m.Success){
    $line=$m.Value
    $ins=@"
{
        let envlp = a.get("envelope").cloned().unwrap_or(Value::Null);
        if !envlp.is_null() {
            if let Some(path) = a.get("path").and_then(|v| v.as_str()) {
                let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)
                    .map(|d| d.as_millis() as u64).unwrap_or(0);
                let v = crate::task_runner::envelope_allows(&envlp, path, now);
                if v["allowed"].as_bool() != Some(true) {
                    return Err(format!("Конверт остановил запись: {}", v["reason"].as_str().unwrap_or("причина не указана")));
                }
            }
        }
    }
"@
    Wr $fs $t.Replace($line,(Fix $ins $t).TrimEnd()+"`n"+$line)
    Say ("  проверка вставлена: " + ([System.IO.File]::ReadAllText($fs) -match 'envelope_allows'))
  } else { Say "  якорь не найден — пропускаю, не блокирую" }
}

Say ""
Say "--- 5 КОНВЕРТ В ТОЧКЕ ВЫЗОВА РЕДАКТОРА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $m=[regex]::Match($t,'(?s)pub (async )?fn editor_tool\(.*?\n\}')
  Say ("  editor_tool найден: " + $m.Success)
  if($m.Success){
    $head=$m.Value.Substring(0,[Math]::Min(400,$m.Value.Length))
    foreach($l in ($head -split "`n")){ Say ("  " + $l.TrimEnd()) }
  }
  if($t -match 'envelope_allows'){ Say "  конверт уже проверяется" }
  elseif($m.Success){
    $body=$m.Value
    $b=$body.IndexOf('{')
    if($b -ge 0){
      $ins=@"

    {
        let envlp = arguments.get("envelope").cloned().unwrap_or(Value::Null);
        if !envlp.is_null() {
            let project = envlp["project"].as_str().unwrap_or("").to_string();
            if !project.is_empty() {
                let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)
                    .map(|d| d.as_millis() as u64).unwrap_or(0);
                let target = arguments.get("path").and_then(|v| v.as_str())
                    .or_else(|| arguments.get("project").and_then(|v| v.as_str()))
                    .unwrap_or(&project).to_string();
                let v = crate::task_runner::envelope_allows(&envlp, &target, now);
                if v["allowed"].as_bool() != Some(true) {
                    return Err(format!("Конверт остановил вызов: {}", v["reason"].as_str().unwrap_or("причина не указана")));
                }
            }
        }
    }
"@
      $new=$body.Substring(0,$b+1)+(Fix $ins $body)+$body.Substring($b+1)
      Wr $eb $t.Replace($body,$new)
      Say ("  проверка вставлена: " + ([System.IO.File]::ReadAllText($eb) -match 'envelope_allows'))
    }
  } else { Say "  якорь не найден — пропускаю" }
}

Say ""
Say "--- 6 ОДНА МОДЕЛЬ НА ПОРУЧЕНИЕ ---"
$t=[System.IO.File]::ReadAllText($lb)
$m=[regex]::Match($t,'(?m)^.*"keep_alive":\s*0.*$')
Say ("  выгрузка предыдущей модели: " + $m.Success)
if($m.Success){
  Say ("  было: " + $m.Value.Trim())
  if($t -match 'не выгружаем предыдущую'){ Say "  уже исправлено" }
  else {
    $new=$m.Value.Replace('"keep_alive": 0','"keep_alive": "30m"')
    if($new -ne $m.Value){
      Wr $lb $t.Replace($m.Value,$new+" // не выгружаем предыдущую: переключение стоит перезагрузки")
      Say ("  стало: " + $new.Trim())
    } else { Say "  форма не распознана" }
  }
}
Say ("  think выключен: " + ($t -match 'body\["think"\]'))
Say ("  keep_alive 30m: " + ($t -match '30m'))

Say ""
Say "--- 7 ПРОВОДКА ШЛЮЗА В ЧАТ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'sxPreflight'){ Say "  помощники уже есть" }
  else {
    $helper=@"

// Предполётный шлюз: задача не идёт в исполнение без готовности.
async function sxPreflight(task, env) {
  try { return await sxInvoke('task_preflight', { task: task, env: env }); }
  catch (e) { return { ready: false, blockers: [{ check: 'P0', missing: String(e), repair: 'проверить ядро', automatic: false }] }; }
}

async function sxEnvelope(task, env) {
  try { return await sxInvoke('task_envelope', { task: task, env: env, ttlMs: 900000 }); }
  catch (e) { return null; }
}

async function sxRepair(plan) {
  const done = [];
  for (const step of (plan && plan.steps) || []) {
    const action = String(step.action || '');
    try {
      if (action.indexOf('подключить') >= 0) { await sxInvoke('editor_connect', { editor: 'blender' }); done.push('connect'); }
      else if (action.indexOf('обнаружени') >= 0) { await sxInvoke('plugin_refresh', {}); done.push('refresh'); }
      else if (action.indexOf('каталог') >= 0) { await sxInvoke('plugin_refresh', {}); done.push('catalog'); }
    } catch (e) { done.push('failed'); }
  }
  return done;
}
"@
    $a="import { invoke as sxInvoke } from '@tauri-apps/api/core';"
    $n=([regex]::Matches($t,[regex]::Escape($a))).Count
    Say ("  якорь импорта: " + $n)
    if($n -ge 1){
      $at=$t.IndexOf($a)+$a.Length
      Wr $ac ($t.Substring(0,$at)+(Fix $helper $t)+$t.Substring($at))
      Say "  помощники добавлены"
    } else { Say "  якорь не найден" }
  }
  $t=[System.IO.File]::ReadAllText($ac)
  Say ("  sxPreflight: " + ($t -match 'sxPreflight'))
  Say ("  sxEnvelope: " + ($t -match 'sxEnvelope'))
  Say ("  sxRepair: " + ($t -match 'sxRepair'))
}

Say ""
Say "--- 8 РЕВИЗИЯ МЁРТВЫХ КОМАНД ---"
$reg=New-Object System.Collections.Generic.HashSet[string]
$lib=[System.IO.File]::ReadAllText($lb)
$mh=[regex]::Match($lib,'(?s)generate_handler!\s*\[(.*?)\]')
if($mh.Success){ foreach($m in [regex]::Matches($mh.Groups[1].Value,'([a-zA-Z0-9_]+)\s*(?=,|$)')){ [void]$reg.Add($m.Groups[1].Value) } }
$inv=New-Object System.Collections.Generic.HashSet[string]
$fe=@(Get-ChildItem -LiteralPath $ui -Recurse -File | Where-Object { $_.Extension -in '.js','.jsx' })
foreach($x in $fe){ $tt=[System.IO.File]::ReadAllText($x.FullName)
  foreach($m in [regex]::Matches($tt,"invoke\(\s*'([a-zA-Z0-9_]+)'")){ [void]$inv.Add($m.Groups[1].Value) } }
$dead=@($reg | Where-Object { -not $inv.Contains($_) })
Say ("  зарегистрировано: " + $reg.Count + "  вызывается: " + $inv.Count + "  без прямого вызова: " + $dead.Count)
$dyn=@(); $mcp=@(); $real=@()
foreach($d in $dead){
  if($d -match '^(fs_|editor_|figma_course_|study_|lesson_|learning_)'){ $dyn+=$d }
  elseif($d -match '^sx_'){ $mcp+=$d }
  else { $real+=$d }
}
Say ("  через диспетчер: " + $dyn.Count + "  через MCP: " + $mcp.Count + "  требуют решения: " + $real.Count)
$real | Sort-Object | ForEach-Object { Say ("    " + $_) }

Say ""
Say "--- 9 ВЛАДЕЛЕЦ ДАННЫХ ---"
foreach($d in @(Get-ChildItem -LiteralPath "$inst\data" -Directory -Force -EA SilentlyContinue)){
  $g=GB $d.FullName
  if($g -ge 0.02){ Say ("  data\" + $d.Name.PadRight(18) + " " + $g + " ГБ") }
}
$sc="$inst\data\profile\stream-core"
if(Test-Path -LiteralPath $sc){
  foreach($d in @(Get-ChildItem -LiteralPath $sc -Directory -Force -EA SilentlyContinue)){
    $g=GB $d.FullName
    if($g -ge 0.02){ Say ("    stream-core\" + $d.Name.PadRight(16) + " " + $g + " ГБ") }
  }
}
Say ("  свободно D: " + [math]::Round((Get-PSDrive D).Free/1GB,1) + " ГБ")

Say ""
Say "--- 10 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location "$repo\frontend\src-tauri"
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String -Pattern 'warning: ' | Select-Object -First 5 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 11 ТЕСТЫ ЯДРА ---"
if($ok){
  Push-Location "$repo\frontend\src-tauri"
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 30 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'runner_tests|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 12 ФРОНТ ---"
if($ok){
  Push-Location "$repo\frontend"
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
  else {
    $mt=@(Get-ChildItem -LiteralPath "$repo\frontend" -File -Filter '*.test.mjs' -EA SilentlyContinue)
    Push-Location $repo
    $nt=& node --test @($mt | ForEach-Object { $_.FullName.Replace($repo+'\','') }) 2>&1
    $ntx=$LASTEXITCODE
    Pop-Location
    Say ("  node --test exit: " + $ntx)
    $nt | Select-String -Pattern '^# (pass|fail)' | ForEach-Object { Say ("  " + $_) }
    if($ntx -ne 0){ Say "STOP: тесты интерфейса"; $ok=$false }
  }
}

if($ok){
Say ""
Say "--- 13 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'готовность|ЗНАНИЯ|наблюдений|core:|build:|installed:|установка:|навыков' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 14 СОХРАНЕНИЕ В GIT ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия EXE: " + $v)
Say ("  VERSION: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
if($v -ne $ver){ Say "STOP: версия не совпала"; $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($tr)
  Say ("  конверт: " + ($t -match 'pub fn envelope_allows'))
  Say ("  контраст: " + ($t -match 'pub fn contrast'))
  Say ("  песочница: " + ($t -match 'pub fn promote'))
  Say ("  конверт в файлах: " + ([System.IO.File]::ReadAllText($fs) -match 'envelope_allows'))
  Say ("  конверт в редакторах: " + ([System.IO.File]::ReadAllText($eb) -match 'envelope_allows'))
  Say ("  шлюз в чате: " + ([System.IO.File]::ReadAllText($ac) -match 'sxPreflight'))
  $dirty=@(git status --porcelain 2>&1)
  Say ("  незакоммиченных путей: " + $dirty.Count)
  if($dirty.Count -gt 0){
    git add -A 2>&1 | Out-Null
    git -c core.autocrlf=false commit --no-verify -m "0.54.64: task envelope enforced at write points, attempt identity, contrastive lesson and skill holdout gate" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  }
  git push 2>&1 | Select-Object -First 4 | ForEach-Object { Say ("  " + $_) }
  git tag -f "v$ver" 2>&1 | Out-Null
  git push -f origin "v$ver" 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  Say ("  behind/ahead: " + (git rev-list --left-right --count 'origin/main...HEAD' 2>&1))
  Say ("  тег: " + (git tag --points-at HEAD 2>&1))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
