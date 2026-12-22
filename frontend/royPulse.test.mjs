import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {registerHooks} from 'node:module';
import {transformSync} from 'rolldown/utils';
import {createElement as h} from 'react';
import {renderToStaticMarkup as render} from 'react-dom/server';

const file=new URL('./src/RoyPulse.jsx',import.meta.url);
const hooks=registerHooks({
  resolve(name,ctx,next) {
    if (name==='./RoyPulse.css') return {url:'data:text/javascript,export default null',shortCircuit:true};
    return next(name,ctx);
  },
  load(url,ctx,next) {
    if (url!==file.href) return next(url,ctx);
    const out=transformSync(file.pathname,readFileSync(file,'utf8'),{jsx:{runtime:'automatic'}});
    assert.deepEqual(out.errors,[]);
    return {format:'module',shortCircuit:true,source:out.code};
  },
});
const {PulsePanel,followPulse,pulseState}=await import(file);
hooks.deregister();

const request={provider:'qwen',model:'qwen4-max',effort:'xhigh',started:90};
const snapshot={now:101,active:[request],last:null,latest:null,lessons:6,unavailable:0,
  goals:{active:3,paused:2,blocked:1,done:7},delivery:{status:'sent',sent_at:97,message_id:64,parent:63}};
const local={active:true,phase:'Проверяю данные',startedAt:40000,steps:[],model:'test-local'};
const draw=opts=>render(h(PulsePanel,{snapshot,local,now:102,...opts}));

test('Service requests, project totals and the local window stay separate',()=>{
  const html=draw();
  for (const text of ['qwen4-max · xhigh','00:00:12','Активных целей <b>3','Уроков <b>6','Сверено',
    'Проверяю данные','test-local','Открыть журнал работы']) assert.ok(html.includes(text),text);
  assert.doesNotMatch(html,/Telegram|сообщение №64/);
  assert.match(draw({personal:true}),/Telegram.*сообщение №64/);
  const idle=draw({snapshot:{...snapshot,active:[],last:{...request,ok:true,ended:99}}});
  assert.match(idle,/Цель в очереди · нет запроса к модели/);
  assert.match(draw({snapshot:{...snapshot,active:[],goals:{...snapshot.goals,active:0}}}),/Нет запросов/);
  assert.doesNotMatch(idle,/data-live="true"/);
  assert.match(idle,/Последний запрос/);
});

test('Tool heartbeat expires and peer wait never implies inference',()=>{
  const work={id:11,label:'E · Тесты интерфейса',stamp:98,state:'running',started:93,until:105};
  const frame=(row,now=102)=>draw({snapshot:{...snapshot,active:[],work:row},local:{active:false},now});
  assert.match(frame(work),/data-live="true".*Тесты интерфейса.*00:00:09/);
  assert.doesNotMatch(frame(work,106),/data-live="true"/);
  const review=frame({...work,state:'waiting',label:'Жду проверки Нолика · A'});
  assert.match(review,/Жду проверки Нолика/);
  assert.doesNotMatch(review,/data-live="true"/);
});

test('Expired and missing snapshots cannot imply live service activity or zero lessons',()=>{
  for (const opts of [{now:116},{snapshot:null},{snapshot:{...snapshot,lessons:-1}}]) {
    const html=draw({...opts,personal:true});
    assert.doesNotMatch(html,/data-live="true"|Telegram|qwen4-max/);
    assert.match(html,/Уроков <b>—/);
    assert.match(html,/Проверяю данные/);
  }
  assert.match(draw({snapshot:{...snapshot,unavailable:2}}),/Неполная сводка/);
  assert.ok(pulseState({...snapshot,active:[{...request,started:222}]},101).notice);
});

test('Hidden screens suspend requests, late responses after unmount are ignored',async()=>{
  const page=new EventTarget(),calls=[],seen=[];
  page.hidden=true;
  let resolve;
  const close=followPulse(q=>{calls.push(q);return new Promise(r=>{resolve=r;});},s=>seen.push(s),page);
  assert.equal(calls.length,0);
  page.hidden=false;
  page.dispatchEvent(new Event('visibilitychange'));
  page.dispatchEvent(new Event('visibilitychange'));
  assert.deepEqual(calls,[{action:'pulse'}]);
  close();
  resolve(snapshot);
  await Promise.resolve();
  assert.ok(seen.every(s=>!s));
});
