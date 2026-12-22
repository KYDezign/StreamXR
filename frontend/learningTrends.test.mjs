import test from 'node:test';
import assert from 'node:assert/strict';
import { FIGMA_LEARNER, STREAM, learningPeriod, makeTrends } from './src/learningTrends.js';
import { abilities, ARSENAL_VERSION } from './src/arsenalCatalog.js';

const day='2026-12-03';
const clock=Date.parse(day+'T12:05:00Z');
const ability=abilities[0];
const evidence={abilityId:ability.id,arsenalVersion:ARSENAL_VERSION,criterion:ability.check,level:1,
  outcome:'passed',agentId:'designer',verifiedAt:day+'T08:00:00Z',toolVersion:'Figma Desktop',
  artifact:'test/frame',observation:'Измерено в редакторе',projectId:'training',inputRevision:'1'};
const theory={items:[{id:'editor',title:'Инструменты',attempts:[
  {actor:'designer',replies:1,total:2,at:clock},{actor:'model',replies:2,total:2,at:clock},
  {actor:'designer',replies:1,total:2,at:clock},
  {actor:'designer',replies:2,total:2,at:Date.parse('2026-10-15T10:00:00Z')},
]}]};
const activity={asOf:day+'T12:00:00Z',windows:{'7':{actors:[{id:FIGMA_LEARNER}],
  daily:[{date:day,firstVerified:2,reconfirmed:1,revisionRequested:2}],tools:[{id:'observe',title:'Измерение в Figma',count:2,firstVerifiedAt:day+'T07:00:00Z'}],
  techniques:[{id:'grid',title:'Сетка Figma',approved:2}]} }};
function run(scope,records=[],days=7) { return makeTrends({activity,records,control:theory,scope,days,clock}); }

test('aggregate includes all real activity and never invents days or authorship',()=>{
  assert.equal(learningPeriod(7,clock)[0],'2026-11-27');
  const all=run(STREAM,[evidence,{...evidence}]);
  assert.deepEqual(all.totals,{firstVerified:3,reconfirmed:1,revisionRequested:2,correct:3,incorrect:1});
  assert.equal(all.daily.length,7);
  assert.equal(all.tools.find(tool=>tool.id==='observe').isNew,true);
  const agent=run('designer',[evidence]);
  assert.equal(agent.totals.firstVerified,1);
  assert.equal(agent.totals.correct,1);
  assert.equal(agent.tools.some(tool=>tool.id==='observe'),false);
  assert.equal(run(FIGMA_LEARNER,[evidence]).totals.firstVerified,2);
  assert.equal(run('no-data',[evidence]).skills.length,0);
});
test('a skill approved before the period counts as repeated, invalid records never count',()=>{
  const initial={...evidence,verifiedAt:'2026-11-01T08:00:00Z',inputRevision:'0'};
  const one=run('designer',[initial,evidence,{...evidence,outcome:'failed',inputRevision:'2'}]);
  assert.equal(one.totals.firstVerified,0);
  assert.equal(one.totals.reconfirmed,1);
  assert.equal(one.tools[0].isNew,false);
  assert.equal(run('designer',[],90).totals.correct,3);
});
