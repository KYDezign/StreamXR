import test from 'node:test';
import assert from 'node:assert/strict';
import directory from '../ontology/roy_team.json' with {type:'json'};
import {bindOperation,selectionFor,verifiedOperation} from './src/royOperation.js';
import {executionStep} from './src/royExecution.js';
import {royProjectRoute} from './src/royProjectTurn.js';
import {sxPlan,sxOrchestrate} from './src/streamOrchestrator.js';

const state={provider:'qwen',model:'qwen4-max',effort:'xhigh',revision:4};
const agent=id=>({id,name:id,enabled:true});
const agents=['stream','devops','analyst','coder',...Object.keys(directory.roles).map(k=>k==='roy'?k:'roy-'+k)].map(agent);
const reg={agents,skills:[{...agent('unrelated'),triggers:['сборку']}]};
const registry=async()=>[agents,reg.skills];
const job={id:'a'.repeat(32),projectId:'PRIVATE_PROJECT',request:'PRIVATE_QUEUE',submissionHash:'b'.repeat(64)};
const stage=(workType,id=1,dependsOn=[])=>({...executionStep(workType,agents,[]),id,dependsOn});
const model=stage('blender_model');
const operation={
  id:job.id,projectId:job.projectId,workType:model.workType,task:'Проверь геометрию модели.',
  executor:model.executor,reviewer:model.reviewer,skill:model.skill,tools:model.tools,
  criterion:'PRIVATE_CRITERION D:\\PRIVATE_PROJECT\\FILES',journal:'PRIVATE_HISTORY',
};
const ok=()=>true;
const respond=value=>({text:JSON.stringify(value),model:state.model,revision:state.revision});
const source=(op=operation,profile=state)=>async()=>({operation:op,state:profile});
const bind=(call=source(),current=ok,roles=registry)=>bindOperation(call,job,job.projectId,current,roles);
const catalogs={blender:[{name:'blender_session'},{name:'blender_tree'}],
  unreal:[{name:'ue_tree'}],figma_bridge:[{name:'figma_tree'}],files:[{name:'write'}]};
const catalog=Object.entries(catalogs).flatMap(([k,rows])=>rows.map(r=>k+'.'+r.name));

test('Only the service-bound job and its original MCP reference identify the operation',async()=>{
  const bound=await bind();
  const origin={channel:'mcp',reference:job.id};
  assert.ok(verifiedOperation(bound,origin));
  assert.ok(!verifiedOperation({...bound},origin));
  assert.ok(!verifiedOperation(bound,{...origin,channel:'chat'}));
  assert.ok(!verifiedOperation(bound,{...origin,reference:'c'.repeat(32)}));
  assert.equal(bound.plan.model,state.model);
  assert.equal(bound.route.model,state.model);
  assert.deepEqual(bound.plan.steps[0].tools,model.tools);
  await bound.check();
  await assert.rejects(bindOperation(source(),job,'other',ok,registry));
  await assert.rejects(bind(source({...operation,projectId:'other'})));
  await assert.rejects(bind(source({...operation,id:'c'.repeat(32)})));
  await assert.rejects(bindOperation(source(),{...job,submissionHash:''},job.projectId,ok,registry));
  await assert.rejects(bind(source(null)));
  const local={provider:'local',revision:3,model:'auto',effort:'auto'};
  assert.equal(await bind(source(null,local)),null);
  assert.equal((await bind(source(operation,local))).route,null);
});

test('Different project, profile, effort or status invalidates the check instead of resubmission',async()=>{
  for (const change of [{state:{...state,revision:5}},{state:{...state,effort:'low'}},
    {state:{...state,model:'qwen3.8-max'}},{operation:{...operation,projectId:'another'}},{offline:true}]) {
    let active={operation,state};
    const calls=[];
    const bound=await bind(async query=>{calls.push(query);return active;});
    active={...active,...change};
    await assert.rejects(bound.check());
    assert.ok(calls.every(q=>q.action==='status'));
  }
  let live=true;
  const bound=await bind(source(),()=>live);
  live=false;
  await assert.rejects(bound.check());
  await assert.rejects(bound.route.infer({royCatalog:{}}));
  await assert.rejects(bind(source(),()=>live));
});

test('Enabled alternative reviewer stays pinned. Disabled roles, skill vetoes and foreign tools fail closed',async()=>{
  const alt={...operation,reviewer:'roy-reviewer'};
  assert.equal((await bind(source(alt))).plan.reviewer,alt.reviewer);
  await assert.rejects(bind(source(alt),ok,async()=>[agents.filter(a=>a.id!==alt.reviewer),[]]));
  await assert.rejects(bind(source(),ok,async()=>[agents,[{id:operation.skill,enabled:false}]]));
  for (const edit of [{reviewer:operation.executor},{executor:'roy-office'},{skill:'ue-scene'},
    {tools:[...operation.tools,'ue_spawn']},{tools:operation.tools.slice(1)},{workType:'__proto__'}])
    await assert.rejects(bind(source({...operation,...edit})));
});

test('Pinned orchestration ignores textual editor names, extra agents, trigger skills and foreign editor tools',async()=>{
  const {plan}=await bind();
  const selection=selectionFor(plan,catalog,{agents:['devops'],skills:['unrelated'],tools:['absent.tool','unreal.ue_tree']});
  assert.equal(selection.pinned,true);
  assert.deepEqual(selection.agents,[model.executor,model.reviewer]);
  assert.deepEqual(selection.skills,[model.skill]);
  assert.deepEqual(selection.editors,['blender']);
  assert.ok(!selection.tools.includes('absent.tool'));
  const text='Проверь сборку Rust. Не запускай Unreal или Figma.';
  const ctx={provider:'ollama',model:'local',selection,roots:['PRIVATE_PATH']};
  const routed=sxPlan(text,reg,catalogs,ctx);
  assert.deepEqual(routed.targets,['blender']);
  assert.deepEqual(routed.agents.map(r=>r.id),selection.agents);
  assert.deepEqual(routed.skills.map(s=>s.id),selection.skills);
  assert.deepEqual(routed.names,{blender:['blender_session','blender_tree']});
  assert.deepEqual(routed.roots,[]);
  assert.throws(()=>sxPlan(text,reg,catalogs,{...ctx,internalOnly:true}));
  const disabled={...reg,skills:[{id:model.skill,enabled:false}]};
  assert.throws(()=>sxPlan(text,disabled,catalogs,ctx));
  assert.throws(()=>sxPlan(text,{...reg,agents:agents.filter(a=>a.id!==model.reviewer)},catalogs,ctx));
  const {context}=await sxOrchestrate({...ctx,text,registry:reg,toolsBy:catalogs});
  assert.doesNotMatch(context,/PRIVATE_PATH|devops|unrelated|ue_tree/u);
  assert.match(context,/roy-blender/u);
  // Unpinned work keeps the normal heuristic path.
  assert.ok(sxPlan(text,reg,catalogs,{}).agents.some(a=>a.id==='devops'));
});

test('Long plans retain all approved roles, methods and editor targets without old heuristic caps',()=>{
  const types=['blender_model','unreal_scene','figma_tokens','document','react_component','code','build','release'];
  const selection=selectionFor({steps:types.map((t,i)=>stage(t,i+1))},catalog);
  const result=sxPlan('Разбери задачу',reg,catalogs,{selection});
  assert.ok(selection.agents.length>7 && selection.skills.length>5);
  assert.deepEqual(result.agents.map(a=>a.id),selection.agents);
  assert.deepEqual(result.skills.map(s=>s.id),selection.skills);
  assert.deepEqual(result.targets,['blender','unreal','figma']);
});

test('Only the anonymized dependency graph crosses the catalog boundary',async()=>{
  const sent=[];
  const call=async query=>{
    if (query.action==='status') return {state};
    sent.push(query);
    return respond({summary:'Сверить геометрию и оформить выводы.'});
  };
  const plan={schema:1,model:state.model,evidence:'PRIVATE_CRITERION',steps:[
    {...model,path:'PRIVATE_PATH',label:'PRIVATE_LABEL'},
    {...stage('document',2,[1]),task:'PRIVATE_TASK',instruction:'PRIVATE_NOTE'},
  ]};
  const route=await royProjectRoute(call,state,'PRIVATE_APPROVED_REQUEST',plan,ok);
  route.note('core','read','observed');
  await route.infer({royCatalog:{agents:['PRIVATE_AGENT'],tools:['PRIVATE_TOOL'],editors:['PRIVATE_EDITOR']},
    messages:[{role:'system',content:'PRIVATE_CHAT'}]});
  const payload=JSON.parse(sent[0].messages[1].content);
  assert.deepEqual(payload,{steps:plan.steps.map(s=>({
    id:s.id,work_type:s.workType,executor:s.executor,reviewer:s.reviewer,skill:s.skill,depends_on:s.dependsOn,
  }))});
  assert.doesNotMatch(JSON.stringify(sent),/PRIVATE|observed/u);
  for (const patch of [{executor:'invented'},{skill:'invented'},{dependsOn:[1]},{id:'PRIVATE_ID'}])
    await assert.rejects(royProjectRoute(call,state,'Проверь модель',{...plan,steps:[{...model,...patch}]},ok));
  await assert.rejects(royProjectRoute(call,state,'Проверь модель',{...plan,model:'qwen3.8-max'},ok));
  assert.equal(sent.length,1);
});

test('The approved public task is distinct from the private queue, profile metadata and evidence',async()=>{
  const sent=[];
  const call=async query=>{
    if (query.action==='status') return {operation,state};
    sent.push(query);
    return query.format.properties.index ? respond({index:0,check:'Проверить габариты.'}) :
      respond({response:'Подтверждения нет.'});
  };
  const {route}=await bind(call);
  await route.infer({format:{type:'object',description:'PRIVATE_FORMAT',properties:{
      response:{type:'string',examples:['PRIVATE_EXAMPLE']},PRIVATE_LOCAL:{type:'string'}}},
    messages:[{role:'user',content:'PRIVATE_LOCAL'}]});
  route.note('blender','blender_tree','observed');
  assert.equal((await route.review()).royVerdict,'insufficient');
  assert.equal(sent.length,2);
  assert.doesNotMatch(JSON.stringify(sent),/PRIVATE/u);
  for (const entry of sent) {
    assert.equal(entry.revision,state.revision);
    const payload=JSON.parse(entry.messages[1].content);
    assert.equal(payload.request,operation.task);
    assert.ok(!Object.hasOwn(payload,'criterion'));
  }
});

test('Paths and project-specific schema metadata cannot cross the planning boundary',async()=>{
  const sent=[];
  const call=async query=>{
    if (query.action==='status') return {state,operation};
    sent.push(query);
    return respond({goal:'Сверка',steps:[{pri:'P1'}]});
  };
  const {plan,route}=await bind(call);
  for (const path of ['D:\\PRIVATE_PROJECT\\doc.txt','/mnt/PRIVATE_PROJECT/doc.txt','\\\\host\\PRIVATE_PROJECT','../PRIVATE_PROJECT'])
    await assert.rejects(royProjectRoute(call,state,'Проверь '+path,plan,ok));
  await route.infer({format:{type:'object',properties:{
    goal:{description:'PRIVATE_EXAMPLE'},steps:{maxItems:1,items:{properties:{
      pri:{description:'PRIVATE_PATH'},PRIVATE_HISTORY:{enum:['PRIVATE_LABEL']},
    }}},
  }}});
  assert.equal(sent.length,1);
  assert.equal(sent[0].format.properties.steps.maxItems,1);
  assert.doesNotMatch(JSON.stringify(sent),/PRIVATE/u);
});
