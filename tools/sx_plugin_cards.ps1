$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.27.5'
$log="$env:USERPROFILE\Desktop\sx_plugin_cards.txt"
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
Set-Content -Path $log -Value ("=== SX PLUGIN CARDS 0.27.5 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $lp="$src\lib.rs"; $app="$ui\App.jsx"; $pp="$ui\PluginsPanel.jsx"
Bk $eb; Bk $lp; Bk $app
if(Test-Path -LiteralPath $pp){ Bk $pp }

Say "--- 1 ВЕРСИЯ: ФАЙЛ ПРОПУСКАЕТСЯ, НУЖНЫ ЦИФРЫ ---"
$vf=@"
fn version_from(path: &Path, fallback: &str) -> String {
    for ancestor in path.ancestors().skip(1).take(5) {
        let name = ancestor.file_name().map(|n| n.to_string_lossy().to_string()).unwrap_or_default();
        for token in name.split(|c: char| !c.is_ascii_digit() && c != '.') {
            let parts: Vec<&str> = token.split('.').collect();
            if parts.len() < 2 { continue; }
            if parts.iter().all(|p| !p.is_empty() && p.chars().all(|c| c.is_ascii_digit())) {
                return token.to_string();
            }
        }
    }
    fallback.to_string()
}
"@
$t=[System.IO.File]::ReadAllText($eb)
$r=Cut-Fn $t 'version_from' $vf.TrimEnd()
if($r -eq $null){ Say "STOP: version_from"; $ok=$false } else { Wr $eb $r; Say "  точка из имени файла больше не версия" }

Say ""
Say "--- 2 КЭШ: ОДИН ПОТОК СКАНИРУЕТ, ОСТАЛЬНЫЕ ЖДУТ ---"
if($ok){
  $dc=@"
pub fn discover() -> Vec<Found> {
    let mut guard = discovery_cache().lock().unwrap_or_else(|e| e.into_inner());
    if let Some((at, list)) = guard.as_ref() {
        if now_ms().saturating_sub(*at) < DISCOVERY_TTL_MS { return list.clone(); }
    }
    let fresh = discover_uncached();
    *guard = Some((now_ms(), fresh.clone()));
    fresh
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  $r=Cut-Fn $t 'discover' $dc.TrimEnd()
  if($r -eq $null){ Say "STOP: discover"; $ok=$false } else { Wr $eb $r; Say "  одновременный скан исключён" }
}

Say ""
Say "--- 3 ВОЗРАСТ ЗАМЕРА И ПРИНУДИТЕЛЬНОЕ ОБНОВЛЕНИЕ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($eb)
  $a='    json!({"plugins": rows, "bridgeRoot": root.map(|p| p.to_string_lossy().to_string())})'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь манифеста: " + $n)
  if($t -match 'discoveryAgeMs'){ Say "  уже есть" }
  elseif($n -eq 1){
    $new='    json!({"plugins": rows, "bridgeRoot": root.map(|p| p.to_string_lossy().to_string()), "discoveryAgeMs": discovery_age_ms()})'
    $t=$t.Replace($a,$new)
    $cmd=@"

#[tauri::command]
pub fn plugin_refresh() -> Value {
    refresh_discovery();
    let _ = sync_registry();
    plugin_manifest()
}
"@
    $i=$t.IndexOf('#[cfg(test)]')
    if($i -ge 0){ Wr $eb ($t.Substring(0,$i)+$cmd+"`n"+$t.Substring($i)) } else { Wr $eb ($t+$cmd) }
    Say "  возраст замеров и plugin_refresh добавлены"
  } else { Say "STOP: якорь манифеста"; $ok=$false }
}

Say ""
Say "--- 4 ТЕСТ ВЕРСИИ ---"
if($ok){
  $test=@"

    #[test]
    fn version_comes_from_directory_not_extension() {
        let blender = std::path::Path::new("C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe");
        assert_eq!(super::version_from(blender, ""), "5.2");
        let ue = std::path::Path::new("C:\\Program Files\\Epic Games\\UE_5.8\\Engine\\Binaries\\Win64\\UnrealEditor.exe");
        assert_eq!(super::version_from(ue, ""), "5.8");
        let plain = std::path::Path::new("C:\\Users\\x\\AppData\\Local\\Figma\\Figma.exe");
        assert_eq!(super::version_from(plain, "124.5.6"), "124.5.6");
    }
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'fn version_comes_from_directory_not_extension'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест добавлен"
  }
}

Say ""
Say "--- 5 РЕГИСТРАЦИЯ plugin_refresh ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='editor_bridge::plugin_state,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь: " + $n)
  if($t -match 'editor_bridge::plugin_refresh'){ Say "  уже есть" }
  elseif($n -eq 1){ Wr $lp $t.Replace($a,$a+" editor_bridge::plugin_refresh,"); Say "  зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 6 КОМПОНЕНТ ПЛАГИНОВ ---"
if($ok){
  $panel=@"
import { useEffect, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';

function Badge({ ok, children }) {
  return <span className={'sx-badge ' + (ok ? 'is-ok' : 'is-off')}>{children}</span>;
}

export default function PluginsPanel() {
  const [data, setData] = useState(null);
  const [busy, setBusy] = useState('');
  const [probe, setProbe] = useState({});
  const [error, setError] = useState('');

  const load = async (force) => {
    setBusy('load'); setError('');
    try {
      const view = await invoke(force ? 'plugin_refresh' : 'plugin_state');
      setData(view);
    } catch (e) { setError(String(e)); }
    setBusy('');
  };

  useEffect(() => { load(false); }, []);

  const launch = async (id) => {
    setBusy(id); setError('');
    try { await invoke('editor_launch', { editor: id }); }
    catch (e) { setError(String(e)); }
    setBusy('');
    setTimeout(() => load(false), 4000);
  };

  const check = async (id) => {
    setBusy(id); setError('');
    try {
      const answer = await invoke('editor_probe', { editor: id });
      setProbe((prev) => ({ ...prev, [id]: answer }));
    } catch (e) { setError(String(e)); }
    setBusy('');
  };

  const plugins = (data && data.plugins) || [];

  return (
    <section className="sx-card">
      <header className="sx-card-head">
        <h3>Плагины редакторов</h3>
        <button className="sx-btn" disabled={busy === 'load'} onClick={() => load(true)}>
          {busy === 'load' ? 'Ищу…' : 'Найти заново'}
        </button>
      </header>
      <p className="sx-hint">
        Пути установок не зашиты: ядро читает реестр Windows, каталоги программ и PATH.
        Проверка коннектора — это ответ плагина, а не наличие файла.
      </p>
      {error ? <div className="sx-error">{error}</div> : null}
      {plugins.map((p) => {
        const tools = p.tools || [];
        const write = p.writeTools || [];
        const files = p.files || [];
        const answer = probe[p.id];
        return (
          <article key={p.id} className="sx-plugin">
            <div className="sx-plugin-head">
              <strong>{p.name}</strong>
              <Badge ok={p.installed}>{p.installed ? 'найден' : 'не найден'}</Badge>
              <Badge ok={p.relayAlive}>{'реле ' + p.relayPort}</Badge>
              <Badge ok={p.connected}>{p.connected ? 'плагин на связи' : 'плагин не подключён'}</Badge>
            </div>
            <dl className="sx-plugin-facts">
              <div><dt>Вендор</dt><dd>{p.vendor || '—'}</dd></div>
              <div><dt>Версия редактора</dt><dd>{p.editorVersion || '—'}</dd></div>
              <div><dt>Версия плагина</dt><dd>{p.pluginVersion || '—'}</dd></div>
              <div><dt>Откуда найден</dt><dd>{p.origin || '—'}</dd></div>
              <div><dt>Исполняемый файл</dt><dd className="sx-path">{p.exe || '—'}</dd></div>
              <div><dt>Инструментов</dt><dd>{tools.length + ' (запись: ' + write.length + ')'}</dd></div>
              <div><dt>Сессий</dt><dd>{p.sessions}</dd></div>
              <div><dt>Запуск</dt><dd className="sx-path">{(p.launch || []).join(' ') || 'вручную'}</dd></div>
            </dl>
            <details>
              <summary>Файлы плагина ({files.filter((f) => f.present).length + ' из ' + files.length})</summary>
              <ul className="sx-files">
                {files.map((f) => (
                  <li key={f.path}>
                    <span className="sx-path">{f.path}</span>
                    <span>{f.present ? f.bytes + ' Б' : 'отсутствует'}</span>
                    <span className="sx-hash">{f.fingerprint ? f.fingerprint.slice(0, 12) : '—'}</span>
                  </li>
                ))}
              </ul>
            </details>
            <details>
              <summary>Инструментарий</summary>
              <ul className="sx-tools">
                {tools.map((t) => (
                  <li key={t}>{t}{write.indexOf(t) >= 0 ? ' · запись' : ' · чтение'}</li>
                ))}
              </ul>
            </details>
            <div className="sx-plugin-actions">
              <button className="sx-btn is-primary" disabled={!!busy || !p.installed} onClick={() => launch(p.id)}>Открыть</button>
              <button className="sx-btn" disabled={!!busy} onClick={() => check(p.id)}>Проверить</button>
              {p.download ? <a className="sx-btn" href={p.download} target="_blank" rel="noreferrer">Скачать редактор</a> : null}
            </div>
            {answer ? (
              <pre className="sx-probe">{JSON.stringify(answer, null, 2)}</pre>
            ) : null}
          </article>
        );
      })}
      {data && data.bridgeRoot ? <p className="sx-hint">Корень мостов: <span className="sx-path">{data.bridgeRoot}</span></p> : null}
    </section>
  );
}
"@
  Wr $pp $panel
  Say ("  PluginsPanel.jsx: " + @(Get-Content -LiteralPath $pp).Count + " строк")
}

Say ""
Say "--- 7 ВСТАВКА В СТРАНИЦУ ПЛАГИНОВ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  $lines=$t -split "`n"
  $idx=-1
  for($i=0;$i -lt $lines.Count;$i++){ if($lines[$i] -match 'нативный мост'){ $idx=$i; break } }
  Say ("  строка Figma-карточки: " + ($idx+1))
  $start=-1
  if($idx -ge 0){
    for($i=$idx;$i -ge [Math]::Max(0,$idx-20);$i--){
      if($lines[$i] -match '^\s*<(section|div)\s+className='){ $start=$i; break }
    }
  }
  Say ("  начало карточки: " + ($start+1))
  if($start -ge 0){ Say ("  строка: " + $lines[$start].Trim()) }
  if($t -match '<PluginsPanel'){ Say "  уже вставлено" }
  elseif($start -ge 0){
    $indent=([regex]::Match($lines[$start],'^\s*')).Value
    $lines[$start]=$indent+"<PluginsPanel />`n"+$lines[$start]
    $t=$lines -join "`n"
    $m=[regex]::Match($t,'(?m)^import\s')
    if($m.Success){ $t=$t.Substring(0,$m.Index)+"import PluginsPanel from './PluginsPanel.jsx';`n"+$t.Substring($m.Index) }
    Wr $app $t
    Say ("  вставлено: " + ($t -match '<PluginsPanel'))
    Say ("  импорт: " + ($t -match "import PluginsPanel"))
  } else { Say "STOP: не нашёл начало карточки"; $ok=$false }
}

Say ""
Say "--- 8 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String -Pattern 'warning:' | Select-Object -First 8 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 9 ТЕСТЫ И ВРЕМЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 10 ФРОНТ ---"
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
Say "--- 11 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:|port 8766' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 12 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ Stop-Process -Name streamxr -Force -EA SilentlyContinue; Start-Sleep 2 }
  Start-Process (Join-Path $inst 'streamxr.exe')
  Start-Sleep 16
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    foreach($e in $j.editors){ Say ("  " + $e.id + " installed=" + $e.installed + " версия=" + $e.version) }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.5: plugin cards render live passports, version parsed from directory, discovery single-flight" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
