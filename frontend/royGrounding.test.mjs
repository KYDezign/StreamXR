import test from 'node:test';
import assert from 'node:assert/strict';
import { groundedReply, reviewLocal } from './src/royGrounding.js';
import { executionPlan } from './src/royExecution.js';
import team from '../ontology/roy_team.json' with { type: 'json' };

test('Self-knowledge precedes any action and handles an empty answer',async()=>{
  for (const kind of [{knowledge:'standards',intent:'work'}, {reply:'',intent:'chat'},null]) {
    const text=await groundedReply(kind,'Какие стандарты зашиты в ядре?',{},async request=>{
      assert.deepEqual(request.format.required,['knowledge','reply']);
      return {text:JSON.stringify({knowledge:'standards',reply:''})};
    });
    assert.match(text,/ISA-95/);
    assert.match(text,/RAMI/);
  }
  assert.equal(await groundedReply({intent:'move'},'в проект',{},null),null);
  assert.ok(await groundedReply(null,'',{},async()=>({text:''})));
});

test('Local review checks quotes against same-turn tool output',async()=>{
  const roster=Object.keys(team.roles).map(k=>({id:k==='roy'?'roy':'roy-'+k,enabled:true}));
  const plan=executionPlan('backlog',roster,[]);
  const fact='Открытых поручений за сутки — 16';
  const review=(facts,quote)=>reviewLocal(plan,'Сколько открытых поручений?','16',facts,()=>[roster,[]],
    async()=>({text:JSON.stringify({verdict:'confirmed',quote})}));
  assert.equal((await review([],fact)).royVerdict,'insufficient');
  const label='backlog.list_tasks B7 — готово';
  assert.equal((await review([label],label)).royVerdict,'insufficient');
  assert.equal((await review([fact],'Неподтверждённое число')).royVerdict,'insufficient');
  assert.equal((await review([fact],fact)).royVerdict,'confirmed');
  roster.find(r=>r.id===plan.reviewer).enabled=false;
  await assert.rejects(review([fact],fact));
});
