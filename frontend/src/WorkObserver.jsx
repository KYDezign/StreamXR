
import { useEffect, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { listen } from '@tauri-apps/api/event';
import { EDITORS, rowTarget, rowTitle, runRows, scopedRequests } from './workObservation';
import './WorkObserver.css';
import WindowControls from './WindowControls';

const STATUS = {
  running: 'В работе', waiting: 'Ожидает решения', ok: 'Выполнено',
  answered: 'Завершено', error: 'Ошибка', fail: 'Ошибка', invalid: 'Ошибка',
  blocked: 'Заблокировано', interrupted: 'Прервано', unverified: 'Требует проверки',
  not_dispatched: 'Не отправлено', acknowledged: 'Команда принята', verified: 'Результат сверен',
};
const CLOCK = new Intl.DateTimeFormat('ru', { timeStyle: 'medium' });

function mergeEvents(history, live) {
  const unique = new Map();
  for (const entry of [...history, ...live]) unique.set(entry.eventId || JSON.stringify(entry), entry);
  return [...unique.values()].sort((a, b) => a.t - b.t);
}

function useWorkEvents() {
  const [scope, setScope] = useState(null);
  const [events, setEvents] = useState([]);
  const [error, setError] = useState('');
  useEffect(() => {
    let open = true;
    const eventListener = listen('streamxr-work-event', ({ payload }) => {
      if (open) setEvents((rows) => [...rows.slice(-4999), payload]);
    });
    let updated = false;
    const scopeListener = listen('streamxr-work-scope', ({ payload }) => {
      updated = true;
      if (open) setScope(payload);
    });
    Promise.all([eventListener, scopeListener]).then(() => Promise.all([
      invoke('work_observer_scope'),
      invoke('journal_read', { limit: 5000 }),
    ])).then(([nextScope, history]) => {
      if (!open) return;
      if (!updated) setScope(nextScope);
      setEvents((live) => mergeEvents(history, live));
    }).catch((failure) => {
      if (open) setError(String(failure));
    });
    return () => {
      open = false;
      for (const listener of [eventListener, scopeListener]) listener.then((detach) => detach()).catch(() => {});
    };
  }, []);
  return { scope, events, error };
}

function EditorView({ connector }) {
  const [windows, setWindows] = useState([]);
  const [selected, setSelected] = useState('');
  const [view, setView] = useState('step');
  const [state, setState] = useState({ visible: false, error: '' });
  const canvas = useRef(null);
  useEffect(() => {
    let open = true;
    let timer;
    async function refresh() {
      try {
        const list = await invoke('work_editor_windows', { connector });
        if (open) {
          setWindows(list);
          setSelected((previous) => list.some(({ id }) => id === previous) ? previous : list.length === 1 ? list[0].id : '');
        }
      } catch (failure) {
        if (open) setState({ visible: false, error: String(failure) });
      } finally {
        if (open) timer = window.setTimeout(refresh, 1200);
      }
    }
    void refresh();
    return () => { open = false; window.clearTimeout(timer); };
  }, [connector]);

  const editor = windows.find(({ id }) => id === selected);
  const minimized = editor?.minimized === true;
  useEffect(() => {
    if (!selected || minimized || !canvas.current) {
      setState({ visible: false, error: '' });
      return;
    }
    const node = canvas.current;
    let open = true;
    let frame;
    function update() {
      window.cancelAnimationFrame(frame);
      frame = window.requestAnimationFrame(() => {
        if (!open) return;
        const rect = node.getBoundingClientRect();
        const scale = window.devicePixelRatio || 1;
        const bounds = [Math.ceil(rect.left * scale), Math.ceil(rect.top * scale),
          Math.floor(rect.right * scale), Math.floor(rect.bottom * scale)];
        invoke('work_editor_preview', { connector, id: selected, bounds })
          .then(() => { if (open) setState({ visible: true, error: '' }); })
          .catch((failure) => { if (open) setState({ visible: false, error: String(failure) }); });
      });
    }
    const observer = new ResizeObserver(update);
    observer.observe(node);
    observer.observe(document.documentElement);
    window.addEventListener('resize', update);
    update();
    return () => {
      open = false;
      window.cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener('resize', update);
      invoke('work_editor_preview', {}).catch(() => {});
    };
  }, [connector, selected, minimized]);

  return (
    <section className="wo-editor" aria-label="Изображение редактора">
      <div className="wo-editor-bar">
        {windows.length > 1 ? (
          <select aria-label="Окно редактора" value={selected} onChange={(event) => setSelected(event.target.value)}>
            <option value="">Выберите окно {EDITORS[connector]}</option>
            {windows.map(({ id, title }) => <option value={id} key={id}>{title}</option>)}
          </select>
        ) : <strong title={editor?.title}>{editor?.title || EDITORS[connector]}</strong>}
        {state.visible && <span className="wo-live">В эфире</span>}
        {editor && <button type="button" onClick={() => invoke('work_editor_preview', {
          connector, id: selected, focus: true,
        }).catch((failure) => setState((old) => ({ ...old, error: String(failure) })))}>Открыть редактор</button>}
      </div>
      <div ref={canvas} className="wo-editor-image">
        {!state.visible && <p>{state.error || (minimized ? 'Окно редактора свёрнуто.'
          : windows.length > 1 ? 'Выберите окно для живого просмотра.'
            : !editor ? 'Откройте редактор, чтобы увидеть его здесь.' : 'Подключаю изображение…')}</p>}
      </div>
      {state.visible && state.error && <p role="status">{state.error}</p>}
    </section>
  );
}

function parseResult(text) {
  if (typeof text !== 'string') return text;
  try { return JSON.parse(text); } catch { return text; }
}

function SourceLinks({ data }) {
  if (!Array.isArray(data)) return null;
  const links = data.filter((item) => typeof item?.url === 'string' && /^https?:\/\//iu.test(item.url)).slice(0, 12);
  return links.length > 0 && <ul className="wo-sources">{links.map((item, index) => (
    <li key={item.url + index}>
      <a href={item.url} target="_blank" rel="noopener noreferrer">{item.title || item.url}</a>
      {item.snippet && <p>{item.snippet}</p>}
    </li>
  ))}</ul>;
}

function StudySource({ data, row }) {
  const [error, setError] = useState('');
  const address = data?.url || row.target?.url;
  return (
    <article className="wo-reading" aria-label="Учебный источник">
      <div className="wo-reading-head">
        <h3>{data?.title || (row.status === 'error' ? 'Страница не прочитана' : 'Загрузка учебной страницы')}</h3>
        {address && <button type="button" onClick={() => {
          setError('');
          invoke('work_source_open', { url: address }).catch((failure) => setError(String(failure)));
        }}>Показать страницу</button>}
      </div>
      {address && <p className="wo-meta">{address}</p>}
      {error && <p role="alert" className="wo-error">{error}</p>}
      {data?.content && <p className="wo-reading-text">{data.content}</p>}
    </article>
  );
}

function StepDetails({ row }) {
  if (!row) return null;
  const target = rowTarget(row);
  const source = row.result || row.summary || row.text || row.reason || row.note;
  const data = parseResult(source);
  const authors = row.roles?.map((role) => typeof role === 'string' ? role : role.name || role.id).filter(Boolean);
  const studySource = row.tool === 'study_fetch';
  const displaySource = !studySource || row.status === 'error';
  return (
    <div className="wo-details">
      <h2>{rowTitle(row)}</h2>
      <p className="wo-meta">{[row.connector && row.tool ? row.connector + '.' + row.tool : '', authors?.join(', '), STATUS[row.status],
        row.ms > 0 ? row.ms + ' мс' : ''].filter(Boolean).join(' · ')}</p>
      {target && <p className="wo-target">{target}</p>}
      {row.criterion && <p className="wo-meta">Ожидаемый результат · {row.criterion}</p>}
      {row.verification && <p>{row.verification}</p>}
      {row.target && Object.keys(row.target).length > 1 && <details>
        <summary>Параметры</summary>
        <pre>{JSON.stringify(row.target, null, 2)}</pre>
      </details>}
      {row.type === 'learning' && row.skillId && <p>{'Навык ' + row.skillId}</p>}
      {row.status === 'running' && <p className="wo-empty">Ожидаю ответ инструмента…</p>}
      {studySource && <StudySource key={row.key} row={row} data={data} />}
      {row.connector === 'web' && !studySource && <SourceLinks data={data} />}
      {source && displaySource && <pre className="wo-result">{typeof data === 'string' ? data : JSON.stringify(data, null, 2)}</pre>}
    </div>
  );
}

const LEARNING_STATUS = {
  queued: 'В очереди', running: 'Изучаю', checked: 'Урок проверен', blocked: 'Нужна проверка',
};

function StudyLanes({ plan, focus, onFocus }) {
  const blocked = plan.items.slice(0, 3).some(({ status }) => status !== 'checked');
  return (
    <div className="wo-study" aria-label="Самостоятельное обучение">
      <div className="wo-study-group">
        {plan.items.slice(0, 3).map((item) => <StudyTab key={item.id} {...{ item, focus, onFocus }} />)}
        <span className="wo-study-gate">{blocked ? 'Проект после проверки маршрута' : 'Стартовые уроки проверены'}</span>
      </div>
      <div className="wo-study-group">
        <span className="wo-meta">В фоне</span>
        {plan.items.slice(3).map((item) => <StudyTab key={item.id} {...{ item, focus, onFocus }} />)}
      </div>
    </div>
  );
}

function StudyTab({ item, focus, onFocus }) {
  return (
    <button type="button" aria-pressed={focus === item.turnId} disabled={item.status === 'queued'}
      onClick={() => onFocus(item.turnId)} title={item.detail || LEARNING_STATUS[item.status]}>
      <span className={'wo-indicator ' + (item.status === 'checked' ? 'ok' : item.status)} />
      {item.title}<small>{LEARNING_STATUS[item.status]}</small>
    </button>
  );
}

function OperationPath({ step, request }) {
  if (!step || !request) return <p className="wo-empty">Связи появятся после первого события поручения.</p>;
  const roles = (step.roles || []).map(role => typeof role === 'string' ? role : role.name || role.id).filter(Boolean);
  const editor = EDITORS[step.editorConnector || step.connector];
  const nodes = [
    ['Поручение', request.text],
    ['Роли поручения', roles.join(', ')],
    ['Модель', step.model],
    ['Инструмент', step.tool && rowTitle(step)],
    ['Редактор', editor],
    ['Объект', rowTarget(step)],
    ['Состояние', STATUS[step.status]],
  ].filter(([, value]) => typeof value === 'string' && value.trim());
  return <ol className="wo-path" aria-label="Связи выбранного шага">{nodes.map(([label, value]) =>
    <li key={label}><span>{label}</span><strong>{value}</strong></li>)}</ol>;
}

export default function WorkObserver({ embeddedScope, onOverview, compact = false } = {}) {
  const { scope: standaloneScope, events, error } = useWorkEvents();
  const scope = embeddedScope ? { ...embeddedScope, runningSince: standaloneScope?.runningSince ?? 0 } : standaloneScope;
  const [plan, setPlan] = useState(null);
  const [controls, setControls] = useState(null);
  const [studyError, setStudyError] = useState('');
  const [run, setRun] = useState('');
  const [selected, setSelected] = useState('');
  const [view, setView] = useState('step');
  const list = useRef(null);
  const projectId = scope?.projectId;
  useEffect(() => { setRun(''); setSelected(''); setView('step'); }, [projectId]);
  useEffect(() => {
    if (compact || scope?.project !== 'StreamXR') return;
    let open = true;
    const refresh = () => Promise.all([invoke('study_status'), invoke('study_control_status')]).then(([current, control]) => {
      if (open) { setPlan(current); setControls(control); }
    }).catch((failure) => {
      if (open) setStudyError(String(failure));
    });
    void refresh();
    const timer = window.setInterval(refresh, 1500);
    return () => { open = false; window.clearInterval(timer); };
  }, [scope?.project, compact]);
  const lesson = plan?.projectId === projectId ? plan : null;
  const canRetry = lesson?.items.some(({ status }) => status === 'blocked')
    && !lesson?.items.some(({ status }) => status === 'running');
  function startLessons(retryBlocked = false) {
    setStudyError('');
    invoke('study_start', { projectId, project: scope.project, model: scope.model || lesson?.model || '', retryBlocked })
      .then(setPlan).catch((failure) => setStudyError(String(failure)));
  }
  const requests = scopedRequests(events, scope);
  const shownLessons = lesson && controls?.projectId === projectId ? { ...lesson, items: lesson.items.map((row) => {
    const checked = controls.items.find(({ id }) => id === row.id);
    return checked ? { ...row, turnId: checked.turnId,
      status: checked.state === 'passed' ? 'checked' : checked.state,
      detail: checked.attempts.at(-1)?.explanation || row.detail,
    } : row;
  }) } : lesson;
  const primary = shownLessons?.items.find(({ lane, status }) => lane === 'route' && ['running', 'blocked'].includes(status));
  const current = (primary && requests.some(({ taskId }) => taskId === primary.turnId) ? primary.turnId : requests.at(-1)?.taskId) || '';
  const turn = requests.some(({ taskId }) => taskId === run) ? run : current;
  const request = requests.find(({ taskId }) => taskId === turn);
  const checkpoint = events.findLast(({ taskId, type }) => taskId === turn && type === 'checkpoint');
  const active = request && request.t >= scope.runningSince && (!checkpoint || checkpoint.status === 'waiting');
  const rows = runRows(events, turn, Boolean(active));
  const recent = rows.at(-1);
  const step = rows.find(({ key }) => key === selected)
    || rows.findLast(({ status }) => status === 'running') || recent;
  const lastSource = !selected && step?.study && step.tool !== 'study_fetch'
    ? rows.findLast((row) => row.tool === 'study_fetch' && row.status === 'ok') : null;
  const editorStep = !run && !selected && active
    ? rows.findLast((row) => EDITORS[row.editorConnector || row.connector] && row.status !== 'error') : null;
  const connector = editorStep?.editorConnector || editorStep?.connector;
  useEffect(() => {
    if (!selected && list.current) list.current.scrollTop = list.current.scrollHeight;
  }, [recent, selected]);
  return (
    <main className={embeddedScope ? 'wo wo-contained' : 'wo'}>
      <header className="wo-header" data-tauri-drag-region={embeddedScope ? undefined : ''}>
        <div data-tauri-drag-region={embeddedScope ? undefined : ''}><h1 data-tauri-drag-region={embeddedScope ? undefined : ''}>Ход работы</h1><p>{scope ? scope.project || 'Свободный чат' : 'Загружаю проект…'}</p></div>
        <div className="wo-controls">
          {!compact && onOverview && <button type="button" onClick={onOverview}>Обзор уровня</button>}
          {!compact && scope?.project === 'StreamXR' && !lesson
            && <button type="button" onClick={() => startLessons()}>Начать обучение</button>}
          {!compact && canRetry && <button type="button" onClick={() => startLessons(true)}>Повторить проверку</button>}
          {requests.length > 0 && <select aria-label="Поручение" value={run} onChange={(event) => {
            setRun(event.target.value); setSelected('');
          }}>
            <option value="">Последнее поручение</option>
            {requests.slice(-30).reverse().map(({ taskId, text, t }) => (
              <option key={taskId} value={taskId}>{CLOCK.format(t) + ' · ' + (text || 'Поручение').slice(0, 80)}</option>
            ))}
          </select>}
          {requests.length > 0 && <button type="button" aria-pressed={!run && !selected} onClick={() => { setRun(''); setSelected(''); }}>Следить</button>}
        </div>
        {!embeddedScope && <WindowControls />}
      </header>
      {error && <p role="alert" className="wo-error">{error}</p>}
      {studyError && <p role="alert" className="wo-error">{studyError}</p>}
      {!compact && shownLessons && <StudyLanes plan={shownLessons} focus={turn} onFocus={(id) => { setRun(id); setSelected(''); }} />}
      {compact && !requests.length && !rows.length ? <div className="wo-idle"><h2>Поручений пока нет</h2><p>Отправьте сообщение или файл. Здесь появятся действия СТРИМа.</p></div> : <div className="wo-layout">
        <section className="wo-timeline" aria-label="Шаги поручения">
          <div className="wo-task">
            <span className={active ? 'wo-live' : 'wo-meta'}>{active ? STATUS[checkpoint?.status] || 'В работе' : request ? STATUS[checkpoint?.status] || 'История' : 'Ожидание'}</span>
            {request && <p title={request.text}>{request.text || 'Поручение'}</p>}
          </div>
          <div ref={list} className="wo-rows">
            {rows.map((row) => (
              <button type="button" className="wo-row" key={row.key} aria-current={row.key === step?.key}
                onClick={() => setSelected(row.key)}>
                <span className={'wo-indicator ' + (row.status || 'info')} />
                <span className="wo-row-content"><strong>{rowTitle(row)}</strong>
                  <span>{rowTarget(row) || EDITORS[row.connector] || row.connector || STATUS[row.status] || ''}</span>
                </span>
                <time dateTime={new Date(row.t).toISOString()}>{CLOCK.format(row.t)}</time>
              </button>
            ))}
            {rows.length === 0 && <p className="wo-empty">Начните поручение в СТРИМе.</p>}
          </div>
        </section>
        <section className="wo-content" aria-label="Подробности шага">
          <nav className="wo-views" aria-label="Представление шага">
            {[['step', 'Шаг'], ['path', 'Связи'], ['editor', 'Редактор']].map(([id, label]) =>
              <button type="button" key={id} aria-pressed={view === id} onClick={() => setView(id)}>{label}</button>)}
          </nav>
          {view === 'editor' && (connector ? <EditorView key={connector} connector={connector} />
            : <p className="wo-empty">{run || selected ? 'Включите «Следить», чтобы увидеть текущую работу в редакторе.'
              : 'Здесь появится редактор, когда начнётся работа с ним.'}</p>)}
          {view === 'path' && <div className="wo-detail-scroll"><OperationPath step={step} request={request} /></div>}
          {view === 'step' && <div className="wo-detail-scroll">
            <StepDetails row={step} />
            {lastSource && <StudySource key={lastSource.key} row={lastSource} data={parseResult(lastSource.result)} />}
          </div>}
        </section>
      </div>}
    </main>
  );
}
