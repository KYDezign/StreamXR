// A file name or an active window alone cannot identify a Figma document.
const KEY = /^[a-zA-Z0-9_-]{8,100}$/;
const ID = /^\d{1,15}:\d{1,15}$/;
const SHA = /^[a-f0-9]{64}$/;
export const figmaReads = ['figma_tree','figma_token_snapshot'];

function check(condition) {
  if (!condition) throw Error('Не удалось подтвердить документ, узел, сессию и права Figma.');
}

async function digest(data) {
  const bytes = new TextEncoder().encode(JSON.stringify(data, (_key,value) =>
    value && typeof value === 'object' && !Array.isArray(value)
      ? Object.fromEntries(Object.keys(value).sort().map(key => [key,value[key]])) : value));
  const result = await crypto.subtle.digest('SHA-256',bytes);
  return Array.from(new Uint8Array(result),b => b.toString(16).padStart(2,'0')).join('');
}

function measure(tool,args,session,data) {
  check(data?.file === session.file);
  if (tool === 'figma_tree') {
    const node=data.node;
    check(data.fileKey === session.fileKey && ID.test(data.rootPage?.id) &&
      data.pages?.some(p=>p.id === data.rootPage.id && p.name === data.rootPage.name) &&
      node?.id === args.node_id && typeof node.type === 'string' &&
      [node.w,node.h].every(n=>Number.isSafeInteger(n) && n>=0));
    const layers=[node,...(node.children || [])];
    check(layers.every(r => ID.test(r.id)) && new Set(layers.map(r=>r.id)).size === layers.length);
    return {target:node.id,pageId:data.rootPage.id,width:node.w,height:node.h,count:layers.length};
  }
  check(Array.isArray(data.variables) && Array.isArray(data.collections) &&
    data.offset === 0 && data.total === data.variables.length && data.next_offset === undefined &&
    data.total<=100 && new Set(data.variables.map(v=>v.id)).size === data.total);
  const collections = new Map(data.collections.map(c => [c.id,c]));
  check(collections.size === data.collections.length && (!args.collection_id || collections.has(args.collection_id)));
  for(const variable of data.variables) {
    const collection=collections.get(variable.collectionId);
    check(collection && variable.id && (!args.collection_id || collection.id === args.collection_id) &&
      Array.isArray(collection.modes) && collection.modes.length &&
      collection.modes.every(mode=>mode.id && Object.hasOwn(variable.valuesByMode,mode.id)));
  }
  return {target:args.collection_id || 'all',pageId:session.page,count:data.total};
}

function scope(tool,args) {
  check(figmaReads.includes(tool) && args && typeof args==='object' && !Array.isArray(args));
  if (tool==='figma_tree') {
    check(Object.keys(args).every(k=>['node_id','depth'].includes(k)) &&
      typeof args.node_id==='string' && ID.test(args.node_id) && [0,1,undefined].includes(args.depth));
    return {node_id:args.node_id,depth:args.depth ?? 1};
  }
  check(Object.keys(args).every(k=>['collection_id','offset','limit'].includes(k)) &&
    (args.collection_id === undefined || /^VariableCollectionId:\d+:\d+$/.test(args.collection_id)) &&
    (args.offset===undefined || args.offset===0) &&
    (args.limit===undefined || Number.isInteger(args.limit) && args.limit>0 && args.limit<=100));
  return {...(args.collection_id?{collection_id:args.collection_id}:{}),offset:0,limit:args.limit ?? 50};
}

export function canBindFigma(tool,args,initial) {
  if (!initial?.session || !initial.fileKey || !KEY.test(initial.fileKey)) return false;
  try { scope(tool,args ?? {}); return true; } catch { return false; }
}

// Call the native, rights-checked bridge. Both reads target the same plugin,
// including when another tab with the same file name becomes active.
export async function readBoundFigma({invoke,initial,tool,args,current,expectedRevision}) {
  const {session,fileKey,page} = initial;
  check(current() && typeof session==='string' && /^[a-zA-Z0-9_-]{4,128}$/.test(session) &&
    typeof fileKey==='string' && KEY.test(fileKey) && ID.test(page));
  const query=scope(tool,args);
  const targetFile='session:'+session;
  const policyRevision=await invoke('core_policy_revision');
  check(SHA.test(policyRevision) && (!expectedRevision || policyRevision===expectedRevision));
  async function probe(){
    check(current());
    const live=await invoke('figma_bridge_status',{expectedFile:targetFile});
    check(current() && live?.plugin===true && live.fileRouting===true);
    const value=JSON.parse(await invoke('figma_call',{tool:'figma_session',arguments:{},targetFile}));
    check(current() && value?.fileKey===fileKey && value.page===page && value.session===session &&
          typeof value.file==='string' && value.file.length>0);
    return value;
  }
  const before=await probe();
  const raw=await invoke('figma_call',{tool,arguments:query,targetFile});
  const data=JSON.parse(raw);
  const summary=measure(tool,query,before,data);
  const after=await probe();
  check(before.file===after.file && policyRevision===await invoke('core_policy_revision') && current());
  const proof={session,fileKey,page,policyRevision,query,...summary,digest:await digest([tool,query,data])};
  return {raw,proof};
}

export async function repeatFigmaRead({args,events,project,chatKey,current,invoke}) {
  const {operationId,turnId,challenge,projectId}=args.arguments.royReadback;
  check(current() && chatKey && project?.path && String(project.id)===projectId &&
    figmaReads.includes(args.tool) && /^t[a-z0-9-]{1,80}$/.test(turnId) &&
    [operationId,challenge].every(x=>typeof x==='string' && /^[a-f0-9]{32}$/.test(x)));
  const rows=events.filter(r=>r.taskId===turnId);
  const requests=rows.filter(r=>r.type==='request');
  const req=requests[0];
  check(requests.length===1 && req.origin?.reference===operationId && req.origin.channel==='mcp' &&
    req.origin.session===chatKey && req.localExecution===true && String(req.projectId)===projectId &&
    req.projectPath===project.path && !rows.some(r=>r.changed===true));
  const calls=rows.filter(r=>r.connector==='figma_bridge' && figmaReads.includes(r.tool) &&
    ['work_call_start','work_call_finish','exec'].includes(r.type));
  const [start,finish,exec]=calls;
  check(calls.length===3 && start.callId && calls.every(c=>c.callId===start.callId && c.tool===args.tool) &&
    start.type==='work_call_start' && start.status==='running' && finish.type==='work_call_finish' &&
    finish.status==='ok' && exec.type==='exec' && exec.changed===false && exec.status==='ok' && exec.risk==='read');
  const initial=finish.figmaProof;
  check(initial?.fileKey===args.file && SHA.test(initial.policyRevision) && SHA.test(initial.digest));
  const {proof}=await readBoundFigma({invoke,initial,current,tool:args.tool,args:initial.query,
    expectedRevision:initial.policyRevision});
  check(current() && await digest(initial)===await digest(proof));
  const revision=await digest([operationId,turnId,chatKey,start.callId,args.tool,proof.session,proof.fileKey,
    proof.page,proof.pageId,proof.target,proof.policyRevision,proof.digest,proof.count]);
  check(current());
  return {operationId,turnId,projectId,challenge,revision,operation:args.tool,count:proof.count};
}
