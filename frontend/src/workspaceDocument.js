import { STATUSES, STATUS_NAMES } from './backlogOps.js';
import { validateDataset } from './workspaceCsv.mjs';

export const GROUPS = { status: 'Статус', priority: 'Приоритет', area: 'Направление' };
export const MAX_DOCUMENT_BYTES = 2 * 1024 * 1024;
export const emptyWorkspace = () => ({ schemaVersion: 1, layout: 'columns', widgets: [] });

function onlyFields(record, fields) {
  return record !== null && typeof record === 'object' && !Array.isArray(record) &&
    Object.keys(record).every(key => fields.includes(key));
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
  if (w.source === 'csv' && version === 2) {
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
  if (!onlyFields(doc, ['schemaVersion', 'layout', 'widgets']) || ![1,2].includes(doc.schemaVersion) ||
      !['columns', 'rows'].includes(doc.layout) || !Array.isArray(doc.widgets) || doc.widgets.length > 64) {
    throw new Error('Формат рабочего пространства не поддерживается.');
  }
  if (doc.schemaVersion === 2 && new TextEncoder().encode(JSON.stringify(doc)).length > MAX_DOCUMENT_BYTES) {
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
    } else if (w.type === 'chart' && onlyFields(w, ['id','type','title','groupBy','tableId'])) {
      continue;
    } else if (w.type !== 'kpi' || doc.schemaVersion !== 2 || !onlyFields(w, ['id','type','title','tableId'])) {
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
  return validateWorkspace({ ...doc, schemaVersion:version, widgets:[...doc.widgets, widget] });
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

export function groupName(row, field) {
  if (Array.isArray(row)) return row[Number(field.slice(4))] || '(пусто)';
  if (field === 'priority') return row.pri || 'Без приоритета';
  if (field === 'area') return row.zone || 'Без направления';
  return STATUS_NAMES[row.status || 'todo'] || row.status;
}

export function distribution(tasks, field) {
  const groups = new Map();
  for (const task of tasks) {
    const label = groupName(task, field);
    groups.set(label, (groups.get(label) || 0) + 1);
  }
  return [...groups].sort((a,b) => b[1] - a[1] || a[0].localeCompare(b[0], 'ru'));
}
