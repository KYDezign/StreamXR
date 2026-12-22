import test from 'node:test';
import assert from 'node:assert/strict';
import {activity,profile,readProgress,subscribeProgress} from './src/projectActivity.js';
const goal={id:9,state:'active',provider:'qwen', model:'qwen4-max',effort:'xhigh', events:[]};
const response={project:'sample',goals:[goal],now:177};
test('Project identity and actual selected model are authoritative',()=>{
  assert.equal(profile(goal),'MCP · Qwen Code · qwen4-max · xhigh');
  assert.equal(readProgress('sample',response).goals[0].id,9);
  assert.throws(()=>readProgress('other',response));
  assert.throws(()=>readProgress('sample',{...response,goals:undefined}));
});
test('Queued, expired, unconfirmed and paused jobs are not shown running',()=>{
  const ready={...goal,started:30,lease:180};
  assert.deepEqual(activity(ready,107),{running:true,label:'В работе',elapsed:'1 мин 17 с'});
  for(const g of [goal,{...goal,due:170},{...ready,lease:90},{...ready,started:0},
    {...ready,state:'paused'},{...ready,state:'stopping'},{...ready,state:'unconfirmed'}])
    assert.ok(!activity(g,107).running);
});
test('Late replies after switching chats are discarded, concurrent refreshes coalesce',async()=>{
  const page=new EventTarget();
  let resolve,count=0;
  const seen=[];
  const stop=subscribeProgress('sample', query=>{
    assert.deepEqual(query,{action:'progress',project:'sample'});
    count++;
    return new Promise(r=>{resolve=r});
  },s=>seen.push(s),page);
  page.dispatchEvent(new Event('visibilitychange'));
  stop();resolve(response);await Promise.resolve();
  assert.equal(count,1);
  assert.ok(seen.every(s=>!s.goals.length));
});
test('Disconnect and access revocation do not leave a stale active job',async()=>{
  for (const [message,expected] of [['offline','offline'],['У Роя нет доступа к этому проекту.','denied']]){
    const page=new EventTarget(),seen=[];
    let online=true;
    const stop=subscribeProgress('sample',async()=>{if(!online)throw Error(message);return response},s=>seen.push(s),page);
    try {
      await Promise.resolve();
      assert.equal(seen.at(-1).goals[0].id,9);
      online=false;
      page.dispatchEvent(new Event('visibilitychange'));
      await Promise.resolve();
      assert.deepEqual(seen.at(-1),{status:expected,goals:[],project:'sample'});
    } finally {stop()}
  }
});
