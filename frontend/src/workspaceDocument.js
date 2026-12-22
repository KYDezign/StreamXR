import { STATUSES, STATUS_NAMES } from './backlogOps.js';
import { validateDataset } from './workspaceCsv.mjs';

export const GROUPS = { status: 'Статус', priority: 'Приоритет', area: 'Направление' };
export const MAX_DOCUMENT_BYTES = 2 * 1024 * 1024;
export const emptyWorkspace = () => ({ schemaVersion: 1, layout: 'columns', widgets: [] });

function onlyFields(record, fields) {
  return record !== null && typeof record === 'object' && !Array.isArray(record) &&
    Object.keys(record).every(key => fields.includes(key));
}

export const principalPattern = /^win-[0-9a-f]{64}$/;

function validateAccess(policy) {
  if (!onlyFields(policy,['owner','editors']) || typeof policy.owner !== 'string' || !principalPattern.test(policy.owner) ||
      !Array.isArray(policy.editors) || policy.editors.length > 64 ||
      policy.editors.some(id => typeof id !== 'string' || !principalPattern.test(id) || id === policy.owner) ||
      new Set(policy.editors).size !== policy.editors.length) throw new Error('Проверьте владельца и список редакторов.');
}

export function workspaceRole(doc, actor) {
  if (!actor) return 'viewer';
  if (!doc.access || doc.access.owner === actor) return 'owner';
  return doc.access.editors.includes(actor) ? 'editor' : 'viewer';
}

export function keepWorkspaceAccess(current, imported) {
  return current.access ? {...imported,schemaVersion:4,access:current.access} : imported;
}

export function tableFields(table) {
  return table.source === 'csv'
    ? table.dataset.columns.map((name, index) => ['col:' + index, name])
    : Object.entries(GROUPS);
}

const csvColumn = (index, table) => Number.isInteger(index) && index >= 0 && index < table.dataset.columns.length;
function validGroup(table, key) {
  return typeof key === 'string' && tableFields(table).some(([field]) => key === field);
}

function validateTable(w, version) {
  const fields = ['id', 'type', 'title', 'source', 'filter', 'groupBy'];
  if (w.source === 'csv' && version >= 2) {
    if (!onlyFields(w, [...fields, 'dataset']) || !onlyFields(w.dataset, ['columns','rows'])) throw new Error('Проверьте структуру таблицы CSV.');
    validateDataset(w.dataset);
    if (!onlyFields(w.filter, ['column','value']) || !csvColumn(w.filter.column, w) ||
        !(w.filter.value === null || typeof w.filter.value === 'string')) throw new Error('Недопустимый фильтр CSV.');
  } else if (w.source !== 'backlog' || !onlyFields(w, fields) || !onlyFields(w.filter, ['status']) ||
      !['all', ...STATUSES].includes(w.filter.status)) {
    throw new Error('Неизвестный источник или фильтр таблицы.');
  }
  if (!validGroup(w, w.groupBy)) throw new Error('Проверьте столбец группировки таблицы.');
}

export function validateWorkspace(doc) {
  const fields = ['schemaVersion','layout','widgets'];
  if (doc?.schemaVersion === 4) fields.push('access');
  if (!onlyFields(doc, fields) || ![1,2,3,4].includes(doc.schemaVersion) ||
      !['columns', 'rows'].includes(doc.layout) || !Array.isArray(doc.widgets) || doc.widgets.length > 64) {
    throw new Error('Формат рабочего пространства не поддерживается.');
  }
  if (doc.schemaVersion === 4) validateAccess(doc.access);
  if (doc.schemaVersion >= 2 && new TextEncoder().encode(JSON.stringify(doc)).length > MAX_DOCUMENT_BYTES) {
    throw new Error('Суммарный размер рабочего пространства превышает 2 МБ.');
  }
  const ids = new Set();
  const tables = new Map();
  for (const w of doc.widgets) {
    if (!w || typeof w.id !== 'string' || !/^[A-Za-z0-9_.-]{1,80}$/.test(w.id) || ids.has(w.id) ||
        typeof w.title !== 'string' || !w.title.trim() || Array.from(w.title).length > 120) {
      throw new Error('Проверьте имя и ID каждого виджета.');
    }
    ids.add(w.id);
    if (w.type === 'table') {
      validateTable(w, doc.schemaVersion);
      tables.set(w.id, w);
    } else if (w.type === 'chart') {
      const fields = ['id','type','title','groupBy','tableId'];
      if (doc.schemaVersion >= 3) fields.push('interaction');
      if (!onlyFields(w, fields)) throw new Error('Неизвестное свойство графика.');
      if (Object.hasOwn(w,'interaction')) {
        const rule = w.interaction;
        if (!onlyFields(rule,['event','action','minCount']) || rule.event !== 'category.select' ||
            rule.action !== 'filterBoundTable' || !Number.isSafeInteger(rule.minCount) || rule.minCount < 1 || rule.minCount > 1000000) {
          throw new Error('Проверьте событие, действие и порог выбора категории.');
        }
      }
    } else if (w.type !== 'kpi' || doc.schemaVersion < 2 || !onlyFields(w, ['id','type','title','tableId'])) {
      throw new Error('Тип или свойства виджета не поддерживаются.');
    }
  }
  for (const w of doc.widgets.filter(w => w.type !== 'table')) {
    const source = tables.get(w.tableId);
    if (!source) throw new Error('Виджет ссылается на отсутствующую таблицу.');
    if (w.type === 'chart' && !validGroup(source, w.groupBy)) throw new Error('Проверьте столбец группировки графика.');
  }
  return doc;
}

function append(doc, widget, version = doc.schemaVersion) {
  return validateWorkspace({ ...doc, schemaVersion:Math.max(doc.schemaVersion,version), widgets:[...doc.widgets, widget] });
}

export function addCsvTable(doc, title, {columns, rows}, id = crypto.randomUUID()) {
  return append(doc, { id, type:'table', title, source:'csv', dataset:{columns,rows}, filter:{column:0,value:null}, groupBy:'col:0' }, 2);
}

export function addWidget(doc, type, id = crypto.randomUUID()) {
  const first = doc.widgets.find(w => w.type === 'table');
  if (type !== 'table' && !first) throw new Error('Сначала добавьте таблицу с данными.');
  const count = doc.widgets.filter(w => w.type === type).length;
  const baseTitle = type === 'table' ? 'Задачи проекта' : type === 'kpi' ? 'Число записей' : 'Распределение задач';
  const title = baseTitle + (count ? ' · ' + (count + 1) : '');
  if (type === 'table') return append(doc, { id, type, title, groupBy:'status', source:'backlog', filter:{status:'all'} });
  if (type === 'kpi') return append(doc, { id, type, title, tableId:first.id }, 2);
  if (type !== 'chart') throw new Error('Тип виджета не поддерживается.');
  return append(doc, { id, type, title:first.source === 'csv' ? 'Распределение записей' : title, groupBy:first.groupBy, tableId:first.id });
}

export function updateWidget(doc, id, patch) {
  return validateWorkspace({ ...doc, widgets: doc.widgets.map(w => w.id === id ? { ...w, ...patch } : w) });
}

export function setChartInteraction(doc, id, minCount) {
  const chart = doc.widgets.find(w => w.id === id && w.type === 'chart');
  if (!chart) throw new Error('Выберите график проекта.');
  const next = {...chart};
  if (minCount === null) delete next.interaction;
  else next.interaction = {event:'category.select', action:'filterBoundTable', minCount};
  return validateWorkspace({...doc, schemaVersion:minCount === null ? doc.schemaVersion : Math.max(3,doc.schemaVersion),
    widgets:doc.widgets.map(w => w.id === id ? next : w)});
}

export function removeWidget(doc, id) {
  if (doc.widgets.some(w => w.tableId === id)) {
    throw new Error('Сначала переключите связанные виджеты на другую таблицу или удалите их.');
  }
  return validateWorkspace({ ...doc, widgets: doc.widgets.filter(w => w.id !== id) });
}

export function moveWidget(doc, id, offset) {
  const widgets = [...doc.widgets];
  const from = widgets.findIndex(w => w.id === id);
  const to = from + offset;
  if (from < 0 || to < 0 || to >= widgets.length) return doc;
  [widgets[from], widgets[to]] = [widgets[to], widgets[from]];
  return { ...doc, widgets };
}

export function visibleTasks(table, tasks) {
  if (table.source === 'csv') {
    const { column, value } = table.filter;
    return value === null ? table.dataset.rows : table.dataset.rows.filter(row => row[column] === value);
  }
  return table.filter.status === 'all' ? tasks : tasks.filter(t => (t.status || 'todo') === table.filter.status);
}

function categoryValue(row, field) {
  if (Array.isArray(row)) return row[Number(field.slice(4))];
  if (field === 'priority') return row.pri || '';
  if (field === 'area') return row.zone || '';
  return row.status || 'todo';
}

function categoryLabel(value, field) {
  if (field === 'status') return STATUS_NAMES[value] || value;
  const empty = field === 'area' ? 'Без направления' : field === 'priority' ? 'Без приоритета' : '(пусто)';
  if (value === empty) return '«' + value + '»';
  return value || empty;
}

export function groupName(row, field) {
  return categoryLabel(categoryValue(row,field),field);
}

export function categories(rows, field) {
  const groups = new Map();
  for (const row of rows) {
    const value = categoryValue(row, field);
    groups.set(value,(groups.get(value) || 0) + 1);
  }
  return [...groups].map(([value,count]) => ({value,count,label:categoryLabel(value,field)}))
    .sort((a,b) => b.count - a.count || a.label.localeCompare(b.label,'ru'));
}

export function distribution(rows, field) {
  return categories(rows,field).map(({label,count}) => [label,count]);
}

// A category click filters the table and its other widgets for this view only.
export function workspaceViews(doc, tasks, selections) {
  const views = new Map();
  for (const table of doc.widgets.filter(w => w.type === 'table')) {
    const rows = visibleTasks(table,tasks);
    const selected = selections.get(table.id);
    const chart = selected && doc.widgets.find(w => w.id === selected.chartId && w.tableId === table.id);
    const eligible = chart?.interaction && chart.groupBy === selected.field;
    const filtered = eligible ? rows.filter(row => categoryValue(row,chart.groupBy) === selected.value) : [];
    const active = eligible && filtered.length >= chart.interaction.minCount;
    views.set(table.id,{rows,visible:active ? filtered : rows,selected:active ? selected : null});
  }
  return views;
}
