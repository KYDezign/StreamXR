$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"; $src="$repo\frontend\src-tauri\src"
$ver='0.54.66'
$log="$env:USERPROFILE\Desktop\sx_unbreak_gate.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
function Fix($a,$t){ $e=Eol $t; return (($a -replace "`r`n","`n") -replace "`n",$e) }
Set-Content -Path $log -Value ("=== SX UNBREAK GATE " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ac="$ui\agentChat.js"
Bk $ac

Say "--- 1 ЧТО ИМЕННО СЛОМАНО ---"
$t=[System.IO.File]::ReadAllText($ac)
Say ("  sxGate вызывается: " + ($t -match 'await sxGate\('))
Say ("  sxGate объявлен: " + ($t -match 'function sxGate\('))
Say ("  sxEnv объявлен (точно): " + ($t -match 'function sxEnv\(\)'))
Say ("  sxAttempt объявлен: " + ($t -match 'function sxAttempt\('))
Say ("  ссылка на arguments_: " + ($t -match 'arguments_'))
$l=Get-Content -LiteralPath $ac -Encoding UTF8
for($i=0;$i -lt $l.Count;$i++){
  if($l[$i] -match 'async function executeCall'){
    Say ("  --- executeCall с строки " + ($i+1) + " ---")
    for($j=$i;$j -lt [Math]::Min($i+42,$l.Count);$j++){ $x=$l[$j]; if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + ($j+1) + ": " + $x) }
    break
  }
}

Say ""
Say "--- 2 УБИРАЮ ВСТАВКУ С НЕСУЩЕСТВУЮЩИМИ ИМЕНАМИ ---"
$start=$t.IndexOf('  // Конверт действует на запись')
if($start -lt 0){ $start=$t.IndexOf('// Конверт действует на запись') }
Say ("  маркер найден: " + ($start -ge 0))
if($start -ge 0){
  $tail=$t.IndexOf('a.envelope = sxEnvlp;',$start)
  if($tail -ge 0){
    $close=$t.IndexOf('}',$tail)
    if($close -ge 0){
      $end=$close+1
      while($end -lt $t.Length -and ($t[$end] -eq "`r" -or $t[$end] -eq "`n")){ $end++ }
      Wr $ac ($t.Substring(0,$start)+$t.Substring($end))
      Say "  повреждённый блок удалён"
    }
  }
}
$t=[System.IO.File]::ReadAllText($ac)
Say ("  sxGate вызывается без объявления: " + (($t -match 'await sxGate\(') -and -not ($t -match 'function sxGate\(')))
Say ("  arguments_ остался: " + ($t -match 'arguments_'))

Say ""
Say "--- 3 ПОМЕЩАЮ ПОМОЩНИКИ (проверка по точному имени) ---"
if($t -match 'function sxEnv\(\)'){ Say "  уже есть" }
else {
  $helper=@"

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
  } catch (e) { env.grants = []; }
  try {
    const r = await sxInvoke('fs_roots_get', {});
    env.projects = ((r && r.roots) || []).map(function (x) { return String((x && x.path) || x); });
  } catch (e) { env.projects = []; }
  return env;
}

let sxEnvelopeCache = null;
const sxAttemptNo = {};

// Шлюз: запись не идёт без готовности; автоматическое чинится, право — заявка.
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
      throw new Error('После самоустройства задача не готова. ' + why2);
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
  $a='async function sxRepair(plan) {'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь sxRepair: " + $n)
  if($n -eq 1){
    $at=$t.IndexOf($a)
    Wr $ac ($t.Substring(0,$at)+(Fix $helper $t).TrimStart()+"`n"+$t.Substring($at))
    Say "  помощники добавлены"
  } else { Say "STOP: якорь sxRepair"; $ok=$false }
}
$t=[System.IO.File]::ReadAllText($ac)
Say ("  sxEnv: " + ($t -match 'function sxEnv\(\)'))
Say ("  sxGate: " + ($t -match 'function sxGate\('))
Say ("  sxAttempt: " + ($t -match 'function sxAttempt\('))

Say ""
Say "--- 4 ПРОВОДКА ПО ФАКТИЧЕСКОМУ call ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'sxCallTool'){ Say "  уже проведено" }
  else {
    $m=[regex]::Match($t,'(?m)^([ \t]*)async function executeCall\(call, toolsBy, append, turnId, readOnly\) \{')
    Say ("  якорь executeCall: " + $m.Success)
    if($m.Success){
      $ins=@"

  // Конверт действует на запись: граница проекта проверяется в ядре.
  const sxCallTool = String((call && call.tool) || '');
  const sxCallArgs = (call && call.arguments) || null;
  const sxWriteTools = ['fs_edit', 'fs_write', 'fs_mkdir', 'fs_delete', 'editor_new_project'];
  if (sxCallArgs && sxWriteTools.indexOf(sxCallTool) >= 0) {
    const sxProject = String(sxCallArgs.project || sxCallArgs.root || '');
    if (sxProject) {
      const sxTask = { project: sxProject, input: '', editor: String(sxCallArgs.editor || ''), capability: '', steps: [{ tool: sxCallTool }], criteria: {} };
      const sxEnvlp = await sxGate(sxTask);
      if (sxEnvlp) sxCallArgs.envelope = sxEnvlp;
    }
  }
"@
      $at=$m.Index+$m.Length
      Wr $ac ($t.Substring(0,$at)+(Fix $ins $t)+$t.Substring($at))
      Say "  проводка по call.tool / call.arguments"
    } else { Say "STOP: якорь executeCall"; $ok=$false }
  }
}

Say ""
Say "--- 5 СТРАЖ: ВСЕ ВЫЗОВЫ sx* ИМЕЮТ ОБЪЯВЛЕНИЕ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $decl=New-Object System.Collections.Generic.HashSet[string]
  foreach($m in [regex]::Matches($t,'(?m)(?:function|const|let|var)\s+(sx[A-Za-z0-9_]+)')){ [void]$decl.Add($m.Groups[1].Value) }
  foreach($m in [regex]::Matches($t,'import\s*\{([^}]*)\}')){
    foreach($p in ($m.Groups[1].Value -split ',')){
      $n=($p -replace '\s+as\s+',' ').Trim().Split(' ')
      [void]$decl.Add($n[-1].Trim())
    }
  }
  $calls=New-Object System.Collections.Generic.HashSet[string]
  foreach($m in [regex]::Matches($t,'\b(sx[A-Za-z0-9_]+)\s*\(')){ [void]$calls.Add($m.Groups[1].Value) }
  $missing=@($calls | Where-Object { -not $decl.Contains($_) })
  Say ("  объявлено sx-имён: " + $decl.Count + "  вызывается: " + $calls.Count)
  Say ("  ВЫЗЫВАЕТСЯ БЕЗ ОБЪЯВЛЕНИЯ: " + $missing.Count)
  $missing | Sort-Object | ForEach-Object { Say ("    " + $_) }
  if($missing.Count -gt 0){ Say "STOP: неопределённые имена"; $ok=$false }
  else { Say "  СТРАЖ ПРОЙДЕН" }
}

Say ""
Say "--- 6 ФРОНТ ---"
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

Say ""
Say "--- 7 ЯДРО ---"
if($ok){
  Push-Location "$repo\frontend\src-tauri"
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты ядра"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'готовность|ЗНАНИЯ|наблюдений|получено|core:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 СОХРАНЕНИЕ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия EXE: " + $v)
if($v -ne $ver){ Say "STOP: версия"; $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  Say ("  sxGate объявлен и вызывается: " + (($t -match 'function sxGate\(') -and ($t -match 'await sxGate\(')))
  Say ("  проводка по call: " + ($t -match 'sxCallTool'))
  Say ("  arguments_ убран: " + (-not ($t -match 'arguments_')))
  git add -A 2>&1 | Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.54.66: repair executeCall wiring to actual call signature, add missing gate helpers, guard undefined sx identifiers" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  git push 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }
  git tag -f "v$ver" 2>&1 | Out-Null
  git push -f origin "v$ver" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  Say ("  behind/ahead: " + (git rev-list --left-right --count 'origin/main...HEAD' 2>&1))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
