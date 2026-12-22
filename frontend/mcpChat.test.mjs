import test from 'node:test';
import assert from 'node:assert/strict';
import {chatExchange,recommendedModels,transferPrompt} from './src/mcpChat.js';
const args={id:crypto.randomUUID(),client:'Qwen',model:'Qwen3.8-Max'};
const message={id:args.id,role:'user',content:'Тестовый вопрос',mcpChat:{client:args.client,model:args.model,status:'pending',expires:100}};
const rows=[{role:'user',content:'other'},message,{role:'user',content:'later'}];
const mask=(_,s)=>s.replace('sensitive','***');
test('MCP command carries only the route and the question id',()=>{
  assert.equal(recommendedModels('Qwen')[0],args.model);
  const text=transferPrompt(message);
  assert.ok(text.includes(args.id) && !text.includes(message.content));
  assert.deepEqual(chatExchange(rows,args,10,mask).data,{id:args.id,question:message.content,model:args.model});
});
test('MCP chat isolates clients, models and sessions and enforces deadline',()=>{
  for(const patch of [{client:'Codex'},{model:'Qwen4-Max'},{id:'wrong'},{reply:' '}])
    assert.throws(()=>chatExchange(rows,{...args,...patch},10,mask));
  assert.throws(()=>chatExchange([],args,10,mask));
  assert.throws(()=>chatExchange(rows,args,100,mask));
  assert.throws(()=>chatExchange([{...message,mcpChat:{...message.mcpChat,status:'cancelled'}}],args,10,mask));
});
test('one reply is inserted by source id even with intervening messages',()=>{
  const reply={...args,reply:'sensitive'};
  const out=chatExchange(rows,reply,10,mask);
  assert.equal(out.rows[2].content,'***');
  assert.equal(out.rows[2].mcpSource,message.id);
  assert.equal(out.rows[3],rows[2]);
  assert.throws(()=>chatExchange(out.rows,reply,11,mask));
  assert.equal(message.mcpChat.status,'pending');
});

test('editor handoff binds project, model and source folder only for a deliberate editor request',()=>{
  const project={id:42,path:'D:/Practice'};
  const text=transferPrompt(message,project);
  for(const value of ['sx_editor','sx_result','blender_save_copy','"projectId":"42"',args.model,project.path])
    assert.ok(text.includes(value));
  assert.ok(!text.includes(message.content));
  assert.ok(!transferPrompt(message).includes('sx_editor'));
});
