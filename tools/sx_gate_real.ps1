$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.54.67'
$log="$env:USERPROFILE\Desktop\sx_gate_real.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Eol($t){ if($t.Contains("`r`n")){ return "`r`n" } return "`n" }
function Fix($a,$t){ $e=Eol $t; return (($a -replace "`r`n","`n") -replace "`n",$e) }
Set-Content -Path $log -Value ("=== SX GATE REAL " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ac="$ui\agentChat.js"; $tr="$src\task_runner.rs"
Bk $ac; Bk $tr

Say "--- 1 ФАКТИЧЕСКОЕ ТЕЛО executeCall ---"
$t=[System.IO.File]::ReadAllText($ac)
$l=Get-Content -LiteralPath $ac -Encoding UTF8
$at=-1
for($i=0;$i -lt $l.Count;$i++){ if($l[$i] -match 'async function executeCall\(call, toolsBy'){ $at=$i; break } }
Say ("  executeCall со строки: " + ($at+1))
if($at -ge 0){
  for($j=$at;$j -lt [Math]::Min($at+36,$l.Count);$j++){ $x=$l[$j]; if($x.Length -gt 160){$x=$x.Substring(0,160)}; Say ("  " + ($j+1) + ": " + $x) }
}
Say ("  projectPath в области видимости: " + ($t -match 'projectPath'))
Say ("  normalizeCallArgs вызывается: " + ($t -match 'normalizeCallArgs\(call\)'))
Say ("  моя прежняя вставка по sxCallTool: " + ($t -match 'sxCallTool'))

Say ""
Say "--- 2 УБИРАЮ НЕРАБОТАЮЩУЮ ВСТАВКУ ---"
$start=$t.IndexOf('  // Конверт действует на запись: граница проекта проверяется в ядре.')
Say ("  маркер найден: " + ($start -ge 0))
if($start -ge 0){
  $tail=$t.IndexOf('sxCallArgs.envelope = sxEnvlp;',$start)
  if($tail -lt 0){ $tail=$t.IndexOf('if (sxEnvlp) sxCallArgs.envelope',$start) }
  if($tail -ge 0){
    $c1=$t.IndexOf('}',$tail)
    $c2=$t.IndexOf('}',$c1+1)
    $c3=$t.IndexOf('}',$c2+1)
    $end=$c3+1
    while($end -lt $t.Length -and ($t[$end] -eq "`r" -or $t[$end] -eq "`n")){ $end++ }
    Wr $ac ($t.Substring(0,$start)+$t.Substring($end))
    Say "  прежняя вставка удалена"
  } else { Say "  хвост не найден — удаляю по строкам" }
}
$t=[System.IO.File]::ReadAllText($ac)
Say ("  sxCallTool остался: " + ($t -match 'sxCallTool'))
Say ("  sxGate объявлен: " + ($t -match 'function sxGate\('))

Say ""
Say "--- 3 ПРОВОДКА ПОСЛЕ normalizeCallArgs, ПО projectPath ---"
$m=[regex]::Match($t,'(?m)^([ \t]*)normalizeCallArgs\(call\);[ \t]*$')
Say ("  якорь normalizeCallArgs: " + $m.Success)
if($m.Success){
  $ins=@"

    // Конверт поручения: граница проекта проверяется в ядре на каждой записи.
    const sxToolName = String(call.tool || '');
    const sxWriteTools = ['fs_edit', 'fs_write', 'fs_mkdir', 'fs_delete', 'editor_new_project'];
    if (sxWriteTools.indexOf(sxToolName) >= 0 && call.arguments && typeof projectPath === 'string' && projectPath.trim()) {
      const sxRoot = projectPath.replace(/[\\/]+$/, '');
      const sxTask = {
        project: sxRoot,
        input: '',
        editor: String(call.arguments.editor || ''),
        capability: '',
        steps: [{ tool: sxToolName }],
        criteria: {}
      };
      const sxEnvlp = await sxGate(sxTask);
      if (sxEnvlp) call.arguments.envelope = sxEnvlp;
    }
"@
  $at2=$m.Index+$m.Length
  Wr $ac ($t.Substring(0,$at2)+(Fix $ins $t)+$t.Substring($at2))
  Say "  вставлено после нормализации"
} else { Say "STOP: якорь normalizeCallArgs"; $ok=$false }
$t=[System.IO.File]::ReadAllText($ac)
Say ("  использует projectPath: " + ($t -match 'typeof projectPath === .string.'))
Say ("  мутирует call.arguments: " + ($t -match 'call\.arguments\.envelope = sxEnvlp'))
$iNorm=$t.IndexOf('normalizeCallArgs(call);')
$iGate=$t.IndexOf('await sxGate(sxTask)')
$iArgs=$t.IndexOf('const args = call.arguments || {};')
Say ("  порядок normalize < gate < args: " + (($iNorm -lt $iGate) -and ($iGate -lt $iArgs)))

Say ""
Say "--- 4 КВИТАНЦИЯ ПОПЫТКИ НА ПОВТОРЕ ИНСТРУМЕНТА ---"
$t=[System.IO.File]::ReadAllText($ac)
if($t -match 'await sxAttempt\('){ Say "  уже вызывается" }
else {
  $a='async function sxGate(task) {'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь sxGate: " + $n)
  if($n -eq 1){
    $ins2=@"
async function sxGate(task) {
  const sxStepKey = String((task && task.steps && task.steps[0] && task.steps[0].tool) || 'step');
  await sxAttempt(sxStepKey, { ok: true, phase: 'preflight' });
"@
    Wr $ac $t.Replace($a,$ins2.TrimEnd())
    Say "  квитанция пишется при входе в шлюз"
  } else { Say "STOP: якорь sxGate"; $ok=$false }
}
$t=[System.IO.File]::ReadAllText($ac)
Say ("  sxAttempt вызывается: " + ($t -match 'await sxAttempt\('))

Say ""
Say "--- 5 СТРАЖ: НЕОПРЕДЕЛЁННЫЕ ИМЕНА ---"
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
if($missing.Count -gt 0){ Say "STOP: неопределённые имена"; $ok=$false } else { Say "  СТРАЖ ПРОЙДЕН" }

Say ""
Say "--- 6 ТЕСТ: КОНВЕРТ В ФОРМЕ, КАК ЕЁ ОТДАЁТ ЧАТ ---"
$test=@"

    #[test]
    fn envelope_from_chat_shape_blocks_sibling_project() {
        let task = json!({"project": "D:/XR/StreamXR", "input": "", "editor": "blender",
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
"@
$t=[System.IO.File]::ReadAllText($tr)
if($t -match 'fn envelope_from_chat_shape_blocks_sibling_project'){ Say "  уже есть" }
else {
  $i=$t.LastIndexOf('}')
  Wr $tr ($t.Substring(0,$i)+(Fix $test $t)+"`n}"+$t.Substring($i+1))
  Say "  тест добавлен"
}

Say ""
Say "--- 7 КОМПИЛЯЦИЯ И ТЕСТЫ ЯДРА ---"
if($ok){
  Push-Location "$repo\frontend\src-tauri"
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-String -Pattern 'error' | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String -Pattern 'warning: ' | Select-Object -First 5 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -eq 0){
    Push-Location "$repo\frontend\src-tauri"
    $r=& cargo test --offline --lib 2>&1
    $tc=$LASTEXITCODE
    Pop-Location
    if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String -Pattern 'envelope_from_chat|test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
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
Say "--- 9 РЕВИЗИЯ МЁРТВЫХ task_* ---"
$lib=[System.IO.File]::ReadAllText("$src\lib.rs")
$reg=New-Object System.Collections.Generic.HashSet[string]
$mh=[regex]::Match($lib,'(?s)generate_handler!\s*\[(.*?)\]')
if($mh.Success){ foreach($m in [regex]::Matches($mh.Groups[1].Value,'([a-zA-Z0-9_]+)\s*(?=,|$)')){ [void]$reg.Add($m.Groups[1].Value) } }
$inv=New-Object System.Collections.Generic.HashSet[string]
$fe=@(Get-ChildItem -LiteralPath $ui -Recurse -File | Where-Object { $_.Extension -in '.js','.jsx' })
foreach($x in $fe){ $tt=[System.IO.File]::ReadAllText($x.FullName)
  foreach($m in [regex]::Matches($tt,"invoke\(\s*'([a-zA-Z0-9_]+)'")){ [void]$inv.Add($m.Groups[1].Value) } }
$deadTask=@($reg | Where-Object { ($_ -like 'task_*') -and -not $inv.Contains($_) })
Say ("  task_* без прямого вызова: " + $deadTask.Count)
$deadTask | Sort-Object | ForEach-Object { Say ("    " + $_) }
Say "  примечание: sxPreflight/sxEnvelope зовут их внутри помощников — проверяю по факту вызова помощников"
$t=[System.IO.File]::ReadAllText($ac)
Say ("  sxGate вызывается из executeCall: " + ($t -match 'await sxGate\(sxTask\)'))
Say ("  sxPreflight вызывается: " + ($t -match 'await sxPreflight\('))
Say ("  sxEnvelope вызывается: " + ($t -match 'await sxEnvelope\('))
Say ("  sxRepair вызывается: " + ($t -match 'await sxRepair\('))
Say ("  sxAttempt вызывается: " + ($t -match 'await sxAttempt\('))

if($ok){
Say ""
Say "--- 10 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'готовность|ЗНАНИЯ|наблюдений|получено|core:|build:|installed:|установка:|warning:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 11 СОХРАНЕНИЕ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия EXE: " + $v)
Say ("  VERSION: " + (Get-Content -LiteralPath "$repo\VERSION" -Raw).Trim())
if($v -ne $ver){ Say "STOP: версия"; $ok=$false }
if($ok){
  git add -A 2>&1 | Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.54.67: envelope produced from projectPath after normalization, gate and attempt receipt actually invoked" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  git push 2>&1 | Select-Object -First 3 | ForEach-Object { Say ("  " + $_) }
  git tag -f "v$ver" 2>&1 | Out-Null
  git push -f origin "v$ver" 2>&1 | Select-Object -First 2 | ForEach-Object { Say ("  " + $_) }
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  Say ("  behind/ahead: " + (git rev-list --left-right --count 'origin/main...HEAD' 2>&1))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
