import { useEffect, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import './PluginsPanel.css';
import TrustGraph from './TrustGraph.jsx';

const MARK = { figma: 'F', blender: 'B', unreal: 'U' };

const operationNames = {
  session: 'Проверка связи', tree: 'Чтение сцены', object_info: 'Проверка объекта',
  actor_info: 'Проверка актора', asset_list: 'Чтение списка ресурсов', create: 'Создание объекта',
  update: 'Обновление объекта', render: 'Рендер', export: 'Экспорт', select: 'Выделение',
  info: 'Чтение документа', level: 'Работа с уровнем', pie: 'Работа в Play Mode',
};
function operationName(tool) {
  return operationNames[String(tool).replace(/^(blender|ue|figma)_/, '')] || tool;
}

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
  const [conn, setConn] = useState({});
  const [error, setError] = useState('');
  const [project, setProject] = useState('');
  const [activity, setActivity] = useState({});
  const loading = useRef(false);

  const load = async (force) => {
    if (loading.current) return;
    loading.current = true;
    if (force) { setBusy('load'); setError(''); }
    try {
      setData(await invoke(force ? 'plugin_refresh' : 'plugin_state'));
      setPulse(await invoke('core_pulse'));
    } catch (e) { setError(String(e)); }
    loading.current = false;
    if (force) setBusy('');
  };

  useEffect(() => { load(false); }, []);
  useEffect(() => {
    let mounted = true;
    let pending = false;
    const refresh = async () => {
      if (pending) return;
      pending = true;
      try {
        const next = await invoke('plugin_activity');
        if (mounted) setActivity(next);
      } catch {
        if (mounted) setActivity({ unavailable: true });
      } finally { pending = false; }
    };
    refresh();
    const fast = setInterval(refresh, 1500);
    const discovery = setInterval(() => load(false), 30000);
    return () => { mounted = false; clearInterval(fast); clearInterval(discovery); };
  }, []);

  const open = async (id) => {
    setBusy(id); setError('');
    try {
      if (id === 'figma') await invoke('figma_bridge_start');
      const answer = id === 'figma'
        ? await invoke('figma_bridge_status')
        : await invoke('editor_connect', { editor: id, project: id === 'unreal' ? project.trim() || null : null });
      setConn((prev) => Object.assign({}, prev, { [id]: answer }));
      if (answer && answer.connected) setProbe((prev) => Object.assign({}, prev, { [id]: answer.data }));
    } catch (e) { setError(String(e)); }
    setBusy('');
    load(false);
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

  const plugins = (data?.plugins || []).map(p => ({ ...p, ...activity[p.id] }));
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
        <div>
          <h3 className="sx-plug-title">Редакторы</h3>
          <div className="sx-plug-sub">{data ? (activity.unavailable ? 'Статус связи недоступен' : 'На связи · ' + live + ' из ' + plugins.length) : 'Проверяем подключения…'}</div>
        </div>
        <span className="sx-plug-spacer" />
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
          const figma = p.id === 'figma';
          const unknown = figma ? !figmaStatus : !!activity.unavailable;
          const sent = figma ? figmaStatus?.sent : p.activity?.sent;
          const queued = figma ? figmaStatus?.queued : p.activity?.queued;
          const last = figma ? figmaStatus?.lastTiming : p.activity?.last;
          const multiple = !figma && p.sessions > 1;
          const failed = conn[p.id]?.steps?.find(step => !step.ok);
          const working = busy === p.id;
          const status = unknown ? 'Статус недоступен' : !connected ? 'Нет связи' : 'На связи';
          const action = unknown ? 'Ожидаем сведения о подключении'
            : !connected ? (working ? 'Проверяем подключение…' : ({
                figma: 'Откройте плагин в документе Figma', blender: 'Подключите Blender для работы со сценой',
                unreal: 'Выберите проект для подключения',
              }[p.id] || 'Ожидание подключения'))
            : multiple ? 'Подключено сессий · ' + p.sessions
            : sent ? 'Ожидаем ответ · ' + operationName(sent)
            : queued ? 'В очереди · ' + operationName(queued) : 'Ожидание поручения';
          return (
            <article className="sx-plug-card" data-editor={p.id} key={p.id}>
              <div className="sx-plug-name">
                <span className="sx-plug-mark">{MARK[p.id] || '?'}</span>
                <h3>{p.name}</h3>
                <span className={'sx-plug-connection' + (connected && !unknown ? ' online' : '')}>{status}</span>
              </div>
              <div className="sx-plug-work" role="status">
                <strong>{action}</strong>
                {!unknown && connected && !multiple && last?.tool && <small>
                  {last.ok === true ? 'Выполнено' : last.ok === false ? 'Ошибка' : 'Получен ответ'} · {operationName(last.tool)}
                  {Number.isFinite(last.ms ?? last.executionAndReplyMs) && ' · ' + (last.ms ?? last.executionAndReplyMs) + ' мс'}
                </small>}
                {!connected && failed && <small>{failed.detail}</small>}
                {answer?.timeout && <small>Редактор не ответил на проверку вовремя.</small>}
              </div>
              {!connected && p.id === 'unreal' && <label className="sx-plug-project">Проект Unreal
                <input className="sx-plug-proj" placeholder="Путь к файлу .uproject" value={project} onChange={e => setProject(e.target.value)} />
              </label>}
              <div className="sx-plug-actions">
                <button className="sx-plug-btn is-primary" disabled={!!busy || (!connected && !p.installed && !figma)}
                  onClick={() => connected ? check(p.id) : open(p.id)}>
                  {working ? 'Проверяем…' : connected ? 'Проверить связь' : 'Подключить'}
                </button>
              </div>
              <details className="sx-plug-det sx-plug-diagnostics">
                <summary>Подробнее о подключении</summary>
              <div className="sx-plug-chips">
                <Chip tone={p.installed ? 'ok' : 'bad'}>{p.installed ? 'найден' : 'не найден'}</Chip>
                <Chip tone={files.length && present === files.length ? 'ok' : 'bad'}>{present + '/' + files.length + ' файлов'}</Chip>
                <Chip tone={p.toolsOk ? 'ok' : (p.toolsReported && p.toolsReported.length ? 'bad' : 'warn')}>
                  {p.toolsOk ? 'инструменты в порядке' : (p.toolsReported && p.toolsReported.length ? 'инструменты разошлись' : 'инструменты не подтверждены')}
                </Chip>
                {(p.toolsNew || []).length ? <Chip tone="warn">{'новых: ' + p.toolsNew.length}</Chip> : null}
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
              {(p.toolsMissing || []).length || (p.toolsNew || []).length ? (
                <div className="sx-plug-err">
                  {(p.toolsMissing || []).length ? <div>{'Ядро ждёт, но плагин не объявил: ' + p.toolsMissing.join(', ')}</div> : null}
                  {(p.toolsNew || []).length ? <div>{'Плагин объявил новое, ядро ещё не знает: ' + p.toolsNew.join(', ')}</div> : null}
                </div>
              ) : null}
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
              {answer ? <pre className="sx-plug-probe">{JSON.stringify(answer, null, 2)}</pre> : null}
              {p.id === 'figma' && figmaBridge ? <div className="sx-plug-legacy">{figmaBridge}</div> : null}
              </details>
            </article>
          );
        })}
      </div>
      <details className="sx-plug-det">
        <summary>Диагностика ядра и реле</summary>
        <Pulse pulse={pulse} live={live} total={plugins.length} />
        <TrustGraph />
      {root ? <div className="sx-plug-sub">Корень мостов: <span className="sx-plug-mono">{root}</span></div> : null}
      </details>
    </section>
  );
}