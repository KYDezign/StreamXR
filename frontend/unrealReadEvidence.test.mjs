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

import { wantsUnrealSession, sessionReport } from './src/unrealReadEvidence.js';

test('chat routes scene status to UE and keeps edits and other tools out', () => {
  for (const prompt of ['Проверь в Unreal Engine открытую карту L_CDS_Main проекта DemoScene через плагин СТРИМ. Вызови editors.editor_call с editor=unreal, tool=ue_session, arguments={}. Сообщи фактический уровень и число объектов. Ничего не изменяй. Если сессий несколько, сообщи об этом.','Unreal Engine. Выполни одно чтение через editors.editor_call {"editor":"unreal","tool":"ue_session","arguments":{}}. Покажи название уровня и число объектов. Только чтение.','Какая карта открыта в Unreal и сколько объектов в сцене?', 'ue_session']) {
    assert.equal(wantsUnrealSession(prompt), true, prompt);
  }
  for (const prompt of ['Создай в UE объект и вызови ue_session', 'Не вызывай ue_session', 'Сравни Unreal и Figma', 'Прочитай ue_tree и ue_session', 'Объясни ue_session']) {
    assert.equal(wantsUnrealSession(prompt), false, prompt);
  }
});

test('chat reports a verified read in this project only', () => {
  assert.match(sessionReport({...data,actors:0}, 'D:/Examples/'), /Объектов в сцене — 0/);
  assert.match(sessionReport(data,'d:/examples'), /Game\/Maps\/Demo/);
  for (const change of [{write:true},{actors:-1},{actors:null},{tool:'ue_tree'},{level:null},{project:'D:/Examples/Saved/Example.uproject'}])
    assert.throws(() => sessionReport({...data,...change},'D:/Examples'));
});
