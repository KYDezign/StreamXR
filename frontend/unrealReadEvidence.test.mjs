import test from 'node:test';
import assert from 'node:assert/strict';
import { unrealReadEvidence, unrealStepTool } from './src/unrealReadEvidence.js';

const project = 'D:/Examples/Example.uproject';
const data = { project, level: '/Game/Maps/Demo', actors: 4, engine: '5.8', tool: 'ue_session', write: false };
const first = { id: 'A', title: 'Подключиться через editors.editor_connect', note: project, deps: [], waiting: [], status: 'doing' };
const second = { id: 'B', title: 'Прочитать ue_session', note: 'Источник: editors.editor_call', deps: ['A'], waiting: [], status: 'todo' };
const connect = { step: first, call: { connector: 'editors', tool: 'editor_connect', arguments: { editor: 'unreal', project } },
  result: { editor: 'unreal', connected: true, session: 's', steps: [{step: 'проект редактора', ok: true}], data }, tasks: [], prompt: '' };
const follow = { step: second, call: { connector: 'editors', tool: 'editor_call', arguments: { editor: 'unreal', tool: 'ue_session' } },
  result: data, session: 's', tasks: [{ ...first, status: 'done', verification: { session: 's', project } }], prompt: project };
test('separate receipts satisfy connect and dependent session read, including a legacy approval', () => {
  assert.equal(unrealReadEvidence(connect).operation, 'editor_connect');
  assert.equal(unrealReadEvidence(follow).operation, 'ue_session');
  assert.equal(unrealReadEvidence({ ...connect, step: second }), null);
});
test('changed project, changed session, waiting step, write and missing world give no proof', () => {
  for (const patch of [{ session: 'different' }, { result: { ...data, project: 'D:/Other.uproject' } },
    { result: {...data, level: null} }, { result: {...data, write: true} }, { step: {...second, waiting:['A']} }]) {
    assert.equal(unrealReadEvidence({ ...follow, ...patch }), null);
  }
  assert.equal(unrealReadEvidence({ ...connect, result:{...connect.result, steps:[]} }), null);
  assert.equal(unrealStepTool({title:'Проверить зависимость',note:'Проверка: после editor_connect'}), null);
});
