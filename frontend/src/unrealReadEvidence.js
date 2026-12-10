function pathKey(path) {
  return typeof path === 'string' ? path.replaceAll('\\', '/').toLowerCase() : '';
}

// Read the operation from this step only. A dependency description can mention other tools.
export function unrealStepTool(step) {
  const text = [step?.title, step?.note?.split('Проверка:')[0]].join(' ');
  const connect = /\beditor_connect\b/u.test(text);
  const read = /\bue_session\b/u.test(text);
  if (connect === read) return null;
  return connect ? 'editor_connect' : 'ue_session';
}

export function unrealReadEvidence({ step, call, result, session, tasks, prompt }) {
  if (call.connector !== 'editors' || call.arguments?.editor !== 'unreal' ||
      !['todo', 'doing'].includes(step?.status) || step.waiting?.length || !result) return null;
  const operation = unrealStepTool(step);
  const connect = operation === 'editor_connect';
  if (connect ? call.tool !== 'editor_connect' || result.connected !== true || result.editor !== 'unreal'
              : operation !== 'ue_session' || call.tool !== 'editor_call' || call.arguments.tool !== 'ue_session') return null;
  const data = connect ? result.data : result;
  const sid = connect ? result.session : session;
  if (!sid || data?.tool !== 'ue_session' || data.write !== false || !data.level?.startsWith('/') ||
      !pathKey(data.project).endsWith('.uproject') || !data.engine || !Number.isInteger(data.actors)) return null;
  const project = pathKey(data.project);
  const dependencies = tasks.filter(row => step.deps.includes(row.id) && unrealStepTool(row) === 'editor_connect');
  if (dependencies.some(row => row.status !== 'done' || row.verification?.session !== sid ||
      pathKey(row.verification?.project) !== project)) return null;
  if (connect && (pathKey(call.arguments.project) !== project ||
      !result.steps?.some(row => row.step === 'проект редактора' && row.ok === true))) return null;
  if (!dependencies.length && !pathKey(step.title + ' ' + step.note + ' ' + prompt).includes(project)) return null;
  return { operation, session: sid, project: data.project, level: data.level, actors: data.actors, engine: data.engine };
}
