import { STATUS_NAMES } from './backlogOps.js';
import { tableFields } from './workspaceDocument.js';

const layouts = {columns:'Колонки', rows:'По вертикали'};
const types = {table:'Таблица', chart:'График', kpi:'KPI'};

function filterText(widget) {
  if (widget.source !== 'csv') return STATUS_NAMES[widget.filter.status] || 'Все статусы';
  const {column,value} = widget.filter;
  return widget.dataset.columns[column] + ' · ' + (value === null ? 'Все значения' : value === '' ? 'Пустое поле' : '«' + value + '»');
}

function fieldText(widget, table) {
  return tableFields(table).find(([key]) => key === widget.groupBy)?.[1] || widget.groupBy;
}

function dataSummary(dataset) {
  return dataset ? dataset.rows.length + ' стр. × ' + dataset.columns.length + ' ст.' : '—';
}

export function workspaceDiff(current, selected) {
  const rows = [];
  function change(label, before, after) {
    if (before !== after) rows.push({label,before,after});
  }
  change('Раскладка', layouts[current.layout], layouts[selected.layout]);
  change('Формат', current.schemaVersion, selected.schemaVersion);
  const old = new Map(current.widgets.map(w => [w.id,w]));
  const next = new Map(selected.widgets.map(w => [w.id,w]));
  for (const id of new Set([...old.keys(), ...next.keys()])) {
    const a = old.get(id), b = next.get(id);
    const title = b?.title || a.title;
    if (!a || !b) {
      change(title, a ? types[a.type] : 'Отсутствует', b ? types[b.type] : 'Будет удалён');
      continue;
    }
    const label = field => title + ' · ' + field;
    change(label('Название'), a.title, b.title);
    change(label('Тип'), types[a.type], types[b.type]);
    const sourceA = a.type === 'table' ? a : old.get(a.tableId);
    const sourceB = b.type === 'table' ? b : next.get(b.tableId);
    if (a.type !== 'table' || b.type !== 'table') {
      const name = (widget, table) => widget.type === 'table' ? '—' : table.title + ' (' + table.id + ')';
      change(label('Связанная таблица'), name(a,sourceA), name(b,sourceB));
    }
    if (a.type === 'table' && b.type === 'table') {
      change(label('Источник'), a.source === 'csv' ? 'CSV' : 'Бэклог', b.source === 'csv' ? 'CSV' : 'Бэклог');
      change(label('Фильтр'), filterText(a), filterText(b));
      if (JSON.stringify(a.dataset) !== JSON.stringify(b.dataset)) {
        const present = dataSummary(a.dataset), target = dataSummary(b.dataset);
        rows.push({label:label('Данные CSV'),before:present,after:target === present ? target + ' · содержимое изменится' : target});
      }
    }
    const ruleName = widget => widget.interaction ? 'Фильтровать таблицу · минимум ' + widget.interaction.minCount : 'Без действия';
    change(label('Выбор категории'),ruleName(a),ruleName(b));
    change(label('Группировка'), a.groupBy ? fieldText(a,sourceA) : '—', b.groupBy ? fieldText(b,sourceB) : '—');
  }
  const orderA = current.widgets.filter(w => next.has(w.id));
  const orderB = selected.widgets.filter(w => old.has(w.id));
  if (orderA.some((w,i) => w.id !== orderB[i].id)) {
    rows.push({label:'Порядок виджетов',before:orderA.map(w => w.title).join(' → '),after:orderB.map(w => w.title).join(' → ')});
  }
  return rows;
}
