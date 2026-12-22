import test from 'node:test';
import assert from 'node:assert/strict';
import { dimensionCriteria, measuredMm, measurementVerdictInput, verdictBlockReason } from './src/workGuard.js';

test('dimension criterion parses to core keys width/depth/height in mm', () => {
  assert.deepEqual(dimensionCriteria('Проверка: объект 80x40x20 мм'), { width: 80, depth: 40, height: 20 });
  assert.deepEqual(dimensionCriteria('Проверка: блок 80 × 40 × 20 mm'), { width: 80, depth: 40, height: 20 });
  assert.deepEqual(dimensionCriteria('Проверка: 80,5x40x20 мм'), { width: 80.5, depth: 40, height: 20 });
  assert.equal(dimensionCriteria('Проверка: объект 80x40x20'), null);
  assert.equal(dimensionCriteria('Проверка: страница создана'), null);
  assert.equal(dimensionCriteria(''), null);
});

test('measurement reads blender dimensions in meters and drawing actualMm', () => {
  assert.deepEqual(measuredMm('{"ok":true,"dimensions":[0.08,0.04,0.02]}'), { width: 80, depth: 40, height: 20 });
  assert.deepEqual(measuredMm('{"actualMm":[80,40,20]}'), { width: 80, depth: 40, height: 20 });
  assert.deepEqual(measuredMm('{"data":{"dimensions":[0.081,0.04,0.02]}}'), { width: 81, depth: 40, height: 20 });
  assert.equal(measuredMm('не JSON'), null);
  assert.equal(measuredMm('{"dimensions":[0.08,0.04]}'), null);
  assert.equal(measuredMm('{"ok":true}'), null);
});

test('verdict input binds criterion and last measurement, absent observation stays null', () => {
  const criterion = 'Проверка: объект 80x40x20 мм';
  const proof = [{ kind: 'blender', tool: 'editor_call', confirmed: true, measured: { width: 81, depth: 40, height: 20 } }];
  const input = measurementVerdictInput(criterion, proof);
  assert.deepEqual(input.task, { criteria: { width: 80, depth: 40, height: 20 } });
  assert.deepEqual(input.observation, { ok: true, measured: { width: 81, depth: 40, height: 20 } });
  assert.equal(measurementVerdictInput(criterion, []).observation, null);
  assert.equal(measurementVerdictInput(criterion, undefined).observation, null);
  assert.equal(measurementVerdictInput('Проверка: страница создана', proof), null);
});

test('mismatch blocks done and names the diverged key, no observation is not done', () => {
  const criterion = 'Проверка: объект 80x40x20 мм';
  const input = measurementVerdictInput(criterion, [
    { kind: 'blender', measured: { width: 81, depth: 40, height: 20 } },
  ]);
  // Форма вердикта ядра (task_runner::verdict): измерение 81 против критерия 80.
  const verdict = { done: false, observed: true, reason: 'измерение расходится с критерием',
    mismatch: [{ key: 'width', expected: 80, actual: 81 }] };
  const reason = verdictBlockReason(verdict);
  assert.match(reason, /Заблокировано/);
  assert.match(reason, /width/);
  assert.match(reason, /80/);
  assert.match(reason, /81/);
  assert.equal(input.observation.measured.width, 81);
  assert.equal(verdictBlockReason({ done: true, observed: true, mismatch: [] }), '');
  assert.match(verdictBlockReason({ done: false, observed: false, reason: 'наблюдение отсутствует или неуспешно' }), /наблюдение отсутствует/);
  assert.match(verdictBlockReason(null), /вердикт ядра недоступен/);
});
