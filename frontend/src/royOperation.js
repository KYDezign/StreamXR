// Bind the desktop to the exact step approved by the owner service. No operation from model text.
import { royProjectRoute } from './royProjectTurn.js';
import { executionStep } from './royExecution.js';

const bound = new WeakSet();
const fail = () => Error('СТРИМ не подтвердил операцию, проект или профиль Роя. Шаг не выполнялся.');
const unique = items => [...new Set(items)];
export function verifiedOperation(operation,origin) {
  return bound.has(operation) && origin?.channel==='mcp' && origin.reference===operation.id;
}

export function editorAllowed(editors,connector,tool,args={}) {
  const token=String(connector)+'.'+String(tool);
  const target=connector==='editors' ? args?.editor :
    /^(?:ue|unreal)[_.-]/iu.test(token) ? 'unreal' :
    /^(blender|figma|powerpoint)[_.-]/iu.exec(token)?.[1]?.toLowerCase();
  return !target || editors.includes(target);
}

export function selectionFor(plan, catalog=[], proposal={}) {
  if (!plan?.steps?.length) throw fail();
  const names = new Set(plan.steps.flatMap(step => step.tools));
  const tools = catalog.filter(key => names.has(key.slice(key.indexOf('.')+1)));
  const editors = unique([...names].map(name=>name.startsWith('ue_')?'unreal':
    name.startsWith('blender_')?'blender':name.startsWith('figma_')?'figma':null).filter(Boolean));
  return {
    pinned:true, editors,
    bindings:plan.steps.map(({workType,executor,reviewer,skill})=>({workType,executor,reviewer,skill})),
    agents:unique(plan.steps.flatMap(s=>[s.executor,s.reviewer])),
    skills:unique(plan.steps.map(s=>s.skill)),
    tools:unique([...tools,...(proposal?.tools||[]).filter(key=>catalog.includes(key))])
      .filter(key=>editorAllowed(editors,...key.split('.'))),
  };
}

export async function bindOperation(call,job,projectId,current,registry) {
  const {id,request,submissionHash}=job;
  if (!current() || !/^[0-9a-f]{32}$/.test(id) || !/^[0-9a-f]{64}$/.test(submissionHash)
      || typeof request!=='string' || !request.trim() || !projectId || job.projectId!==projectId) throw fail();
  const query = {action:'status',operation:{id,projectId,submissionHash,request}};
  const status=await call(query);
  if (!current() || !status?.state || status.offline) throw fail();
  const {operation:op,state}=status;
  if (op===null && state.provider==='local') return null; // pre-existing one-off work
  if (op?.id!==id || op.projectId!==projectId || !op.task?.trim() || !op.criterion?.trim()
      || !['qwen','codex','local'].includes(state.provider) || !Number.isSafeInteger(state.revision)) throw fail();
  const [agents,skills]=await registry();
  if (!agents.some(a=>a.id==='roy' && a.enabled===true) || !current()) throw fail();
  const step=executionStep(op.workType,agents,skills,{executor:op.executor,reviewer:op.reviewer});
  if (op.skill!==step.skill || op.executor!==step.executor || op.reviewer!==step.reviewer ||
      JSON.stringify(op.tools)!==JSON.stringify(step.tools)) throw fail();
  const signature=JSON.stringify(status);
  const check=async()=>{
    if (!current() || JSON.stringify(await call(query))!==signature || !current()) throw fail();
  };
  const plan=Object.freeze({...step,schema:1,steps:Object.freeze([Object.freeze({...step,id:1,dependsOn:Object.freeze([])})]),
    evidence:op.criterion,model:state.provider==='local'?'':state.model});
  // Only public stage instructions from the service go through the selected model.
  // Local workspace context, raw MCP job, chat, tool responses and paths never enter this projection.
  const scoped=state.projectScope ? req=>call({...req,projectScope:state.projectScope}) : call;
  const route=state.provider==='local'?null:await royProjectRoute(scoped,state,op.task,plan,current);
  const result=Object.freeze({id,plan,route,check});
  bound.add(result);
  return result;
}
