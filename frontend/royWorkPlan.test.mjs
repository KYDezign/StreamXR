import test from 'node:test';
import assert from 'node:assert/strict';
import directory from '../ontology/roy_team.json' with {type:'json'};
import {workPlan, workSummary, checkTeam, reviewWorkPlan} from './src/royWorkPlan.js';
import {executionPlan} from './src/royExecution.js';
import {workTypes, readSources} from './src/royTeam.js';
import {checkWorkIntent, checkedRequest, ROY_SCOPE} from './src/royChat.js';
import {royView,requestBinding,projectRequest} from './src/royBinding.js';

const profiles = Object.keys(directory.roles).map(k=>({
  id:k==='roy' ? k : 'roy-'+k,enabled:true,name:'UNTRUSTED',instruction:'UNTRUSTED',
}));
const row = (work_type,...depends_on) => ({work_type,depends_on});
const proposal = (...steps) => ({decision:'current',steps});
const assign = (p,agents=profiles,skills=[]) => workPlan(p,agents,skills,'qwen4-max');
const task = proposal(row('blender_model'),row('unreal_scene'),row('document',2,1));

test('The same classification links the user request to a project and builds a read-only plan',()=>{
  const project={name:'Маяк',id:'a',path:'PRIVATE_PATH'};
  const projects=[project];
  const source=royView(ROY_SCOPE,null,projects,'original');
  const target=royView('a:dev:roy-next',project,projects,'destination');
  const text='В проекте Маяк сравни сцены Blender и Unreal, затем напиши отчёт. Только чтение.';
  const check=checkWorkIntent(project,text,[],null,source,projects);
  assert.equal(check.invalid,false);
  assert.ok(check.format.properties.steps);
  assert.ok(!check.format.properties.decision.enum.includes('previous'));
  assert.equal(checkedRequest(JSON.stringify(task),check,text).text,text);
  const binding=requestBinding(source,'original-question',text,projects);
  const request=projectRequest(binding,source,target,project,text,projects);
  assert.equal(request.request_id,'original-question');
  const plan=assign(task);
  assert.equal(plan.model,'qwen4-max');
  assert.deepEqual(plan.steps.map(s=>s.id),[1,2,3]);
  assert.deepEqual(plan.steps.map(s=>s.dependsOn),[[],[],[1,2]]);
  assert.deepEqual(plan.steps.map(s=>s.executor),['roy-blender','roy-unreal','roy-office']);
  assert.deepEqual(plan.steps[0].tools,['blender_session','blender_tree','blender_stats']);
  assert.equal(plan.skill,plan.steps[0].skill);
  assert.doesNotMatch(JSON.stringify(plan),/original-question|Маяк|PRIVATE_PATH|UNTRUSTED|roy-next/u);
  for (const step of plan.steps) {
    assert.notEqual(step.executor,step.reviewer);
    for (const part of [step.label,step.skill,step.reviewLabel,step.evidence]) {
      assert.ok(workSummary(plan).includes(part));
      assert.ok(plan.instruction.includes(part));
    }
    assert.ok(plan.evidence.includes(step.evidence));
  }
  assert.match(workSummary(plan),/3 \(после 1, 2\)/u);
  assert.throws(()=>plan.steps[2].dependsOn.push(3));
  assert.throws(()=>plan.steps[0].tools.push('ue_spawn'));
  assert.throws(()=>{plan.steps[1].executor='roy';});
  assert.throws(()=>{plan.model='local';});
});

test('One step keeps every existing skill and acceptance criterion, including a clarification',()=>{
  for (const workType of workTypes()) {
    const plan=assign({decision:'previous',steps:[row(workType)]});
    const original=executionPlan(workType,profiles,[]);
    for (const [k,v] of Object.entries(original)) assert.equal(plan[k],v);
  }
});

test('The model cannot inject roles, tools, grants, tasks, a provider change or unsafe dependencies',()=>{
  for (const bad of [
    {decision:'cancel',steps:task.steps},{decision:'unclear',steps:task.steps},null,
    {...task,model:'other'}, {...task,role:'roy'},proposal(),proposal(null),
    proposal(row('constructor')),proposal(row('code',1)),proposal(row('code'),row('code')),
    proposal(row('code'),row('build',0)),proposal(row('code'),row('build',true)),
    proposal(row('code'),row('build',3)),proposal(row('code'),row('build','1')),
    proposal(row('code'),row('build'),row('document',1,1)),
    proposal(...workTypes().slice(0,9).map(type=>row(type))),
    ...['executor','reviewer','capability','instruction','tools','task','criterion','role']
      .map(field=>proposal({...row('code'),[field]:'UNTRUSTED'})),
  ]) assert.throws(()=>assign(bad));
  for (const bad of [[],['ue_spawn'],['figma_write'],['sx_read','sx_read'],['__proto__']])
    assert.throws(()=>readSources(bad));
  assert.throws(()=>workPlan(task,profiles,[],null));
});

test('A later blocked step vetoes the whole assignment and an alternative reviewer cannot silently replace one',()=>{
  const plan=assign(task);
  const disabled=[{id:'data-model',enabled:false}];
  assert.throws(()=>assign(task,profiles,disabled));
  assert.throws(()=>checkTeam(plan,profiles,disabled));
  const changed=profiles.filter(p=>p.id!=='roy-verifier');
  assert.throws(()=>checkTeam(plan,changed,[]));
  assert.throws(()=>checkTeam(plan,profiles.filter(p=>p.id!=='roy'),[]));
  assert.throws(()=>checkTeam(plan,profiles.filter(p=>p.id!=='roy-unreal'),[]));
  assert.doesNotThrow(()=>checkTeam(plan,profiles,[]));
});

test('One local review call must supply distinct and grounded evidence for every stage',async()=>{
  const plan=assign(task);
  const facts=['Blender objects 17','Unreal actors 12','Отчёт содержит расхождение в 5 объектов'];
  const checks=facts.map((quote,i)=>({id:i+1,verdict:'confirmed',quote}));
  let calls=0;
  const review=(result,observations=facts)=>reviewWorkPlan(plan,'Сколько объектов?','17 и 12',observations,
    ()=>[profiles,[]],async options=>{
      calls++;
      assert.equal(options.format.properties.checks.maxItems,3);
      assert.ok(options.messages[0].content.includes(plan.evidence));
      return {text:JSON.stringify({checks:result})};
    });
  assert.equal((await review(checks,[])).royVerdict,'insufficient');
  assert.equal(calls,0);
  assert.equal((await review(checks)).royVerdict,'confirmed');
  assert.equal(calls,1);
  assert.equal((await review(checks.slice(0,2))).royVerdict,'insufficient');
  assert.equal((await review([checks[0],{...checks[1],quote:facts[0]},checks[2]])).royVerdict,'insufficient');
  const missing=await review([{...checks[0],quote:'This is fabricated'},...checks.slice(1)]);
  assert.equal(missing.royVerdict,'insufficient');
  assert.match(missing.content.split('\n')[2],/подтверждения нет/u);
  assert.equal((await review([{...checks[0],verdict:'contradiction'},...checks.slice(1)])).royVerdict,'contradiction');
});
