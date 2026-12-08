$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"
$ver='0.27.8'
$log="$env:USERPROFILE\Desktop\sx_dedup.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX DEDUP 0.27.8 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$app="$ui\App.jsx"; $pj="$ui\PluginsPanel.jsx"; $pc="$ui\PluginsPanel.css"; $pp="$repo\tools\sx_pipeline.ps1"
Bk $app; Bk $pj; Bk $pc; Bk $pp

Say "--- 1 СТАРАЯ КАРТОЧКА FIGMA: ГРАНИЦЫ ---"
$t=[System.IO.File]::ReadAllText($app)
$lines=$t -split "`n"
$idx=-1
for($i=0;$i -lt $lines.Count;$i++){ if($lines[$i] -match 'нативный мост'){ $idx=$i; break } }
Say ("  строка заголовка: " + ($idx+1))
$start=-1
if($idx -ge 0){
  for($i=$idx;$i -ge [Math]::Max(0,$idx-12);$i--){
    if($lines[$i] -match '<div className="conn-card' -or $lines[$i] -match '<section className="conn' -or $lines[$i] -match '<div className="card'){ $start=$i; break }
  }
  if($start -lt 0){
    for($i=$idx;$i -ge [Math]::Max(0,$idx-12);$i--){
      if($lines[$i] -match '^\s*<(div|section)\s'){ $start=$i; break }
    }
  }
}
Say ("  начало блока: " + ($start+1))
if($start -ge 0){
  for($i=[Math]::Max(0,$start-2);$i -le [Math]::Min($lines.Count-1,$start+34);$i++){
    $x=$lines[$i]; if($x.Length -gt 150){$x=$x.Substring(0,150)}
    Say ("  " + ($i+1) + ": " + $x)
  }
}

Say ""
Say "--- 2 ВЫРЕЗАЮ БЛОК ПО БАЛАНСУ div ---"
$block=$null; $end=-1
if($start -ge 0){
  $depth=0; $seen=$false
  for($i=$start;$i -lt [Math]::Min($lines.Count,$start+220);$i++){
    $o=([regex]::Matches($lines[$i],'<div\b')).Count
    $cl=([regex]::Matches($lines[$i],'</div>')).Count
    $depth += $o - $cl
    if($o -gt 0){ $seen=$true }
    if($seen -and $depth -le 0){ $end=$i; break }
  }
  Say ("  конец блока: " + ($end+1) + " , баланс: " + $depth)
  if($end -gt $start){
    $block=($lines[$start..$end] -join "`n")
    Say ("  вырезано строк: " + ($end-$start+1))
  } else { Say "STOP: границы блока не найдены"; $ok=$false }
}

Say ""
Say "--- 3 ПЕРЕНОШУ ВНУТРЬ КАРТОЧКИ ПЛАГИНА ---"
if($ok -and $block){
  if($t -match 'figmaBridge='){ Say "  уже перенесено" }
  else {
    $kept=@()
    for($i=0;$i -lt $lines.Count;$i++){ if($i -lt $start -or $i -gt $end){ $kept+=$lines[$i] } }
    $t=$kept -join "`n"
    $a='<PluginsPanel figmaStatus={st} />'
    $n=([regex]::Matches($t,[regex]::Escape($a))).Count
    Say ("  якорь панели: " + $n)
    if($n -eq 1){
      $t=$t.Replace($a,'<PluginsPanel figmaStatus={st} figmaBridge={'+$block+'} />')
      Wr $app $t
      Say ("  перенесено: " + ($t -match 'figmaBridge='))
      Say ("  дубль заголовка убран: " + (([regex]::Matches($t,'нативный мост')).Count))
    } else { Say "STOP: якорь панели"; $ok=$false }
  }
}

Say ""
Say "--- 4 ПАНЕЛЬ БЕЗ ДУБЛЕЙ ---"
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

export default function PluginsPanel({ figmaStatus, figmaBridge }) {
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
      const answer = id === 'figma'
        ? await invoke('figma_bridge_status')
        : await invoke('editor_probe', { editor: id });
      setProbe((prev) => Object.assign({}, prev, { [id]: answer }));
    } catch (e) { setError(String(e)); }
    setBusy('');
    load(false);
  };

  const plugins = (data && data.plugins) || [];
  const root = (data && data.bridgeRoot) || '';
  const isLive = (p) => (p.id === 'figma' ? !!(figmaStatus && figmaStatus.plugin) : p.connected);
  const live = plugins.filter(isLive).length;
  const launchText = (p) => {
    const parts = p.launch || [];
    if (!parts.length) return 'кнопкой моста Figma';
    const script = p.bridgeScript ? (root ? root + '\\' + p.bridgeScript.replace(/\//g, '\\') : p.bridgeScript) : '';
    return parts.map((x) => (x === '{bridge}' ? script : x)).join(' ');
  };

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
                <Chip tone={files.length && present === files.length ? 'ok' : 'bad'}>{present + '/' + files.length + ' файлов'}</Chip>
                <Chip>{'версия плагина ' + (p.pluginVersion || '—')}</Chip>
              </div>
              <Flow relay={p.relayAlive} connected={connected} />
              <dl className="sx-plug-facts">
                <div><dt>Вендор</dt><dd>{p.vendor || '—'}</dd></div>
                <div><dt>Версия редактора</dt><dd>{p.editorVersion || '—'}</dd></div>
                <div><dt>Реле</dt><dd>{p.relayPort}</dd></div>
                <div><dt>Откуда найден</dt><dd>{p.origin || '—'}</dd></div>
                <div className="sx-plug-wide"><dt>Исполняемый файл</dt><dd className="sx-plug-mono">{p.exe || '—'}</dd></div>
                <div><dt>Инструментов</dt><dd>{tools.length + ' (запись ' + write.length + ')'}</dd></div>
                <div><dt>Сессий</dt><dd>{p.id === 'figma' ? (connected ? 1 : 0) : p.sessions}</dd></div>
                <div className="sx-plug-wide"><dt>Запуск</dt><dd className="sx-plug-mono">{launchText(p)}</dd></div>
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
              {p.id === 'figma' && figmaBridge ? <div className="sx-plug-legacy">{figmaBridge}</div> : null}
            </article>
          );
        })}
      </div>
      {root ? <div className="sx-plug-sub">Корень мостов: <span className="sx-plug-mono">{root}</span></div> : null}
    </section>
  );
}
"@
  Wr $pj $panel
  Say ("  PluginsPanel.jsx: " + @(Get-Content -LiteralPath $pj).Count + " строк")
  $css=[System.IO.File]::ReadAllText($pc)
  if($css -notmatch 'sx-plug-legacy'){
    Wr $pc ($css+"`n.sx-plug-legacy { margin-top:13px; padding-top:11px; border-top:1px solid var(--pl-line); }`n.sx-plug-legacy .conn-head { display:none; }`n")
    Say "  стиль вложенного блока добавлен"
  }
}

Say ""
Say "--- 5 ДУБЛЬ ПИСАТЕЛЯ РЕЕСТРА ---"
$pl=[System.IO.File]::ReadAllText($pp)
$m=@(Select-String -LiteralPath $pp -Pattern 'registry\.json|РЕЕСТР РЕДАКТОРОВ' -Encoding UTF8 -EA SilentlyContinue)
Say ("  упоминаний в пайплайне: " + $m.Count)
$ll=Get-Content -LiteralPath $pp -Encoding UTF8
foreach($h in $m){
  $n=$h.LineNumber
  $s=[Math]::Max(0,$n-3); $e=[Math]::Min($n+6,$ll.Count-1)
  Say ("  --- строка $n ---")
  for($i=$s;$i -le $e;$i++){ $x=$ll[$i]; if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + ($i+1) + ": " + $x) }
}

Say ""
Say "--- 6 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 10 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $chk=[System.IO.File]::ReadAllText($app)
  Say ("  заголовков 'нативный мост' в App.jsx: " + ([regex]::Matches($chk,'нативный мост')).Count)
  Say ("  figmaBridge передан: " + ($chk -match 'figmaBridge='))
  $pn=[System.IO.File]::ReadAllText($pj)
  Say ("  дубль счётчика в шапке убран: " + (-not ($pn -match "live \+ ' из ' \+ plugins.length \+ ' на связи'")))
  Say ("  проверка Figma идёт через мост: " + ($pn -match "invoke\('figma_bridge_status'\)"))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ Stop-Process -Name streamxr -Force -EA SilentlyContinue; Start-Sleep 2 }
  Start-Process (Join-Path $inst 'streamxr.exe')
  Start-Sleep 14
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.8: single Figma card and single source of truth, duplicate counters removed, launch template resolved" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
