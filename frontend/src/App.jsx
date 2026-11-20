import StreamCorePanel from './StreamCorePanel';
import LivePreloader from './LivePreloader';
import LocalSetup from './LocalSetup';
import LocalMap from './LocalMap';
import AgentGraph from './AgentGraph';
import LocalModelsPanel from './localModels';
import { useEffect, useRef, useState } from 'react';
import BacklogView from './BacklogView';
import { AutonomySwitch } from './AutonomySwitch';
import { autoConnectAll, requestStop } from './autonomy';
import { invoke } from '@tauri-apps/api/core';
import AskCard from './AskCard';
import FilesPanel from './FilesPanel';
import StreamStatus from './StreamStatus';
import ConceptPreview from './ConceptPreview';
import ControlTree from './ControlTree';
import { useAgent } from './agentChat';
import './App.css';
import './dockMount';
import BacklogPanel from './BacklogPanel.jsx';
import ScreenPanel from './ScreenPanel.jsx';

window.addEventListener('error', (e) => {
  const pre = document.createElement('pre');
  pre.style.cssText = 'color:#ff8080;padding:16px;white-space:pre-wrap';
  pre.textContent = 'Ошибка запуска: ' + (e && e.message ? e.message : String(e));
  document.body.replaceChildren(pre);
});
const IN_TAURI = typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;

const MODES = [
  { id: 'dev', label: 'Разработка', hint: 'Код, продукты, сцены, макеты' },
  { id: 'present', label: 'Презентация', hint: 'Слайды, отчёты, документы' },
  { id: 'montage', label: 'Монтаж', hint: 'Видео и проморолики' },
];

const PERSONAL = [
  { id: 'stream-core', label: 'Ядро СТРИМ' },
  { id: 'agent-map', label: 'Карта агентов' },
  { id: 'control', label: 'Управление' },
  { id: 'screen', label: 'Экран' },
  { id: 'backlog', label: 'Бэклог проекта' },
  { id: 'connectors', label: 'Коннекторы' },
  { id: 'update', label: 'Обновление' },
  { id: 'refs', label: 'Справочники' },
  { id: 'concept', label: 'Концепты' },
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
  { id: 'ollama', label: 'СТРИМ (локально)' },
];
const SX_PROVIDERS = PROVIDERS.filter((p) => p.id !== 'local');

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
const SYSTEM_COMMANDS = [
  'задач', 'беклог', 'по порядку', 'сделай', 'выполняй', 'продолжай', 
  'p0', 'p1', 'p2', 'p3', 'p4', 'автономн', 'до конца', 'реестр', 'умеешь', 'систем', 'streamxr', 'стрим', 'интерфейс', 'состоит', 'состав', 'архитектур', 'компонент', 'модул', 'версия', 'агент', 'модел', 'навык', 'инструмент', 'коннектор', 'паспорт', 'себя', 'приложен'
];
function isSystemCommand(s) {
  const lower = String(s || '').toLowerCase();
  return SYSTEM_COMMANDS.some(kw => lower.includes(kw));
}

// SELF-PATH v2: короткие вопросы о себе — без веб-поиска. Список совпадает с agentChat.js.
const SELF_ASK_RE = [
    /^(а )?что (ты )?умеешь$/,
    /^что ты можешь$/,
    /^кто ты$/,
    /^расскажи о себе$/,
    /^из чего (ты )?состоишь$/,
    /^какие (у тебя )?(есть )?агенты$/,
    /^какие (у тебя )?(есть )?модели$/,
    /^какие (у тебя )?(есть )?навыки$/,
    /^какие (у тебя )?(есть )?инструменты$/,
    /^какая (у тебя )?версия$/,
    /^(покажи|дай) (реестр|статус|состояние)( ядра| стрим)?$/
  ];
function isSelfAsk(s) {
  const n = String(s || '').toLowerCase().replace(/ё/g, 'е')
    .replace(/\s+/g, ' ').replace(/[?!.\s]+$/, '').trim();
  return SELF_ASK_RE.some((re) => re.test(n));
}


const SELF_Q_RE = /(что\s+ты\s+умеешь|что\s+можешь|из\s+чего\s+(ты\s+)?состоишь|твои\s+возможност|кто\s+ты|расскажи\s+о\s+себе|твоя\s+структур|интерфейс\s+стрима|где\s+хранит|какие\s+есть\s+(агенты|модели|навыки|инструменты)|какие\s+(агенты|модели|навыки|инструменты)|опиши\s+процесс|как\s+ты\s+работаешь|как\s+ты\s+думаешь|как\s+ты\s+анализируешь|твой\s+процесс|твоя\s+логика|как\s+работает\s+стрим|процесс\s+работы|алгоритм\s+работы|рассуждени)/i;
function isSelfQ(s) { return SELF_Q_RE.test(String(s || '')); }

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

// B44: после принятия релиза агент чистоты убирает лишнее (в карантин, ничего не удаляется).
async function runHygiene() {
  try {
    const out = String(await invoke('shell_run', { command: 'python repo_hygiene.py apply --yes' }));
    const lines = out.split('\n');
    const first = lines.find((l) => l.includes('Чистота репозитория')) || '';
    const moved = lines.find((l) => l.startsWith('Перенесено')) || 'Переносить в карантин было нечего.';
    const m = first.match(/с оговорками (\d+)/);
    const left = m && Number(m[1]) > 0 ? ` На ваше решение: ${m[1]} пунктов, список в logs\\hygiene_report.md.` : '';
    return `Агент чистоты репозитория: ${moved}${left}`;
  } catch (e) {
    return 'Агент чистоты репозитория не отработал: ' + String(e);
  }
}

/** Карточки подтверждений живут только в памяти: в сохранённой истории они давали «Запрос разрешения устарел». */
function stripAsks(all) {
  const out = {};
  for (const [k, list] of Object.entries(all || {})) out[k] = Array.isArray(list) ? list.filter((m) => m && m.role !== 'ask') : list;
  return out;
}

function SxPalette({ open, onClose, items }) {
  const [q, setQ] = useState('');
  const [sel, setSel] = useState(0);
  useEffect(() => { if (open) { setQ(''); setSel(0); } }, [open]);
  if (!open) return null;
  const list = items.filter((it) => !q || (it.label + ' ' + (it.hint || '')).toLowerCase().includes(q.toLowerCase())).slice(0, 12);
  const run = (it) => { if (it) { it.run(); onClose(); } };
  return (
    <div className="sx-pal-scrim" onClick={onClose}>
      <div className="sx-pal" onClick={(e) => e.stopPropagation()}>
        <input autoFocus value={q} placeholder="Раздел, режим, проект… (Ctrl+K)"
          onChange={(e) => { setQ(e.target.value); setSel(0); }}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown') { e.preventDefault(); setSel((s) => Math.min(list.length - 1, s + 1)); }
            else if (e.key === 'ArrowUp') { e.preventDefault(); setSel((s) => Math.max(0, s - 1)); }
            else if (e.key === 'Enter') { e.preventDefault(); run(list[sel]); }
            else if (e.key === 'Escape') { e.preventDefault(); onClose(); }
          }} />
        <div className="sx-pal-list">
          {list.map((it, i) => (
            <div key={it.id} className={`sx-pal-item ${i === sel ? 'sel' : ''}`} onMouseEnter={() => setSel(i)} onClick={() => run(it)}>
              <span>{it.label}</span><small>{it.hint || ''}</small>
            </div>
          ))}
          {list.length === 0 && <div className="sx-pal-empty">Ничего не найдено</div>}
        </div>
      </div>
    </div>
  );
}
function Logo() {
  return (
    <div className="logo">
      <span className="logo-mark">X</span>
      <span className="logo-text">StreamXR</span>
    </div>
  );
}

// Группа 3: живая плашка уровня Модели СТРИМ (по оценкам 👍/👎 в журнале).
const STREAM_LEVELS = ['сбор опыта', 'поиск по опыту', 'набор для дообучения', 'дообучение'];
function useStreamLevel() {
  const [s, setS] = useState({ level: 0, ok: 0, fail: 0, total: 0, next_at: 20 });
  useEffect(() => {
    if (!IN_TAURI) return;
    let alive = true;
    const tick = () => invoke('journal_level').then((v) => { if (alive) setS(v); }).catch(() => {});
    tick();
    const id = setInterval(tick, 15000);
    return () => { alive = false; clearInterval(id); };
  }, []);
  return s;
}
function StreamBadge() {
  const s = useStreamLevel();
  return (
    <span className="agent-badge stream-badge" title={`оценок: ${s.total}, удачных: ${s.ok}, неудачных: ${s.fail}`}>
      СТРИМ ур. {s.level} · {STREAM_LEVELS[s.level] || ''} · 👍{s.ok} 👎{s.fail}
    </span>
  );
}
function StreamLevelInfo() {
  const s = useStreamLevel();
  const pct = s.level >= 3 ? 100 : Math.min(100, Math.round((s.total / s.next_at) * 100));
  return (
    <>
      <p>Уровень обучения: <b>{s.level}</b> ({STREAM_LEVELS[s.level] || ''}). Оценено случаев: <b>{s.total}</b>
        {s.level < 3 ? `, до следующего уровня: ${Math.max(0, s.next_at - s.total)}` : ''}.
        Удачных {s.ok}, неудачных {s.fail}. Локальная модель пока не дообучалась: СТРИМ копит опыт и подмешивает похожие прошлые случаи в запрос к облачной модели.</p>
      <div className="bar"><div style={{ width: `${pct}%` }} /></div>
    </>
  );
}

function OllamaPanel({ models, error }) {
  return (
    <div className="conn">
      <div className="conn-head">
        <span className={`dot ${models.length ? 'ok' : ''}`}>Ollama (локально)</span>
        <em>{models.length ? `моделей: ${models.length}` : 'не запущена'}</em>
      </div>
      <p className="hint">Локальный сервер Ollama на 127.0.0.1:11434. Запустите Ollama и загрузите модель, например qwen3.5:9b. Ключ не нужен, запросы не уходят в облако.</p>
      {error && <div className="note">{error}</div>}
      {models.length > 0 && <ul>{models.map((m) => <li key={m}>{m}</li>)}</ul>}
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

function ModelBar({ provider, model, models, onProvider, onModel, configured, error, onRetry }) {
  return (
    <div className="modelbar">
      <label>
        ИИ
        <select value={provider} onChange={(e) => onProvider(e.target.value)}>
          {SX_PROVIDERS.map((p) => (
            <option key={p.id} value={p.id}>{p.label}</option>
          ))}
        </select>
      </label>
      <label>
        Модель
        <select value={model} onChange={(e) => onModel(e.target.value)} disabled={models.length === 0}>
          {models.length === 0 && <option value="">{(provider === 'ollama' || provider === 'local') ? 'нет моделей — запустите Ollama' : 'нет моделей'}</option>}
          {models.map((m) => (
            <option key={m.id} value={m.id}>{m.label}</option>
          ))}
        </select>
      </label>
      <span className={`dot ${configured ? 'ok' : ''}`}>
        {(provider === 'ollama' || provider === 'local')
          ? (models.length ? models.length + ' моделей локально' : 'Ollama не запущена')
          : (configured ? 'ключ задан' : 'ключ не задан')}
      </span>
      {(provider === 'ollama' || provider === 'local') && !models.length && (
        <span className="muted" title={error || 'Ollama не ответила на sx_ollama_tags'}>
          {error ? String(error).slice(0, 90) : 'Запустите Ollama — список обновится сам'}
          {onRetry && <button className="ghost" onClick={onRetry}>Повторить</button>}
        </span>
      )}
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
        {busy && <LivePreloader />}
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
      const hy = await runHygiene();
      await invoke('run_installer', { path: info.installer });
      setNote('Установщик запущен. После установки закройте и откройте приложение.\n' + hy);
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
                onChange={(e) => setCfg((c) => ({ ...c, [def.id]: { ...(c[def.id] || {}), target: e.target.value } }))}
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
            <label className="auto-conn"><input type="checkbox" checked={!!cfg[def.id]?.auto} onChange={(e) => setCfg((c) => ({ ...c, [def.id]: { ...(c[def.id] || {}), auto: e.target.checked } }))} /> Подключать при запуске приложения</label>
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
    <div className={'section' + (item.id === 'stream-core' ? ' sx-flat' : '')}>
      {item.id !== 'stream-core' && <h2>{item.label}</h2>}
      {item.id === 'update' ? (
        <UpdatePanel />
      ) : item.id === 'backlog' ? (
        <BacklogView />
      ) : (item.id === 'stream-core' || item.id === 'conn-ollama' || item.id === 'conn-local') ? (
        (item.id === 'stream-core' ? <StreamCorePanel /> : <><LocalMap /><LocalSetup /><LocalModelsPanel /></>)
      ) : item.id === 'agent-map' ? (
 <AgentGraph />
      ) : item.id === 'control' ? (
 <ControlTree />
 ) : item.id === 'concept' ? (
 <ConceptPreview />
 ) : item.id === 'connectors' ? (
        <ConnectorsPanel />
      ) : item.id === 'stream' ? (
        <>
          <StreamLevelInfo />
          <p>Накоплено случаев: <b>{agent.stats.total}</b> (получилось {agent.stats.ok}, частично {agent.stats.partial}, не получилось {agent.stats.fail}).</p>
          {agent.journalPath && <p className="muted">Журнал: {agent.journalPath}. В нём только отфильтрованный текст запросов и шаги, без ключей.</p>}
        </>
      ) : (
        <p>Раздел пока пуст.</p>
      )}
    </div>
  );
}

// ---------- панель проекта: паспорт, структура, бэклог, состояние ----------
function ppStrip(text) {
  return String(text || '')
    .split('\n')
    .filter((l) => !l.startsWith('— строки'))
    .map((l) => l.replace(/^\s*\d+\| /, ''))
    .join('\n');
}
function ppBuildTree(text) {
  const root = { dirs: {}, files: [], skip: false };
  const lines = String(text || '').split('\n');
  for (const raw of lines.slice(1)) {
    const line = raw.trimEnd();
    if (!line || line.startsWith('…')) continue;
    let rel = line;
    let skip = false;
    if (rel.endsWith('(пропущена)')) { skip = true; rel = rel.replace(/\s*\(пропущена\)$/, ''); }
    if (rel.endsWith('/')) {
      const parts = rel.replace(/\/+$/, '').split('/');
      let cur = root;
      for (const p of parts) { cur = cur.dirs[p] = cur.dirs[p] || { dirs: {}, files: [], skip: false }; }
      cur.skip = skip;
      continue;
    }
    let size = '';
    const m = rel.match(/^(.*?)\s{2}(\S.*)$/);
    if (m) { rel = m[1]; size = m[2]; }
    const parts = rel.split('/');
    const name = parts.pop();
    let cur = root;
    for (const p of parts) { cur = cur.dirs[p] = cur.dirs[p] || { dirs: {}, files: [], skip: false }; }
    cur.files.push({ name, size });
  }
  return root;
}
function ppTree(node) {
  const dirs = Object.keys(node.dirs).sort((a, b) => a.localeCompare(b, 'ru'));
  const files = node.files.slice().sort((a, b) => a.name.localeCompare(b.name, 'ru'));
  return (
    <ul style={{ listStyle: 'none', margin: 0, padding: '0 0 0 14px' }}>
      {dirs.map((name) => (
        <li key={'d' + name}>
          <details>
            <summary style={{ cursor: 'pointer', padding: '1px 0' }}>
              📁 {name}{node.dirs[name].skip ? ' (пропущена)' : ''}
            </summary>
            {ppTree(node.dirs[name])}
          </details>
        </li>
      ))}
      {files.map((f) => (
        <li key={'f' + f.name} style={{ padding: '1px 0' }}>
          📄 {f.name} <span className="muted">{f.size}</span>
        </li>
      ))}
    </ul>
  );
}
function ppBacklog(data) {
  if (!data) return <p className="muted">Загрузка…</p>;
  if (!data.backlog && data.backlogErr) return <p className="muted">Бэклог не найден ни в проекте, ни в общих папках: {data.backlogErr}</p>;
  const tasks = data.backlog || [];
  if (!tasks.length) return <p className="muted">Задач пока нет.</p>;
  const norm = (t) => t.status || 'todo';
  const done = tasks.filter((t) => norm(t) === 'done');
  const doing = tasks.filter((t) => norm(t) === 'doing');
  const rest = tasks.filter((t) => norm(t) !== 'done' && norm(t) !== 'doing');
  const pct = Math.round((done.length / tasks.length) * 100);
  const grp = (list, cls, label) => (
    <details className={'bl-group ' + cls} open={cls !== 'done'}>
      <summary className="bl-ghead"><span>{label}</span><b>{list.length}</b></summary>
      <ul className="bl-list">
        {list.map((t) => (
          <li key={t.id} className={'bl-row pri-' + String(t.pri || 'P3').toLowerCase()}>
            <em className="bl-pri">{t.pri || '—'}</em>
            <b className="bl-id">{t.id}</b>
            <span className="bl-title">{t.title}</span>
          </li>
        ))}
        {!list.length && <li className="bl-empty">пусто</li>}
      </ul>
    </details>
  );
  return (
    <div className="bl-panel">
      <div className="bl-sync">
        <span className="bl-dot ok" />
        <span className="bl-sync-text">общий бэклог · {data.backlogSrc || 'backlog.json'} · задач {tasks.length}</span>
      </div>
      <div className="bl-meter" title={pct + '% готово'}><i style={{ width: pct + '%' }} /></div>
      <div className="bl-sum"><b className="ok">{done.length}</b> готово · <b className="w">{doing.length}</b> в работе · <b className="t">{rest.length}</b> осталось</div>
      {grp(doing, 'doing', 'В работе')}
      {grp(rest, 'todo', 'Осталось')}
      {grp(done, 'done', 'Готово')}
    </div>
  );
}
function ppBacklogV2(data) {
  if (!data) return <p className="muted">Загрузка…</p>;
  const create = async () => {
    const tpl = JSON.stringify({ tasks: [
      { id: 'T1', title: 'Первая задача проекта', pri: 'P1', zone: 'project', deps: [], status: 'todo', note: '', why: '' },
    ] }, null, 2);
    try {
      await invoke('fs_call', { tool: 'fs_write', arguments: { path: data.projectPath + '/backlog.json', content: tpl } });
      data.reload && data.reload();
    } catch (e) { alert('Не удалось создать: ' + e + '. Разрешите запись в папку проекта.'); }
  };
  if (data.backlogEmpty) {
    return (
      <div className="bl-panel">
        <div className="bl-sync"><span className="bl-dot" /><span className="bl-sync-text">у проекта пока нет своего бэклога · {data.projectPath}</span></div>
        <p className="muted">Бэклог привязан к папке проекта и не пересекается с другими проектами.</p>
        <button className="bl-create" onClick={create}>Создать backlog.json для проекта</button>
      </div>
    );
  }
  const tasks = data.backlog || [];
  if (!tasks.length) return <p className="muted">Задач пока нет.</p>;
  const norm = (t) => t.status || 'todo';
  const done = tasks.filter((t) => norm(t) === 'done');
  const doing = tasks.filter((t) => norm(t) === 'doing');
  const rest = tasks.filter((t) => norm(t) !== 'done' && norm(t) !== 'doing');
  const pct = Math.round((done.length / tasks.length) * 100);
  const grp = (list, cls, label) => (
    <details className={'bl-group ' + cls} open={cls !== 'done'}>
      <summary className="bl-ghead"><span>{label}</span><b>{list.length}</b></summary>
      <ul className="bl-list">
        {list.map((t) => (
          <li key={t.id} className={'bl-row pri-' + String(t.pri || 'P3').toLowerCase()}>
            <em className="bl-pri">{t.pri || '—'}</em>
            <b className="bl-id">{t.id}</b>
            <span className="bl-title">{t.title}</span>
          </li>
        ))}
        {!list.length && <li className="bl-empty">пусто</li>}
      </ul>
    </details>
  );
  return (
    <div className="bl-panel">
      <div className="bl-sync">
        <span className="bl-dot ok" />
        <span className="bl-sync-text">бэклог проекта · {data.projectPath || 'backlog.json'} · задач {tasks.length}</span>
      </div>
      <div className="bl-meter" title={pct + '% готово'}><i style={{ width: pct + '%' }} /></div>
      <div className="bl-sum"><b className="ok">{done.length}</b> готово · <b className="w">{doing.length}</b> в работе · <b className="t">{rest.length}</b> осталось</div>
      {grp(doing, 'doing', 'В работе')}
      {grp(rest, 'todo', 'Осталось')}
      {grp(done, 'done', 'Готово')}
    </div>
  );
}

function ProjectPanel({ project, onPatch, providerLabel, model, routerModels }) {
  const [path, setPath] = useState(project.path || '');
  const [desc, setDesc] = useState(project.description || '');
  const [data, setData] = useState(null);
  const [astats, setAstats] = useState(null);
  const [busy, setBusy] = useState(false);
  const [ppTab, setPpTab] = useState('backlog');

  async function loadAll(root) {
    setBusy(true);
    const out = { tree: null, structureErr: '', backlog: null, backlogErr: '', backlogEmpty: false, backlogSrc: '', version: '', state: [], agents: [], agentsErr: '', tools: [] };
    try {
      const list = await invoke('fs_call', { tool: 'fs_list', arguments: { path: root, depth: 3 } });
      out.tree = ppBuildTree(list);
    } catch (e) { out.structureErr = String(e); }
    try {
      const raw = ppStrip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: root + '/backlog.json', max_lines: 2000 } }));
      out.backlog = JSON.parse(raw).tasks || [];
      out.backlogSrc = root + '/backlog.json';
    } catch (e) {
      out.backlogEmpty = true;
      out.backlogErr = '';
      out.backlog = [];
      out.backlogSrc = '';
    }
    const rels = ['/frontend/src-tauri/tauri.conf.json', '/frontend/package.json', '/package.json'];
    for (const rel of rels) {
      if (out.version) break;
      try {
        const raw = ppStrip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: root + rel, max_lines: 60 } }));
        const m = raw.match(/"version"\s*:\s*"([^"]+)"/);
        if (m) out.version = m[1] + ' (' + rel.replace(/^\//, '') + ')';
      } catch (e) { /* файла нет */ }
    }
    try {
      const raw = ppStrip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: root + '/HANDOFF.md', max_lines: 400 } }));
      out.state = raw.split('\n').filter((l) => /^- (Последний запуск|Статус|Этап|Установщик|Лог):/.test(l)).slice(0, 6);
      if (out.state.length === 0) out.state = ['Строки состояния в HANDOFF.md не найдены.'];
    } catch (e) { out.state = ['HANDOFF.md недоступен: ' + String(e)]; }
    try {
      const raw = ppStrip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: root + '/agents', max_lines: 200 } }));
      out.agents = raw.split('\n').filter((l) => l.trim().endsWith('.md')).map((l) => l.trim().replace(/\.md$/, ''));
    } catch (e) { out.agentsErr = String(e); }
    const mcp = ['unreal', 'blender', 'figma', 'powerpoint'];
    for (const id of mcp) {
      try {
        const tools = await invoke('mcp_tools', { id });
        out.tools.push(id + ': инструментов ' + tools.length);
      } catch (e) { out.tools.push(id + ': недоступен'); }
    }
    out.tools.unshift('files: 9 инструментов', 'shell: команды из белого списка');
    setData(out);
    setBusy(false);
  }

  useEffect(() => {
    let alive = true;
    invoke('agent_stats').then((v) => { if (alive) setAstats(v); }).catch(() => {});
    return () => { alive = false; };
  }, []);

  useEffect(() => {
    let alive = true;
    if (!project.path) {
      invoke('fs_roots_get')
        .then((roots) => {
          if (!alive) return;
          const hit = (roots || []).find((r) => {
            const seg = String(r.path).replace(/[\\/]+$/, '').split(/[\\/]/).pop() || '';
            return seg.toLowerCase() === String(project.name || '').toLowerCase();
          });
          if (hit) onPatch(project.id, { path: String(hit.path).replace(/\\/g, '/') });
        })
        .catch(() => {});
    }
    return () => { alive = false; };
  }, [project.id]);

  useEffect(() => {
    setPath(project.path || '');
    setDesc(project.description || '');
    setData(null);
    if (project.path) loadAll(project.path);
  }, [project.id, project.path]);

  async function bindPath() {
    const p = path.trim().replace(/[\\/]+$/, '').replace(/\\/g, '/');
    if (!p) return;
    try {
      const roots = await invoke('fs_roots_get').catch(() => []);
      const norm = (s) => String(s).toLowerCase().replace(/\//g, '\\').replace(/\\+$/, '');
      const hit = roots.some((r) => norm(r.path) === norm(p) || norm(p).startsWith(norm(r.path) + '\\'));
      if (!hit) await invoke('fs_root_add', { path: p, write: false });
    } catch (e) {}
    onPatch(project.id, { path: p });
  }

  return (
    <div className="section pp">
      <div className="pp-head">
        <h2>Проект: {project.name}</h2>
        {data && data.backlogSrc && <span className="pp-src" title={data.backlogSrc}>бэклог: общий</span>}
      </div>
      <div className="pp-tabs" role="tablist">
        {[['passport', 'Паспорт'], ['state', 'Состояние'], ['backlog', 'Бэклог'], ['agents', 'Агенты'], ['struct', 'Структура']].map(([id, label]) => (
          <button key={id} role="tab" aria-selected={ppTab === id} className={'pp-tab' + (ppTab === id ? ' on' : '')} onClick={() => setPpTab(id)}>{label}</button>
        ))}
      </div>
      {ppTab === 'passport' && (
        <div className="pp-sec">
          <div className="row">
            <input value={path} placeholder="Путь к папке проекта, например D:/XR/StreamXR" onChange={(e) => setPath(e.target.value)} style={{ flex: 1 }} />
            <button onClick={bindPath} disabled={busy || !path.trim()}>Привязать</button>
            <button className="ghost" onClick={() => project.path && loadAll(project.path)} disabled={busy || !project.path}>Обновить</button>
          </div>
          {!project.path && <p className="hint">Папка подберётся сама, если её имя совпадает с названием проекта и она разрешена в файловом коннекторе. Иначе укажите путь вручную.</p>}
          <h2 className="sub">Описание</h2>
          <textarea value={desc} rows={3} onChange={(e) => setDesc(e.target.value)} style={{ width: '100%' }} placeholder="Что это за проект, цель, особенности" />
          <div className="row"><button onClick={() => onPatch(project.id, { description: desc })}>Сохранить описание</button></div>
        </div>
      )}
      {ppTab === 'state' && (
        <div className="pp-sec">
          <h2 className="sub">Состояние и версия</h2>
          {data ? <ul>{data.state.map((l, i) => <li key={i}>{l.replace(/^- /, '')}</li>)}</ul> : <p className="muted">Загрузка…</p>}
          <p>Версия: <b>{data && data.version ? data.version : 'не найдена'}</b>. Модель сейчас: <b>{providerLabel} · {model}</b>. В списках доступно моделей: {GIGACHAT_MODELS.length + routerModels.length}.</p>
        </div>
      )}
      {ppTab === 'backlog' && ppBacklogV2({ ...data, projectPath: project.path, reload: () => project.path && loadAll(project.path) })}
      {ppTab === 'agents' && (
        <div className="pp-sec">
          <h2 className="sub">Агенты</h2>
          {data && data.agents.length > 0 ? <p>{data.agents.join(', ')}</p> : <p className="muted">{data && data.agentsErr ? data.agentsErr : 'Загрузка…'}</p>}
          <p className="muted">
            {astats
              ? `Журнал агентов: шагов ${astats.steps}, ролей ${astats.roles}, последний ${astats.lastRole || '—'} ${astats.lastStatus || ''}.`
              : 'Журнал агентов: загружаю…'}
          </p>
          <h2 className="sub">Инструменты</h2>
          {data ? <ul>{data.tools.map((t, i) => <li key={i}>{t}</li>)}</ul> : <p className="muted">Загрузка…</p>}
        </div>
      )}
      {ppTab === 'struct' && (
        <div className="pp-sec">
          <h2 className="sub">Структура</h2>
          {data && data.tree ? ppTree(data.tree) : <p className="muted">{data && data.structureErr ? data.structureErr : 'Загрузка…'}</p>}
        </div>
      )}
    </div>
  );
}

// B42: баннер релиза (номер + предложение обновить) и баннер самодиагностики.
function ReleaseBanner({ info, note, hidden, onInstall, onLater }) {
  if (hidden || !info?.available) return null;
  const tested = note && note.version === info.available && note.tested;
  return (
    <div className="msg system">
      {tested
        ? `Релиз ${info.available} успешно создан и проверен.`
        : `Доступен релиз ${info.available}.`}
      {' '}Обновить основной StreamXR сейчас? При обновлении агент чистоты уберёт лишнее из репозитория (в карантин, без удаления).
      <div className="row">
        <button onClick={onInstall}>Обновить</button>
        <button className="ghost" onClick={onLater}>Позже — вкладка «Обновление»</button>
      </div>
    </div>
  );
}
function DiagBanner({ items, onOpen, onHide }) {
  const bad = (items || []).filter((x) => !x.ok);
  if (!bad.length) return null;
  return (
    <div className="msg system">
      Проверка после запуска: не всё настроено.
      <ul>
        {bad.map((x) => (
          <li key={x.id}>
            {x.id}: {x.detail}. {x.hint}{' '}
            <button className="link" onClick={() => onOpen(x.id)}>Открыть настройку</button>
          </li>
        ))}
      </ul>
      <button className="link" onClick={onHide}>Скрыть до следующего запуска</button>
    </div>
  );
}


function AutoModelBadge() {
  const [s, setS] = useState(null);
  useEffect(() => {
    const h = (e) => { if (e.detail) setS(e.detail); };
    window.addEventListener('sx-model-routed', h);
    return () => window.removeEventListener('sx-model-routed', h);
  }, []);
  if (!s || !s.model) return null;
  return (
    <span className="agent-badge" title={'СТРИМ сам выбрал модель под тип задачи: ' + (s.role || '')}>
      СТРИМ выбрал: {s.model}{s.role ? ' · ' + s.role : ''}
    </span>
  );
}

export default function App() {
  const [modeId, setModeId] = useState('dev');
  const [projects, setProjects] = useState(() => load(PROJECTS_KEY, []));
  const [chats, setChats] = useState(() => stripAsks(load(CHATS_KEY, {})));
  const [projectId, setProjectId] = useState(null);
  const [sectionId, setSectionId] = useState(null);
  const [coreState, setCoreState] = useState({ tab: 'agents', counts: {} });
  useEffect(() => {
    const h = (e) => { if (e.detail) setCoreState({ tab: e.detail.tab || 'agents', counts: e.detail.counts || {} }); };
    window.addEventListener('sx-core-state', h);
    return () => window.removeEventListener('sx-core-state', h);
  }, []);
  const [sel, setSel] = useState(() => load('streamxr.selection', { provider: 'gigachat', model: 'GigaChat-3-Ultra' }));
  const [routerModels, setRouterModels] = useState(() => load('streamxr.routerModels', ROUTER_PRESETS));
  const [keys, setKeys] = useState({ gigachat: false, router: false });
  const [busy, setBusy] = useState(false);
  const [searchOn, setSearchOn] = useState(() => load('streamxr.search', false));
  const [panelOn, setPanelOn] = useState(true);

  useEffect(() => { if (IN_TAURI) autoConnectAll(); }, []);


  useEffect(() => save('streamxr.search', searchOn), [searchOn]);
  useEffect(() => save('streamxr.selection', sel), [sel]);
  useEffect(() => save('streamxr.routerModels', routerModels), [routerModels]);
  useEffect(() => save(PROJECTS_KEY, projects), [projects]);
  useEffect(() => save(CHATS_KEY, stripAsks(chats)), [chats]);

  useEffect(() => {
    if (!IN_TAURI) return;
    invoke('connection_status')
      .then((st) => setKeys((k) => ({ ...k, gigachat: st.configured })))
      .catch(() => {});
    invoke('router_status')
      .then((ok) => setKeys((k) => ({ ...k, router: ok })))
      .catch(() => {});
  }, []);

  const [updateInfo, setUpdateInfo] = useState(null);
  const [releaseNote, setReleaseNote] = useState(null);
  const [diag, setDiag] = useState([]);
  const [bannerOff, setBannerOff] = useState('');
  const [diagOff, setDiagOff] = useState(false);
  useEffect(() => {
    if (!IN_TAURI) return;
    const refresh = () => {
      invoke('check_update').then(setUpdateInfo).catch(() => {});
      invoke('release_note')
        .then((t) => { try { setReleaseNote(JSON.parse(t)); } catch { /* заметки нет */ } })
        .catch(() => {});
      invoke('diagnose').then(setDiag).catch(() => {});
    };
    refresh();
    const id = setInterval(refresh, 60000);
    return () => clearInterval(id);
  }, []);

  const [hygieneNote, setHygieneNote] = useState('');
  async function acceptRelease() {
    if (!updateInfo?.installer) return;
    setHygieneNote('Агент чистоты репозитория работает…');
    setHygieneNote(await runHygiene());
    invoke('run_installer', { path: updateInfo.installer }).catch((e) => window.alert(String(e)));
  }
  const [ollamaModels, setOllamaModels] = useState([]);
  const [ollamaErr, setOllamaErr] = useState('');
  useEffect(() => {
    if (!IN_TAURI) return;
    invoke('sx_ollama_tags')
      .then((s) => {
        setOllamaModels(s.models || []);
        setOllamaErr(s.available ? '' : (s.error || 'Ollama недоступна'));
      })
      .catch((e) => { setOllamaModels([]); setOllamaErr(String(e)); });
  }, []);
  function sxRefreshOllama() {
    if (!IN_TAURI) return;
    setOllamaErr('');
    invoke('sx_ollama_tags')
      .then((s) => {
        setOllamaModels(s.models || []);
        setOllamaErr(s.available ? '' : (s.error || 'Ollama недоступна'));
      })
      .catch((e) => { setOllamaModels([]); setOllamaErr(String(e)); });
  }
  function sxUseLocalModel(n) {
    pickProvider('ollama');
    setSel((s) => ({ ...s, provider: 'ollama', model: n }));
  }
  useEffect(() => {
    if (!IN_TAURI) return undefined;
    const h = () => { invoke('sx_ollama_tags').then((s) => setOllamaModels(s.models || [])).catch(() => {}); };
    window.addEventListener('sx-models-changed', h);
    return () => window.removeEventListener('sx-models-changed', h);
  }, []);
  const [palOpen, setPalOpen] = useState(false);
  useEffect(() => {
    const h = (e) => {
      if ((e.ctrlKey || e.metaKey) && String(e.key).toLowerCase() === 'k') { e.preventDefault(); setPalOpen((v) => !v); }
      else if (e.key === 'Escape') { setPalOpen(false); }
    };
    window.addEventListener('keydown', h);
    return () => window.removeEventListener('keydown', h);
  }, []);
  const provider = sel.provider;
  const providerLabel = SX_PROVIDERS.find((p) => p.id === provider)?.label || provider;
  const modelList = provider === 'router'
    ? routerModels.map((id) => ({ id, label: id }))
    : (provider === 'ollama' || provider === 'local')
      ? ollamaModels.map((id) => ({ id, label: id }))
      : GIGACHAT_MODELS;
  const model = modelList.some((m) => m.id === sel.model) ? sel.model : (modelList[0]?.id || '');
useEffect(() => {
  if (!IN_TAURI || provider !== 'ollama') return;
  invoke('fs_call', { tool: 'fs_read', arguments: { path: 'D:/XR/StreamXR/model_routing.json', max_lines: 100 } })
    .then((raw) => {
      const body = String(raw || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n');
      const cfg = JSON.parse(body);
      const rec = cfg.ollama && cfg.ollama.recommended;
      if (rec && ollamaModels.includes(rec) && model !== rec) {
        setSel((s) => ({ ...s, model: rec }));
      }
    })
    .catch(() => {});
}, [provider, ollamaModels.length, model]);

  const configured = (provider === 'ollama' || provider === 'local') ? ollamaModels.length > 0 : !!keys[provider];
  useEffect(() => {
    if (!IN_TAURI) return undefined;
    if (!(provider === 'ollama' || provider === 'local') || ollamaModels.length) return undefined;
    const t = setInterval(sxRefreshOllama, 10000);
    return () => clearInterval(t);
  }, [provider, ollamaModels.length]);

  function pickProvider(id) {
    const list = id === 'router' ? routerModels : (id === 'ollama' || id === 'local') ? ollamaModels : GIGACHAT_MODELS.map((m) => m.id);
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

  function patchProject(id, patch) {
    setProjects((list) => list.map((p) => (p.id === id ? { ...p, ...patch } : p)));
  }

  // B45: маска секретов в истории чата (пузырь + localStorage). Роль user — включая email.
function maskHistoryText(role, s) {
  if (typeof s !== 'string') return s;
  const strong = [
    /sk-[A-Za-z0-9]{20,}/g,
    /ghp_[A-Za-z0-9]{36}/g,
    /glpat-[A-Za-z0-9_-]{20,}/g,
    /eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/g,
    /\b220[0-4]\d{13}\b/g,
    /(?:password|passwd|secret|token|api[_-]?key)\s*[:=]\s*\S+/gi,
  ];
  let out = s;
  for (const re of strong) out = out.replace(re, '***');
  out = out.replace(/\b([A-Z]:\\Users\\)[^\\/\s]+/g, '$1<user>');
  if (role === 'user') out = out.replace(/\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g, '***');
  return out;
}

function append(key, msg) {
  if (msg && typeof msg.content === 'string') {
    msg = { ...msg, content: maskHistoryText(msg.role, msg.content) };
  }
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

      if (searchOn && !isSystemCommand(content) && !isSelfAsk(content)) {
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
              onClick={() => { setProjectId(p.id); setSectionId(null); setPanelOn(true); }}
            >
              {p.name}
            </button>
          ))}
        </div>

        <div className="cat">
          <div className="cat-head"><span>Ядро</span></div>
          <button
            className={`item ${sectionId === 'stream-core' ? 'active' : ''}`}
            onClick={() => setSectionId('stream-core')}
            title="Агенты, модели, навыки, инструменты и обучение"
          >
            <span>Ядро СТРИМ</span>
          </button>
          {[['agents', 'Агенты'], ['models', 'Модели'], ['skills', 'Навыки'], ['tools', 'Инструменты'], ['learn', 'Обучение']].map(([id, label]) => (
            <button
              key={id}
              className={`item sx-navsub ${sectionId === 'stream-core' && coreState.tab === id ? 'active' : ''}`}
              onClick={() => { window.__sxCoreTab = id; setSectionId('stream-core'); window.dispatchEvent(new CustomEvent('sx-core-tab', { detail: { tab: id } })); }}
            >
              <span>{label}</span>
              {coreState.counts[id] > 0 && <small>{coreState.counts[id]}</small>}
            </button>
          ))}
        </div>

        <div className="cat">
          <div className="cat-head"><span>Среда</span></div>
          {PERSONAL.filter((s) => s.id !== 'stream-core').map((s) => (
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
          {SX_PROVIDERS.map((p) => (
            <button
              key={p.id}
              className={`item ${sectionId === `conn-${p.id}` ? 'active' : ''}`}
              onClick={() => setSectionId(`conn-${p.id}`)}
            >
              <span>{p.label}</span>
              <small>{p.id === 'ollama' ? (ollamaModels.length ? ollamaModels.length + ' моделей' : 'не запущена') : (keys[p.id] ? 'ключ задан' : 'нет ключа')}</small>
            </button>
          ))}
        </div>
      <StreamStatus />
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
            error={ollamaErr}
            onRetry={sxRefreshOllama}
          />
          <AgentBadge />
      <AutoModelBadge />
          <AutonomySwitch />
          <StreamBadge />
          <SxPalette open={palOpen} onClose={() => setPalOpen(false)} items={[
            ...MODES.map((m) => ({ id: 'mode-' + m.id, label: 'Режим: ' + m.label, hint: m.hint || '', run: () => { setModeId(m.id); setSectionId(null); } })),
            ...PERSONAL.map((s) => ({ id: 'sec-' + s.id, label: 'Раздел: ' + s.label, hint: 'ядро и среда', run: () => setSectionId(s.id) })),
            ...projects.map((p) => ({ id: 'prj-' + p.id, label: 'Проект: ' + p.name, hint: 'переключить', run: () => { setProjectId(p.id); setSectionId(null); setPanelOn(true); } })),
            { id: 'chat', label: 'Вернуться в чат', hint: 'закрыть раздел', run: () => setSectionId(null) },
          ]} />

      {project && !section && (
        <button className="ghost" onClick={() => setPanelOn((v) => !v)} title="Панель проекта рядом с чатом">
          {panelOn ? 'Скрыть проект' : 'Проект'}
        </button>
      )}
        </header>

        <ReleaseBanner
          info={updateInfo}
          note={releaseNote}
          hidden={bannerOff === (updateInfo?.available || '')}
          onInstall={acceptRelease}
          onLater={() => setBannerOff(updateInfo?.available || '')}
        />
        {hygieneNote && <div className="msg system">{hygieneNote}</div>}
        {!diagOff && (
          <DiagBanner
            items={diag}
            onHide={() => setDiagOff(true)}
            onOpen={(id) => setSectionId(id === 'gigachat' ? 'conn-gigachat' : id === 'router' ? 'conn-router' : 'connectors')}
          />
        )}

        <section className="content" style={{ minHeight: 0, display: "flex", flexDirection: "column" }}>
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
        <div style={{ display: 'flex', flex: '1 1 0', minHeight: 0, width: '100%' }}>
          <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' }}>
            {busy && <div className="agent-progress"><span className="pulse-dot" /> Агент работает… <button className="stop-btn" onClick={requestStop}>Стоп</button></div>}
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
          </div>
          {project && panelOn && (
            <aside style={{ flex: '0 0 430px', width: 430, overflowY: 'auto', borderLeft: '1px solid #333', padding: '4px 14px 28px' }}>
              <ProjectPanel project={project} onPatch={patchProject} providerLabel={providerLabel} model={model} routerModels={routerModels} />
            </aside>
          )}
        </div>
          )}
        </section>
      </main>
    </div>
  );
}
