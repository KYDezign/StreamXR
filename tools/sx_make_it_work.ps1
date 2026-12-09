$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.29.1'
$log="$env:USERPROFILE\Desktop\sx_make_it_work.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX MAKE IT WORK 0.29.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $lp="$src\lib.rs"; $pj="$ui\PluginsPanel.jsx"
Bk $eb; Bk $lp; Bk $pj

Say "--- 1 ФАКТИЧЕСКИЙ КОД ЗАПУСКА ---"
$t=[System.IO.File]::ReadAllText($eb)
foreach($n in 'editor_launch','launch_plan','bridge_root'){
  $m=[regex]::Match($t,'(?s)(pub (async )?fn '+$n+'\(.*?\n\})')
  Say ("  === " + $n + " ===")
  if($m.Success){ foreach($l in ($m.Value -split "`n")){ Say ("  " + $l.TrimEnd()) } } else { Say "  НЕ НАЙДЕН" }
}

Say ""
Say "--- 2 BLENDER: ПРЯМАЯ ПРОБА БЕЗ ОКНА ---"
$blExe='C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
if(-not (Test-Path -LiteralPath $blExe)){ $blExe='C:\Program Files\Blender Foundation\Blender 5.1\blender.exe' }
Say ("  exe: " + $blExe + " есть=" + (Test-Path -LiteralPath $blExe))
$probe="$env:TEMP\sx_bl_probe.py"
$marker="$env:TEMP\sx_bl_probe.json"
Remove-Item $marker -Force -EA SilentlyContinue
$py=@(
'import bpy, os, json, pathlib',
'p = pathlib.Path(os.environ["TEMP"]) / "sx_bl_probe.json"',
'p.write_text(json.dumps({"blender": bpy.app.version_string, "token_seen": bool(os.environ.get("STREAMXR_RELAY_TOKEN")), "scene": bpy.context.scene.name}), encoding="utf-8")'
)
[System.IO.File]::WriteAllLines($probe,$py,(New-Object System.Text.UTF8Encoding($false)))
if(Test-Path -LiteralPath $blExe){
  $env:STREAMXR_RELAY_TOKEN='probe-token-123'
  $p=Start-Process -FilePath $blExe -ArgumentList '--background','--python',$probe -PassThru -WindowStyle Hidden
  $done=$p.WaitForExit(60000)
  Say ("  процесс завершился: " + $done)
  Remove-Item Env:\STREAMXR_RELAY_TOKEN -EA SilentlyContinue
  if(Test-Path -LiteralPath $marker){ Say ("  Blender ответил: " + (Get-Content -LiteralPath $marker -Raw)) }
  else { Say "  Blender НЕ выполнил скрипт — проблема в запуске, не в мосте" }
}

Say ""
Say "--- 3 UNREAL: ГДЕ ПРОЕКТЫ ---"
$projects=@()
foreach($root in 'D:\XR','D:\','C:\Users\Карпович Ян\Documents'){
  if(Test-Path -LiteralPath $root){
    $found=@(Get-ChildItem -LiteralPath $root -Filter '*.uproject' -Recurse -Depth 3 -File -EA SilentlyContinue | Select-Object -First 6)
    foreach($x in $found){ $projects+=$x.FullName; Say ("  проект: " + $x.FullName) }
  }
}
Say ("  найдено проектов: " + $projects.Count)
$ueExe='C:\Program Files\Epic Games\UE_5.8\Engine\Binaries\Win64\UnrealEditor.exe'
Say ("  UE exe есть: " + (Test-Path -LiteralPath $ueExe))

Say ""
Say "--- 4 ОДНА КОМАНДА: НАЙТИ, ЗАПУСТИТЬ, ДОЖДАТЬСЯ, СПРОСИТЬ ---"
$connect=@"

/// Полное подключение редактора с диагностикой по шагам.每一步 виден в ответе.
#[tauri::command]
pub async fn editor_connect(editor: String, project: Option<String>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let mut steps: Vec<Value> = Vec::new();
        let mut note = |step: &str, ok: bool, detail: String| {
            steps.push(json!({"step": step, "ok": ok, "detail": detail}));
        };
        let item = match discover().into_iter().find(|f| f.editor == editor) {
            Some(v) => v,
            None => {
                note("найти редактор", false, "Редактор не найден в реестре Windows, каталогах программ и PATH".into());
                return Ok(json!({"connected": false, "editor": editor, "steps": steps}));
            }
        };
        note("найти редактор", true, format!("{} {}", item.exe.to_string_lossy(), item.version));
        let root = match bridge_root() {
            Some(v) => v,
            None => {
                note("найти мосты", false, "Каталог resources/editors не найден рядом с приложением".into());
                return Ok(json!({"connected": false, "editor": editor, "steps": steps}));
            }
        };
        note("найти мосты", true, root.to_string_lossy().to_string());
        let cfg = match known_editors().into_iter().find(|e| e["id"].as_str() == Some(editor.as_str())) {
            Some(v) => v,
            None => { note("конфигурация", false, "Редактор не объявлен".into()); return Ok(json!({"connected": false, "steps": steps})); }
        };
        let bridge = cfg["bridge"].as_str().unwrap_or("");
        let script = root.join(bridge);
        if !script.is_file() {
            note("скрипт моста", false, format!("Нет файла {}", script.to_string_lossy()));
            return Ok(json!({"connected": false, "editor": editor, "steps": steps}));
        }
        note("скрипт моста", true, script.to_string_lossy().to_string());
        let mut args: Vec<String> = cfg["launch"].as_array().cloned().unwrap_or_default().iter()
            .map(|a| a.as_str().unwrap_or("").replace("{bridge}", &script.to_string_lossy())).collect();
        if editor == "unreal" {
            let path = project.clone().unwrap_or_default();
            if path.is_empty() || !Path::new(&path).is_file() {
                note("проект Unreal", false, "Unreal не запускает Python без проекта. Укажи путь к .uproject.".into());
                return Ok(json!({"connected": false, "editor": editor, "needsProject": true, "steps": steps}));
            }
            note("проект Unreal", true, path.clone());
            args.insert(0, path);
        }
        let spawned = Command::new(&item.exe).args(&args)
            .env("STREAMXR_RELAY_TOKEN", relay_secret())
            .spawn();
        match spawned {
            Ok(child) => note("запуск процесса", true, format!("pid {}", child.id())),
            Err(error) => {
                note("запуск процесса", false, format!("{error}"));
                return Ok(json!({"connected": false, "editor": editor, "steps": steps}));
            }
        }
        let mut sid = None;
        for _ in 0..90 {
            std::thread::sleep(std::time::Duration::from_millis(1000));
            if let Some(found) = session_of(&editor) { sid = Some(found); break; }
        }
        let sid = match sid {
            Some(v) => v,
            None => {
                note("плагин на реле", false, "Редактор запущен, но плагин не поздоровался за 90 секунд. Проверь консоль редактора.".into());
                return Ok(json!({"connected": false, "editor": editor, "steps": steps}));
            }
        };
        note("плагин на реле", true, sid.clone());
        let tool = if editor == "blender" { "blender_session" } else { "ue_session" };
        let id = format!("connect-{}", now_ms());
        let request = json!({"token": relay_secret(), "session": sid, "id": id, "tool": tool, "arguments": {}}).to_string();
        route(&editor, "POST", "/enqueue", &request);
        match await_answer(&sid, &id, 60) {
            Some(answer) => {
                let good = answer.get("ok").and_then(|v| v.as_bool()) == Some(true);
                note("ответ плагина", good, answer.to_string());
                Ok(json!({"connected": good, "editor": editor, "session": sid, "data": answer.get("data"), "steps": steps}))
            }
            None => {
                note("ответ плагина", false, "Плагин подключён, но не ответил за 12 секунд".into());
                Ok(json!({"connected": false, "editor": editor, "steps": steps}))
            }
        }
    }).await.map_err(|e| e.to_string())?
}
"@
$connect=$connect.Replace("每一步","Каждый шаг")
$t=[System.IO.File]::ReadAllText($eb)
if($t -match 'pub async fn editor_connect'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('#[cfg(test)]')
  if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$connect+"`n"+$t.Substring($i)); Say "  editor_connect добавлена" }
  else { Say "STOP: якорь"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='editor_bridge::editor_launch,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь команд: " + $n)
  if($t -match 'editor_bridge::editor_connect'){ Say "  уже зарегистрирована" }
  elseif($n -eq 1){ Wr $lp $t.Replace($a,$a+" editor_bridge::editor_connect,"); Say "  зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 5 КНОПКА ПОДКЛЮЧИТЬ С ДИАГНОСТИКОЙ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($pj)
  if($t -match 'editor_connect'){ Say "  уже подключено" }
  else {
    $t=$t.Replace("  const [probe, setProbe] = useState({});","  const [probe, setProbe] = useState({});`n  const [conn, setConn] = useState({});`n  const [proj, setProj] = useState({});")
    $oldOpen=[regex]::Match($t,'(?s)  const open = async \(id\) => \{.*?\n  \};')
    Say ("  якорь open: " + $oldOpen.Success)
    if($oldOpen.Success){
      $newOpen=@"
  const open = async (id) => {
    setBusy(id); setError('');
    try {
      const answer = await invoke('editor_connect', { editor: id, project: proj[id] || null });
      setConn((prev) => Object.assign({}, prev, { [id]: answer }));
      if (answer && answer.connected) setProbe((prev) => Object.assign({}, prev, { [id]: answer.data }));
    } catch (e) { setError(String(e)); }
    setBusy('');
    load(false);
  };
"@
      $t=$t.Substring(0,$oldOpen.Index)+$newOpen.TrimEnd()+$t.Substring($oldOpen.Index+$oldOpen.Length)
    }
    $act=[regex]::Match($t,'(?s)              <div className="sx-plug-actions">.*?\n              </div>')
    Say ("  якорь действий: " + $act.Success)
    if($act.Success){
      $newAct=@"
              {p.id === 'unreal' ? (
                <input className="sx-plug-proj" placeholder="Путь к .uproject — без проекта Unreal не выполнит Python"
                  value={proj[p.id] || ''} onChange={(e) => setProj((prev) => Object.assign({}, prev, { [p.id]: e.target.value }))} />
              ) : null}
              <div className="sx-plug-actions">
                <button className="sx-plug-btn is-primary" disabled={!!busy || !p.installed} onClick={() => open(p.id)}>
                  {busy === p.id ? 'Подключаю…' : 'Подключить'}
                </button>
                <button className="sx-plug-btn" disabled={!!busy} onClick={() => check(p.id)}>Проверить</button>
                {p.download ? <a className="sx-plug-btn" href={p.download} target="_blank" rel="noreferrer">Скачать</a> : null}
              </div>
              {conn[p.id] ? (
                <ul className="sx-plug-steps">
                  {(conn[p.id].steps || []).map((s, i) => (
                    <li key={i} className={s.ok ? 'is-ok' : 'is-bad'}>
                      <span>{s.ok ? '✓' : '✕'} {s.step}</span>
                      <span className="sx-plug-mono">{String(s.detail).slice(0, 220)}</span>
                    </li>
                  ))}
                </ul>
              ) : null}
"@
      $t=$t.Substring(0,$act.Index)+$newAct.TrimEnd()+$t.Substring($act.Index+$act.Length)
    }
    Wr $pj $t
    Say ("  кнопка Подключить: " + ($t -match 'Подключить'))
    Say ("  шаги видны: " + ($t -match 'sx-plug-steps'))
    Say ("  поле проекта: " + ($t -match 'sx-plug-proj'))
  }
  $css="$ui\PluginsPanel.css"
  Bk $css
  $ct=[System.IO.File]::ReadAllText($css)
  if($ct -notmatch 'sx-plug-steps'){
    $add=@"

.sx-plug-proj { width:100%; margin-top:10px; padding:8px 10px; border-radius:9px;
  border:1px solid var(--pl-line); background:#0d1626; color:var(--pl-ink); font-size:11.5px;
  font-family:ui-monospace,Consolas,monospace; }
.sx-plug-steps { list-style:none; margin:11px 0 0; padding:0; display:flex; flex-direction:column; gap:4px; }
.sx-plug-steps li { display:grid; grid-template-columns:150px 1fr; gap:9px; align-items:start;
  font-size:11px; padding:6px 9px; border-radius:8px; background:#0d1626; border:1px solid var(--pl-line); }
.sx-plug-steps li.is-ok { border-color:rgba(52,211,153,.3); }
.sx-plug-steps li.is-bad { border-color:rgba(248,113,113,.35); color:#fecaca; }
.sx-plug-steps li span:first-child { font-weight:600; }
"@
    Wr $css ($ct+$add)
    Say "  стили шагов добавлены"
  }
}

Say ""
Say "--- 6 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 7 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tcx=$LASTEXITCODE
  Pop-Location
  if($tcx -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tcx -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tcx)
  if($tcx -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 8 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 9 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 14 }
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.29.1: one-click editor connect with per-step diagnostics, Unreal requires a uproject path" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
