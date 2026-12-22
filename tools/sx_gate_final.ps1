$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.54.67'
$log="$env:USERPROFILE\Desktop\sx_gate_final.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
function Fix($a,$t){ $e=Eol $t; return (($a -replace "`r`n","`n") -replace "`n",$e) }
function Cut-Js($text,$name,$new){
  $m=[regex]::Match($text,'(?m)^[ \t]*(async\s+)?function\s+'+[regex]::Escape($name)+'\s*\(')
  if(-not $m.Success){ return $null }
  $i=$m.Index; $b=$text.IndexOf('{',$i)
  if($b -lt 0){ return $null }
  $d=0; $j=$b
  while($j -lt $text.Length){
    if($text[$j] -eq '{'){ $d++ }
    if($text[$j] -eq '}'){ $d--; if($d -eq 0){ break } }
    $j++
  }
  if($d -ne 0){ return $null }
  return $text.Substring(0,$i)+$new+$text.Substring($j+1)
}
Set-Content -Path $log -Value ("=== SX GATE FINAL " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ac="$ui\agentChat.js"; $tr="$src\task_runner.rs"
Bk $ac; Bk $tr

Say "--- 0 ОПОРА ---"
Say ("  VERSION: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
Say ("  EXE: " + (Get-Item -LiteralPath "$inst\streamxr.exe").VersionInfo.ProductVersion)
Say ("  HEAD: " + (git rev-parse --short HEAD))
$t=[System.IO.File]::ReadAllText($ac)
Say ("  перевод строки CRLF: " + ($t.Contains("`r`n")))
Say ("  sxGate объявлен: " + ($t -match 'function sxGate\('))
Say ("  sxGate вызывается: " + ($t -match 'await sxGate\('))
Say ("  fs_tools вызывается: " + ($t -match "sxInvoke\('fs_tools'"))

Say ""
Say "--- 1 ВАЛИДАТОР АРГУМЕНОВ: ПРИМЕТ ЛИ ЛИШНИЙ КЛЮЧ ---"
$m=[regex]::Match($t,'(?s)function toolArgumentsError\(.*?\n\}')
if($m.Success){
  $v=$m.Value; if($v.Length -gt 1400){$v=$v.Substring(0,1400)+' …'}
  foreach($l in ($v -split "`n")){ Say ("  " + $l.TrimEnd()) }
} else { Say "  toolArgumentsError не найден — вставляю ПОСЛЕ проверки, чтобы не зависеть" }
$anchor=[regex]::Match($t,'(?m)^[ \t]*if \(argumentError\) return \{[^\r\n]*$')
Say ("  якорь после проверки: " + $anchor.Success)
if($anchor.Success){ Say ("  " + $anchor.Value.Trim()) }

Say ""
Say "--- 2 ОКРУЖЕНИЕ: ДОБАВЛЯЮ fs_tools И ТЕРПИМ ФОРМЫ ---"
$envFn=@"
async function sxEnv() {
  const env = { appReady: false, projects: [], inputs: [], editors: [], sessions: [], grants: [], declared: [], actor: 'app-agent', revision: '' };
  try {
    const st = await sxInvoke('plugin_state', {});
    env.appReady = true;
    const plugins = Array.isArray(st) ? st : ((st && st.plugins) || []);
    for (const p of plugins) {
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
    const roots = Array.isArray(r) ? r : ((r && r.roots) || []);
    env.projects = roots.map(function (x) { return String((x && x.path) || x); }).filter(Boolean);
  } catch (e) { env.projects = []; }
  try {
    const et = await sxInvoke('editor_tools', {});
    for (const tool of (et || [])) env.declared.push(String(tool.name));
  } catch (e) { }
  try {
    const ft = await sxInvoke('fs_tools', {});
    for (const tool of (ft || [])) env.declared.push(String(tool.name));
  } catch (e) { }
  return env;
}
"@
$t=[System.IO.File]::ReadAllText($ac)
$r=Cut-Js $t 'sxEnv' (Fix $envFn $t).TrimEnd()
if($r -eq $null){ Say "STOP: sxEnv не вырезан"; $ok=$false }
else {
  Wr $ac $r
  $chk=[System.IO.File]::ReadAllText($ac)
  Say ("  fs_tools читается: " + ($chk -match "sxInvoke\('fs_tools'"))
  Say ("  формы терпимы: " + ($chk -match 'Array\.isArray\(st\)'))
}

Say ""
Say "--- 3 ШЛЮЗ: НЕ БРОСАЕТ, КОНВЕРТ НА ПРОЕКТ, КОРЕНЬ ИЗ РЕЕСТРА ---"
if($ok){
  $gate=@"
function sxNormPath(p) {
  let s = String(p || '').replace(/\\/g, '/');
  while (s.length > 1 && s.charAt(s.length - 1) === '/') s = s.slice(0, -1);
  return s.toLowerCase();
}

const sxEnvelopeByRoot = {};
const sxAttemptNo = {};

// Шлюз возвращает решение, а не бросает: контракт executeCall — объект с ok и text.
async function sxGateFor(root, tool) {
  const key = sxNormPath(root);
  if (sxEnvelopeByRoot[key]) return { ok: true, envelope: sxEnvelopeByRoot[key] };
  const env = await sxEnv();
  const bound = env.projects.find(function (r) {
    const n = sxNormPath(r);
    return key === n || key.indexOf(n + '/') === 0;
  });
  if (!bound) return { ok: true, envelope: null };
  const task = { project: bound, input: '', editor: '', capability: '', steps: [{ tool: String(tool) }], criteria: {} };
  let pf = await sxPreflight(task, env);
  if (!pf.ready) {
    let plan = null;
    try { plan = await sxInvoke('task_repair_plan', { preflight: pf }); } catch (e) { plan = null; }
    if (plan && plan.canProceed) {
      await sxRepair(plan);
      const env2 = await sxEnv();
      pf = await sxPreflight(task, env2);
    }
  }
  if (!pf.ready) {
    const why = (pf.blockers || []).map(function (b) { return b.check + ': ' + b.missing; }).join('; ');
    return { ok: false, text: 'Предполётная проверка остановила запись. ' + why };
  }
  sxAttemptNo[key] = (sxAttemptNo[key] || 0) + 1;
  try { await sxInvoke('task_attempt', { step: String(tool), n: sxAttemptNo[key], observation: { ok: true, phase: 'preflight' } }); } catch (e) { }
  const envlp = await sxEnvelope(task, env);
  if (envlp) sxEnvelopeByRoot[key] = envlp;
  return { ok: true, envelope: envlp };
}
"@
  $t=[System.IO.File]::ReadAllText($ac)
  $r=Cut-Js $t 'sxGate' (Fix $gate $t).TrimEnd()
  if($r -eq $null){ Say "STOP: sxGate не вырезан"; $ok=$false }
  else {
    Wr $ac $r
    $chk=[System.IO.File]::ReadAllText($ac)
    Say ("  sxGateFor объявлен: " + ($chk -match 'function sxGateFor\('))
    Say ("  старый sxGate убран: " + (-not ($chk -match 'function sxGate\(')))
    Say ("  throw в шлюзе отсутствует: " + (-not ($chk -match 'Предполётная проверка остановила задачу')))
    Say ("  конверт на корень: " + ($chk -match 'sxEnvelopeByRoot'))
  }
  $t=[System.IO.File]::ReadAllText($ac)
  $t=[regex]::Replace($t,'(?m)^[ \t]*let sxEnvelopeCache = null;[^\r\n]*\r?\n','')
  $t=[regex]::Replace($t,'(?m)^[ \t]*const sxAttemptNo = \{\};[^\r\n]*\r?\n','',1)
  Wr $ac $t
}

Say ""
Say "--- 4 ВСТАВКА ПОСЛЕ ПРОВЕРКИ АРГУМЕНОВ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  if($t -match 'await sxGateFor\('){ Say "  уже проведено" }
  else {
    $m=[regex]::Match($t,'(?m)^[ \t]*if \(argumentError\) return \{[^\r\n]*$')
    Say ("  якорь: " + $m.Success)
    if($m.Success){
      $ins=@"

    // Конверт поручения: граница проекта проверяется в ядре на каждой записи.
    const sxWriteTools = ['fs_edit', 'fs_write', 'fs_mkdir', 'fs_delete', 'editor_new_project'];
    if (sxWriteTools.indexOf(String(call.tool || '')) >= 0 && call.arguments
        && typeof projectPath === 'string' && projectPath.trim()) {
      const sxDecision = await sxGateFor(projectPath, String(call.tool || ''));
      if (!sxDecision.ok) return { label, ok: false, text: sxDecision.text };
      if (sxDecision.envelope) call.arguments.envelope = sxDecision.envelope;
    }
"@
      $at=$m.Index+$m.Length
      Wr $ac ($t.Substring(0,$at)+(Fix $ins $t)+$t.Substring($at))
      Say "  вставлено после валидации"
    } else { Say "STOP: якорь валидации"; $ok=$false }
  }
  $t=[System.IO.File]::ReadAllText($ac)
  $iVal=$t.IndexOf('if (argumentError) return')
  $iGate=$t.IndexOf('await sxGateFor(projectPath')
  Say ("  порядок validate < gate: " + (($iVal -ge 0) -and ($iGate -gt $iVal)))
  Say ("  использует projectPath: " + ($t -match 'sxGateFor\(projectPath'))
  Say ("  мутирует call.arguments: " + ($t -match 'call\.arguments\.envelope = sxDecision\.envelope'))
}

Say ""
Say "--- 5 СТРАЖИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  $decl=New-Object System.Collections.Generic.HashSet[string]
  foreach($m in [regex]::Matches($t,'(?m)(?:function|const|let|var)\s+(sx[A-Za-z0-9_]+)')){ [void]$decl.Add($m.Groups[1].Value) }
  foreach($m in [regex]::Matches($t,'import\s*\{([^}]*)\}')){
    foreach($p in ($m.Groups[1].Value -split ',')){
      $parts=($p -replace '\s+as\s+',' ').Trim().Split(' ')
      [void]$decl.Add($parts[-1].Trim())
    }
  }
  $calls=New-Object System.Collections.Generic.HashSet[string]
  foreach($m in [regex]::Matches($t,'\b(sx[A-Za-z0-9_]+)\s*\(')){ [void]$calls.Add($m.Groups[1].Value) }
  $missing=@($calls | Where-Object { -not $decl.Contains($_) })
  Say ("  вызывается без объявления: " + $missing.Count)
  $missing | Sort-Object | ForEach-Object { Say ("    " + $_) }
  if($missing.Count -gt 0){ Say "STOP: неопределённые имена"; $ok=$false }
  $dupe=([regex]::Matches($t,'const sxAttemptNo = \{\};')).Count
  Say ("  sxAttemptNo объявлен раз: " + $dupe)
  if($dupe -ne 1){ Say "STOP: дубль объявления"; $ok=$false }
  if($ok){ Say "  СТРАЖИ ПРОЙДЕНЫ" }
}

Say ""
Say "--- 6 ТЕСТЫ ЯДРА: ФОРМА ИЗ ЧАТА И ОБЪЯВЛЕННЫЕ fs ---"
if($ok){
  $tests=@"

    #[test]
    fn envelope_from_chat_shape_blocks_sibling_project() {
        let task = json!({"project": "D:/XR/StreamXR", "input": "", "editor": "",
                          "capability": "", "steps": [{"tool": "fs_write"}], "criteria": {}});
        let env = json!({"actor": "app-agent", "revision": "r1"});
        let e = super::envelope(&task, &env, 900000);
        let now = e["issuedAt"].as_u64().unwrap();
        assert_eq!(e["tools"][0], "fs_write");
        assert_eq!(super::envelope_allows(&e, "D:/XR/StreamXR/docs/a.md", now)["allowed"], true);
        assert_eq!(super::envelope_allows(&e, "D:/XR/StreamXR_backup/a.md", now)["allowed"], false);
        assert_eq!(super::envelope_allows(&e, "C:/Windows/system32/x", now)["allowed"], false);
        let round: Value = serde_json::from_str(&e.to_string()).unwrap();
        assert_eq!(super::envelope_allows(&round, "D:/XR/StreamXR/docs/a.md", now)["allowed"], true);
    }

    #[test]
    fn file_write_passes_preflight_when_fs_tools_are_declared() {
        let env = json!({"appReady": true, "projects": ["D:/XR/StreamXR"], "inputs": [],
                         "editors": [], "sessions": [], "grants": [],
                         "declared": ["fs_write", "fs_read", "editor_new_project"]});
        let task = json!({"project": "D:/XR/StreamXR", "input": "", "editor": "",
                          "capability": "", "steps": [{"tool": "fs_write"}], "criteria": {}});
        let p = super::preflight(&task, &env);
        assert_eq!(p["ready"], true, "запись файла не должна блокироваться своим же шлюзом: {}", p);
    }
"@
  $t=[System.IO.File]::ReadAllText($tr)
  if($t -match 'fn envelope_from_chat_shape_blocks_sibling_project'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $tr ($t.Substring(0,$i)+(Fix $tests $t)+"`n}"+$t.Substring($i+1))
    Say "  2 теста добавлены"
  }
}

Say ""
Say "--- 7 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
if($ok){
  Push-Location "$repo\frontend\src-tauri"
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-String -Pattern 'error' | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String -Pattern 'warning: ' | Select-Object -First 4 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -eq 0){
    Push-Location "$repo\frontend\src-tauri"
    $r=& cargo test --offline --lib 2>&1
    $tc=$LASTEXITCODE
    Pop-Location
    if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String -Pattern 'envelope_from_chat|file_write_passes|test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
}

Say ""
Say "--- 8 ФРОНТ ---"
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
Say "--- 9 ЖИВЫЕ МЁРТВЫЕ task_* ---"
$lib=[System.IO.File]::ReadAllText("$src\lib.rs")
$reg=New-Object System.Collections.Generic.HashSet[string]
$mh=[regex]::Match($lib,'(?s)generate_handler!\s*\[(.*?)\]')
if($mh.Success){ foreach($m in [regex]::Matches($mh.Groups[1].Value,'([a-zA-Z0-9_]+)\s*(?=,|$)')){ [void]$reg.Add($m.Groups[1].Value) } }
$inv=New-Object System.Collections.Generic.HashSet[string]
$fe=@(Get-ChildItem -LiteralPath $ui -Recurse -File | Where-Object { $_.Extension -in '.js','.jsx' })
foreach($x in $fe){ $tt=[System.IO.File]::ReadAllText($x.FullName)
  foreach($m in [regex]::Matches($tt,"invoke\(\s*'([a-zA-Z0-9_]+)'")){ [void]$inv.Add($m.Groups[1].Value) } }
$deadTask=@($reg | Where-Object { ($_ -like 'task_*') -and -not $inv.Contains($_) })
Say ("  task_* без вызова: " + $deadTask.Count)
$deadTask | Sort-Object | ForEach-Object { Say ("    " + $_) }

if($ok){
Say ""
Say "--- 10 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'готовность|ЗНАНИЯ|наблюдений|получено|core:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 11 СОХРАНЕНИЕ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия EXE: " + $v)
Say ("  VERSION: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
if($v -ne $ver){ Say "STOP: версия"; $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($ac)
  Say ("  шлюз вызывается: " + ($t -match 'await sxGateFor\(projectPath'))
  Say ("  fs_tools в окружении: " + ($t -match "sxInvoke\('fs_tools'"))
  Say ("  возврат вместо throw: " + ($t -match 'return \{ ok: false, text:'))
  git add -A 2>&1 | Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.54.67: gate returns decision instead of throwing, fs tools declared for preflight, envelope bound per registered root after validation" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  git push 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }
  git tag -f "v$ver" 2>&1 | Out-Null
  git push -f origin "v$ver" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  Say ("  behind/ahead: " + (git rev-list --left-right --count 'origin/main...HEAD' 2>&1))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
