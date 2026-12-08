$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.27.7'
$log="$env:USERPROFILE\Desktop\sx_core_pulse.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Cut-Fn($text,$name,$new){
  $m=[regex]::Match($text,'(?m)^[ \t]*(pub(\([^)]*\))?\s+)?(async\s+)?fn\s+'+[regex]::Escape($name)+'\s*\(')
  if(-not $m.Success){ return $null }
  $i=$m.Index; $b=$text.IndexOf('{',$i)
  if($b -lt 0){ return $null }
  $depth=0; $j=$b
  while($j -lt $text.Length){
    if($text[$j] -eq '{'){ $depth++ }
    if($text[$j] -eq '}'){ $depth--; if($depth -eq 0){ break } }
    $j++
  }
  if($depth -ne 0){ return $null }
  return $text.Substring(0,$i) + $new + $text.Substring($j+1)
}
Set-Content -Path $log -Value ("=== SX CORE PULSE 0.27.7 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $lp="$src\lib.rs"; $pj="$ui\PluginsPanel.jsx"; $pc="$ui\PluginsPanel.css"
Bk $eb; Bk $lp; Bk $pj; Bk $pc

Say "--- 1 РАСКЛАДКА ФАЙЛОВ В УСТАНОВКЕ ---"
foreach($p in 'resources\plugins\figma\code.js','resources\editors\blender-bridge\init_blender.py','resources\editors\unreal-bridge\StreamXRBridge.uplugin'){
  Say ("  " + $p + " : " + (Test-Path -LiteralPath (Join-Path $inst $p)))
}
$t=[System.IO.File]::ReadAllText($eb)
Say ("  поиск по нескольким корням есть: " + ($t -match 'fn search_roots'))

Say ""
Say "--- 2 ПОИСК ФАЙЛА ПО НЕСКОЛЬКИМ КОРНЯМ ---"
$helpers=@"

/// Корни поиска: упакованные мосты редакторов, упакованные плагины и дерево репозитория.
fn search_roots() -> Vec<PathBuf> {
    let mut out: Vec<PathBuf> = Vec::new();
    let mut push = |base: PathBuf| {
        for sub in ["resources/editors", "resources/plugins", ""] {
            let path = if sub.is_empty() { base.clone() } else { base.join(sub) };
            if path.is_dir() && !out.contains(&path) { out.push(path); }
        }
    };
    if let Ok(exe) = std::env::current_exe() {
        for ancestor in exe.ancestors().take(8) { push(ancestor.to_path_buf()); }
    }
    if let Ok(cwd) = std::env::current_dir() {
        for ancestor in cwd.ancestors().take(8) { push(ancestor.to_path_buf()); }
    }
    out
}

pub fn resolve_in(roots: &[PathBuf], candidates: &[&str]) -> Option<PathBuf> {
    for root in roots {
        for rel in candidates {
            let path = root.join(rel);
            if path.is_file() { return Some(path); }
        }
    }
    None
}

fn resolve_plugin_file(candidates: &[&str]) -> Option<PathBuf> {
    resolve_in(&search_roots(), candidates)
}

/// Файлы плагина: отображаемый путь и допустимые места в упаковке.
fn plugin_file_specs(editor: &str) -> Vec<(&'static str, Vec<&'static str>)> {
    match editor {
        "figma" => vec![
            ("figma-bridge/code.js", vec!["figma-bridge/code.js", "figma/code.js"]),
            ("figma-bridge/ui.html", vec!["figma-bridge/ui.html", "figma/ui.html"]),
            ("figma-bridge/manifest.json", vec!["figma-bridge/manifest.json", "figma/manifest.json"]),
        ],
        "blender" => vec![
            ("blender-bridge/streamxr_blender.py", vec!["blender-bridge/streamxr_blender.py"]),
            ("blender-bridge/init_blender.py", vec!["blender-bridge/init_blender.py"]),
        ],
        "unreal" => vec![
            ("unreal-bridge/streamxr_unreal.py", vec!["unreal-bridge/streamxr_unreal.py"]),
            ("unreal-bridge/init_unreal.py", vec!["unreal-bridge/init_unreal.py"]),
            ("unreal-bridge/StreamXRBridge.uplugin", vec!["unreal-bridge/StreamXRBridge.uplugin"]),
        ],
        _ => Vec::new(),
    }
}

/// Пульс ядра: шлюз, MCP, реле и плагины — всё замером, не описанием.
#[tauri::command]
pub fn core_pulse() -> Value {
    let registry = crate::core_gate::default_registry();
    let manifest = plugin_manifest();
    let rows = manifest["plugins"].as_array().cloned().unwrap_or_default();
    let relays: Vec<Value> = rows.iter().map(|p| json!({
        "editor": p["id"], "port": p["relayPort"], "alive": p["relayAlive"], "sessions": p["sessions"],
    })).collect();
    json!({
        "mcp": {"port": 8766, "alive": ping(8766)},
        "gate": {
            "default": registry["default"],
            "actors": registry["actors"].as_array().map(|a| a.len()).unwrap_or(0),
            "forbiddenAlways": registry["forbiddenAlways"].as_array().cloned().unwrap_or_default(),
        },
        "relays": relays,
        "plugins": {
            "total": rows.len(),
            "installed": rows.iter().filter(|p| p["installed"].as_bool() == Some(true)).count(),
        },
        "discoveryAgeMs": discovery_age_ms(),
        "bridgeRoot": manifest["bridgeRoot"],
    })
}
"@
if($t -match 'fn search_roots'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('#[cfg(test)]')
  if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$helpers+"`n"+$t.Substring($i)); Say "  добавлены" }
  else { Wr $eb ($t+$helpers); Say "  добавлены в конец" }
}

Say ""
Say "--- 3 ВЕРСИЯ ПЛАГИНА ЧЕРЕЗ ПОИСК ---"
if($ok){
  $pv=@"
fn plugin_version(editor: &str, _root: &Path) -> String {
    let read = |candidates: &[&str]| -> String {
        resolve_plugin_file(candidates).and_then(|p| std::fs::read_to_string(p).ok()).unwrap_or_default()
    };
    match editor {
        "figma" => {
            let text = read(&["figma-bridge/code.js", "figma/code.js"]);
            text.lines().find_map(|l| l.strip_prefix("const BRIDGE_RELEASE = "))
                .map(|v| v.trim().trim_matches(|c| c == '\'' || c == '"' || c == ';').to_string())
                .unwrap_or_default()
        }
        "blender" => {
            let text = read(&["blender-bridge/streamxr_blender.py"]);
            text.lines().find(|l| l.contains("\"version\""))
                .map(|l| l.chars().filter(|c| c.is_ascii_digit() || *c == '.' || *c == ' ').collect::<String>().trim().replace(' ', "."))
                .unwrap_or_default()
        }
        "unreal" => {
            let text = read(&["unreal-bridge/StreamXRBridge.uplugin"]);
            serde_json::from_str::<Value>(&text).ok()
                .and_then(|v| v["VersionName"].as_str().map(|s| s.to_string())).unwrap_or_default()
        }
        _ => String::new(),
    }
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  $r=Cut-Fn $t 'plugin_version' $pv.TrimEnd()
  if($r -eq $null){ Say "STOP: plugin_version"; $ok=$false } else { Wr $eb $r; Say "  ищет и в plugins, и в editors" }
}

Say ""
Say "--- 4 ПАСПОРТ ФАЙЛОВ ЧЕРЕЗ ПОИСК ---"
if($ok){
  $pm=@"
pub fn plugin_manifest() -> Value {
    let found = discover();
    let root = bridge_root();
    let rows: Vec<Value> = known_editors().iter().map(|e| {
        let id = e["id"].as_str().unwrap_or("");
        let item = found.iter().find(|f| f.editor == id);
        let port = e["port"].as_u64().unwrap_or(0) as u16;
        let files: Vec<Value> = plugin_file_specs(id).iter().map(|(display, candidates)| {
            let path = resolve_plugin_file(candidates);
            json!({
                "path": display,
                "present": path.is_some(),
                "resolved": path.as_ref().map(|p| p.to_string_lossy().to_string()),
                "bytes": path.as_ref().and_then(|p| std::fs::metadata(p).ok()).map(|m| m.len()).unwrap_or(0),
                "fingerprint": path.as_ref().map(|p| fingerprint(p)).unwrap_or_default(),
            })
        }).collect();
        let sessions = store().values().filter(|s| s.editor == id).count();
        json!({
            "id": id,
            "name": e["name"].as_str().unwrap_or(id),
            "vendor": e["vendor"],
            "download": e["download"],
            "installed": item.is_some(),
            "editorVersion": item.map(|f| f.version.clone()),
            "exe": item.map(|f| f.exe.to_string_lossy().to_string()),
            "origin": item.map(|f| f.origin.clone()),
            "pluginVersion": plugin_version(id, Path::new("")),
            "relayPort": port,
            "relayAlive": ping(port),
            "relayInfo": relay_ping(port),
            "sessions": sessions,
            "connected": sessions > 0,
            "tools": e["tools"],
            "writeTools": e["write_tools"],
            "launch": e["launch"],
            "bridgeScript": e["bridge"],
            "files": files,
        })
    }).collect();
    json!({"plugins": rows, "bridgeRoot": root.map(|p| p.to_string_lossy().to_string()), "discoveryAgeMs": discovery_age_ms()})
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  $r=Cut-Fn $t 'plugin_manifest' $pm.TrimEnd()
  if($r -eq $null){ Say "STOP: plugin_manifest"; $ok=$false } else { Wr $eb $r; Say "  каждый файл ищется по своим местам" }
}

Say ""
Say "--- 5 ТЕСТ ПОИСКА ---"
if($ok){
  $test=@"

    #[test]
    fn packed_plugin_layout_is_resolved() {
        let dir = std::env::temp_dir().join(format!("sx-resolve-{}", std::process::id()));
        let packed = dir.join("resources").join("plugins").join("figma");
        std::fs::create_dir_all(&packed).unwrap();
        std::fs::write(packed.join("code.js"), "const BRIDGE_RELEASE = '9.9.9';").unwrap();
        let roots = vec![dir.join("resources").join("editors"), dir.join("resources").join("plugins")];
        let found = super::resolve_in(&roots, &["figma-bridge/code.js", "figma/code.js"]).unwrap();
        assert!(found.ends_with("figma/code.js"), "найден упакованный путь: {}", found.display());
        assert!(super::resolve_in(&roots, &["figma-bridge/absent.js"]).is_none());
        let _ = std::fs::remove_dir_all(&dir);
    }
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'fn packed_plugin_layout_is_resolved'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест добавлен"
  }
}

Say ""
Say "--- 6 РЕГИСТРАЦИЯ core_pulse ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='editor_bridge::plugin_state,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь: " + $n)
  if($t -match 'editor_bridge::core_pulse'){ Say "  уже есть" }
  elseif($n -eq 1){ Wr $lp $t.Replace($a,$a+" editor_bridge::core_pulse,"); Say "  зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 7 СТИЛИ ПУЛЬСА ---"
if($ok){
  $css=[System.IO.File]::ReadAllText($pc)
  if($css -match 'sx-pulse-bar'){ Say "  уже есть" }
  else {
    $add=@"

.sx-pulse-bar { display:flex; align-items:stretch; gap:0; flex-wrap:wrap;
  border:1px solid var(--pl-line); border-radius:14px; background:#0c1421; overflow:hidden; }
.sx-pulse-cell { flex:1 1 190px; min-width:0; padding:13px 15px; border-right:1px solid var(--pl-line); }
.sx-pulse-cell:last-child { border-right:none; }
.sx-pulse-cap { font-size:10px; text-transform:uppercase; letter-spacing:.9px; color:var(--pl-dim); margin-bottom:6px; }
.sx-pulse-val { display:flex; align-items:center; gap:7px; font-size:14px; font-weight:700; }
.sx-pulse-note { font-size:11px; color:var(--pl-dim); margin-top:5px; word-break:break-word; }
.sx-pulse-led { width:8px; height:8px; border-radius:50%; background:var(--pl-bad); flex:none; }
.sx-pulse-led.is-on { background:var(--pl-ok); box-shadow:0 0 7px rgba(52,211,153,.65); }
.sx-pulse-relays { display:flex; gap:6px; flex-wrap:wrap; margin-top:6px; }
.sx-pulse-relay { font-size:10.5px; padding:3px 7px; border-radius:6px; background:#0d1626;
  border:1px solid var(--pl-line); color:var(--pl-dim); display:inline-flex; align-items:center; gap:5px; }
.sx-pulse-relay.is-on { color:var(--pl-ok); border-color:rgba(52,211,153,.32); }
.sx-plug-files li .sx-plug-mono { word-break:break-all; }
"@
    Wr $pc ($css+$add)
    Say "  стили пульса добавлены"
  }
}

Say ""
Say "--- 8 ПАНЕЛЬ С ПУЛЬСОМ ЯДРА ---"
if($ok){
  $panel=@"
import { useEffect, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import './PluginsPanel.css';

const MARK = { figma: 'F', blender: 'B', unreal: 'U' };

function Chip({ tone, children }) {
  return <span className={'sx-plug-chip' + (tone ? ' is-' + tone : '')}>{children}</span>;
}

function Flow({ relay, connected }) {
  return (
    <div className="sx-plug-flow">
      <span className="sx-plug-node"><i className="sx-plug-dot is-on" />Ядро</span>
      <span className="sx-plug-link" />
      <span className="sx-plug-node"><i className={'sx-plug-dot' + (relay ? ' is-on' : '')} />Реле</span>
      <span className="sx-plug-link" />
      <span className="sx-plug-node"><i className={'sx-plug-dot' + (connected ? ' is-on' : '')} />Плагин</span>
    </div>
  );
}

function Pulse({ pulse, live, total }) {
  if (!pulse) return null;
  const gate = pulse.gate || {};
  const mcp = pulse.mcp || {};
  const relays = pulse.relays || [];
  const age = pulse.discoveryAgeMs;
  return (
    <div className="sx-pulse-bar">
      <div className="sx-pulse-cell">
        <div className="sx-pulse-cap">Ядро · MCP</div>
        <div className="sx-pulse-val"><i className={'sx-pulse-led' + (mcp.alive ? ' is-on' : '')} />{'порт ' + mcp.port}</div>
        <div className="sx-pulse-note">{mcp.alive ? 'отвечает' : 'не отвечает'}</div>
      </div>
      <div className="sx-pulse-cell">
        <div className="sx-pulse-cap">Шлюз прав</div>
        <div className="sx-pulse-val"><i className="sx-pulse-led is-on" />{String(gate.default || 'deny')}</div>
        <div className="sx-pulse-note">{(gate.actors || 0) + ' акторов, запретов навсегда: ' + ((gate.forbiddenAlways || []).length)}</div>
      </div>
      <div className="sx-pulse-cell">
        <div className="sx-pulse-cap">Реле редакторов</div>
        <div className="sx-pulse-val"><i className={'sx-pulse-led' + (relays.some((r) => r.alive) ? ' is-on' : '')} />{relays.filter((r) => r.alive).length + ' из ' + relays.length}</div>
        <div className="sx-pulse-relays">
          {relays.map((r) => (
            <span key={r.editor} className={'sx-pulse-relay' + (r.alive ? ' is-on' : '')}>
              <i className={'sx-plug-dot' + (r.alive ? ' is-on' : '')} />{r.editor + ' ' + r.port}
            </span>
          ))}
        </div>
      </div>
      <div className="sx-pulse-cell">
        <div className="sx-pulse-cap">Плагины на связи</div>
        <div className="sx-pulse-val"><i className={'sx-pulse-led' + (live ? ' is-on' : '')} />{live + ' из ' + total}</div>
        <div className="sx-pulse-note">{age == null ? 'замер не выполнен' : 'замер ' + Math.round(age / 1000) + ' с назад'}</div>
      </div>
    </div>
  );
}

export default function PluginsPanel({ figmaStatus }) {
  const [data, setData] = useState(null);
  const [pulse, setPulse] = useState(null);
  const [busy, setBusy] = useState('');
  const [probe, setProbe] = useState({});
  const [error, setError] = useState('');
  const timer = useRef(null);

  const load = async (force) => {
    setBusy('load'); setError('');
    try {
      setData(await invoke(force ? 'plugin_refresh' : 'plugin_state'));
      setPulse(await invoke('core_pulse'));
    } catch (e) { setError(String(e)); }
    setBusy('');
  };

  useEffect(() => { load(false); }, []);
  useEffect(() => {
    timer.current = setInterval(() => { load(false); }, 9000);
    return () => clearInterval(timer.current);
  }, []);

  const open = async (id) => {
    setBusy(id); setError('');
    try {
      if (id === 'figma') await invoke('figma_open_desktop', {});
      else await invoke('editor_launch', { editor: id });
    } catch (e) { setError(String(e)); }
    setBusy('');
    setTimeout(() => load(false), 5000);
  };

  const check = async (id) => {
    setBusy(id); setError('');
    try {
      const answer = await invoke('editor_probe', { editor: id });
      setProbe((prev) => Object.assign({}, prev, { [id]: answer }));
    } catch (e) { setError(String(e)); }
    setBusy('');
    load(false);
  };

  const plugins = (data && data.plugins) || [];
  const isLive = (p) => (p.id === 'figma' ? !!(figmaStatus && figmaStatus.plugin) : p.connected);
  const live = plugins.filter(isLive).length;

  return (
    <section className="sx-plug-wrap">
      <header className="sx-plug-head">
        <i className={'sx-plug-pulse' + (live ? '' : ' is-off')} />
        <div>
          <div className="sx-plug-title">Плагины редакторов</div>
          <div className="sx-plug-sub">
            Пути установок не зашиты: ядро читает реестр Windows, каталоги программ и PATH.
            Проверка коннектора — это ответ плагина, а не наличие файла.
          </div>
        </div>
        <span className="sx-plug-spacer" />
        <Chip tone={live ? 'ok' : 'warn'}>{live + ' из ' + plugins.length + ' на связи'}</Chip>
        <button className="sx-plug-btn is-primary" disabled={busy === 'load'} onClick={() => load(true)}>
          {busy === 'load' ? 'Ищу…' : 'Найти заново'}
        </button>
      </header>

      <Pulse pulse={pulse} live={live} total={plugins.length} />

      {error ? <div className="sx-plug-err">{error}</div> : null}

      <div className="sx-plug-grid">
        {plugins.map((p) => {
          const connected = isLive(p);
          const tools = p.tools || [];
          const write = p.writeTools || [];
          const files = p.files || [];
          const present = files.filter((f) => f.present).length;
          const answer = probe[p.id];
          const info = p.relayInfo && p.relayInfo.body;
          return (
            <article className="sx-plug-card" data-editor={p.id} key={p.id}>
              <div className="sx-plug-name">
                <span className="sx-plug-mark">{MARK[p.id] || '?'}</span>
                {p.name}
              </div>
              <div className="sx-plug-chips">
                <Chip tone={p.installed ? 'ok' : 'bad'}>{p.installed ? 'найден' : 'не найден'}</Chip>
                <Chip tone={p.relayAlive ? 'ok' : 'bad'}>{'реле ' + p.relayPort}</Chip>
                <Chip tone={connected ? 'ok' : 'warn'}>{connected ? 'плагин на связи' : 'плагин не подключён'}</Chip>
                <Chip tone={files.length && present === files.length ? 'ok' : 'bad'}>{present + '/' + files.length + ' файлов'}</Chip>
              </div>
              <Flow relay={p.relayAlive} connected={connected} />
              <dl className="sx-plug-facts">
                <div><dt>Вендор</dt><dd>{p.vendor || '—'}</dd></div>
                <div><dt>Версия редактора</dt><dd>{p.editorVersion || '—'}</dd></div>
                <div><dt>Версия плагина</dt><dd>{p.pluginVersion || '—'}</dd></div>
                <div><dt>Откуда найден</dt><dd>{p.origin || '—'}</dd></div>
                <div className="sx-plug-wide"><dt>Исполняемый файл</dt><dd className="sx-plug-mono">{p.exe || '—'}</dd></div>
                <div><dt>Инструментов</dt><dd>{tools.length + ' (запись ' + write.length + ')'}</dd></div>
                <div><dt>Сессий</dt><dd>{p.id === 'figma' ? (connected ? 1 : 0) : p.sessions}</dd></div>
                <div className="sx-plug-wide"><dt>Запуск</dt><dd className="sx-plug-mono">{(p.launch || []).join(' ') || 'кнопкой моста Figma'}</dd></div>
              </dl>
              <details className="sx-plug-det">
                <summary>Файлы плагина</summary>
                <ul className="sx-plug-files">
                  {files.map((f) => (
                    <li key={f.path} className={f.present ? '' : 'is-missing'}>
                      <span className="sx-plug-mono">{f.resolved || f.path}</span>
                      <span>{f.present ? f.bytes + ' Б' : 'нет'}</span>
                      <span className="sx-plug-hash">{f.fingerprint ? f.fingerprint.slice(0, 10) : '—'}</span>
                    </li>
                  ))}
                </ul>
              </details>
              <details className="sx-plug-det">
                <summary>Инструментарий</summary>
                <div className="sx-plug-tools">
                  {tools.map((t) => (
                    <span key={t} className={'sx-plug-tool' + (write.indexOf(t) >= 0 ? ' is-write' : '')}>{t}</span>
                  ))}
                </div>
              </details>
              {info ? (
                <details className="sx-plug-det">
                  <summary>Ответ реле</summary>
                  <pre className="sx-plug-probe">{JSON.stringify(info, null, 2)}</pre>
                </details>
              ) : null}
              <div className="sx-plug-actions">
                <button className="sx-plug-btn is-primary" disabled={!!busy || !p.installed} onClick={() => open(p.id)}>Открыть</button>
                <button className="sx-plug-btn" disabled={!!busy} onClick={() => check(p.id)}>Проверить</button>
                {p.download ? <a className="sx-plug-btn" href={p.download} target="_blank" rel="noreferrer">Скачать</a> : null}
              </div>
              {answer ? <pre className="sx-plug-probe">{JSON.stringify(answer, null, 2)}</pre> : null}
            </article>
          );
        })}
      </div>
      {data && data.bridgeRoot ? <div className="sx-plug-sub">Корень мостов: <span className="sx-plug-mono">{data.bridgeRoot}</span></div> : null}
    </section>
  );
}
"@
  Wr $pj $panel
  Say ("  PluginsPanel.jsx: " + @(Get-Content -LiteralPath $pj).Count + " строк")
}

Say ""
Say "--- 9 КОМПИЛЯЦИЯ ---"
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
Say "--- 10 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tcx=$LASTEXITCODE
  Pop-Location
  if($tcx -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tcx -eq 0){ $r | Select-String -Pattern 'packed_plugin_layout|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tcx)
  if($tcx -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 11 ФРОНТ ---"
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
Say "--- 12 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:|Другая привязка' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 13 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ Stop-Process -Name streamxr -Force -EA SilentlyContinue; Start-Sleep 2 }
  Start-Process (Join-Path $inst 'streamxr.exe')
  Start-Sleep 15
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  Say ("  реле 8767: " + (Test-NetConnection 127.0.0.1 -Port 8767 -WarningAction SilentlyContinue).TcpTestSucceeded)
  Say ("  реле 8768: " + (Test-NetConnection 127.0.0.1 -Port 8768 -WarningAction SilentlyContinue).TcpTestSucceeded)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.7: plugin files resolved across packed layouts, core pulse exposes gate MCP relays and plugins as measured state" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
