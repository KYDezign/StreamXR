import assert from 'node:assert/strict';
import test from 'node:test';
import { abilities, domains, tools, workflow } from './src/arsenalCatalog.js';
import { arsenalResource, evidenceStatus, reviewIndustrialProject, trainingProject } from './src/arsenal.js';

function assertGraph(rows, external = new Set()) {
  const index = new Map(rows.map(row => [row.id, row]));
  assert.equal(index.size, rows.length);
  const completed = new Set(external);
  function visit(id, active = new Set()) {
    if (completed.has(id)) return;
    assert(index.has(id), 'Неизвестная зависимость ' + id);
    assert(!active.has(id), 'Циклическая зависимость ' + id);
    active.add(id);
    for (const dependency of index.get(id).deps) visit(dependency, active);
    active.delete(id);
    completed.add(id);
  }
  for (const row of rows) visit(row.id);
}

test('31 компетенция, девять доменов и согласованный маршрут', () => {
  assert.equal(abilities.length, 31);
  assert.equal(new Set(abilities.map(item => item.domain)).size, 9);
  for (const item of abilities) {
    assert(Object.hasOwn(domains, item.domain));
    assert(item.tools.every(id => Object.hasOwn(tools, id)));
    assert(item.actions.length && item.artifact && item.check);
    assert.equal(arsenalResource({ resource: 'competency', id: item.id }).id, item.id);
  }
  assertGraph(abilities);
  assertGraph(workflow);
  const byId = new Map(abilities.map(item => [item.id, item]));
  const covered = new Set();
  for (const step of workflow) {
    for (const id of step.uses) {
      assert.equal(byId.get(id)?.scope, 'active');
      assert(byId.get(id).deps.every(dep => covered.has(dep)), 'Порядок умений нарушен у ' + id);
      covered.add(id);
    }
  }
});

test('паспорт стенда и приёмка связей ISA-95 и RAMI 4.0', () => {
  assert.deepEqual(reviewIndustrialProject(trainingProject), []);
  const broken = structuredClone(trainingProject);
  broken.assets[0].parentId = 'tank';
  broken.assets[1].typeId = 'missing';
  broken.sources[0].isa = 4;
  broken.exchanges[0].signals[1].staleAfterMs = 0;
  broken.screens[0].functionId = 'measurement';
  const review = arsenalResource({ resource: 'review', project: broken });
  assert.equal(review.passed, false);
  for (const issue of ['цикл', 'тип актива', 'уровень источника', 'порог устаревания', 'свяжите экран']) {
    assert(review.issues.some(entry => entry.includes(issue)), issue);
  }
  assert.equal(arsenalResource({ resource: 'review', project: null }).passed, false);
});

test('подключение и доказательства подтверждают разные состояния', () => {
  const item = abilities.find(ability => ability.id === 'B1');
  const records = [{
    abilityId: item.id, projectId: trainingProject.id, inputRevision: '1', toolVersion: '1',
    artifact: 'figma-frame', criterion: item.check, observation: 'Подтверждён размер компонента.',
    outcome: 'passed', verifiedAt: '2026-12-01',
  }];
  assert.equal(evidenceStatus(item), 'Описано');
  assert.equal(evidenceStatus(item, { groups: [{ id: 'figma', count: 2 }] }), 'Инструменты доступны');
  assert.equal(evidenceStatus(item, { records, inputRevision: '2', toolVersion: '1' }), 'Описано');
  assert.equal(evidenceStatus(item, { records, inputRevision: '1', toolVersion: '1' }), 'Проверено на эталоне');
  assert.equal(evidenceStatus(item, { records, inputRevision: '1', toolVersion: '1', projectId: trainingProject.id }), 'Проверено в проекте');
});
