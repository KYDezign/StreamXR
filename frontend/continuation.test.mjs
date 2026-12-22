import test from 'node:test';
import assert from 'node:assert/strict';
import {continuation} from './src/continuation.js';

const task=(id,patch={})=>({id,status:'doing',title:'Считать версию из tauri.conf.json',pri:'P0',...patch});
test('group equivalent build reads from all pages and exclude blocked or gated work',()=>{
 const db={tasks:[...Array.from({length:120},(_,i)=>task('old'+i,{status:'done'})),
   task('blocked',{status:'blocked'}),task('B1'),task('B2',{deps:['blocked']}),
   task('B3',{title:'Прочитать tauri.conf.json и зафиксировать версию'}),
   task('B4',{title:'Обновить версию в tauri.conf.json'}),task('B5')],
   approvedWork:[{ordered:true,tasks:[{id:'B5'}]}],execution:{current:''}};
 const result=continuation(db);
 assert.equal(result.action,'read_build');
 assert.deepEqual(result.tasks.map(t=>t.id),['B1','B3']);
 db.execution.current='B2';
 assert.deepEqual(continuation(db),{blocked:'B2'});
 db.execution.current='B4';
 assert.deepEqual(continuation(db).tasks.map(t=>t.id),['B4']);
 assert.equal(continuation(db).action,undefined);
});
test('completed and missing prerequisites cannot trigger another run',()=>{
 assert.deepEqual(continuation({tasks:[task('B1',{status:'done'}),task('B2',{deps:['missing']})]}),{empty:true});
});
test('fallback uses priority and bounds context, leaving the source untouched',()=>{
 const tasks=['D','A','B','C'].map((id,i)=>task(id,{title:'Сверить данные',pri:i?'P0':'P1'}));
 assert.deepEqual(continuation({tasks}).tasks.map(t=>t.id),['A','B','C']);
 assert.equal(tasks[0].id,'D');
});
import {runQueue,wantsRun,sessionEvidence} from './src/continuation.js';
test('continuous request advances against fresh state through dependencies',async()=>{
 const db={tasks:[task('A',{title:'Один'}),task('B',{title:'Два',deps:['A']}),task('C',{title:'Три',deps:['B']})]};
 const seen=[];
 const report=await runQueue({snapshot:async()=>structuredClone(db),active:()=>true,continuous:wantsRun('делай все задачи по порядку, продолжай!'),
   onStage:ids=>seen.push(...ids),execute:async q=>{
     const id=q.tasks[0].id;
     db.tasks.find(t=>t.id===id).status='done';return id;
   }});
 assert.deepEqual(seen,['A','B','C']);
 assert.match(report,/больше нет/);
});
test('no repeat or automatic acceptance on a claim, no work after cancellation',async()=>{
 const db={tasks:[task('A'),task('B')]};
 let calls=0;
 const args={snapshot:async()=>db,active:()=>true,continuous:true,onStage:()=>{},execute:async()=>{calls++;return 'Готово'}};
 assert.match(await runQueue(args),/Ждут проверки/);
 assert.equal(await runQueue({...args,active:()=>false}),'');
 assert.equal(calls,1);
 assert.equal(db.tasks[0].status,'doing');
 assert.equal(wantsRun('Продолжи задачи по бэклогу'),false);
});
test('only witnessed checkpoint criteria accept the extracted next steps',()=>{
 const item=task('B252',{title:'Прочитать SESSION.md',note:'files.fs_read дословно'});
 const content='## Текущая задача\nПроверить\n## Следующие шаги\nB419 продолжить';
 const db={tasks:[item,task('B419')]};
 assert.equal(sessionEvidence(item,content,'B252 B419',db),'B419 продолжить');
 assert.equal(sessionEvidence(item,content,'Готово',db),'');
 assert.equal(sessionEvidence({...item,id:'B99'},content,'B99 B419',db),'');
});
test('unconfirmed item defers only dependents, progresses without user message',async()=>{
 const db={tasks:[task('A',{title:'Missing'}),task('B',{title:'Depends',deps:['A']}),task('C',{title:'Independent'}),task('D',{title:'Other'})]};
 const calls=[],records=[];
 await runQueue({snapshot:async()=>structuredClone(db),active:()=>true,continuous:true,
   onStage:ids=>calls.push(...ids),onResult:s=>records.push(s),
   execute:async q=>{
     const id=q.tasks[0].id;
     if(id==='C')throw Error('Qwen Code исчерпал лимит шагов');
     if(id==='D')db.tasks[3].status='done';
     return id;
   }});
 assert.deepEqual(calls,['A','C','D']);
 assert.deepEqual(records.map(s=>s.states[0]),['doing','unconfirmed','done']);
});
test('explicit plan keeps strict order and the pass cannot grow with newly added tasks',async()=>{
 const db={tasks:[task('A'),task('B')],execution:{current:'A'}};
 const seen=[];
 const input={snapshot:async()=>structuredClone(db),active:()=>true,continuous:true,
   onStage:ids=>seen.push(...ids),execute:async()=>{db.tasks.push(task('new'));return 'Нет подтверждения'}};
 await runQueue(input);
 assert.deepEqual(seen,['A']);
});
test('a pass ignores tasks created by the executor itself',async()=>{
 const db={tasks:[task('A',{title:'first'})]};
 const seen=[];
 await runQueue({snapshot:async()=>structuredClone(db),active:()=>true,continuous:true,
   onStage:ids=>seen.push(...ids),execute:async()=>{db.tasks.push(task('new'));return 'no change'}});
 assert.deepEqual(seen,['A']);
});

import {backgroundRequest} from './src/continuation.js';

test('background scope requires an instruction and retains explicit card IDs', () => {
  assert.deepEqual(backgroundRequest('Выполняй задачи в фоне B433, B387, B433'), ['B433','B387']);
  assert.equal(backgroundRequest('Как выполняются задачи в фоне?'), null);
  assert.equal(backgroundRequest('Продолжи B433'), null);
});

test('offline document defers a card until reconnect, without replaying other work', async () => {
  const tasks = [task('B433',{title:'Figma',pri:'P0',status:'todo'}), task('B387',{title:'Read status',pri:'P1'}),
    task('B999',{title:'Outside scope'}),task('B434',{deps:['B433']})];
  const calls = [], records = [];
  let online = false;
  await runQueue({
    snapshot:async () => ({tasks}), continuous:true, active:() => true, onStage:() => {},
    background:{ids:['B433','B387','B434'], connected:async file => {
      assert.equal(file,'Stream DS');
      return online;
    }, wait:async () => { assert.deepEqual(calls,['B387']); online = true; }},
    execute:async queue => { calls.push(queue.tasks[0].id); return 'review'; },
    onResult:step => records.push(step.states[0])
  });
  assert.deepEqual(calls,['B387','B433']);
  assert.deepEqual(records,['waiting_editor','doing','todo']);
});

test('cancellation while waiting respects mandatory plan and stops all dispatch', async () => {
  const db = {tasks:[task('B433'),task('B387')],execution:{current:'B433'}};
  let active = true;
  const report = await runQueue({snapshot:async () => db, continuous:true, active:() => active,
    background:{ids:[],connected:async () => false,wait:async () => {active=false;}},
    execute:assert.fail, onStage:assert.fail});
  assert.equal(report,'');
});
