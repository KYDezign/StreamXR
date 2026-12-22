import test from 'node:test';
import assert from 'node:assert/strict';
import {reviewQuery,inspectReview} from './src/royQuickCheck.js';
test('Local Telegram reads only',()=>{
  for(const s of ['Проверь, он дал ответ','Проверь, он ответил','Проверь телеграмм он ответил','Проверь телеграмм','Рой, что ответил Нолик?','Посмотри в тг'])assert.ok(reviewQuery(s),s);
  for(const s of ['Напиши Нолику','Проверь тесты и ответь','Проверь телеграмм и запусти шаг','Проверь код','Прими ответ Нолика'])assert.ok(!reviewQuery(s));
});
test('one local read, no inference, no copied Telegram text, reject stale session',async()=>{
  let count=0;
  const scope={project:'p',session:'p:dev'};
  const call=async q=>{count++;assert.equal(q.action,'project_stream');assert.equal(q.inspect,true);return {...scope,polled:100,goal:11,latest:{mid:203,id:'11-in203',text:'private'}};};
  const r=await inspectReview(call,scope,()=>true,()=>102000);
  assert.equal(count,1);assert.match(r.content,/№203/);assert.ok(!JSON.stringify(r).includes('private'));
  assert.match((await inspectReview(call,scope,()=>true,()=>150000)).content,/не подтверждена/);
  await assert.rejects(inspectReview(call,scope,()=>false));
});
import {addressedToPeer,questionForPeer,resumeIntent} from './src/royQuickCheck.js';
test('Owner continuation and private suffix',()=>{
  const text='спроси у нолика что дальше тебе делать и продолжай';
  assert.ok(addressedToPeer(text) && resumeIntent(text));
  assert.equal(questionForPeer(text),'что дальше тебе делать');
  assert.equal(questionForPeer('Нолик, проверь замечания'),'проверь замечания');
  assert.ok(resumeIntent('Продолжай работу'));
  for(const s of ['Что ответил Нолик?', 'Не спрашивай у Нолика', 'он сказал спроси у нолика что дальше', 'Не продолжай'])assert.ok(!addressedToPeer(s)&&!resumeIntent(s));
});
test('explicit report is separate from questions and conversation',()=>{
  const text='Напиши нолику результат и прими следующую задачу';
  assert.ok(addressedToPeer(text) && resumeIntent(text));
  assert.ok(!questionForPeer(text).includes('прими'));
  for(const s of ['Не пиши Нолику результат','Напиши нолику результат и всю историю','Что ответил Нолик?']) assert.ok(!addressedToPeer(s));
});
