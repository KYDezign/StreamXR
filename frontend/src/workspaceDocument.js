import { STATUSES, STATUS_NAMES } from './backlogOps.js';

export const GROUPS = { status: 'Статус', priority: 'Приоритет', area: 'Направление' };
export const emptyWorkspace = () => ({ schemaVersion: 1, layout: 'columns', widgets: [] });

function onlyFields(record, fields) {
  return record !== null && typeof record === 'object' && !Array.isArray(record) &&
    Object.keys(record).every(key => fields.includes(key));
}

export function validateWorkspace(doc) {
  if (!onlyFields(doc, ['schemaVersion', 'layout', 'widgets']) || doc.schemaVersion !== 1 || !['columns', 'rows'].includes(doc.layout) ||
      !Array.isArray(doc.widgets) || doc.widgets.length > 64) {
    throw new Error('Формат рабочего пространства не поддерживается.');
  }
  const ids = new Set();
  const tables = new Set();
  for (const w of doc.widgets) {
    if (!w || typeof w.id !== 'string' || !/^[A-Za-z0-9_.-]{1,80}$/.test(w.id) || ids.has(w.id) ||
        typeof w.title !== 'string' || !w.title.trim() || Array.from(w.title).length > 120 ||
        typeof w.groupBy !== 'string' || !Object.hasOwn(GROUPS, w.groupBy)) {
      throw new Error('Проверьте имя, ID и группировку каждого виджета.');
    }
    ids.add(w.id);
    if (w.type === 'table') {
      if (!onlyFields(w, ['id','type','title','source','filter','groupBy']) || !onlyFields(w.filter, ['status']) ||
          w.source !== 'backlog' || !['all', ...STATUSES].includes(w.filter?.status)) {
        throw new Error('Неизвестный источник или фильтр таблицы.');
      }
      tables.add(w.id);
    } else if (w.type !== 'chart' || !onlyFields(w, ['id','type','title','groupBy','tableId'])) {
      throw new Error('Тип или свойства виджета не поддерживаются.');
    }
  }
  if (doc.widgets.some(w => w.type === 'chart' && !tables.has(w.tableId))) {
    throw new Error('График ссылается на отсутствующую таблицу.');
  }
  return doc;
}

export function addWidget(doc, type, id = crypto.randomUUID()) {
  const first = doc.widgets.find(w => w.type === 'table');
  if (type === 'chart' && !first) throw new Error('Сначала добавьте таблицу с данными.');
  const count = doc.widgets.filter(w => w.type === type).length;
  const title = (type === 'table' ? 'Задачи проекта' : 'Распределение задач') + (count ? ' · ' + (count + 1) : '');
  const widget = type === 'table'
    ? { id, type, title, groupBy: 'status', source: 'backlog', filter: { status: 'all' } }
    : { id, type, title, groupBy: 'status', tableId: first.id };
  return validateWorkspace({ ...doc, widgets: [...doc.widgets, widget] });
}

export function updateWidget(doc, id, patch) {
  return validateWorkspace({ ...doc, widgets: doc.widgets.map(w => w.id === id ? { ...w, ...patch } : w) });
}

export function removeWidget(doc, id) {
  if (doc.widgets.some(w => w.type === 'chart' && w.tableId === id)) {
    throw new Error('Сначала переключите связанные графики на другую таблицу или удалите их.');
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
  return table.filter.status === 'all' ? tasks : tasks.filter(t => (t.status || 'todo') === table.filter.status);
}

export function groupName(task, field) {
  if (field === 'priority') return task.pri || 'Без приоритета';
  if (field === 'area') return task.zone || 'Без направления';
  return STATUS_NAMES[task.status || 'todo'] || task.status;
}

export function distribution(tasks, field) {
  const groups = new Map();
  for (const task of tasks) {
    const label = groupName(task, field);
    groups.set(label, (groups.get(label) || 0) + 1);
  }
  return [...groups].sort((a,b) => b[1] - a[1] || a[0].localeCompare(b[0], 'ru'));
}
