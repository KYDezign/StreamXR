import test from 'node:test';
import assert from 'node:assert/strict';
import { addWidget, distribution, emptyWorkspace, moveWidget, removeWidget, updateWidget,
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

test('rejects broken links, duplicate IDs and embedded data without losing the original', () => {
  const doc = addWidget(emptyWorkspace(), 'table', 'table');
  assert.throws(() => addWidget(emptyWorkspace(), 'chart', 'chart'));
  assert.throws(() => addWidget(doc, 'table', 'table'));
  assert.throws(() => updateWidget(doc, 'table', { source:'another-project' }));
  assert.throws(() => validateWorkspace({ ...doc, schemaVersion:2 }));
  assert.throws(() => validateWorkspace({ ...doc, rows:tasks }));
  assert.throws(() => updateWidget(doc, 'table', { groupBy:['status'] }));
  assert.throws(() => updateWidget(doc, 'table', { filter:{status:'all', rows:tasks} }));
  assert.deepEqual(validateWorkspace(doc).widgets[0].filter, {status:'all'});
  assert.deepEqual(distribution(visibleTasks({filter:{status:'blocked'}},tasks), 'status'), []);
});
