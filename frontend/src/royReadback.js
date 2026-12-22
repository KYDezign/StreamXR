// Read-only repeat of the exact measurements recorded by the local project chat.
// Never route this through a model, editor_connect or a caller-provided command.
const fields = {
  ue_session: ['project','level','actors','engine','playing'],
  blender_session: ['file','blender','scene','objects','materials','collections','unit','scale'],
  blender_stats: ['objects','meshes','vertices','polygons','triangles','modifiers','materials'],
};

function requireProof(ok) {
  if (!ok) throw Error('Нет подтверждения той же сцены, сессии и прав.');
}

export async function repeatEditorRead({args, events, project, chatKey, current, invoke}) {
  const {editor, projectId, model} = args;
  const {turnId, operationId, challenge} = args.arguments || {};
  const blender = editor === 'blender';
  const tools = blender ? ['blender_session','blender_stats'] : ['ue_session'];
  requireProof(args.client === 'roy-readback' && (blender || editor === 'unreal') &&
    args.tool === tools.at(-1) && /^t[a-z0-9-]{1,80}$/.test(turnId) &&
    [operationId,challenge].every(x => typeof x === 'string' && /^[a-f0-9]{32}$/.test(x)) &&
    project?.path && String(project.id) === projectId && chatKey && model &&
    !/(?:^|[\/.:_-])cloud(?:[\/.:_-]|$)/i.test(model));
  const rows = events.filter(row => row.taskId === turnId);
  const requests = rows.filter(row => row.type === 'request');
  const req = requests[0];
  requireProof(requests.length === 1 && req.origin?.reference === operationId &&
    req.origin.channel === 'mcp' && req.localExecution === true && req.origin.session === chatKey &&
    String(req.projectId) === projectId && req.projectPath === project.path &&
    !rows.some(row => row.changed === true));
  const calls = rows.filter(row => row.connector === 'editors' &&
    ['work_call_start','work_call_finish','exec'].includes(row.type));
  requireProof(calls.length === tools.length * 3);
  const {session,policyRevision} = calls[0];
  requireProof(typeof session === 'string' && session && /^[a-f0-9]{64}$/.test(policyRevision));
  const before = tools.map((tool,index) => {
    const [start,finish,exec] = calls.slice(3*index,3*index+3);
    requireProof([start,finish,exec].every(row => row.callId && row.callId === start.callId &&
      row.tool === 'editor_call') && start.type === 'work_call_start' && start.target?.tool === tool &&
      start.status === 'running' && finish.type === 'work_call_finish' && finish.status === 'ok' &&
      [start,finish].every(row => row.actor === 'app-agent' && row.session === session &&
        row.policyRevision === policyRevision) && exec.type === 'exec' && exec.changed === false &&
      exec.status === 'ok' && exec.risk === 'read' && (exec.operation === undefined || exec.operation === tool));
    const data = JSON.parse(finish.result);
    requireProof(data?.tool === tool && data.write === false &&
      fields[tool].every(field => data[field] !== undefined && data[field] !== null));
    return data;
  });
  const steps = tools.map(tool => ({editor,tool}));
  async function checkSession() {
    requireProof(current());
    const plan = await invoke('editor_plan_sessions', {steps,includeRevision:true});
    requireProof(current() && plan.sessions?.[editor] === session && plan.policyRevision === policyRevision);
  }
  requireProof(current() && (await invoke('ontology_check_plan',{plan:{steps}}))?.conforms === true);
  await checkSession();
  const measured = [];
  // Bracket Blender statistics with the file and scene identity. The bridge
  // session alone does not disambiguate two files opened in the same process.
  for (const index of blender ? [0,1,0] : [0]) {
    const tool = tools[index];
    requireProof(current());
    const data = await invoke('editor_call_planned',{editor,tool,arguments:{},session,policyRevision});
    requireProof(current() && data?.tool === tool && data.write === false &&
      fields[tool].every(field => data[field] === before[index][field]));
    measured[index] = data;
  }
  await checkSession();
  // Only return a digest of identities (including paths) and measurements.
  const signature = [operationId,turnId,chatKey,session,policyRevision,
    ...tools.map((tool,i) => [tool,...fields[tool].map(key => measured[i][key])])];
  const bytes = new TextEncoder().encode(JSON.stringify(signature));
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
  const revision = Array.from(hash,b => b.toString(16).padStart(2,'0')).join('');
  requireProof(current());
  return {operationId,turnId,projectId,challenge,revision,operation:args.tool,
    count:blender ? measured[1].meshes : measured[0].actors};
}
