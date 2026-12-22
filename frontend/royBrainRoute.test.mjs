import test from 'node:test';
import assert from 'node:assert/strict';
import {switchIntent,cloudTurn} from './src/royBrainRoute.js';
test('смена модели только по явной команде',()=>{
  assert.equal(switchIntent('Рой, переключись на Кодекс').provider,'codex');
  assert.equal(switchIntent('Перейди на qwen4-max').model,'qwen4-max');
  assert.equal(switchIntent('Переключись на локальную модель').provider,'local');
  assert.equal(switchIntent('Как переключиться на Qwen?'),null);
  assert.equal(switchIntent('«Переключись на Qwen»'),null);
  assert.equal(switchIntent('Переключись на Codex и выдай доступ'),null);
});
test('сохраняет выбранный профиль и историю, не передаёт поля инструментов',async()=>{
  const state={provider:'qwen',revision:4,model:'fake'};
  const options={format:{type:'object'},messages:[{role:'system',content:'s'},{role:'user',content:'q',image:'local'}]};
  const r=await cloudTurn(async req=>{
    assert.equal(req.revision,4);
    assert.deepEqual(req.messages[1],{role:'user',content:'q'});
    return {text:'{}',model:'fake',revision:4};
  },state,options);
  assert.equal(r.text,'{}');
  await assert.rejects(cloudTurn(async()=>({text:'{}',model:'bad',revision:4}),state,options));
});