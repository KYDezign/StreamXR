import { Component, useEffect, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { readDb } from './backlogLive';
import { STATUSES, STATUS_NAMES } from './backlogOps.js';
import WorkspaceHistory from './WorkspaceHistory';
import WorkspaceCsvImport, { CsvRows } from './WorkspaceCsvImport';
import { addCsvTable, addWidget, distribution, emptyWorkspace, GROUPS, groupName, MAX_DOCUMENT_BYTES, moveWidget, removeWidget, tableFields,
  updateWidget, validateWorkspace, visibleTasks } from './workspaceDocument.js';
import './WorkspaceBuilder.css';

const fileName = 'workspace.json';
const missing = error => /os error 2\b/i.test(String(error));
const message = error => String(error?.message || error);

function Select({ label, value, options, onChange, disabled }) {
  return <label className="wb-control">{label}
    <select aria-label={label} data-stream-action="select" value={value} disabled={disabled}
      onChange={e => onChange(e.target.value)}>
      {options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
    </select>
  </label>;
}

class WidgetBoundary extends Component {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() {
    return this.state.failed
      ? <p role="alert">Данные этого виджета не удалось отобразить. <button onClick={() => this.setState({ failed: false })}>Повторить</button></p>
      : this.props.children;
  }
}

function TaskTable({ rows, groupBy }) {
  const [limit, setLimit] = useState(12);
  const sorted = [...rows].sort((a,b) => groupName(a, groupBy).localeCompare(groupName(b, groupBy), 'ru'));
  if (!rows.length) return <p className="wb-empty">Под этот фильтр задач нет.</p>;
  return <>
    <div className="wb-table-scroll"><table><thead><tr><th>Задача</th><th>{GROUPS[groupBy]}</th></tr></thead>
      <tbody>{sorted.slice(0, limit).map(t => <tr key={t.id}>
        <td><small>{t.id}</small>{t.title}</td><td>{groupName(t, groupBy)}</td>
      </tr>)}</tbody></table></div>
    {limit < rows.length && <button data-stream-action="click" onClick={() => setLimit(n => n + 24)}>Показать ещё · {rows.length - limit}</button>}
  </>;
}

function CsvTable({table, rows}) {
  const [limit, setLimit] = useState(12);
  if (!rows.length) return <p className="wb-empty">Под этот фильтр строк нет.</p>;
  return <><CsvRows columns={table.dataset.columns} rows={rows.slice(0, limit)} />
    {limit < rows.length && <button onClick={() => setLimit(n => n + 24)}>Показать ещё · {rows.length - limit}</button>}</>;
}

function CsvFilter({table, change, busy}) {
  const {column,value} = table.filter;
  const values = [...new Set(table.dataset.rows.map(row => row[column]))].sort((a,b) => a.localeCompare(b,'ru'));
  return <><Select label="Поле фильтра" value={String(column)} disabled={busy}
    options={table.dataset.columns.map((name,i) => [String(i),name])}
    onChange={index => change({filter:{column:Number(index),value:null}})} />
    <Select label="Значение фильтра" value={JSON.stringify(value)} disabled={busy}
      options={[['null','Все значения'], ...values.map(v => [JSON.stringify(v),v || '(пусто)'])]}
      onChange={choice => change({filter:{column,value:JSON.parse(choice)}})} /></>;
}

function Bars({ rows, groupBy, csv }) {
  const series = distribution(rows, groupBy);
  if (!series.length) return <p className="wb-empty">В связанной таблице нет строк по этому фильтру.</p>;
  const visible = series.slice(0, 12);
  const rest = series.length > 12 ? series.slice(12).reduce((sum, item) => sum + item[1], 0) : 0;
  return <figure className="wb-chart"><figcaption>{csv ? 'Число записей' : 'Число задач'} · всего {rows.length}</figcaption>
    {visible.map(([label, count], i) => <div className="wb-bar" key={label}>
      <span>{label}</span><div aria-hidden="true"><i data-series={i % 4} style={{ width: (100 * count / series[0][1]) + '%' }} /></div><b>{count}</b>
    </div>)}
    {rest > 0 && <figcaption>Остальные категории · {series.length - 12}, записей · {rest}</figcaption>}
  </figure>;
}

function Widget({ widget: w, doc, tasks, sourceProblem, isLoading, busy, commit }) {
  const tables = doc.widgets.filter(w => w.type === 'table');
  const pos = doc.widgets.findIndex(item => item.id === w.id);
  const table = w.type === 'table' ? w : tables.find(table => table.id === w.tableId);
  const csv = table.source === 'csv';
  const rows = visibleTasks(table, tasks);
  const change = patch => commit(next => updateWidget(next, w.id, patch));
  return <article className="wb-widget" aria-label={w.title}>
    <header><div><small>{w.type === 'table' ? (csv ? 'Таблица · CSV' : 'Таблица · Бэклог проекта') : (w.type === 'kpi' ? 'Показатель · ' : 'График · ') + table.title}</small><h3>{w.title}</h3></div>
      <details className="wb-edit"><summary aria-label={'Настроить ' + w.title}>Настроить</summary>
        <form onSubmit={e => { e.preventDefault(); const title = new FormData(e.currentTarget).get('title').trim(); if (title) change({title}); }}>
          <label>Название<input data-stream-action="fill" key={w.title} name="title" defaultValue={w.title} maxLength={120} required /></label>
          <button data-stream-action="click" disabled={busy}>Переименовать</button>
        </form>
        <div className="wb-actions">
          <button data-stream-action="click" disabled={busy || pos === 0} onClick={() => commit(d => moveWidget(d, w.id, -1))}>Раньше</button>
          <button data-stream-action="click" disabled={busy || pos === doc.widgets.length - 1} onClick={() => commit(d => moveWidget(d, w.id, 1))}>Позже</button>
          <button data-stream-action="click" disabled={busy} onClick={() => commit(d => removeWidget(d, w.id))}>Удалить виджет</button>
        </div>
      </details>
    </header>
    <div className="wb-filters">
      {w.type === 'table' && csv ? <CsvFilter table={w} change={change} busy={busy} /> : w.type === 'table'
        ? <Select label="Фильтр статуса" value={w.filter.status} disabled={busy}
          options={[['all','Все статусы'], ...STATUSES.map(key => [key, STATUS_NAMES[key]])]}
          onChange={status => change({ filter: { status } })} />
        : <Select label="Связанная таблица" value={w.tableId} options={tables.map(t => [t.id, t.title])}
          disabled={busy} onChange={tableId => {
            const selected = tables.find(t => t.id === tableId);
            const patch = {tableId};
            if (w.type === 'chart' && !tableFields(selected).some(([key]) => key === w.groupBy)) patch.groupBy = selected.groupBy;
            change(patch);
          }} />}
      {(w.type === 'chart' || (w.type === 'table' && !csv)) && <Select label={w.type === 'table' ? 'Группировка таблицы' : 'Группировка графика'} value={w.groupBy}
        options={tableFields(table)} disabled={busy} onChange={groupBy => change({ groupBy })} />}
    </div>
    {!csv && sourceProblem ? <p role="alert">{sourceProblem}</p> : !csv && isLoading ? <p>Читаю задачи проекта…</p> :
      w.type === 'kpi' ? <p className="wb-kpi"><strong>{rows.length.toLocaleString('ru')}</strong> записей по фильтру</p> :
      w.type === 'chart' ? <Bars rows={rows} groupBy={w.groupBy} csv={csv} /> :
      csv ? <CsvTable key={JSON.stringify(w.filter)} table={w} rows={rows} /> : <TaskTable key={w.filter.status} rows={rows} groupBy={w.groupBy} />}
  </article>;
}

function ProjectCanvas({ projectRoot }) {
  const [saved, setSaved] = useState(null);
  const [previous, setPrevious] = useState(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [reload, setReload] = useState(0);
  const [incoming, setIncoming] = useState(null);
  const [csvOpen, setCsvOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [source, setSource] = useState({ tasks: [], loading: true, error: '' });
  const lock = useRef(false);
  const mounted = useRef(false);
  const picker = useRef(null);
  useEffect(() => {
    let alive = true;
    mounted.current = true;
    async function loadDocument() {
      try {
        let raw = null;
        try { raw = await invoke('sx_project_read', {projectRoot, name: fileName}); }
        catch (e) { if (!missing(e)) throw e; }
        const doc = raw === null ? emptyWorkspace() : validateWorkspace(JSON.parse(raw));
        if (alive) { setSaved({ raw, doc }); setError(''); setPrevious(null); }
      } catch (e) { if (alive) setError(message(e)); }
    }
    let reading = false;
    async function loadRows() {
      if (reading) return;
      reading = true;
      try {
        const { db } = await readDb(projectRoot);
        if (alive) setSource({ tasks: db.tasks, loading: false, error: '' });
      } catch (e) {
        if (alive) setSource({ tasks: [], loading: false, error: missing(e) ? 'У проекта пока нет бэклога.' : message(e) });
      } finally { reading = false; }
    }
    loadDocument(); loadRows();
    const timer = setInterval(loadRows, 8000);
    window.addEventListener('streamxr-backlog', loadRows);
    return () => { alive = false; mounted.current = false; clearInterval(timer); window.removeEventListener('streamxr-backlog', loadRows); };
  }, [projectRoot, reload]);

  async function commit(transform, undo = false, notice = 'Сохранено в проекте') {
    if (lock.current || !saved) return;
    lock.current = true; setBusy(true); setError('');
    try {
      const next = validateWorkspace(transform(saved.doc));
      const raw = JSON.stringify(next);
      await invoke('sx_project_write', { projectRoot, name:fileName, content:raw, expectedContent:saved.raw });
      if (mounted.current) {
        setPrevious(undo ? null : saved.doc); setSaved({ raw, doc:next });
        setCsvOpen(false); setIncoming(null); setNotice(undo ? 'Изменение отменено' : notice);
      }
    } catch (e) { if (mounted.current) setError(message(e)); }
    finally { lock.current = false; if (mounted.current) setBusy(false); }
  }

  function exportLayout() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(saved.doc)], {type:'application/json'}));
    const link = document.createElement('a'); link.href = url; link.download = 'stream-workspace.json'; link.click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }

  async function importLayout(file) {
    if (!file) return;
    setIncoming(null); setError('');
    try {
      if (file.size > MAX_DOCUMENT_BYTES) throw new Error('Файл рабочего пространства превышает 2 МБ.');
      const next = validateWorkspace(JSON.parse(await file.text()));
      if (mounted.current) setIncoming(next);
    } catch (e) { if (mounted.current) setError(message(e)); }
  }

  const doc = saved?.doc;
  return <>
    {error && <div role="alert" className="wb-alert">{error}
      <button data-stream-action="click" disabled={busy} onClick={() => { setSaved(null); setReload(n => n + 1); }}>Перечитать</button></div>}
    {doc && <>
      <div className="wb-toolbar">
        <button className="wb-primary" data-stream-action="click" disabled={busy || doc.widgets.length >= 64} onClick={() => commit(d => addWidget(d, 'table'))}>Добавить таблицу</button>
        <button data-stream-action="click" disabled={busy || !doc.widgets.some(w => w.type === 'table') || doc.widgets.length >= 64} onClick={() => commit(d => addWidget(d, 'chart'))}>Добавить график</button>
        <button data-stream-action="click" disabled={busy || !doc.widgets.some(w => w.type === 'table') || doc.widgets.length >= 64} onClick={() => commit(d => addWidget(d,'kpi'))}>Добавить KPI</button>
        <button data-stream-action="click" aria-expanded={csvOpen} disabled={busy || doc.widgets.length >= 64} onClick={() => setCsvOpen(v => !v)}>Импорт CSV</button>
        <Select label="Раскладка" value={doc.layout} disabled={busy} options={[['columns','Колонки'],['rows','По вертикали']]} onChange={layout => commit(d => ({...d,layout}))} />
        <details className="wb-file"><summary>Файл</summary><div className="wb-actions">
          <button data-stream-action="click" disabled={busy} onClick={exportLayout}>{doc.widgets.some(w => w.source === 'csv') ? 'Экспорт JSON с данными CSV' : 'Экспорт схемы'}</button>
          <button data-stream-action="click" disabled={busy} onClick={() => picker.current.click()}>Импорт схемы</button>
          <input ref={picker} hidden type="file" accept=".json,application/json" onChange={e => {
            const file = e.target.files[0]; e.target.value = ''; void importLayout(file);
          }} />
        </div></details>
        <button data-stream-action="click" aria-expanded={historyOpen} onClick={() => setHistoryOpen(open => !open)}>История</button>
        {previous && <button data-stream-action="click" disabled={busy} onClick={() => commit(() => previous, true)}>Отменить изменение</button>}
      </div>
      {historyOpen && <WorkspaceHistory projectRoot={projectRoot} current={doc} busy={busy}
        onRestore={version => commit(() => version, false, 'Версия восстановлена')} />}
      {csvOpen && <WorkspaceCsvImport busy={busy} onCancel={() => setCsvOpen(false)}
        onApply={(title,data) => commit(d => addCsvTable(d,title,data))} />}
      {incoming && <div className="wb-alert">Открыть схему в этом проекте? Виджетов в файле · {incoming.widgets.length}
        <button data-stream-action="click" disabled={busy} onClick={() => commit(() => incoming)}>Применить схему</button>
        <button onClick={() => setIncoming(null)}>Отмена</button></div>}
      <div role="status" className="wb-status">{busy ? 'Сохранение…' : notice}</div>
      {!doc.widgets.length && <div className="wb-start"><h3>Добавьте первую таблицу</h3><p>Выберите бэклог проекта или импортируйте свой CSV. К таблице можно подключить график и показатель.</p></div>}
      <div className={'wb-canvas wb-' + doc.layout}>{doc.widgets.map(w =>
        <WidgetBoundary key={w.id}><Widget widget={w} doc={doc} tasks={source.tasks} isLoading={source.loading}
          sourceProblem={source.error} busy={busy} commit={commit} /></WidgetBoundary>)}</div>
    </>}
    {!doc && !error && <p role="status">Открываю рабочее пространство…</p>}
  </>;
}

export default function WorkspaceBuilder({ projects, project, onSelect }) {
  const root = project?.path || (project && 'project:' + project.name);
  return <section className="section wb-shell">
    <div className="wb-heading"><h2>Конструктор</h2>
      <Select label="Проект конструктора" value={project ? String(project.id) : ''} options={[
        ['', 'Выберите проект'], ...projects.map(p => [String(p.id), p.name])]}
        onChange={id => onSelect(projects.find(p => String(p.id) === id)?.id ?? null)} />
    </div>
    {root ? <ProjectCanvas key={root} projectRoot={root} /> : <p className="wb-empty">Выберите проект, чтобы открыть его рабочее пространство.</p>}
  </section>;
}
