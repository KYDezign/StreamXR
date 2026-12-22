import test from 'node:test';
import assert from 'node:assert/strict';
import { royReceipt, historyForRoyBrain, royRouteLabel } from './src/royBrainRoute.js';
import { royProjectRoute } from './src/royProjectTurn.js';
import { knowledgeAnswer } from './src/royKnowledge.js';
import { roySessionData } from './src/roySessionData.js';
import { conversation, ROY_SCOPE } from './src/royChat.js';
import { requestBinding, royView } from './src/royBinding.js';

const state={provider:'qwen', model:'qwen4-max',effort:'xhigh',revision:4};
const task='Проверь список задач макета';
const plan={executor:'roy-backlog',skill:'stream-queue',evidence:'Данные проверены по источнику'};
const response=(value, revision=state.revision)=>({text:JSON.stringify(value),model:state.model,revision});
const callList=[{properties:{connector:{const:'backlog'},tool:{const:'get_task'},arguments:{
  type:'object',properties:{id:{type:'string',description:'PRIVATE'}},required:['id'],additionalProperties:false,
}}}];
const options={format:{type:'object',properties:{calls:{type:'array',items:{anyOf:callList},maxItems:2},
  response:{type:'string'}}},messages:[{role:'system',content:'PRIVATE local file'}]};

test('Один маршрут в справке, журнале и ответе, прежние ответы не переименовываются',()=>{
  const info=knowledgeAnswer('models',{model:state.model,brainState:state});
  assert.match(info,/MCP · Qwen Code · qwen4-max · xhigh/u);
  assert.doesNotMatch(info,/Ollama/u);
  const rows=[{role:'assistant',content:'Ответ',time:100,responseMs:515,...royReceipt(state.model,state)},
    {role:'assistant',content:'Следующий',time:1200,responseMs:18,...royReceipt('qwen2.5-coder:14b',null)}];
  const session=roySessionData({[ROY_SCOPE]:rows},ROY_SCOPE,ROY_SCOPE,null);
  assert.equal(session.events[1].route,'MCP · Qwen Code · qwen4-max · xhigh');
  assert.equal(session.events[0].route,'Ollama · qwen2.5-coder:14b');
  assert.equal(session.events[1].duration,'515 мс');
  assert.equal(session.events[1].time,100);
  for (const extra of [{workerModel:'sk-PRIVATE_TOKEN'},{workerProvider:'PRIVATE'},{workerEffort:'PRIVATE'}])
    assert.ok(!royRouteLabel({...rows[0],...extra}).includes('PRIVATE'));
});

test('Уточнения сохраняют ответ MCP, а локальное поручение и его ответ не уходят в облако',()=>{
  const view=royView(ROY_SCOPE,null,[],'v');
  const now=Date.now()-400;
  const pair=(id,time,text,answer,receipt={})=>{
    const root={engine:'ollama',privateTurn:true,...requestBinding(view,id,text,[],time)};
    return [{...root,id,time,role:'user',content:text},
      {...root,id:'a'+id,time:time+10,role:'assistant',content:answer,...receipt}];
  };
  const rows=[...pair('p',now,'Без облака. PRIVATE','PRIVATE reply'),
    ...pair('c',now+50,'Объясни термин','Технический ответ',royReceipt(state.model,state))];
  const history=historyForRoyBrain(rows,state);
  assert.equal(history.length,2);
  assert.equal(historyForRoyBrain(rows,null).length,4);
  const prompt=conversation(history,'Расскажи подробнее',null,'',[],view);
  assert.equal(prompt.at(-2).content,'Технический ответ');
  assert.doesNotMatch(JSON.stringify(prompt),/PRIVATE/u);
  assert.deepEqual(historyForRoyBrain([{royContext:true,royLocalOnly:true,content:'PRIVATE'}],state),[]);
});

test('Проект получает выбранную модель и схему. Закрытые фрагменты не передаются',async()=>{
  const sent=[];
  const invoke=async req=>{
    if(req.action==='status')return {state};
    sent.push(req);
    return response({response:'',calls:[{operation:'backlog.get_task',arguments:'{"id":"B7"}'}]});
  };
  const route=await royProjectRoute(invoke,state,task,plan,()=>true);
  assert.equal(route.model,state.model);
  route.note('backlog','get_task','observed');
  const result=await route.infer(options);
  assert.deepEqual(JSON.parse(result.text).calls,[{connector:'backlog',tool:'get_task',arguments:{id:'B7'}}]);
  assert.equal(sent[0].revision,state.revision);
  assert.match(sent[0].messages[1].content,/observed/u);
  assert.doesNotMatch(JSON.stringify(sent),/PRIVATE|anyOf/u);
});

test('Устаревший профиль, закрытые данные и недопустимые инструменты не приводят к запасной модели',async()=>{
  let calls=0;
  let result;
  const invoke=async req=>{if(req.action==='status')return {state};calls++;return result;};
  await assert.rejects(royProjectRoute(invoke,{...state,revision:8},task,plan,()=>true));
  for (const blocked of ['Только локально запусти проект','Файл D:\\work\\PRIVATE.txt','password=PRIVATE'])
    await assert.rejects(royProjectRoute(invoke,state,blocked,plan,()=>true));
  let current=true;
  const route=await royProjectRoute(invoke,state,task,plan,()=>current);
  await assert.rejects(route.infer({...options,images:['PRIVATE']}));
  assert.equal(calls,0);
  for (const op of [{operation:'backlog.delete',arguments:'{}'},
                    {operation:'backlog.get_task',arguments:'{"id":42}'}]) {
    result=response({response:'',calls:[op]});
    await assert.rejects(route.infer(options));
  }
  result=response({response:'',calls:[]},9);
  await assert.rejects(route.infer(options));
  current=false;
  await assert.rejects(route.infer(options));
  assert.equal(calls,3);
});

test('Один профиль на подбор, план, исполнение и оценку рисков. Статус команды не подменяет приёмку',async()=>{
  const stages=[];
  const call=async req=>{
    if(req.action==='status')return {state};
    assert.equal(req.revision,4);
    assert.equal(req.action,'infer');
    assert.doesNotMatch(JSON.stringify(req),/PRIVATE/u);
    const data=JSON.parse(req.messages[1].content);
    const shape=req.format.properties;
    if (shape.summary) {
      stages.push('roles');
      return response({summary:'Проверить задачу',agents:['roy-backlog'],skills:[],tools:[],editor:'none',requiresEditorRead:false});
    }
    if (shape.steps) {
      stages.push('plan');
      assert.equal(shape.steps.items.properties.pri.type,'string');
      return response({goal:'Подтверждённое состояние',steps:[{pri:'P1'}]});
    }
    if (shape.calls) {
      stages.push('execute');
      return response({response:'',calls:[{operation:'backlog.get_task',arguments:'{"id":"B7"}'}]});
    }
    assert.deepEqual(data.actions,[{connector:'backlog',tool:'get_task',status:'observed'}]);
    stages.push('check');
    return response({index:0,check:'Сверить состояние с карточкой задачи.'});
  };
  const route=await royProjectRoute(call,state,task,plan,()=>true);
  await route.infer({royCatalog:{agents:['roy-backlog'],path:'PRIVATE'},messages:options.messages});
  await route.infer({format:{type:'object',properties:{goal:{type:'string'},
    steps:{type:'array',items:{type:'object',properties:{pri:{enum:['P1']}}}}}}});
  await route.infer(options);
  route.note('backlog','get_task','observed');
  const report=await route.review();
  assert.equal(report.royVerdict,'insufficient');
  assert.match(report.content,/backlog\.get_task/u);
  assert.deepEqual(stages,['roles','plan','execute','check']);
});
