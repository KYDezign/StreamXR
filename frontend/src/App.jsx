import { useEffect, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import AskCard from './AskCard';
import FilesPanel from './FilesPanel';
import { useAgent } from './agentChat';
import './App.css';

const IN_TAURI = typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;

const MODES = [
  { id: 'dev', label: 'Разработка', hint: 'Код, продукты, сцены, макеты' },
  { id: 'present', label: 'Презентация', hint: 'Слайды, отчёты, документы' },
  { id: 'montage', label: 'Монтаж', hint: 'Видео и проморолики' },
];

const PERSONAL = [
  { id: 'stream', label: 'Модель СТРИМ', badge: 'ур. 0' },
  { id: 'agents', label: 'Агенты' },
  { id: 'skills', label: 'Скиллы' },
  { id: 'connectors', label: 'Коннекторы' },
  { id: 'update', label: 'Обновление' },
  { id: 'plugins', label: 'Плагины' },
  { id: 'editors', label: 'Редакторы' },
  { id: 'refs', label: 'Справочники' },
];

// Порядок: Unreal Engine, Blender, Figma, PowerPoint (последним).
const CONNECTOR_DEFS = [
  {
    id: 'unreal',
    name: 'Unreal Engine',
    transport: 'http',
    target: 'http://localhost:8000/mcp',
    hint: 'Откройте проект в Unreal Engine 5.8: встроенный плагин ModelContextProtocol сам поднимает сервер. ' +
      'AI_NPZ слушает порт 8000, мастерские UIKit — 8010 и выше (адрес можно поменять).',
  },
  {
    id: 'blender',
    name: 'Blender',
    transport: 'stdio',
    target: 'uvx blender-mcp',
    hint: 'Нужны uv и аддон BlenderMCP: в Blender включите аддон и нажмите Connect.',
  },
  {
    id: 'figma',
    name: 'Figma',
    transport: 'http',
    target: 'http://127.0.0.1:3845/mcp',
    hint: 'Откройте десктопное приложение Figma и включите сервер Dev Mode MCP в его настройках.',
  },
  {
    id: 'powerpoint',
    name: 'PowerPoint',
    transport: 'stdio',
    target: '',
    placeholder: 'команда запуска MCP-сервера для PowerPoint',
    hint: 'Подключаем последним.',
  },
];

const PROVIDERS = [
  { id: 'gigachat', label: 'GigaChat (Сбер)' },
  { id: 'router', label: 'RouterAPI' },
];

// Идентификаторы для поля model по документации Сбера.
const GIGACHAT_MODELS = [
  { id: 'GigaChat-3-Ultra', label: 'GigaChat 3 Ultra', note: 'Физическим лицам доступна в freemium-режиме.' },
  { id: 'GigaChat-2-Max', label: 'GigaChat 2 Max' },
  { id: 'GigaChat-2-Pro', label: 'GigaChat 2 Pro' },
  { id: 'GigaChat-2', label: 'GigaChat 2 Lite', note: 'Идентификатор GigaChat-2. Если не отвечает, проверьте его по документации Сбера.' },
];

// Примеры идентификаторов из каталога routerapi.ru/models.
const ROUTER_PRESETS = [
  'anthropic/claude-sonnet-5.5',
  'deepseek/deepseek-v4-pro',
  'openai/gpt-6.1-sol',
  'google/gemini-2.5-flash',
];

const SCOPES = [
  { id: 'GIGACHAT_API_PERS', label: 'Физическое лицо (PERS)' },
  { id: 'GIGACHAT_API_B2B', label: 'Юрлицо, пакеты (B2B)' },
  { id: 'GIGACHAT_API_CORP', label: 'Юрлицо, по факту (CORP)' },
];

const PROJECTS_KEY = 'streamxr.projects';
const CHATS_KEY = 'streamxr.chats';

function load(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function save(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* хранилище недоступно — работаем без сохранения */
  }
}

function Logo() {
  return (
    <div className="logo">
      <span className="logo-mark">X</span>
      <span className="logo-text">StreamXR</span>
    </div>
  );
}

function AgentBadge() {
  const [s, setS] = useState(null);
  useEffect(() => {
    if (!IN_TAURI) return;
    let alive = true;
    const tick = () =>
      invoke('agent_stats').then((v) => { if (alive) setS(v); }).catch(() => {});
    tick();
    const id = setInterval(tick, 5000);
    return () => { alive = false; clearInterval(id); };
  }, []);
  if (!s || !s.steps) return null;
  return (
    <span className="agent-badge" title={`последний шаг: ${s.lastTs}`}>
      агентов {s.roles} · шагов {s.steps} · {s.lastRole} {s.lastStatus}
    </span>
  );
}

function ModelBar({ provider, model, models, onProvider, onModel, configured }) {
  return (
    <div className="modelbar">
      <label>
        ИИ
        <select value={provider} onChange={(e) => onProvider(e.target.value)}>
          {PROVIDERS.map((p) => (
            <option key={p.id} value={p.id}>{p.label}</option>
          ))}
        </select>
      </label>
      <label>
        Модель
        <select value={model} onChange={(e) => onModel(e.target.value)} disabled={models.length === 0}>
          {models.length === 0 && <option value="">нет моделей</option>}
          {models.map((m) => (
            <option key={m.id} value={m.id}>{m.label}</option>
          ))}
        </select>
      </label>
      <span className={`dot ${configured ? 'ok' : ''}`}>
        {configured ? 'ключ задан' : 'ключ не задан'}
      </span>
    </div>
  );
}

// Простое отображение разметки ответов (заголовки, списки, **жирный**, `код`, блоки кода).
function Inline({ text }) {
  const parts = String(text).split(/(\*\*[^*]+\*\*|`[^`]+`)/g);
  return (
    <>
      {parts.map((p, i) => {
        if (p.length > 4 && p.startsWith('**') && p.endsWith('**')) return <b key={i}>{p.slice(2, -2)}</b>;
        if (p.length > 2 && p.startsWith('`') && p.endsWith('`')) return <code key={i}>{p.slice(1, -1)}</code>;
        return p;
      })}
    </>
  );
}

function Rich({ text }) {
  const lines = String(text).split('\n');
  const blocks = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (line.startsWith('```')) {
      const code = [];
      i += 1;
      while (i < lines.length && !lines[i].startsWith('```')) {
        code.push(lines[i]);
        i += 1;
      }
      i += 1;
      blocks.push(<pre key={blocks.length}><code>{code.join('\n')}</code></pre>);
      continue;
    }
    const heading = line.match(/^#{1,6}\s+(.*)$/);
    if (heading) {
      blocks.push(<div key={blocks.length} className="md-h"><Inline text={heading[1]} /></div>);
      i += 1;
      continue;
    }
    if (/^\s*[*-]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*[*-]\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*[*-]\s+/, ''));
        i += 1;
      }
      blocks.push(
        <ul key={blocks.length}>
          {items.map((t, k) => <li key={k}><Inline text={t} /></li>)}
        </ul>
      );
      continue;
    }
    if (line.trim() !== '') {
      blocks.push(<p key={blocks.length}><Inline text={line} /></p>);
    }
    i += 1;
  }
  return <>{blocks}</>;
}

function Workspace({ mode, project, messages, busy, onSend, searchOn, onSearchOn, agent, onRate, onClear }) {
  const [text, setText] = useState('');
  const endRef = useRef(null);
  const areaRef = useRef(null);

  // Поле ввода растёт по строкам до предела, дальше прокрутка внутри поля.
  function fitArea() {
    const el = areaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = Math.min(el.scrollHeight, 200) + 'px';
  }

  useEffect(() => { fitArea(); }, [text]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: 'end' });
  }, [messages, busy]);

  function submit() {
    const value = text.trim();
    if (!value || busy) return;
    setText('');
    onSend(value);
  }

  if (mode.id === 'montage') {
    return (
      <div className="empty">
        <h2>Монтаж</h2>
        <p>Этот режим появится на последнем этапе разработки.</p>
      </div>
    );
  }

  return (
    <div className="workspace">
      <div className="messages">
        {messages.length === 0 && (
          <div className="empty">
            <h2>{project ? project.name : 'Проект не выбран'}</h2>
            <p>{mode.hint}</p>
          </div>
        )}
        {messages.map((m, i) => {
          if (m.role === 'ask') return <AskCard key={i} ask={agent.asks[m.askId]} onAnswer={agent.answer} />;
          if (m.role === 'tool') return <div key={i} className={`msg tool ${m.failed ? 'failed' : ''}`}>{m.content}</div>;
          return (
            <div key={i} className={`msg ${m.role}`}>
              {m.role === 'assistant' ? <Rich text={m.content} /> : m.content}
              {m.role === 'assistant' && m.meta && (
                <div className="meta">
                  {m.meta}
                  {m.turnId && !m.rated && (
                    <span className="rate">
                      <button title="Получилось" onClick={() => onRate(i, m.turnId, 'ok')}>👍</button>
                      <button title="Не получилось" onClick={() => onRate(i, m.turnId, 'fail')}>👎</button>
                    </span>
                  )}
                  {m.rated && <span className="rate">оценено</span>}
                </div>
              )}
            </div>
          );
        })}
        {busy && <div className="msg system">Думаю…</div>}
        <div ref={endRef} />
      </div>
      <div className="composer">
        <div className="compose-box">
          <textarea
            ref={areaRef}
            value={text}
            placeholder="Опишите задачу…"
            rows={1}
            onChange={(e) => { setText(e.target.value); fitArea(); }}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                submit();
              }
            }}
          />
          <button
            className="send"
            onClick={submit}
            disabled={busy || !text.trim()}
            title="Отправить (Enter), Shift+Enter — новая строка"
          >
            ↑
          </button>
          <button className="ghost" onClick={onClear} disabled={busy || messages.length === 0} title="Начать разговор заново">Очистить</button>
        </div>
        <label className="toggle">
          <input type="checkbox" checked={searchOn} onChange={(e) => onSearchOn(e.target.checked)} />
          Искать в интернете перед ответом
        </label>
      </div>
    </div>
  );
}

const TEST_PROMPT = 'Ответь одним словом: готов';

function useModelTests(command) {
  const [results, setResults] = useState({});
  async function test(id) {
    setResults((r) => ({ ...r, [id]: { busy: true } }));
    try {
      const reply = await invoke(command, {
        messages: [{ role: 'user', content: TEST_PROMPT }],
        model: id,
      });
      setResults((r) => ({ ...r, [id]: { ok: true, text: reply.text, model: reply.model } }));
    } catch (e) {
      setResults((r) => ({ ...r, [id]: { error: String(e) } }));
    }
  }
  return [results, test];
}

function ModelTable({ models, results, onTest, onRemove, disabled }) {
  if (models.length === 0) return <div className="muted">Список моделей пуст.</div>;
  return (
    <ul className="mlist">
      {models.map((m) => {
        const r = results[m.id] || {};
        const state = r.busy ? 'проверяю…' : r.ok ? 'работает' : r.error ? 'ошибка' : 'не проверено';
        return (
          <li key={m.id}>
            <div className="mrow">
              <div className="mname">
                <b>{m.label}</b>
                <code>{m.id}</code>
              </div>
              <span className={`mstat ${r.ok ? 'ok' : r.error ? 'bad' : ''}`}>{state}</span>
              <button className="ghost" onClick={() => onTest(m.id)} disabled={disabled || r.busy}>Проверить</button>
              {onRemove && (
                <button className="ghost" onClick={() => onRemove(m.id)} title="Убрать из списка">×</button>
              )}
            </div>
            {m.note && <div className="mnote">{m.note}</div>}
            {r.ok && <div className="mnote">Ответ: {r.text || '(пусто)'}{r.model ? ` · модель в ответе: ${r.model}` : ''}</div>}
            {r.error && <div className="note">{r.error}</div>}
          </li>
        );
      })}
    </ul>
  );
}

function GigaChatPanel({ onChanged }) {
  const [key, setKey] = useState('');
  const [scope, setScope] = useState('GIGACHAT_API_PERS');
  const [insecure, setInsecure] = useState(false);
  const [configured, setConfigured] = useState(false);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [results, test] = useModelTests('gigachat_chat');

  async function refresh() {
    if (!IN_TAURI) return;
    try {
      const st = await invoke('connection_status');
      setConfigured(st.configured);
      setScope(st.scope);
      setInsecure(st.insecure);
      onChanged(st.configured);
    } catch (e) {
      setNote(String(e));
    }
  }

  useEffect(() => { refresh(); }, []);

  async function run(action, okText) {
    setBusy(true);
    setNote('');
    try {
      await action();
      if (okText) setNote(okText);
      await refresh();
    } catch (e) {
      setNote(String(e));
    } finally {
      setBusy(false);
    }
  }

  const saveKey = () => run(async () => {
    await invoke('save_credentials', { key, scope, insecure });
    setKey('');
  }, 'Сохранено.');
  const clearKey = () => run(() => invoke('clear_credentials'), 'Ключ удалён.');

  if (!IN_TAURI) {
    return (
      <div className="section">
        <h2>Подключение GigaChat</h2>
        <p>Доступно только в установленном приложении StreamXR.</p>
      </div>
    );
  }

  return (
    <div className="section">
      <h2>Подключение GigaChat (Сбер)</h2>
      <p>
        Прямое подключение через API Сбера. Ключ хранится в хранилище учётных данных Windows и не попадает в проект и git.
        Статус: <b>{configured ? 'ключ задан' : 'ключ не задан'}</b>.
      </p>

      <div className="form">
        <label>
          Ключ авторизации
          <input
            type="password"
            value={key}
            placeholder={configured ? 'введите новый ключ, чтобы заменить' : 'Authorization key'}
            onChange={(e) => setKey(e.target.value)}
            autoComplete="off"
          />
        </label>
        <label>
          Тип доступа
          <select value={scope} onChange={(e) => setScope(e.target.value)}>
            {SCOPES.map((sc) => (
              <option key={sc.id} value={sc.id}>{sc.label}</option>
            ))}
          </select>
        </label>
        <label className="check">
          <input type="checkbox" checked={insecure} onChange={(e) => setInsecure(e.target.checked)} />
          Не проверять сертификаты (включайте, только если без этого не соединяется)
        </label>
        <div className="row">
          <button onClick={saveKey} disabled={busy || !key.trim()}>Сохранить</button>
          <button className="ghost" onClick={clearKey} disabled={busy || !configured}>Удалить ключ</button>
        </div>
        {note && <div className="note">{note}</div>}
      </div>

      <h2 className="sub">Модели</h2>
      <p>Доступность модели зависит от вашего тарифа. Если модель недоступна, кнопка «Проверить» покажет причину.</p>
      <ModelTable models={GIGACHAT_MODELS} results={results} onTest={test} disabled={!configured} />
    </div>
  );
}

function RouterPanel({ models, onModels, onChanged }) {
  const [key, setKey] = useState('');
  const [configured, setConfigured] = useState(false);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [newModel, setNewModel] = useState('');
  const [catalog, setCatalog] = useState([]);
  const [results, test] = useModelTests('router_chat');

  async function refresh() {
    if (!IN_TAURI) return;
    try {
      const ok = await invoke('router_status');
      setConfigured(ok);
      onChanged(ok);
    } catch (e) {
      setNote(String(e));
    }
  }

  useEffect(() => { refresh(); }, []);

  async function run(action, okText) {
    setBusy(true);
    setNote('');
    try {
      await action();
      if (okText) setNote(okText);
      await refresh();
    } catch (e) {
      setNote(String(e));
    } finally {
      setBusy(false);
    }
  }

  const saveKey = () => run(async () => {
    await invoke('save_router_key', { key });
    setKey('');
  }, 'Сохранено.');
  const clearKey = () => run(() => invoke('clear_router_key'), 'Ключ удалён.');
  const loadCatalog = () => run(async () => {
    const ids = await invoke('router_models');
    setCatalog(ids);
    setNote(`Каталог загружен: ${ids.length} моделей. Начните вводить имя в поле «Добавить модель».`);
  });

  function addModel() {
    const id = newModel.trim();
    if (!id) return;
    if (models.includes(id)) {
      setNote('Эта модель уже в списке.');
      return;
    }
    onModels([...models, id]);
    setNewModel('');
    setNote('');
  }

  if (!IN_TAURI) {
    return (
      <div className="section">
        <h2>Подключение RouterAPI</h2>
        <p>Доступно только в установленном приложении StreamXR.</p>
      </div>
    );
  }

  return (
    <div className="section">
      <h2>Подключение RouterAPI</h2>
      <p>
        Единый API с моделями разных разработчиков. Формат запросов совместим с OpenAI,
        адрес <code>https://routerapi.ru/api/v1</code>, авторизация по ключу (Bearer).
        Ключ создаётся в кабинете на routerapi.ru и хранится в хранилище учётных данных Windows.
        Статус: <b>{configured ? 'ключ задан' : 'ключ не задан'}</b>.
      </p>

      <div className="form">
        <label>
          Ключ API
          <input
            type="password"
            value={key}
            placeholder={configured ? 'введите новый ключ, чтобы заменить' : 'API key'}
            onChange={(e) => setKey(e.target.value)}
            autoComplete="off"
          />
        </label>
        <div className="row">
          <button onClick={saveKey} disabled={busy || !key.trim()}>Сохранить</button>
          <button className="ghost" onClick={clearKey} disabled={busy || !configured}>Удалить ключ</button>
        </div>
        {note && <div className="note">{note}</div>}
      </div>

      <h2 className="sub">Модели</h2>
      <p>
        Модели берутся из каталога routerapi.ru/models: нужен точный идентификатор вида <code>разработчик/модель</code>.
        Добавьте нужные, они появятся в списке выбора вверху.
      </p>
      <div className="conn-row add-row">
        <input
          list="router-catalog"
          value={newModel}
          placeholder="например, deepseek/deepseek-v4-pro"
          onChange={(e) => setNewModel(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') addModel(); }}
        />
        <datalist id="router-catalog">
          {catalog.map((id) => <option key={id} value={id} />)}
        </datalist>
        <button onClick={addModel} disabled={!newModel.trim()}>Добавить</button>
        <button className="ghost" onClick={loadCatalog} disabled={busy || !configured}>Загрузить каталог</button>
      </div>
      <ModelTable
        models={models.map((id) => ({ id, label: id }))}
        results={results}
        onTest={test}
        onRemove={(id) => onModels(models.filter((m) => m !== id))}
        disabled={!configured}
      />
      <div className="row reset-row">
        <button className="ghost" onClick={() => onModels(ROUTER_PRESETS)}>Вернуть примеры из каталога</button>
      </div>
    </div>
  );
}

function UpdatePanel() {
  const [current, setCurrent] = useState('');
  const [info, setInfo] = useState(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!IN_TAURI) return;
    invoke('app_version').then(setCurrent).catch((e) => setNote(String(e)));
  }, []);

  async function check() {
    setBusy(true);
    setNote('');
    try {
      setInfo(await invoke('check_update'));
    } catch (e) {
      setNote(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function install() {
    if (!info?.installer) return;
    setBusy(true);
    setNote('');
    try {
      await invoke('run_installer', { path: info.installer });
      setNote('Установщик запущен. После установки закройте и откройте приложение.');
    } catch (e) {
      setNote(String(e));
    } finally {
      setBusy(false);
    }
  }

  if (!IN_TAURI) return <p>Обновление доступно только в установленном приложении.</p>;

  return (
    <div>
      <p>Установленная версия: <b>{current || '…'}</b></p>
      <div className="row">
        <button onClick={check} disabled={busy}>Проверить обновления</button>
        <button className="ghost" onClick={install} disabled={busy || !info?.installer}>Установить</button>
      </div>
      {info && !info.available && <div className="note">Новых версий нет.</div>}
      {info?.available && <div className="note">{`Доступна версия ${info.available}\n${info.installer}`}</div>}
      {note && <div className="note">{note}</div>}
    </div>
  );
}

function ConnectorsPanel() {
  const [cfg, setCfg] = useState(() => load('streamxr.connectors', {}));
  const [info, setInfo] = useState({});

  useEffect(() => save('streamxr.connectors', cfg), [cfg]);

  function patch(id, p) {
    setInfo((all) => ({ ...all, [id]: { ...(all[id] || {}), ...p } }));
  }

  useEffect(() => {
    if (!IN_TAURI) return;
    invoke('mcp_status')
      .then(async (ids) => {
        for (const id of ids) {
          try {
            const tools = await invoke('mcp_tools', { id });
            patch(id, { connected: true, tools });
          } catch {
            /* сервер уже недоступен */
          }
        }
      })
      .catch(() => {});
  }, []);

  async function connect(def) {
    const target = (cfg[def.id]?.target ?? def.target).trim();
    patch(def.id, { busy: true, error: '' });
    try {
      const r = await invoke('mcp_connect', { id: def.id, transport: def.transport, target });
      patch(def.id, { connected: true, tools: r.tools, serverName: r.serverName });
    } catch (e) {
      patch(def.id, { connected: false, tools: [], error: String(e) });
    } finally {
      patch(def.id, { busy: false });
    }
  }

  async function disconnect(def) {
    patch(def.id, { busy: true, error: '' });
    try {
      await invoke('mcp_disconnect', { id: def.id });
      patch(def.id, { connected: false, tools: [] });
    } catch (e) {
      patch(def.id, { error: String(e) });
    } finally {
      patch(def.id, { busy: false });
    }
  }

  if (!IN_TAURI) return <p>Подключение программ работает только в установленном приложении.</p>;

  return (
    <div className="connectors">
      <FilesPanel />
      {CONNECTOR_DEFS.map((def) => {
        const st = info[def.id] || {};
        const target = cfg[def.id]?.target ?? def.target;
        return (
          <div key={def.id} className="conn">
            <div className="conn-head">
              <span className={`dot ${st.connected ? 'ok' : ''}`}>{def.name}</span>
              <em>{st.connected ? `подключено · инструментов: ${st.tools?.length ?? 0}` : 'не подключено'}</em>
            </div>
            <p className="hint">{def.hint}</p>
            <div className="conn-row">
              <input
                value={target}
                placeholder={def.placeholder || ''}
                disabled={st.connected}
                onChange={(e) => setCfg((c) => ({ ...c, [def.id]: { target: e.target.value } }))}
              />
              {st.connected ? (
                <button className="ghost" onClick={() => disconnect(def)} disabled={st.busy}>Отключить</button>
              ) : (
                <button onClick={() => connect(def)} disabled={st.busy || !target.trim()}>
                  {st.busy ? 'Подключаю…' : 'Подключить'}
                </button>
              )}
            </div>
            {st.error && <div className="note">{st.error}</div>}
            {st.connected && st.tools?.length > 0 && (
              <details className="tools">
                <summary>Инструменты ({st.tools.length})</summary>
                <ul>
                  {st.tools.map((t) => (
                    <li key={t.name}><b>{t.name}</b>{t.description ? ` — ${String(t.description).split('\n')[0]}` : ''}</li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        );
      })}
    </div>
  );
}

function Section({ item, agent }) {
  return (
    <div className="section">
      <h2>{item.label}</h2>
      {item.id === 'update' ? (
        <UpdatePanel />
      ) : item.id === 'connectors' ? (
        <ConnectorsPanel />
      ) : item.id === 'stream' ? (
        <>
          <p>Уровень обучения: <b>0</b>. Локальная модель ещё не обучалась; пока СТРИМ копит опыт и подмешивает похожие прошлые случаи в запрос к облачной модели.</p>
          <div className="bar"><div style={{ width: `${Math.min(100, agent.stats.total * 2)}%` }} /></div>
          <p>Накоплено случаев: <b>{agent.stats.total}</b> (получилось {agent.stats.ok}, частично {agent.stats.partial}, не получилось {agent.stats.fail}).</p>
          {agent.journalPath && <p className="muted">Журнал: {agent.journalPath}. В нём только отфильтрованный текст запросов и шаги, без ключей.</p>}
        </>
      ) : (
        <p>Раздел пока пуст.</p>
      )}
    </div>
  );
}

export default function App() {
  const [modeId, setModeId] = useState('dev');
  const [projects, setProjects] = useState(() => load(PROJECTS_KEY, []));
  const [chats, setChats] = useState(() => load(CHATS_KEY, {}));
  const [projectId, setProjectId] = useState(null);
  const [sectionId, setSectionId] = useState(null);
  const [sel, setSel] = useState(() => load('streamxr.selection', { provider: 'gigachat', model: 'GigaChat-3-Ultra' }));
  const [routerModels, setRouterModels] = useState(() => load('streamxr.routerModels', ROUTER_PRESETS));
  const [keys, setKeys] = useState({ gigachat: false, router: false });
  const [busy, setBusy] = useState(false);
  const [searchOn, setSearchOn] = useState(() => load('streamxr.search', false));

  useEffect(() => save('streamxr.search', searchOn), [searchOn]);
  useEffect(() => save('streamxr.selection', sel), [sel]);
  useEffect(() => save('streamxr.routerModels', routerModels), [routerModels]);
  useEffect(() => save(PROJECTS_KEY, projects), [projects]);
  useEffect(() => save(CHATS_KEY, chats), [chats]);

  useEffect(() => {
    if (!IN_TAURI) return;
    invoke('connection_status')
      .then((st) => setKeys((k) => ({ ...k, gigachat: st.configured })))
      .catch(() => {});
    invoke('router_status')
      .then((ok) => setKeys((k) => ({ ...k, router: ok })))
      .catch(() => {});
  }, []);

  const provider = sel.provider;
  const providerLabel = PROVIDERS.find((p) => p.id === provider)?.label || provider;
  const modelList = provider === 'router'
    ? routerModels.map((id) => ({ id, label: id }))
    : GIGACHAT_MODELS;
  const model = modelList.some((m) => m.id === sel.model) ? sel.model : (modelList[0]?.id || '');
  const configured = !!keys[provider];

  function pickProvider(id) {
    const list = id === 'router' ? routerModels : GIGACHAT_MODELS.map((m) => m.id);
    setSel({ provider: id, model: list[0] || '' });
  }

  const mode = MODES.find((m) => m.id === modeId);
  const project = projects.find((p) => p.id === projectId) || null;
  const section = PERSONAL.find((s) => s.id === sectionId) || null;
  const chatKey = `${projectId || 'none'}:${modeId}`;
  const agent = useAgent({
    provider, model, providerLabel, projectName: project ? project.name : '', modeLabel: mode.label,
  });
  const messages = chats[chatKey] || [];

  function addProject() {
    const name = window.prompt('Название проекта');
    if (!name || !name.trim()) return;
    const p = { id: String(Date.now()), name: name.trim() };
    setProjects((list) => [...list, p]);
    setProjectId(p.id);
    setSectionId(null);
  }

  function append(key, msg) {
    setChats((all) => ({ ...all, [key]: [...(all[key] || []), msg] }));
  }

  function rateMessage(index, turnId, outcome) {
    agent.rate(turnId, outcome);
    setChats((all) => {
      const list = [...(all[chatKey] || [])];
      if (list[index]) list[index] = { ...list[index], rated: outcome };
      return { ...all, [chatKey]: list };
    });
  }

  async function send(content) {
    const key = chatKey;
    const history = [...(chats[key] || []), { role: 'user', content }];
    append(key, { role: 'user', content });

    if (!IN_TAURI) {
      append(key, { role: 'system', content: 'Связь с ИИ работает только в установленном приложении.' });
      return;
    }

    if (!model) {
      append(key, { role: 'system', content: 'Не выбрана модель. Добавьте её в разделе «Подключение».' });
      return;
    }
    if (!configured) {
      append(key, { role: 'system', content: `Для «${providerLabel}» не задан ключ. Откройте раздел «Подключение».` });
      return;
    }

    setBusy(true);
    try {
      const payload = history
        .filter((m) => m.role === 'user' || m.role === 'assistant')
        .map((m) => ({ role: m.role, content: m.content }));

      if (searchOn) {
        try {
          const hits = await invoke('web_search', { query: content.slice(0, 200) });
          const lines = hits.map((h, i) => `[${i + 1}] ${h.title}\n${h.url}\n${h.snippet}`);
          payload.unshift({
            role: 'system',
            content:
              'Ниже результаты поиска в интернете по запросу пользователя. Опирайся на них, ' +
              'если они относятся к вопросу, и указывай номера источников [1], [2]. ' +
              'Если в результатах нет ответа, скажи об этом.\n\n' + lines.join('\n\n'),
          });
          append(key, {
            role: 'sources',
            content: 'Источники:\n' + hits.map((h, i) => `[${i + 1}] ${h.title} — ${h.url}`).join('\n'),
          });
        } catch (e) {
          append(key, { role: 'sources', content: `Поиск не удался: ${String(e)}` });
        }
      }

      await agent.run({ payload, text: content, append: (m) => append(key, m) });
    } catch (e) {
      append(key, { role: 'system', content: String(e) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app">
      <aside className="sidebar">
        <Logo />

        <div className="cat">
          <div className="cat-head">
            <span>Проекты</span>
            <button className="icon" onClick={addProject} title="Новый проект">+</button>
          </div>
          {projects.length === 0 && <div className="muted">Пока нет проектов</div>}
          {projects.map((p) => (
            <button
              key={p.id}
              className={`item ${p.id === projectId && !sectionId ? 'active' : ''}`}
              onClick={() => { setProjectId(p.id); setSectionId(null); }}
            >
              {p.name}
            </button>
          ))}
        </div>

        <div className="cat">
          <div className="cat-head"><span>Персонализация</span></div>
          {PERSONAL.map((s) => (
            <button
              key={s.id}
              className={`item ${s.id === sectionId ? 'active' : ''}`}
              onClick={() => setSectionId(s.id)}
            >
              <span>{s.label}</span>
              {s.badge && <small>{s.badge}</small>}
            </button>
          ))}
        </div>

        <div className="cat">
          <div className="cat-head"><span>Подключение</span></div>
          {PROVIDERS.map((p) => (
            <button
              key={p.id}
              className={`item ${sectionId === `conn-${p.id}` ? 'active' : ''}`}
              onClick={() => setSectionId(`conn-${p.id}`)}
            >
              <span>{p.label}</span>
              <small>{keys[p.id] ? 'ключ задан' : 'нет ключа'}</small>
            </button>
          ))}
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <nav className="modes">
            {MODES.map((m) => (
              <button
                key={m.id}
                className={m.id === modeId ? 'active' : ''}
                onClick={() => { setModeId(m.id); setSectionId(null); }}
              >
                {m.label}
              </button>
            ))}
          </nav>
          <ModelBar
            provider={provider}
            model={model}
            models={modelList}
            configured={configured}
            onProvider={pickProvider}
            onModel={(id) => setSel({ provider, model: id })}
          />
          <AgentBadge />
        </header>

        <section className="content">
          {sectionId === 'conn-gigachat' ? (
            <GigaChatPanel onChanged={(ok) => setKeys((k) => ({ ...k, gigachat: ok }))} />
          ) : sectionId === 'conn-router' ? (
            <RouterPanel
              models={routerModels}
              onModels={setRouterModels}
              onChanged={(ok) => setKeys((k) => ({ ...k, router: ok }))}
            />
          ) : section ? (
            <Section item={section} agent={agent} />
          ) : (
            <Workspace onClear={() => setChats((all) => ({ ...all, [chatKey]: [] }))}
              mode={mode}
              project={project}
              messages={messages}
              busy={busy}
              onSend={send}
              searchOn={searchOn}
              onSearchOn={setSearchOn}
              agent={agent}
              onRate={rateMessage}
            />
          )}
        </section>
      </main>
    </div>
  );
}
