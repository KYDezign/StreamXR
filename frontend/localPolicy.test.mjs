import { test } from 'node:test';
import assert from 'node:assert/strict';
import { chooseWorker, chatInventory, localConnector, privateTurn, explicitLocal, projectEvents, historyFor } from './src/localPolicy.js';
const list = ['bge-m3:latest','qwen3-vl:8b','qwen2.5-coder:14b','qwen3.5:9b','model:cloud','model:120b-cloud'];
const route = params => chooseWorker({list, routes:{vision:'qwen3-vl:8b'}, auto:true, current:'qwen3.5:9b', ...params});
test('Exclude embeddings, remote aliases and duplicate tags from dialogue', () => {
  assert.deepEqual(chatInventory([...list, list[1], {name:'alias',remote_host:'remote'}]),['qwen3.5:9b','qwen2.5-coder:14b','qwen3-vl:8b']);
});
test('Keep one specialist and installed model per task', () => {
  assert.equal(route({text:'Проверь журнал'}).worker,'verifier');
  assert.equal(route({text:'Исправь код проверок'}).model,'qwen2.5-coder:14b');
  assert.equal(route({text:'Составь план'}).worker,'coordinator');
  assert.equal(route({text:'скрипт',images:true}).model,'qwen3-vl:8b');
  assert.equal(route({text:'Проверь',images:true}).worker,'observer');
});
test('Explicit model selection is not silently replaced', () => {
  assert.equal(route({text:'напиши код',auto:false}).model,'qwen3.5:9b');
  assert.throws(()=>route({current:'absent',auto:false}), /недоступна/);
  assert.throws(()=>route({list:[],text:'привет'}), /недоступна/);
  assert.throws(()=>route({images:true,list:['text-only:latest']}), /изображений/);
  assert.throws(()=>route({list:['x:cloud','bge-m3:latest']}), /недоступна/);
});
test('Private requests and tools', () => {
  assert.equal(privateTurn('ollama',false,'только локально'),true);
  assert.equal(explicitLocal('Сделай без облака'),true);
  assert.equal(privateTurn('local',true,''),true);
  assert.equal(privateTurn('ollama',false,'найди в сети'),false);
  assert.equal(localConnector('web'),false);
  assert.equal(localConnector('unknown-bridge'),false);
  assert.equal(localConnector('files'),true);
});
test('Chat history never crosses into a different cloud provider or an unrestricted follow-up', () => {
  const rows = [{engine:'ollama',privateTurn:true},{engine:'qwen'},{engine:'gigachat'},{engine:'ollama',privateTurn:false},{role:'legacy'},{mcpSource:'external'}];
  assert.deepEqual(historyFor(rows,'qwen',false),[rows[1]]);
  assert.deepEqual(historyFor(rows,'ollama',true),[rows[0],rows[3],rows[4]]);
  assert.ok(!historyFor(rows,'local',false).includes(rows[0]));
});
test('Experience is explicitly local and belongs to the same project, or same free-chat session',()=>{
  const req={type:'request',localExecution:true,projectId:'1',projectPath:'D:/A',taskId:1};
  const rows=[req,{taskId:1,type:'result'},{...req,projectPath:'D:/B',taskId:2},
    {...req,taskId:3,localExecution:false},{...req,taskId:4,projectId:'',projectPath:'',origin:{session:'x'}}];
  assert.deepEqual(projectEvents(rows,'1','D:/A','x'),rows.slice(0,2));
  assert.deepEqual(projectEvents(rows,'','','x'),[rows[4]]);
  assert.deepEqual(projectEvents(rows,'','','z'),[]);
});
