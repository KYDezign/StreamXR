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