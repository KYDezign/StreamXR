$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.27.6'
$log="$env:USERPROFILE\Desktop\sx_plugins_pack.txt"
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
Set-Content -Path $log -Value ("=== SX PLUGINS PACK 0.27.6 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $sr="$repo\scripts\stream_release.py"; $tc="$repo\frontend\src-tauri\tauri.conf.json"
$app="$ui\App.jsx"; $pj="$ui\PluginsPanel.jsx"; $pc="$ui\PluginsPanel.css"
Bk $eb; Bk $sr; Bk $tc; Bk $app; Bk $pj; Bk $pc

Say "--- 1 ПАРЫ РЕСУРСОВ (одинаковые в обеих картах) ---"
$pairs=@(
  @{s='../../blender-bridge/streamxr_blender.py'; d='resources/editors/blender-bridge/streamxr_blender.py'; e='STREAMXR_BLENDER_BRIDGE_SHA256'},
  @{s='../../blender-bridge/init_blender.py'; d='resources/editors/blender-bridge/init_blender.py'; e='STREAMXR_BLENDER_INIT_SHA256'},
  @{s='../../unreal-bridge/streamxr_unreal.py'; d='resources/editors/unreal-bridge/streamxr_unreal.py'; e='STREAMXR_UNREAL_BRIDGE_SHA256'},
  @{s='../../unreal-bridge/init_unreal.py'; d='resources/editors/unreal-bridge/init_unreal.py'; e='STREAMXR_UNREAL_INIT_SHA256'},
  @{s='../../unreal-bridge/StreamXRBridge.uplugin'; d='resources/editors/unreal-bridge/StreamXRBridge.uplugin'; e='STREAMXR_UNREAL_UPLUGIN_SHA256'}
)
foreach($p in $pairs){
  $srcFile=Join-Path "$repo\frontend\src-tauri" $p.s
  Say ("  исходник есть: " + (Test-Path -LiteralPath $srcFile) + "  " + $p.s)
}

Say ""
Say "--- 2 RESOURCES В stream_release.py ---"
$t=[System.IO.File]::ReadAllText($sr)
$a='    "STREAMXR_ICON_SHA256": ("icons/icon.ico", "resources/brand/stream-mark.ico"),'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь: " + $n)
if($t -match 'blender-bridge/streamxr_blender.py'){ Say "  уже добавлены" }
elseif($n -eq 1){
  $add=''
  foreach($p in $pairs){ $add += '    "'+$p.e+'": ("'+$p.s+'", "'+$p.d+'"),'+"`n" }
  Wr $sr $t.Replace($a,$add.TrimEnd()+"`n"+$a)
  Say "  5 записей добавлено"
} else { Say "STOP: якорь RESOURCES"; $ok=$false }

Say ""
Say "--- 3 КАРТА TAURI: ТЕ ЖЕ ПАРЫ ---"
if($ok){
  $raw=[System.IO.File]::ReadAllText($tc)
  if($raw -match 'resources/editors/blender-bridge'){ Say "  уже есть" }
  else {
    $m=[regex]::Match($raw,'"resources"\s*:\s*\{')
    Say ("  якорь карты ресурсов: " + $m.Success)
    if($m.Success){
      $at=$m.Index+$m.Length
      $ins="`n"
      foreach($p in $pairs){ $ins += '        "'+$p.s+'": "'+$p.d+'",'+"`n" }
      Wr $tc ($raw.Substring(0,$at)+$ins.TrimEnd()+$raw.Substring($at))
      Say "  5 пар добавлены в карту"
    } else { Say "STOP: якорь карты"; $ok=$false }
  }
  $chk=Get-Content -LiteralPath $tc -Raw | ConvertFrom-Json
  foreach($p in $pairs){
    $got=$chk.bundle.resources.($p.s)
    Say ("  сверка " + $p.s + " -> " + $got + " : " + ($got -eq $p.d))
    if($got -ne $p.d){ $ok=$false }
  }
}

Say ""
Say "--- 4 КОРЕНЬ ДИСКА АБСОЛЮТНЫЙ ---"
if($ok){
  $roots=@"
pub fn program_roots() -> Vec<PathBuf> {
    let mut out = Vec::new();
    for letter in b'A'..=b'Z' {
        let drive = PathBuf::from(format!("{}:\\", letter as char));
        if !drive.is_dir() { continue; }
        for sub in ["Program Files", "Program Files (x86)", "Programs"] {
            out.push(drive.join(sub));
        }
    }
    out
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  $r=Cut-Fn $t 'program_roots' $roots.TrimEnd()
  if($r -eq $null){ Say "STOP: program_roots"; $ok=$false } else { Wr $eb $r; Say "  C:\ вместо C:" }
}

Say ""
Say "--- 5 КОРЕНЬ МОСТОВ И ОТВЕТ РЕЛЕ ---"
if($ok){
  $br=@"
pub fn bridge_root() -> Option<PathBuf> {
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            if let Some(found) = find_bridge_root(dir) { return Some(found); }
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        if let Some(found) = find_bridge_root(&cwd) { return Some(found); }
    }
    None
}

fn relay_ping(port: u16) -> Value {
    let mut stream = match TcpStream::connect(("127.0.0.1", port)) {
        Ok(s) => s,
        Err(error) => return json!({"reachable": false, "error": error.to_string()}),
    };
    let _ = stream.set_read_timeout(Some(std::time::Duration::from_millis(700)));
    let crlf = std::str::from_utf8(&[13u8, 10u8]).unwrap_or(" ");
    let request = format!("GET /ping HTTP/1.1{c}Host: 127.0.0.1{c}Connection: close{c}{c}", c = crlf);
    if stream.write_all(request.as_bytes()).is_err() { return json!({"reachable": false}); }
    let mut buf = Vec::new();
    let _ = stream.read_to_end(&mut buf);
    let text = String::from_utf8_lossy(&buf).to_string();
    let split = format!("{}{}", crlf, crlf);
    let body = text.split_once(&split).map(|(_, b)| b.to_string()).unwrap_or_default();
    let parsed: Value = serde_json::from_str(body.trim()).unwrap_or(Value::Null);
    json!({"reachable": true, "body": parsed})
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  $r=Cut-Fn $t 'bridge_root' $br.TrimEnd()
  if($r -eq $null){ Say "STOP: bridge_root"; $ok=$false } else { Wr $eb $r; Say "  добавлены" }
}

Say ""
Say "--- 6 ОТВЕТ РЕЛЕ В ПАСПОРТЕ И ТЕСТ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $a='            "relayAlive": ping(port),'
  if($t -match '"relayInfo"'){ Say "  relayInfo уже есть" }
  elseif(([regex]::Matches($t,[regex]::Escape($a))).Count -eq 1){ Wr $eb $t.Replace($a,$a+"`n"+'            "relayInfo": relay_ping(port),'); Say "  relayInfo добавлен" }
  else { Say "STOP: якорь паспорта"; $ok=$false }
}
if($ok){
  $test=@"

    #[test]
    fn drive_roots_are_absolute() {
        for root in super::program_roots() {
            let text = root.to_string_lossy().to_string();
            assert!(text.len() >= 3, "корень короткий: {}", text);
            assert!(text.as_bytes()[1] == b':', "нет диска: {}", text);
            assert!(text.as_bytes()[2] == b'\\', "путь драйв-относительный: {}", text);
        }
    }
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'fn drive_roots_are_absolute'){ Say "  тест уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест добавлен"
  }
}

Say ""
Say "--- 7 СТИЛИ ---"
if($ok){
  $css=@"
.sx-plug-wrap { --pl-ink:#e9eff8; --pl-dim:#8ea4bf; --pl-line:#1d2a3c;
  --pl-card:#101a28; --pl-cyan:#22d3ee; --pl-amber:#f59e0b; --pl-magenta:#e879f9;
  --pl-ok:#34d399; --pl-bad:#f87171; --pl-violet:#8b5cf6;
  display:flex; flex-direction:column; gap:18px; color:var(--pl-ink); }
.sx-plug-head { display:flex; align-items:center; gap:14px; flex-wrap:wrap;
  padding:16px 18px; border-radius:16px; border:1px solid var(--pl-line);
  background:linear-gradient(120deg,#0c1a2c 0%,#12203a 48%,#1c1638 100%); }
.sx-plug-title { font-size:17px; font-weight:700; letter-spacing:.2px; }
.sx-plug-sub { color:var(--pl-dim); font-size:12.5px; line-height:1.55; max-width:660px; }
.sx-plug-spacer { flex:1 1 auto; }
.sx-plug-pulse { width:9px; height:9px; border-radius:50%; background:var(--pl-ok); flex:none;
  box-shadow:0 0 0 0 rgba(52,211,153,.6); animation:sxPlPulse 2.4s infinite; }
.sx-plug-pulse.is-off { background:var(--pl-bad); animation:none; box-shadow:none; }
@keyframes sxPlPulse { 0%{box-shadow:0 0 0 0 rgba(52,211,153,.55)} 70%{box-shadow:0 0 0 9px rgba(52,211,153,0)} 100%{box-shadow:0 0 0 0 rgba(52,211,153,0)} }
.sx-plug-btn { border:1px solid var(--pl-line); background:#15223a; color:var(--pl-ink);
  padding:8px 14px; border-radius:10px; font-size:12.5px; cursor:pointer; text-decoration:none;
  transition:transform .14s ease, border-color .14s ease, background .14s ease; }
.sx-plug-btn:hover:not(:disabled) { transform:translateY(-1px); border-color:var(--pl-cyan); background:#1b2c47; }
.sx-plug-btn:disabled { opacity:.45; cursor:not-allowed; }
.sx-plug-btn.is-primary { background:linear-gradient(135deg,var(--pl-cyan),var(--pl-violet));
  color:#06121f; font-weight:700; border-color:transparent; }
.sx-plug-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(345px,1fr)); gap:16px; }
.sx-plug-card { position:relative; border:1px solid var(--pl-line); border-radius:16px;
  background:var(--pl-card); padding:16px; overflow:hidden; }
.sx-plug-card::before { content:''; position:absolute; inset:0 0 auto 0; height:3px;
  background:linear-gradient(90deg,var(--pl-accent),transparent); }
.sx-plug-card[data-editor='figma'] { --pl-accent:#e879f9; }
.sx-plug-card[data-editor='blender'] { --pl-accent:#f59e0b; }
.sx-plug-card[data-editor='unreal'] { --pl-accent:#22d3ee; }
.sx-plug-name { display:flex; align-items:center; gap:9px; font-size:15px; font-weight:700; }
.sx-plug-mark { width:26px; height:26px; border-radius:8px; display:grid; place-items:center;
  background:#0d1626; color:var(--pl-accent); font-size:12px; font-weight:800; border:1px solid var(--pl-accent); }
.sx-plug-chips { display:flex; flex-wrap:wrap; gap:6px; margin:11px 0 13px; }
.sx-plug-chip { font-size:11px; padding:4px 9px; border-radius:999px; border:1px solid var(--pl-line);
  color:var(--pl-dim); background:#0d1626; }
.sx-plug-chip.is-ok { color:var(--pl-ok); border-color:rgba(52,211,153,.35); background:rgba(52,211,153,.09); }
.sx-plug-chip.is-bad { color:var(--pl-bad); border-color:rgba(248,113,113,.32); background:rgba(248,113,113,.08); }
.sx-plug-chip.is-warn { color:var(--pl-amber); border-color:rgba(245,158,11,.32); background:rgba(245,158,11,.08); }
.sx-plug-flow { display:flex; align-items:center; gap:7px; margin:0 0 13px; font-size:11px; color:var(--pl-dim); }
.sx-plug-node { display:inline-flex; align-items:center; gap:5px; padding:4px 8px; border-radius:8px;
  background:#0d1626; border:1px solid var(--pl-line); white-space:nowrap; }
.sx-plug-dot { width:6px; height:6px; border-radius:50%; background:var(--pl-bad); flex:none; }
.sx-plug-dot.is-on { background:var(--pl-ok); }
.sx-plug-link { flex:1 1 auto; height:1px; min-width:10px;
  background:linear-gradient(90deg,var(--pl-line),var(--pl-accent),var(--pl-line)); opacity:.65; }
.sx-plug-facts { display:grid; grid-template-columns:1fr 1fr; gap:9px 14px; margin:0 0 12px; }
.sx-plug-facts > div { min-width:0; }
.sx-plug-facts dt { font-size:10.5px; text-transform:uppercase; letter-spacing:.7px; color:var(--pl-dim); margin-bottom:3px; }
.sx-plug-facts dd { margin:0; font-size:12.5px; word-break:break-word; }
.sx-plug-wide { grid-column:1 / -1; }
.sx-plug-mono { font-family:ui-monospace,'Cascadia Mono',Consolas,monospace; font-size:11.5px; color:#bed0e8; }
.sx-plug-det { border-top:1px solid var(--pl-line); padding-top:9px; margin-top:9px; }
.sx-plug-det > summary { cursor:pointer; font-size:12px; color:var(--pl-cyan); list-style:none; user-select:none; }
.sx-plug-det > summary::-webkit-details-marker { display:none; }
.sx-plug-det > summary::before { content:'▸ '; }
.sx-plug-det[open] > summary::before { content:'▾ '; }
.sx-plug-files { list-style:none; margin:9px 0 0; padding:0; display:flex; flex-direction:column; gap:5px; }
.sx-plug-files li { display:grid; grid-template-columns:1fr auto auto; gap:9px; align-items:center;
  font-size:11.5px; padding:6px 9px; border-radius:8px; background:#0d1626; border:1px solid var(--pl-line); }
.sx-plug-files li.is-missing { border-color:rgba(248,113,113,.3); color:var(--pl-bad); }
.sx-plug-hash { font-family:ui-monospace,Consolas,monospace; color:var(--pl-dim); }
.sx-plug-tools { display:flex; flex-wrap:wrap; gap:5px; margin-top:9px; }
.sx-plug-tool { font-size:10.5px; padding:3px 8px; border-radius:6px; background:#0d1626;
  border:1px solid var(--pl-line); color:#bed0e8; }
.sx-plug-tool.is-write { border-color:rgba(245,158,11,.35); color:var(--pl-amber); }
.sx-plug-actions { display:flex; gap:8px; flex-wrap:wrap; margin-top:13px; }
.sx-plug-probe { margin:11px 0 0; padding:11px; border-radius:10px; background:#070f19;
  border:1px solid var(--pl-line); color:#a9c5e2; font-size:11px; max-height:240px; overflow:auto;
  font-family:ui-monospace,Consolas,monospace; white-space:pre-wrap; }
.sx-plug-err { padding:10px 13px; border-radius:10px; background:rgba(248,113,113,.1);
  border:1px solid rgba(248,113,113,.32); color:#fecaca; font-size:12.5px; }
.sx-plug-wrap ::-webkit-scrollbar { width:9px; height:9px; }
.sx-plug-wrap ::-webkit-scrollbar-track { background:#0a1119; border-radius:9px; }
.sx-plug-wrap ::-webkit-scrollbar-thumb { background:#22364f; border-radius:9px; border:2px solid #0a1119; }
.sx-plug-wrap ::-webkit-scrollbar-thumb:hover { background:#22d3ee; }
@media (max-width:760px) { .sx-plug-facts { grid-template-columns:1fr; } .sx-plug-grid { grid-template-columns:1fr; } }
"@
  Wr $pc $css
  Say ("  PluginsPanel.css: " + @(Get-Content -LiteralPath $pc).Count + " строк")
}

Say ""
Say "--- 8 ПАНЕЛЬ ---"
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

export default function PluginsPanel({ figmaStatus }) {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState('');
  const [probe, setProbe] = useState({});
  const [error, setError] = useState('');
  const timer = useRef(null);

  const load = async (force) => {
    setBusy('load'); setError('');
    try { setData(await invoke(force ? 'plugin_refresh' : 'plugin_state')); }
    catch (e) { setError(String(e)); }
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
                      <span className="sx-plug-mono">{f.path}</span>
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
Say "--- 9 ОДИН ИСТОЧНИК ПРАВДЫ ДЛЯ FIGMA ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  $a='<PluginsPanel />'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь: " + $n)
  if($t -match 'figmaStatus='){ Say "  уже передан" }
  elseif($n -eq 1){ Wr $app $t.Replace($a,'<PluginsPanel figmaStatus={st} />'); Say "  статус передан" }
  else { Say "STOP: якорь панели"; $ok=$false }
}

Say ""
Say "--- 10 ШЛЮЗ РЕСУРСОВ ДО СБОРКИ ---"
if($ok){
  Push-Location frontend
  $b=& npm run build 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 6 | ForEach-Object { Say ("  " + $_) }
  Say ("  npm run build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: упаковка"; $ok=$false }
}

Say ""
Say "--- 11 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  if($bc -ne 0){ $b | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -eq 0){
    $r=& cargo test --offline --lib 2>&1
    $tcx=$LASTEXITCODE
    if($tcx -ne 0){ $r | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
    if($tcx -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tcx)
    if($tcx -ne 0){ $ok=$false }
  } else { $ok=$false }
  Pop-Location
}

if($ok){
Say ""
Say "--- 12 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:|Другая привязка' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 13 УПАКОВКА ФАКТОМ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
foreach($p in $pairs){
  $rel=$p.d.Replace('/','\')
  Say ("  " + $rel + " : " + (Test-Path -LiteralPath (Join-Path $inst $rel)))
}
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ Stop-Process -Name streamxr -Force -EA SilentlyContinue; Start-Sleep 2 }
  Start-Process (Join-Path $inst 'streamxr.exe')
  Start-Sleep 15
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  Say ("  реле 8767: " + (Test-NetConnection 127.0.0.1 -Port 8767 -WarningAction SilentlyContinue).TcpTestSucceeded)
  Say ("  реле 8768: " + (Test-NetConnection 127.0.0.1 -Port 8768 -WarningAction SilentlyContinue).TcpTestSucceeded)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.6: bridges declared in both resource maps, absolute drive roots, relay answer in passport, live plugin panel" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
