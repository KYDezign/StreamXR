import test from 'node:test';
import assert from 'node:assert/strict';
import {riskOf, toolChangedState} from './src/pipeline.js';
import {repeatEditorRead} from './src/royReadback.js';

function setup() {
  const operationId='1'.repeat(32), turnId='t123', chatKey='p:ask';
  const project={id:'p',path:'D:/Example'};
  const args={client:'roy-readback',projectId:project.id,tool:'blender_stats',model:'fixture',
    editor:'blender',arguments:{operationId,turnId,challenge:'2'.repeat(32)}};
  const data = {
    blender_session:{tool:'blender_session',write:false,scene:'Главная',file:'D:/Example/File.blend',
      blender:'4',objects:2,materials:1,collections:2,unit:'METRIC',scale:1},
    blender_stats:{tool:'blender_stats',write:false,objects:2,meshes:1,vertices:5,polygons:4,
      triangles:6,modifiers:1,materials:1},
  };
  const events=[{taskId:turnId,type:'request',origin:{reference:operationId,channel:'mcp',session:chatKey},
    projectId:project.id,projectPath:project.path,localExecution:true}];
  const session='local-session',policyRevision='a'.repeat(64);
  for(const [tool,value] of Object.entries(data)){
    const row={connector:'editors',tool:'editor_call',taskId:turnId,callId:crypto.randomUUID()};
    const planned={...row,actor:'app-agent',session,policyRevision};
    events.push({...planned,type:'work_call_start',target:{tool},status:'running'},
      {...planned,type:'work_call_finish',result:JSON.stringify(value),status:'ok'},
      {...row,type:'exec',status:'ok',risk:'read',changed:false});
  }
  const plan={sessions:{blender:session},policyRevision};
  const called=[];
  const invoke=async (name,params)=>{
    if(name==='ontology_check_plan')return {conforms:true};
    if(name==='editor_plan_sessions')return plan;
    assert.equal(name,'editor_call_planned');
    assert.deepEqual(params,{editor:'blender',tool:params.tool,arguments:{},session,policyRevision});
    called.push(params.tool);
    return data[params.tool];
  };
  return {args,project,chatKey,current:()=>true,events,invoke,called,plan,data};
}

test('Blender session and summary statistics are reads only with empty arguments',()=>{
  for(const tool of ['blender_session','blender_stats']){
    const args={editor:'blender',tool,arguments:{}};
    assert.equal(riskOf('editors','editor_call',args),'read');
    assert.equal(toolChangedState({connector:'editors',tool:'editor_call',arguments:args},{ok:true}),false);
    assert.notEqual(riskOf('editors','editor_call',{...args,arguments:{arbitrary:true}}),'read');
  }
  assert.notEqual(riskOf('editors','editor_call',{editor:'blender',tool:'blender_create'}),'read');
});

test('Fresh Blender statistics are bracketed by the same saved scene. Only a digest leaves the app',async()=>{
  const x=setup();
  const result=await repeatEditorRead(x);
  assert.deepEqual(x.called,['blender_session','blender_stats','blender_session']);
  assert.equal(result.count,1);
  assert.match(result.revision,/^[0-9a-f]{64}$/);
  assert.doesNotMatch(JSON.stringify(result),/File\.blend|local-session|Главная/);
});

test('No calls when identity, authorization, editor or operation mismatches',async()=>{
  for(const change of [
    x=>x.args.tool='blender_create',x=>x.args.client='other',x=>x.args.model='fixture:cloud',
    x=>x.project.id='q',x=>x.project.path='D:/Other',x=>x.chatKey='p:new',
    x=>x.events[0].localExecution=false,x=>x.events[0].origin.reference='2'.repeat(32),
    x=>x.events[2].status='error',x=>x.events[3].changed=true,x=>x.events[5].session='other',
    x=>x.plan.sessions.blender='another',x=>x.plan.policyRevision='b'.repeat(64),
    x=>x.invoke=async()=>({conforms:false}),x=>x.current=()=>false,
  ]){
    const x=setup();
    change(x);
    await assert.rejects(repeatEditorRead(x));
    assert.deepEqual(x.called,[]);
  }
});

test('Recheck rejects changed file, statistics, scene, write flag, policy or chat at any point',async()=>{
  for(const change of [
    x=>x.data.blender_session.file='D:/Other/File.blend',x=>x.data.blender_stats.vertices=6,
    x=>x.data.blender_stats.write=true,x=>x.data.blender_session.scene='another',
    x=>x.stale=true,x=>x.plan.policyRevision='b'.repeat(64),
  ]){
    const x=setup(), invoke=x.invoke;
    x.current=()=>!x.stale;
    x.invoke=async(...args)=>{
      const result=await invoke(...args);
      if(x.called.length===2)change(x);
      return result;
    };
    await assert.rejects(repeatEditorRead(x));
  }
});
