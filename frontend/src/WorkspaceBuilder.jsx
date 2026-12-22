import { Component, useEffect, useMemo, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { readDb } from './backlogLive';
import { STATUSES, STATUS_NAMES } from './backlogOps.js';
import WorkspaceHistory from './WorkspaceHistory';
import WorkspaceAccess, { roleNames } from './WorkspaceAccess';
import WorkspaceCsvImport, { CsvRows } from './WorkspaceCsvImport';
import { addCsvTable, addWidget, categories, emptyWorkspace, GROUPS, groupName, MAX_DOCUMENT_BYTES, moveWidget, removeWidget, tableFields,
  setChartInteraction, updateWidget, validateWorkspace, workspaceViews, workspaceRole, keepWorkspaceAccess } from './workspaceDocument.js';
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

function ChartRule({ chart, commit, busy }) {
  const minimum = chart.interaction?.minCount;
  const setRule = next => commit(doc => setChartInteraction(doc,chart.id,next));
  return <div className="wb-rule">
    <Select label="Действие при выборе категории" disabled={busy} value={minimum ? 'filter' : 'none'}
      options={[[ 'none','Без действия' ],[ 'filter','Фильтровать связанную таблицу' ]]}
      onChange={choice => setRule(choice === 'filter' ? 1 : null)} />
    {minimum && <form onSubmit={event => {
      event.preventDefault();
      setRule(Number(new FormData(event.currentTarget).get('minimum')));
    }}>
      <label>Минимум записей<input key={minimum} type="number" name="minimum" aria-label="Минимум записей"
        min="1" max="1000000" step="1" defaultValue={minimum} required disabled={busy} /></label>
      <button disabled={busy} data-stream-action="click">Сохранить порог</button>
    </form>}
  </div>;
}

function Bars({ rows, chart, csv, selected, onSelect }) {
  const series = categories(rows, chart.groupBy);
  if (!series.length) return <p className="wb-empty">В связанной таблице нет строк по этому фильтру.</p>;
  const visible = series.slice(0, 12);
  const rest = series.slice(12).reduce((sum, item) => sum + item.count, 0);
  const rule = chart.interaction;
  const Row = rule ? 'button' : 'div';
  return <figure className="wb-chart"><figcaption>{csv ? 'Число записей' : 'Число задач'} · всего {rows.length}</figcaption>
    {rule && <figcaption>{rule.minCount > 1
      ? 'Выберите категорию с числом записей от ' + rule.minCount + ', чтобы отфильтровать таблицу.'
      : 'Выберите категорию, чтобы отфильтровать таблицу.'}</figcaption>}
    {visible.map(({value,label,count}, i) => <Row className="wb-bar" key={value}
      {...(rule ? {type:'button',disabled:count < rule.minCount,'aria-label':'Фильтровать по категории ' + label,
        'aria-pressed':selected?.chartId === chart.id && selected.value === value,
        'data-stream-action':'click',onClick:() => onSelect({chartId:chart.id,field:chart.groupBy,value,label})} : {})}>
      <span>{label}</span><span className="wb-track" aria-hidden="true"><i data-series={i % 4} style={{ width: (100 * count / series[0].count) + '%' }} /></span><b>{count}</b>
    </Row>)}
    {rest > 0 && <figcaption>Остальные категории · {series.length - 12}, записей · {rest}</figcaption>}
  </figure>;
}

function Widget({ widget: w, doc, views, selectCategory, sourceProblem, isLoading, busy, readOnly, commit }) {
  const tables = doc.widgets.filter(w => w.type === 'table');
  const pos = doc.widgets.findIndex(item => item.id === w.id);
  const table = w.type === 'table' ? w : tables.find(table => table.id === w.tableId);
  const csv = table.source === 'csv';
  const view = views.get(table.id);
  const rows = view.selected?.chartId === w.id ? view.rows : view.visible;
  const change = patch => commit(next => updateWidget(next, w.id, patch));
  return <article className="wb-widget" aria-label={w.title}>
    <header><div><small>{w.type === 'table' ? (csv ? 'Таблица · CSV' : 'Таблица · Бэклог проекта') : (w.type === 'kpi' ? 'Показатель · ' : 'График · ') + table.title}</small><h3>{w.title}</h3></div>
      {!readOnly && <details className="wb-edit"><summary aria-label={'Настроить ' + w.title}>Настроить</summary>
        <form onSubmit={e => { e.preventDefault(); const title = new FormData(e.currentTarget).get('title').trim(); if (title) change({title}); }}>
          <label>Название<input data-stream-action="fill" key={w.title} name="title" defaultValue={w.title} maxLength={120} required /></label>
          <button data-stream-action="click" disabled={busy}>Переименовать</button>
        </form>
        {w.type === 'chart' && <ChartRule chart={w} commit={commit} busy={busy} />}
        <div className="wb-actions">
          <button data-stream-action="click" disabled={busy || pos === 0} onClick={() => commit(d => moveWidget(d, w.id, -1))}>Раньше</button>
          <button data-stream-action="click" disabled={busy || pos === doc.widgets.length - 1} onClick={() => commit(d => moveWidget(d, w.id, 1))}>Позже</button>
          <button data-stream-action="click" disabled={busy} onClick={() => commit(d => removeWidget(d, w.id))}>Удалить виджет</button>
        </div>
      </details>}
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
      w.type === 'chart' ? <Bars rows={rows} chart={w} csv={csv} selected={view.selected}
        onSelect={category => selectCategory(table.id,category)} /> :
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
  const [accessOpen, setAccessOpen] = useState(false);
  const [actor,setActor] = useState(null);
  const [source, setSource] = useState({ tasks: [], loading: true, error: '' });
  const [selections, setSelections] = useState(() => new Map());
  function selectCategory(tableId, category) {
    setSelections(current => {
      const next = new Map(current);
      const previous = current.get(tableId);
      if (!category || (previous?.chartId === category.chartId && previous.field === category.field && previous.value === category.value)) next.delete(tableId);
      else next.set(tableId,category);
      return next;
    });
  }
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
        const identity = await invoke('sx_workspace_identity');
        if (alive) { setActor(identity); setSaved({ raw, doc }); setError(''); setPrevious(null); }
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

  async function persist(write, notice, remember) {
    if (lock.current || !saved || workspaceRole(saved.doc,actor) === 'viewer') return false;
    lock.current = true; setBusy(true); setError('');
    try {
      const raw = await write();
      const doc = validateWorkspace(JSON.parse(raw));
      if (mounted.current) {
        setSelections(new Map()); setPrevious(remember ? saved.doc : null); setSaved({raw,doc});
        setCsvOpen(false); setIncoming(null); setNotice(notice);
      }
      return true;
    } catch (e) { if (mounted.current) setError(message(e)); return false; }
    finally { lock.current = false; if (mounted.current) setBusy(false); }
  }

  function commit(transform, undo = false, notice = 'Сохранено в проекте') {
    return persist(async () => {
      const next = validateWorkspace(keepWorkspaceAccess(saved.doc,transform(saved.doc)));
      const raw = JSON.stringify(next);
      await invoke('sx_project_write',{projectRoot,name:fileName,content:raw,expectedContent:saved.raw});
      return raw;
    },undo ? 'Изменение отменено' : notice,!undo);
  }

  function saveEditors(editors) {
    return persist(() => invoke('sx_workspace_set_editors',{projectRoot,editors,expectedContent:saved.raw}),
      'Права сохранены',false);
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
  const role = doc ? workspaceRole(doc,actor) : 'viewer';
  const readOnly = role === 'viewer';
  const cannotEdit = busy || readOnly;
  const views = useMemo(() => doc ? workspaceViews(doc,source.tasks,selections) : new Map(), [doc,source.tasks,selections]);
  return <>
    {error && <div role="alert" className="wb-alert">{error}
      <button data-stream-action="click" disabled={busy} onClick={() => { setSelections(new Map()); setSaved(null); setReload(n => n + 1); }}>Перечитать</button></div>}
    {doc && <>
      <div className="wb-toolbar" data-workspace-role={role}>
        <button className="wb-primary" data-stream-action="click" disabled={cannotEdit || doc.widgets.length >= 64} onClick={() => commit(d => addWidget(d, 'table'))}>Добавить таблицу</button>
        <button data-stream-action="click" disabled={cannotEdit || !doc.widgets.some(w => w.type === 'table') || doc.widgets.length >= 64} onClick={() => commit(d => addWidget(d, 'chart'))}>Добавить график</button>
        <button data-stream-action="click" disabled={cannotEdit || !doc.widgets.some(w => w.type === 'table') || doc.widgets.length >= 64} onClick={() => commit(d => addWidget(d,'kpi'))}>Добавить KPI</button>
        <button data-stream-action="click" aria-expanded={csvOpen} disabled={cannotEdit || doc.widgets.length >= 64} onClick={() => setCsvOpen(v => !v)}>Импорт CSV</button>
        <Select label="Раскладка" value={doc.layout} disabled={cannotEdit} options={[['columns','Колонки'],['rows','По вертикали']]} onChange={layout => commit(d => ({...d,layout}))} />
        <details className="wb-file"><summary>Файл</summary><div className="wb-actions">
          <button data-stream-action="click" disabled={busy} onClick={exportLayout}>{doc.widgets.some(w => w.source === 'csv') ? 'Экспорт JSON с данными CSV' : 'Экспорт схемы'}</button>
          <button data-stream-action="click" disabled={cannotEdit} onClick={() => picker.current.click()}>Импорт схемы</button>
          <input ref={picker} hidden type="file" accept=".json,application/json" onChange={e => {
            const file = e.target.files[0]; e.target.value = ''; void importLayout(file);
          }} />
        </div></details>
        <button data-stream-action="click" aria-expanded={historyOpen} onClick={() => setHistoryOpen(open => !open)}>История</button>
        <button type="button" aria-expanded={accessOpen} onClick={() => setAccessOpen(open => !open)}>Доступ</button>
        {doc.access && <span>{roleNames[role]}</span>}
        {previous && !readOnly && <button data-stream-action="click" disabled={busy} onClick={() => commit(() => previous, true)}>Отменить изменение</button>}
      </div>
      {accessOpen && <WorkspaceAccess actor={actor} role={role} policy={doc.access} busy={busy} onSave={saveEditors} />}
      {historyOpen && <WorkspaceHistory projectRoot={projectRoot} current={doc} busy={busy} readOnly={readOnly}
        onRestore={version => commit(() => version, false, 'Версия восстановлена')} />}
      {csvOpen && !readOnly && <WorkspaceCsvImport busy={busy} onCancel={() => setCsvOpen(false)}
        onApply={(title,data) => commit(d => addCsvTable(d,title,data))} />}
      {incoming && !readOnly && <div className="wb-alert">Открыть схему в этом проекте? Виджетов в файле · {incoming.widgets.length}
        {doc.access ? <span>Действующие права этого проекта сохранятся.</span>
          : incoming.access && <span>Файл содержит права. Ваша роль после импорта · {roleNames[workspaceRole(incoming,actor)]}.</span>}
        <button data-stream-action="click" disabled={cannotEdit} onClick={() => commit(() => incoming)}>Применить схему</button>
        <button onClick={() => setIncoming(null)}>Отмена</button></div>}
      <div role="status" className="wb-status">{busy ? 'Сохранение…' : notice}</div>
      {!doc.widgets.length && <div className="wb-start"><h3>{readOnly ? 'В пространстве пока нет виджетов' : 'Добавьте первую таблицу'}</h3>
        {!readOnly && <p>Выберите бэклог проекта или импортируйте свой CSV. К таблице можно подключить график и показатель.</p>}</div>}
      {[...views].filter(([,view]) => view.selected).map(([id,view]) =>
        <div className="wb-selection" key={id} role="status">
          <span>{doc.widgets.find(w => w.id === id).title} · {view.selected.label} · {view.visible.length} из {view.rows.length}</span>
          <button type="button" data-stream-action="click" onClick={() => selectCategory(id,null)}>Сбросить выбор</button>
        </div>)}
      <div className={'wb-canvas wb-' + doc.layout}>{doc.widgets.map(w =>
        <WidgetBoundary key={w.id}><Widget widget={w} doc={doc} views={views} selectCategory={selectCategory} isLoading={source.loading}
          sourceProblem={source.error} busy={cannotEdit} readOnly={readOnly} commit={commit} /></WidgetBoundary>)}</div>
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
