import test from 'node:test';
import assert from 'node:assert/strict';
import { knowledgeTopics, knowledgeGuide, knowledgeAnswer } from './src/royKnowledge.js';
import { standards, abilities, workflow } from './src/arsenalCatalog.js';
import topology from '../core/ui_topology.json' with { type: 'json' };

const topics = ['standards','architecture','agents','skills','ontology','editors','workflow','models','permissions'];
const destinations = [
  ...topology.routes,
  ...topology.coreTabs.map(tab => ({ ...tab, id: 'core-' + tab.id })),
];

test('the guide covers the classifier vocabulary and separates help from action', () => {
  const guide = knowledgeGuide();
  assert.ok(guide.length <= 1100);
  assert.deepEqual(knowledgeTopics().sort(), [...topics].sort());
  for (const id of topics) {
    assert.ok(guide.includes(id));
    const text = knowledgeAnswer(id, { destinations });
    assert.ok(text.includes(' → '));
    assert.doesNotMatch(text, /undefined|null|в меню окна не подтверждён/u);
  }
  assert.ok(guide.includes('knowledge пустым'));
  assert.equal(knowledgeAnswer('constructor'), '');
  assert.equal(knowledgeAnswer('unknown'), '');
});

test('the standards answer follows the published cards and distinguishes checks from guidance', () => {
  const text = knowledgeAnswer('standards');
  assert.equal(standards.length, 12);
  for (const item of standards) assert.ok(text.includes(item.name), item.id);
  for (const part of ['ISA-95', 'RAMI 4.0', 'L0', 'L4', 'учебном паспорте', 'порог устаревания',
    'A5', 'data-model', 'Tauri v2', 'сертификац', 'Арсенал → Архитектура → Стандарты и применимость']) {
    assert.ok(text.includes(part), part);
  }
});

test('competencies and the route come from the same directory as the interface', () => {
  const answer = knowledgeAnswer('skills');
  for (const id of ['A5','B2','D1','E4']) {
    const item = abilities.find(a => a.id === id);
    assert.ok(answer.includes(item.title));
    assert.ok(answer.includes(item.nativeSkill));
  }
  const route = knowledgeAnswer('workflow');
  for (const stage of workflow) assert.ok(route.includes(stage.title));
  assert.ok(knowledgeAnswer('editors').includes('Подключения → Плагины'));
  assert.ok(knowledgeAnswer('ontology').includes('Ядро → Онтология ядра'));
  assert.ok(knowledgeAnswer('permissions').includes('Исполнители → Инструменты'));
});

test('absence of current data is distinct from an empty registry or a disabled profile', () => {
  assert.match(knowledgeAnswer('agents'), /не получены/u);
  assert.match(knowledgeAnswer('skills', { skills: [] }), /реестре — 0/u);
  const agents = [{id:'one', enabled:true},{id:'two',enabled:false},{id:'three'}];
  assert.match(knowledgeAnswer('agents',{agents}), /реестре — 3\. Включено 1, выключено 1/u);
  assert.match(knowledgeAnswer('architecture',{version:'1.2.3'}), /Версия приложения 1\.2\.3/u);
  assert.match(knowledgeAnswer('models',{model:'llama3.1:8b'}), /диалога — llama3\.1:8b/u);
  assert.match(knowledgeAnswer('editors',{destinations:[]}), /в меню окна не подтверждён/u);
});

test('no account data, untrusted model labels, project names or instructions are copied into answers', () => {
  const privateRow = {id:'PRIVATE_ID', name:'PRIVATE_NAME', enabled:true, path:'PRIVATE_PATH',
    instruction:'PRIVATE_INSTRUCTION', source:'PRIVATE_SOURCE', body:'PRIVATE_BODY'};
  const data = {project:privateRow, agents:[privateRow], skills:[privateRow], model:'sk-PRIVATE_TOKEN',
    version:'1.2.3 PRIVATE', destinations:destinations.map(d => ({ id:d.id, label:'PRIVATE_LABEL' }))};
  const before = structuredClone(data);
  for (const topic of topics) assert.doesNotMatch(knowledgeAnswer(topic,data), /PRIVATE/u);
  assert.deepEqual(data, before);
});
