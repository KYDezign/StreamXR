import test from 'node:test';
import assert from 'node:assert/strict';
import {canBindFigma,readBoundFigma,repeatFigmaRead} from './src/royFigmaReadback.js';

function setup(tokens=false) {
  const operationId='1'.repeat(32), turnId='t123', chatKey='p:ask';
  const project={id:'p',path:'D:/Example'};
  const initial={fileKey:'FileKey099',file:'Document',page:'1:2',session:'sid123'};
  const tool=tokens?'figma_token_snapshot':'figma_tree';
  const query=tokens?{limit:100}:{node_id:'1:3',depth:1};
  const data=tokens?{file:'Document',offset:0,total:1,collections:[{id:'VariableCollectionId:1:5',modes:[{id:'1:6'}]}],
    variables:[{id:'VariableID:1:7',collectionId:'VariableCollectionId:1:5',valuesByMode:{'1:6':5}}]}:
    {file:'Document',fileKey:initial.fileKey,rootPage:{id:'1:2',name:'Page'},pages:[{id:'1:2',name:'Page'}],
      node:{id:'1:3',type:'FRAME',w:50,h:60,children:[{id:'1:4',name:'Child',type:'TEXT'}]}};
  const state={data,session:{...initial},live:true,active:true,policy:'c'.repeat(64),calls:[]};
  const invoke=async (name,params)=>{
    if(name==='core_policy_revision')return state.policy;
    if(name==='figma_bridge_status'){
      assert.equal(params.expectedFile,'session:sid123');
      return {plugin:state.live,fileRouting:true};
    }
    assert.equal(name,'figma_call');
    assert.equal(params.targetFile,'session:sid123');
    assert.ok([tool,'figma_session'].includes(params.tool));
    state.calls.push(params.tool);
    return JSON.stringify(params.tool==='figma_session'?state.session:state.data);
  };
  const bind={initial,invoke,tool,args:query,current:()=>state.active};
  async function first(){
    const {proof}=await readBoundFigma(bind);
    const row={connector:'figma_bridge',taskId:turnId,tool,callId:crypto.randomUUID()};
    const args={tool,file:initial.fileKey,arguments:{royReadback:{operationId,turnId,challenge:'f'.repeat(32),projectId:'p'}}};
    const events=[{taskId:turnId,type:'request',origin:{reference:operationId,channel:'mcp',session:chatKey},
      projectId:project.id,projectPath:project.path,localExecution:true},
      {...row,type:'work_call_start',status:'running',target:{node_id:query.node_id}},
      {...row,type:'work_call_finish',status:'ok',figmaProof:proof},
      {...row,type:'exec',status:'ok',risk:'read',changed:false}];
    return {args,project,chatKey,current:bind.current,events,invoke};
  }
  return {state,first,bind};
}

test('Figma uses the pinned session for both independent samples. No document text in receipt',async()=>{
  for(const [tokens,count] of [[false,2],[true,1]]){
    const {state,first,bind}=setup(tokens);
    const result=await repeatFigmaRead(await first());
    assert.equal(result.count,count);
    assert.deepEqual(state.calls,[0,1].flatMap(()=>['figma_session',bind.tool,'figma_session']));
    assert.match(result.revision,/^[0-9a-f]{64}$/);
    assert.doesNotMatch(JSON.stringify(result),/Child|Document|FileKey099|sid123|VariableID/);
  }
});

test('Reject same-name files, stale sessions, altered layers, wrong project, wrong policy or missing rights',async()=>{
  for(const change of [
    x=>x.session.fileKey='FileKey999',x=>x.session.page='1:7',x=>x.session.session='other',
    x=>x.policy='d'.repeat(64),x=>x.active=false,x=>x.live=false,
    x=>x.data.node.id='2:3',x=>x.data.node.h=79,x=>x.data.node.children[0].name='Different',
    (x,job)=>job.events[0].origin.session='other',(x,job)=>job.events[0].projectId='q',
    (x,job)=>job.events[3].changed=true,(x,job)=>job.events[2].figmaProof.query.node_id='2:3',
    (x,job)=>job.invoke=async()=>{throw Error('denied');},
  ]){
    const {state,first}=setup();
    const job=await first();
    change(state,job);
    await assert.rejects(repeatFigmaRead(job));
  }
});

test('Figma counts alone do not prove token values. No acceptance on an incomplete snapshot',async()=>{
  for(const change of [x=>x.data.variables[0].valuesByMode['1:6']=7,x=>x.data.next_offset=50,
    x=>x.data.total=8,x=>x.data.variables[0].collectionId='unknown']){
    const {state,first}=setup(true);
    const job=await first();
    change(state);
    await assert.rejects(repeatFigmaRead(job));
  }
});

test('No marker for unscoped operations. Never dispatch writes, custom flags, or unknown keys',async()=>{
  for (const [tool,args] of [['figma_create',{}],['figma_tree',{}],['figma_tree',{node_id:'1:3',depth:9}],
    ['figma_tree',{node_id:'1:3',extra:1}],['figma_token_snapshot',{offset:1}]]){
    const {bind,state}=setup();
    assert.equal(canBindFigma(tool,args,bind.initial),false);
    await assert.rejects(readBoundFigma({...bind,tool,args}));
    assert.deepEqual(state.calls,[]);
  }
  const {bind}=setup();
  assert.equal(canBindFigma(bind.tool,bind.args,{...bind.initial,fileKey:''}),false);
});
