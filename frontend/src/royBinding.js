// Снимок привязки живёт только в окне. Пути остаются в памяти, модель и архив их не получают.
export const REQUEST_TTL = 15 * 60 * 1000;
export const REPEAT_REQUEST = 'Связь с исходной просьбой потеряна. Повторите просьбу целиком и укажите проект.';
const keyOf = p => p ? 'project:' + p.id : 'personal';
const identity = p => p ? [p.id, p.name, p.path ?? null] : null;
const usable = value => typeof value === 'string' && value.trim().length > 0;
const fields = ['goal_id', 'request_id', 'project_key', 'chat_id', 'requested_at', 'view_id'];

export function royViewKey(chatId, current, projects) {
  return JSON.stringify([chatId, identity(current), projects.map(identity)]);
}

export function royView(chatId, current, projects, viewId = crypto.randomUUID()) {
  return Object.freeze({ chat_id:chatId, project_key:keyOf(current), view_id:viewId,
    snapshot:royViewKey(chatId,current,projects) });
}

export function sameRoyView(view, chatId, current, projects) {
  return !!view && usable(view.view_id) && usable(chatId) && view.chat_id === chatId &&
    view.project_key === keyOf(current) && view.snapshot === royViewKey(chatId,current,projects);
}

const words = line => String(line ?? '').normalize('NFKC').toLowerCase()
  .split(/[^\p{L}\p{N}]+/u).filter(Boolean).join(' ');
const mentions = (name, line) => !!words(name) && (' ' + words(line) + ' ').includes(' ' + words(name) + ' ');

// Для обычных русских склонений принимаем только полное название с другим окончанием.
// Любое слово из старой переписки или частичное совпадение внутри другого имени не годится.
function named(project, text) {
  if (mentions(project.name, text)) return true;
  const name = words(project.name);
  if (!/[а-яё]{4,}$/u.test(name)) return false;
  const stem = name.replace(/(?:ия|ая|ый|ий|ой|а|я|ь|о|е)$/u, '');
  return stem.length >= 3 && ['е','а','у','ом','ем','и','ы','ой','ю','ии','ию','ую','ого','ому','ым','им']
    .some(end => mentions(stem + end, text));
}

function mentioned(projects, text) {
  return projects.filter(p => named(p,text));
}

export const targetConflict = (projects, target, text) => mentioned(projects,text).some(p => p.id !== target.id);

export function targetNamed(projects, target, text) {
  const candidates = mentioned(projects, text);
  return candidates.length === 1 && candidates[0].id === target.id;
}

export function requestBinding(view, id, text, projects, time = Date.now()) {
  const named = mentioned(projects,text);
  const target = named.length === 1 ? keyOf(named[0]) : named.length ? 'ambiguous' : view.project_key;
  return Object.freeze({request_id:id, project_key:target, chat_id:view.chat_id, goal_id:null,
    requested_at:time, view_id:view.view_id});
}

export function requestLive(row, view, now = Date.now()) {
  return !!view && row?.goal_id === null && usable(row.request_id) && usable(row.project_key) && usable(row.chat_id) &&
    usable(row.view_id) && row.chat_id === view.chat_id && row.view_id === view.view_id &&
    Number.isSafeInteger(row.requested_at) && row.requested_at > 0 &&
    now >= row.requested_at && now - row.requested_at < REQUEST_TTL;
}

function royMessage(row) {
  return row && ['user','assistant'].includes(row.role) && usable(row.id) &&
    (row.engine === 'ollama' || (row.role === 'assistant' && row.engine === 'roy-mcp' &&
      ['qwen','codex'].includes(row.workerProvider))) && row.privateTurn === true && usable(row.content) &&
    !row.royDiscarded && !sensitiveRoy(row.content) && !row.images?.length && !row.drawing && !row.mcpChat && !row.mcpSource && !row.noticeClient;
}

export function boundHistory(rows, view, now = Date.now()) {
  const roots = new Map();
  return rows.slice(Math.max(0,rows.findLastIndex(row=>row?.royBoundary))).filter(row => {
    if (row?.royContext && row.expires_at != null && !(row.expires_at > now)) return false;
    if (!royMessage(row) || !requestLive(row,view,now) || !Number.isSafeInteger(row.time) ||
        row.time < row.requested_at || row.time > now) return false;
    if (row.id === row.request_id && row.time === row.requested_at &&
        (row.role === 'user' || row.royContext === true)) roots.set(row.id, row);
    const root = roots.get(row.request_id);
    return root && fields.every(field => root[field] === row[field]);
  });
}

// Вся цепочка уточнений должна непосредственно следовать за исходной просьбой.
// Если между ними были другие сообщения, восстановление цепочки по сходству запрещено.
export function clarification(rows, view, now = Date.now()) {
  const last = rows.at(-1);
  if (last?.royClarify !== true || !requestLive(last,view,now)) return null;
  const start = rows.findIndex(row => row?.id === last.request_id);
  if (start < 0 || (rows.length - start) % 2 !== 0) return null;
  const chain = rows.slice(start);
  if (boundHistory(chain,view,now).length !== chain.length || chain[0].time !== last.requested_at ||
      new Set(chain.map(row => row.id)).size !== chain.length) return null;
  const messages = [];
  for (const [i,row] of chain.entries()) {
    if (row.royContext || fields.some(field => row[field] !== last[field]) ||
        (i && row.time < chain[i-1].time)) return null;
    if (i % 2 === 0) {
      if (row.role !== 'user') return null;
      messages.push(row.content);
    } else if (row.role !== 'assistant' || !row.royClarify) return null;
  }
  return {binding:Object.freeze(Object.fromEntries(fields.map(field => [field,last[field]]))),
    messages, previous:messages.join('\n\nУточнение пользователя\n'), question:last.content};
}

export function allowedClarification(pending, view, target, text, projects) {
  if (!pending || !requestLive(pending.binding,view) || !target ||
      projects.filter(p => p.id === target.id).length !== 1 ||
      !projects.some(p => JSON.stringify(identity(p)) === JSON.stringify(identity(target)))) return false;
  if (![...pending.messages.slice(1),text].every(line=>projectReply(line,projects))) return false;
  const chosen = keyOf(target);
  const named = mentioned(projects, text);
  if (named.length && (named.length !== 1 || named[0].id !== target.id)) return false;
  if (view.project_key !== 'personal' && view.project_key !== chosen) return false;
  const prior = pending.messages.flatMap(line => mentioned(projects,line));
  if (prior.some(p => p.id !== target.id)) return false;
  if (pending.binding.project_key === 'personal') {
    return view.project_key === 'personal' && (named.length === 1 || prior.length > 0);
  }
  return pending.binding.project_key === chosen;
}

export function boundQuotes(history, view, target, projects, now = Date.now()) {
  if (!sameRoyView(view, view?.chat_id, null, projects) ||
      !projects.some(p => JSON.stringify(identity(p)) === JSON.stringify(identity(target)))) return [];
  const clarificationIds = new Set(history.filter(m => m?.royClarify).map(m => m.request_id));
  return boundHistory(history,view,now).slice(-12).filter(m => m.role === 'user' && !m.royContext &&
    m.id === m.request_id && !clarificationIds.has(m.request_id) && m.project_key === keyOf(target) &&
    targetNamed(projects,target,m.content) && !privateExcerpt(m.content));
}


// Распознаём типовые секреты до записи чата и отправки модели. Выжимка консервативнее:
// в неё не идут также ссылки, пути, телефоны и сообщения с уже скрытыми фрагментами.
export function sensitiveRoy(line) {
  return /(?:\S+@\S+|\*{3}|\b(?:token|secret|password|passwd|api[_-]?key|authorization|bearer|private[ _-]?key|credential[s]?)\b|парол[ьяюе]|токен|секрет(?:ный|ная|ы|\s*[:=])|(?:ключ|код)\s*(?:доступа|[:=])|скрыт[оа]?[\]›>]|(?:^|\s)(?:sk-|gh[pousr]_|glpat-|xox[baprs]-|github_pat_|AKIA|eyJ)\S{8,}|\d{6,}:[\w-]{16,}|(?=[a-z0-9_=-]*\d)(?=[a-z0-9_=-]*[a-z])[a-z0-9_=-]{32,}|[a-z]:[\\/]users[\\/]|\/(?:home|Users)\/)/iu.test(line);
}

export const privateExcerpt = line => sensitiveRoy(line) ||
  /(?:https?:\/\/|[a-z]:[\\/]|(?:\d[ ().+-]*){10}|[a-z0-9_-]{30,}|[^\s]+=[^\s]+|секрет|почта|телефон)/iu.test(line);

export function cancelRoy(text) {
  return /(?:^|[\s,;.!?])(?:\/(?:cancel|stop)(?:@\w+)?|отмена|отмени(?:ть|те)?|стоп|останови(?:ть|те)?|не надо|не запускай|не выполняй|забудь)(?=$|[\s,;.!?])/iu.test(text);
}

export const newRoyTopic = text =>
  /(?:^|[\s,;.!?])(?:другая тема|новая тема|сменим тему|сменить тему|начнём заново|начнем заново|другой вопрос|новый вопрос|новая задача|вместо этого)(?=$|[\s,:;.!?])/iu.test(text);

// Нельзя делегировать модели решение, что произвольный новый текст продолжает поручение.
// Допускаем только название, указатель места и ограниченный словарь уточнений объёма.
export function projectReply(text, projects) {
  if (text.length > 200 || sensitiveRoy(text) || cancelRoy(text) || newRoyTopic(text)) return false;
  const names = mentioned(projects,text);
  if (names.length > 1) return false;
  let reply = words(text).replace(/^(?:(?:да|именно|это|в|во|по|для|проект|проекте|проекта|проекту) )+/u,'');
  if (names.length) {
    const parts = reply.split(' ');
    const count = words(names[0].name).split(' ').length;
    if (!named(names[0],parts.slice(0,count).join(' '))) return false;
    reply=parts.slice(count).join(' ');
    if (!reply) return true;
  }
  return /^(?:только чтение|только прочитать|без изменений|ничего не меняй|только название|только статус|только список|только заголовок|только описание|текущем проекте|этом проекте)$/u.test(reply);
}

export function royInput(rows,view,text,projects,now = Date.now()) {
  const prior = clarification(rows,view,now);
  const cancel = cancelRoy(text);
  const invalid = !!rows.at(-1)?.royClarify && !prior;
  const reset = cancel || invalid || newRoyTopic(text) || (!!prior && !projectReply(text,projects));
  return {pending:reset ? null : prior, history:reset ? [] : rows, reset, invalid, cancel};
}

// Отдельная неизменяемая привязка получателя. Исходная привязка остаётся в личном чате.
export function projectRequest(binding, source, destination, target, text, projects, pending) {
  if (!target || !requestLive(binding,source) ||
      !sameRoyView(destination,destination?.chat_id,target,projects) ||
      !destination.chat_id.startsWith(target.id+':dev:roy-') ||
      projects.filter(p=>p.id===target.id).length !== 1 ||
      !projects.some(p=>JSON.stringify(identity(p))===JSON.stringify(identity(target))) ||
      cancelRoy(text) || sensitiveRoy(text)) return null;
  const chosen = keyOf(target);
  if (binding.project_key !== chosen && binding.project_key !== 'personal') return null;
  if (pending) {
    if (!allowedClarification(pending,source,target,text,projects) ||
        fields.some(k=>pending.binding[k] !== binding[k])) return null;
  } else if (source.project_key !== chosen || mentioned(projects,text).length) {
    if (!targetNamed(projects,target,text)) return null;
  }
  return Object.freeze({...binding, project_key:chosen, chat_id:destination.chat_id, view_id:destination.view_id});
}

export function dispatchLive(assignment) {
  const {request, binding, nextView, sourceView} = assignment;
  return requestLive(binding,sourceView) && requestLive(request,nextView) &&
    request.project_key === nextView.project_key && request.project_key === 'project:' + assignment.projectId &&
    request.request_id === binding.request_id && request.requested_at === binding.requested_at &&
    request.chat_id === assignment.key;
}
