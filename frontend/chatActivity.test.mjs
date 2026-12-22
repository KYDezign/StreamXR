import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { chatBlocks, revealMessage } from './src/chatActivity.js';

test('command groups preserve transcript anchors, old chats and turn boundaries', () => {
  const user = { role: 'user' };
  const old = { role: 'tool', content: 'legacy' };
  const first = { ...old, turnId: 't1' };
  const failed = { ...first, failed: true };
  const second = { ...old, turnId: 't2' };
  const rows = [user, old, old, first, failed, second, user, second];
  const blocks = chatBlocks(rows);
  assert.deepEqual(blocks.map(b => b.index), [0, 1, 3, 5, 6, 7]);
  assert.deepEqual(blocks[2].commands, [first, failed]);
  assert.equal(blocks[4].message, user);
});

test('search opens a folded command before scrolling', () => {
  const group = { open: false };
  revealMessage({ closest: () => group, scrollIntoView: () => assert.equal(group.open, true) });
  revealMessage(null);
});

test('every core view belongs to one navigable area', () => {
  const topology = JSON.parse(readFileSync(new URL('../core/ui_topology.json', import.meta.url)));
  const ids = topology.coreAreas.flatMap(area => area.views);
  assert.deepEqual([...ids].sort(), topology.coreTabs.map(tab => tab.id).sort());
  assert.equal(new Set(ids).size, ids.length);
});

test('fold route and experience by turn while retaining errors, user text and MCP answers',()=>{
  const ask={role:'user',time:5,content:'СТРИМ: опыт найден локально (test)'};
  const route={role:'system',turnId:'a',content:'СТРИМ: задача «тест» · агенты: stream'};
  const experience={...route,content:ask.content};
  const problem={...route,content:'Ошибка соединения'};
  const answer={role:'assistant',turnId:'a',time:25,phases:['Думаю']};
  const external={role:'assistant',mcpSource:'b',meta:'Qwen'};
  const blocks=chatBlocks([ask,route,experience,problem,answer,external]);
  assert.deepEqual(blocks.map(b=>b.index),[0,1,3,4,5]);
  assert.deepEqual(blocks[1].notes.map(n=>n.index),[1,2]);
  assert.equal(blocks[1].question,ask);
  assert.equal(blocks[1].answer,answer);
  assert.equal(blocks[2].message,problem);
  assert.equal(blocks[4].message,external);
});
