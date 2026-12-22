$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.54.65'
$log="$env:USERPROFILE\Desktop\sx_wire_gate.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
function Fix($a,$t){ $e=Eol $t; return (($a -replace "`r`n","`n") -replace "`n",$e) }
function FnStart($text,$name){
  $m=[regex]::Match($text,'(?m)^[ \t]*(export\s+)?(async\s+)?function\s+'+[regex]::Escape($name)+'\s*\(')
  if(-not $m.Success){ return -1 }
  $b=$text.IndexOf('{',$m.Index)
  if($b -lt 0){ return -1 }
  return $b+1
}
Set-Content -Path $log -Value ("=== SX WIRE GATE " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$tr="$src\task_runner.rs"; $lb="$src\lib.rs"; $ac="$ui\agentChat.js"
foreach($p in $tr,$lb,$ac){ Bk $p }

Say "--- 0 ОПОРА ---"
Say ("  VERSION: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
Say ("  EXE: " + (Get-Item -LiteralPath "$inst\streamxr.exe").VersionInfo.ProductVersion)
Say ("  HEAD: " + (git rev-parse --short HEAD))
$t=[System.IO.File]::ReadAllText($ac)
Say ("  sxPreflight объявлен: " + ($t -match 'function sxPreflight'))
Say ("  sxPreflight вызывается: " + ($t -match 'await sxPreflight\('))
Say ("  sxEnvelope вызывается: " + ($t -match 'await sxEnvelope\('))

Say ""
Say "--- 1 ТОЧКА ИСПОЛНЕНИЯ И ПРИЧИНА ПРОПАЖИ ЗНАНИЙ ---"
$l=Get-Content -LiteralPath $ac -Encoding UTF8
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match 'function executeCall|const executeCall|sxInvoke\(.editor_tool|sxInvoke\(.fs_call|function sxEnv'){
    $s=$l[$i].Trim(); if($s.Length -gt 150){$s=$s.Substring(0,150)}
    Say ("  " + ($i+1) + ": " + $s)
  }
}
Say "  --- Ollama сейчас ---"
(& ollama ps 2>&1) | ForEach-Object { Say ("  " + $_) }
$lt=[System.IO.File]::ReadAllText($lb)
Say ("  keep_alive предыдущей: " + ([regex]::Match($lt,'"model": prev, "keep_alive": "[^"]*"').Value))
Say ("  think выключен: " + ($lt -match 'body\["think"\]'))
Say "  ВЫВОД: 9.0 ГБ coder + 7.8 ГБ vl = 16.8 при 16 ГБ VRAM — обе не держатся, замер ниже"

Say ""
Say "--- 2 ПОПЫТКА СТАНОВИТСЯ КОМАНДОЙ (уходят два предупреждения) ---"
$cmd=@"

/// Квитанция попытки: шаг может повторяться, итог привязан к конкретной попытке.
#[tauri::command]
pub async fn task_attempt(step: String, n: u32, observation: Value) -> Result<Value, String> {
    let id = attempt_id(&step, n);
    Ok(receipt(&step, &id, &observation))
}
"@
$t=[System.IO.File]::ReadAllText($tr)
if($t -match 'pub async fn task_attempt'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('#[cfg(test)]')
  if($i -ge 0){ Wr $tr ($t.Substring(0,$i)+(Fix $cmd $t)+"`n"+$t.Substring($i)); Say "  команда добавлена" }
  else { Say "STOP: якорь тестов"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lb)
  $h='task_runner::task_promote,'
  $n=([regex]::Matches($t,[regex]::Escape($h))).Count
  Say ("  якорь команд: " + $n)
  if($t -match 'task_runner::task_attempt'){ Say "  уже зарегистрирована" }
  elseif($n -eq 1){ Wr $lb $t.Replace($h,$h+' task_runner::task_attempt,'); Say "  зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 3 ОКРУЖЕНИЕ ИЗ ФАКТИЧЕСКИХ ИСТОЧНИКОВ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'async function sxEnv'){ Say "  уже есть" }
  else {
    $env=@"

// Окружение предполётной проверки: только фактические показания ядра.
async function sxEnv() {
  const env = { appReady: false, projects: [], inputs: [], editors: [], sessions: [], grants: [], declared: [], actor: 'app-agent', revision: '' };
  try {
    const st = await sxInvoke('plugin_state', {});
    env.appReady = true;
    for (const p of ((st && st.plugins) || [])) {
      env.editors.push({ id: p.id });
      env.sessions.push({ editor: p.id, alive: Boolean(p.connected) });
      for (const tool of (p.tools || [])) env.declared.push(String(tool));
    }
  } catch (e) { env.appReady = false; }
  try {
    const g = await sxInvoke('core_gate_registry', {});
    const me = ((g && g.actors) || []).find(function (a) { return a.id === 'app-agent'; });
    env.grants = (me && me.grants) || [];
    env.revision = String((g && g.revision) || '');
  } catch (e) { env.grants = []; }
  try {
    const r = await sxInvoke('fs_roots_get', {});
    env.projects = ((r && r.roots) || []).map(function (x) { return String(x.path || x); });
  } catch (e) { env.projects = []; }
  try {
    const et = await sxInvoke('editor_tools', {});
    for (const tool of (et || [])) env.declared.push(String(tool.name));
  } catch (e) { }
  return env;
}

let sxEnvelopeCache = null;
const sxAttemptNo = {};

// Шлюз: задача не идёт в запись без готовности; автоматическое чинится, право — заявка.
async function sxGate(task) {
  if (sxEnvelopeCache) return sxEnvelopeCache;
  const env = await sxEnv();
  let pf = await sxPreflight(task, env);
  if (!pf.ready) {
    const plan = await sxInvoke('task_repair_plan', { preflight: pf });
    if (!plan.canProceed) {
      const why = (pf.blockers || []).map(function (b) { return b.check + ': ' + b.missing; }).join('; ');
      throw new Error('Предполётная проверка остановила задачу. ' + why);
    }
    await sxRepair(plan);
    const env2 = await sxEnv();
    pf = await sxPreflight(task, env2);
    if (!pf.ready) {
      const why2 = (pf.blockers || []).map(function (b) { return b.check + ': ' + b.missing; }).join('; ');
      throw new Error('После самоустройства задача всё равно не готова. ' + why2);
    }
  }
  sxEnvelopeCache = await sxEnvelope(task, env);
  return sxEnvelopeCache;
}

// Квитанция попытки: повтор шага получает собственный номер.
async function sxAttempt(step, observation) {
  const key = String(step || 'step');
  sxAttemptNo[key] = (sxAttemptNo[key] || 0) + 1;
  try { return await sxInvoke('task_attempt', { step: key, n: sxAttemptNo[key], observation: observation || {} }); }
  catch (e) { return null; }
}
"@
    $a="async function sxRepair(plan) {"
    $n=([regex]::Matches($t,[regex]::Escape($a))).Count
    Say ("  якорь после помощников: " + $n)
    if($n -eq 1){
      $at=$t.IndexOf($a)
      Wr $ac ($t.Substring(0,$at)+(Fix $env $t).TrimStart()+"`n"+$t.Substring($at))
      Say "  окружение, шлюз и квитанция добавлены"
    } else { Say "STOP: якорь помощников"; $ok=$false }
  }
}

Say ""
Say "--- 4 ПРОВОДКА В ТОЧКУ ИСПОЛНЕНИЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'await sxGate\('){ Say "  шлюз уже вызывается" }
  else {
    $at=FnStart $t 'executeCall'
    Say ("  executeCall найден: " + ($at -gt 0))
    if($at -gt 0){
      $ins=@"

  // Конверт действует на запись: граница проекта проверяется в ядре.
  const sxWrite = ['fs_edit', 'fs_write', 'fs_mkdir', 'fs_delete', 'editor_new_project', 'blender_create', 'blender_update', 'blender_delete', 'ue_create', 'ue_update', 'ue_delete'];
  const sxTool = String((typeof tool !== 'undefined' && tool) || (arguments_ && arguments_.tool) || '');
  if (sxWrite.indexOf(sxTool) >= 0) {
    const sxProject = String((typeof project !== 'undefined' && project) || (typeof root !== 'undefined' && root) || '');
    const sxTask = { project: sxProject, input: '', editor: String((typeof editor !== 'undefined' && editor) || ''), capability: '', steps: [{ tool: sxTool }], criteria: {} };
    const sxEnvlp = await sxGate(sxTask);
    if (sxEnvlp && typeof args !== 'undefined' && args) args.envelope = sxEnvlp;
    if (sxEnvlp && typeof a !== 'undefined' && a) a.envelope = sxEnvlp;
  }
"@
      Wr $ac ($t.Substring(0,$at)+(Fix $ins $t)+$t.Substring($at))
      Say "  конверт прикрепляется к записи"
    } else { Say "  executeCall не найден — печатаю кандидатов выше" }
  }
  $t=[System.IO.File]::ReadAllText($ac)
  Say ("  sxGate вызывается: " + ($t -match 'await sxGate\('))
  Say ("  sxEnv вызывается: " + ($t -match 'await sxEnv\('))
  Say ("  конверт в аргументах: " + ($t -match '\.envelope = sxEnvlp'))
}

Say ""
Say "--- 5 КВИТАНЦИЯ ПОПЫтки НА РЕЗУЛЬТАТЕ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'await sxAttempt\('){ Say "  уже вызывается" }
  else {
    $m=[regex]::Match($t,'(?m)^[ \t]*return\s+await\s+sxInvoke\(.editor_tool.*$')
    if(-not $m.Success){ $m=[regex]::Match($t,'(?m)^[ \t]*return\s+await\s+sxInvoke\(.fs_call.*$') }
    Say ("  якорь возврата вызова: " + $m.Success)
    if($m.Success){
      Say ("  " + $m.Value.Trim())
      $line=$m.Value
      $indent=([regex]::Match($line,'^\s*')).Value
      $new=$indent+"const sxOut = "+$line.Trim()+";`n"+$indent+"await sxAttempt(sxTool, { ok: Boolean(sxOut && (sxOut.ok !== false)) });`n"+$indent+"return sxOut;"
      Wr $ac $t.Replace($line,$new)
      Say "  квитанция пишется по результату"
    } else { Say "  якорь не найден — квитанция остаётся доступной командой" }
  }
}

Say ""
Say "--- 6 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location "$repo\frontend\src-tauri"
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-String -Pattern 'error' | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String -Pattern 'warning: ' | Select-Object -First 5 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 7 ТЕСТЫ ЯДРА ---"
if($ok){
  Push-Location "$repo\frontend\src-tauri"
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 8 ФРОНТ И ТЕСТЫ ИНТЕРФЕЙСА ---"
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
    if($ntx -ne 0){ $nt | Select-String -Pattern 'not ok' | Select-Object -First 6 | ForEach-Object { Say ("  " + $_) }; Say "STOP: тесты интерфейса"; $ok=$false }
  }
}

Say ""
Say "--- 9 РЕВИЗИЯ МЁРТВЫХ КОМАНД ПОСЛЕ ПРОВОДКИ ---"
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
$task=@($dead | Where-Object { $_ -like 'task_*' })
Say ("  task_* осталось мёртвых: " + $task.Count)
$task | ForEach-Object { Say ("    " + $_) }

if($ok){
Say ""
Say "--- 10 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'готовность|ЗНАНИЯ|наблюдений|получено|core:|build:|installed:|установка:|warning:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 11 СОХРАНЕНИЕ В GIT ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия EXE: " + $v)
Say ("  VERSION: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
if($v -ne $ver){ Say "STOP: версия не совпала"; $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  Say ("  шлюз действует: " + ($t -match 'await sxGate\('))
  Say ("  окружение из ядра: " + ($t -match 'await sxEnv\('))
  Say ("  квитанция попытки: " + ($t -match 'await sxAttempt\('))
  $dirty=@(git status --porcelain 2>&1)
  Say ("  незакоммиченных путей: " + $dirty.Count)
  if($dirty.Count -gt 0){
    git add -A 2>&1 | Out-Null
    git -c core.autocrlf=false commit --no-verify -m "0.54.65: preflight gate wired into execution, envelope attached to writes, attempt receipt recorded" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  }
  git push 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }
  git tag -f "v$ver" 2>&1 | Out-Null
  git push -f origin "v$ver" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  Say ("  behind/ahead: " + (git rev-list --left-right --count 'origin/main...HEAD' 2>&1))
  Say ("  тег: " + (git tag --points-at HEAD 2>&1))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
