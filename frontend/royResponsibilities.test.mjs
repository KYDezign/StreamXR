import test from 'node:test';
import assert from 'node:assert/strict';
import directory from '../ontology/roy_team.json' with {type:'json'};
import {indexResponsibilities,profileId,team,assignmentLabel,stageGroup,stageLabel,dutiesFor} from './src/royResponsibilities.js';
import {executionStep} from './src/royExecution.js';
import {selectionFor} from './src/royOperation.js';
import {sxPlan,sxWorkerContext,sxPlanLine} from './src/streamOrchestrator.js';
import {lessonView,readProgress} from './src/projectActivity.js';
import {knowledgeAnswer} from './src/royKnowledge.js';

const agents = Object.keys(directory.roles).map(k=>({id:profileId(k),enabled:true,name:'extra-name',instruction:'untrusted'}));
const skills = [];
const registry = {agents,skills};

test('Four duties cover all profiles once. A missing, extra or ambiguous assignment is invalid',()=>{
  assert.deepEqual(team.groups.map(g=>g.id),['coordinator','analyst','engineer','expert']);
  assert.deepEqual(team.groups.flatMap(g=>g.profiles.map(p=>p.id)).sort(),agents.map(a=>a.id).sort());
  for (const edit of [r=>r.expert.profiles.pop(),r=>r.engineer.profiles.push('roy'),
    r=>r.expert.profiles.push('architect'),r=>r.analyst.profiles.push('unknown'),r=>r.spare={}]) {
    const bad=structuredClone(directory);
    edit(bad.responsibilities);
    assert.throws(()=>indexResponsibilities(bad));
  }
  for(const g of team.groups) assert.ok(knowledgeAnswer('agents').includes(g.mission));
});

test('Prefer a different duty while honouring the original approved profile and eligible fallback',()=>{
  const build = executionStep('build',agents,skills);
  assert.equal(build.executor,'roy-builder');
  assert.equal(build.reviewer,'roy-verifier');
  assert.equal(executionStep('acceptance',agents,skills).reviewer,'roy-architect');
  const previous = {...build,reviewer:'roy-coder'};
  assert.equal(executionStep('build',agents,skills,previous).reviewer,previous.reviewer);
  const reduced = agents.filter(a=>team.profile(a.id).role!=='expert');
  assert.equal(executionStep('build',reduced,skills).reviewer,previous.reviewer);
  assert.throws(()=>executionStep('build',reduced,skills,build));
});

test('Pinned projects use only their selected duties, preserve target model and reject profile substitution',()=>{
  const step = executionStep('build',agents,skills);
  const selection=selectionFor({steps:[step]});
  const run = selection=>sxPlan('build',registry,{}, {selection,provider:'qwen',model:'test-model'});
  const plan=run(selection), context=sxWorkerContext(plan,[]);
  assert.deepEqual(plan.duties,dutiesFor([step.executor,step.reviewer]));
  assert.equal(plan.duties.length,2);
  assert.equal(plan.worker.model,'test-model');
  assert.match(sxPlanLine(plan),/Инженер, Эксперт/);
  assert.match(context,/roy-builder/);
  assert.match(context,/roy-verifier/);
  assert.doesNotMatch(context,/roy-blender|roy-architect|extra-name|untrusted/);
  assert.throws(()=>run({...selection,agents:[...selection.agents,'roy-architect']}));
  assert.throws(()=>run({...selection,bindings:[{...step,reviewer:step.executor}]}));
  assert.throws(()=>run({...selection,bindings:[{...step,skill:'unknown'}]}));
  const {bindings,...legacy}=selection;
  assert.deepEqual(run(legacy).duties,plan.duties);
});

test('The journal gives priority to the current duty and never interprets a stage as a verdict',()=>{
  assert.equal(stageLabel({role:'roy',responsibility:'analyst'}),'Аналитик');
  assert.equal(stageLabel({role:'coder'}),assignmentLabel('roy-coder'));
  assert.equal(stageLabel({role:'roy-coder'}),assignmentLabel('roy-coder'));
  assert.equal(stageLabel({role:'unknown'}),'');
  assert.equal(stageGroup({role:'roy',stage:'survey'}).id,'engineer');
  assert.equal(stageGroup({role:'roy',stage:'survey',responsibility:'analyst'}).id,'analyst');
  for(const contract of directory.scene_contracts) for(const stage of contract.stages) {
    assert.equal(stageGroup({stage}).id,contract.responsibility);
  }
});

test('Application and transfer of a review method remain separate from acceptance',()=>{
  const lesson={state:'trial',version:1,origin:'Первый объект',applied:11,transferred:2,compared:1,cleared:3,persisted:1};
  const goal={state:'active',id:7,events:[],lesson,definitions:{catalog:'Состав списка'}};
  const progress=readProgress('one',{project:'one',now:1,goals:[goal]});
  assert.equal(progress.goals[0].definitions.catalog,goal.definitions.catalog);
  const displayed=lessonView(progress.goals[0].lesson);
  assert.match(displayed.summary,/испытание/);
  assert.deepEqual(displayed.metrics.map(([,n])=>n),[11,2,1,3,1]);
  assert.match(lessonView({...lesson,state:'withdrawn'}).summary,/отозван/);
  assert.deepEqual(lessonView({...lesson,compared:0,transferred:undefined}).metrics.map(([,n])=>n),[11,'—',0]);
  assert.equal(lessonView(null),null);
  assert.equal(lessonView({...lesson,state:'approved'}),null);
});
