import test from 'node:test';
import { workspaceDiff } from './src/workspaceDiff.js';
import assert from 'node:assert/strict';
import { addCsvTable, addWidget, distribution, emptyWorkspace, moveWidget, removeWidget, updateWidget,
  validateWorkspace, visibleTasks } from './src/workspaceDocument.js';

const tasks = [{ id:'B1', pri:'P0', status:'doing', zone:'Продукт' },
  { id:'B2', pri:'P1', status:'done', zone:'Выпуск' },
  { id:'B3', pri:'P1', status:'doing', zone:'Продукт' }];

test('filter propagates to a chart through its explicitly bound table after a JSON round trip', () => {
  let doc = addWidget(addWidget(addWidget(emptyWorkspace(), 'table', 'a'), 'table', 'b'), 'chart', 'c');
  doc = updateWidget(doc, 'b', { filter:{status:'doing'} });
  doc = updateWidget(doc, 'c', { tableId:'b', groupBy:'area' });
  doc = validateWorkspace(JSON.parse(JSON.stringify(moveWidget(doc, 'c', -1))));
  assert.deepEqual(doc.widgets.map(w => w.id), ['a','c','b']);
  const chart = doc.widgets.find(w => w.id === 'c');
  const rows = visibleTasks(doc.widgets.find(w => w.id === chart.tableId), tasks);
  assert.deepEqual(distribution(rows, chart.groupBy), [['Продукт',2]]);
  assert.equal(visibleTasks(doc.widgets[0], tasks).length, 3);
  assert.throws(() => removeWidget(doc, 'b'));
  assert.equal(removeWidget(removeWidget(doc, 'c'), 'b').widgets.length, 1);
});

test('migrates a v1 project on first CSV import and keeps data and links when reopened', () => {
  const previous = addWidget(emptyWorkspace(), 'table', 'tasks');
  const input = {columns:['Отдел','Статус'],rows:[['UX','Готово'],['Данные','В работе'],['UX','Готово']]};
  let workspace = addCsvTable(previous,'Поставки',input,'inventory');
  workspace = addWidget(addWidget(workspace,'chart','groups'),'kpi','total');
  workspace = updateWidget(workspace,'groups',{tableId:'inventory',groupBy:'col:0'});
  workspace = updateWidget(workspace,'total',{tableId:'inventory'});
  workspace = updateWidget(workspace,'inventory',{filter:{column:1,value:'Готово'}});
  const restored = validateWorkspace(JSON.parse(JSON.stringify(workspace)));
  const [tasksTable, inventory, chart, kpi] = restored.widgets;
  assert.equal(previous.schemaVersion, 1);
  assert.equal(restored.schemaVersion, 2);
  assert.deepEqual(tasksTable, previous.widgets[0]);
  assert.deepEqual(inventory.dataset,input);
  assert.equal(chart.tableId,kpi.tableId);
  assert.equal(visibleTasks(inventory,[]).length,2);
  assert.deepEqual(distribution(visibleTasks(inventory,[]),chart.groupBy),[['UX',2]]);
  assert.throws(() => updateWidget(restored,'groups',{groupBy:'col:9'}));
  assert.throws(() => removeWidget(restored,'inventory'));
  assert.throws(() => validateWorkspace({...restored,schemaVersion:1}));
});

test('previews row filters, actual data edits and widget order without copying private cells into history labels', () => {
  const source = {columns:['Отдел'],rows:[['A'],['B']]};
  const before = addWidget(addCsvTable(emptyWorkspace(),'Поставки',source,'t'),'kpi','k');
  let after = updateWidget(before,'t',{filter:{column:0,value:'Все значения'},dataset:{columns:['Отдел'],rows:[['private'],['B']]}});
  after = moveWidget(after,'k',-1);
  const changes = workspaceDiff(before,after);
  assert.deepEqual(changes.map(row => row.label), ['Поставки · Фильтр','Поставки · Данные CSV','Порядок виджетов']);
  assert.notEqual(changes[0].before,changes[0].after);
  assert.doesNotMatch(JSON.stringify(changes),/private/);
  assert.deepEqual(workspaceDiff(before,before),[]);
});

test('rejects broken links, duplicate IDs and embedded data without losing the original', () => {
  const doc = addWidget(emptyWorkspace(), 'table', 'table');
  assert.throws(() => addWidget(emptyWorkspace(), 'chart', 'chart'));
  assert.throws(() => addWidget(doc, 'table', 'table'));
  assert.throws(() => updateWidget(doc, 'table', { source:'another-project' }));
  assert.throws(() => validateWorkspace({ ...doc, schemaVersion:3 }));
  assert.throws(() => validateWorkspace({ ...doc, rows:tasks }));
  assert.throws(() => updateWidget(doc, 'table', { groupBy:['status'] }));
  assert.throws(() => updateWidget(doc, 'table', { filter:{status:'all', rows:tasks} }));
  assert.deepEqual(validateWorkspace(doc).widgets[0].filter, {status:'all'});
  assert.deepEqual(distribution(visibleTasks({filter:{status:'blocked'}},tasks), 'status'), []);
});
