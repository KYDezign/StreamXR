// Живой бэклог: чистые операции над содержимым backlog.json (без доступа к файлам).
// Формат совместим с backlog.py: { tasks: [{id,title,pri,zone,deps,status,note,why}], resume: {file,line,note}, log: [...] }.
import { sameMessage } from './chatSessions.js';

export const PRI = ['P0', 'P1', 'P2', 'P3', 'P4'];
export const PRI_NAMES = { P0: 'сейчас', P1: 'основа', P2: 'далее', P3: 'позже', P4: 'в конце' };
export const STATUSES = ['todo', 'doing', 'done', 'blocked'];
export const STATUS_NAMES = { todo: 'не начата', doing: 'в работе', done: 'готово', blocked: 'заблокирована' };

export function normDb(d) {
  const db = d && typeof d === 'object' ? d : {};
  if (!Array.isArray(db.tasks)) db.tasks = [];
  if (!db.resume || typeof db.resume !== 'object') db.resume = {};
  if (!Array.isArray(db.log)) db.log = [];
  for (const t of db.tasks) {
    if (!Array.isArray(t.deps)) t.deps = [];
    if (typeof t.note !== 'string') t.note = '';
    if (typeof t.why !== 'string') t.why = '';
  }
  return db;
}

export const mapOf = (db) => Object.fromEntries((db.tasks || []).map((t) => [t.id, t]));
export const waitingOf = (t, m) => (t.deps || []).filter((x) => m[x]?.status !== 'done');

export function nextReadyTask(db) {
  const m = mapOf(db);
  const priority = (t) => PRI.includes(t.pri) ? PRI.indexOf(t.pri) : PRI.length;
  const planned = [db.execution?.current, ...(Array.isArray(db.execution?.next) ? db.execution.next : [])]
    .map((id) => m[id]).filter((task) => task && task.status !== 'done');
  if (planned.length) {
    return planned.find((task) => ['todo', 'doing'].includes(task.status) && !waitingOf(task, m).length) || null;
  }
  return db.tasks
    .filter((t) => ['todo', 'doing'].includes(t.status) && !waitingOf(t, m).length)
    .sort((a, b) => priority(a) - priority(b) || Number(b.status === 'doing') - Number(a.status === 'doing'))[0] || null;
}

export function stateOf(t, m) {
  if (t.status === 'done') return 'готово';
  if (t.status === 'blocked') return 'заблокирована: ' + (t.why || 'причина не указана');
  const w = waitingOf(t, m);
  if (w.length) return 'ждёт ' + w.join(', ');
  return t.status === 'doing' ? 'в работе' : 'готова к старту';
}

// A complete card command can be answered from the selected project's own backlog.
export function requestedTaskCard(text) {
  const match = String(text ?? '').trim().match(/^(?:\/задача|(?:покажи|открой|прочитай)\s+(?:задачу|карточку(?:\s+задачи)?)|статус\s+задачи)\s+(B[0-9]+)[.!?]?$/iu);
  return match?.[1].toUpperCase() || '';
}

export function describeTask(db, id) {
  const tasks = mapOf(db);
  const task = Object.hasOwn(tasks, id) && tasks[id];
  if (!task) throw new Error('Нет задачи ' + id + '.');
  return [
    '[' + task.id + '] ' + task.title,
    'Статус · ' + (STATUS_NAMES[task.status] || 'неизвестен') + ' (' + (task.status || 'не задан') + ')',
    'Доступность · ' + stateOf(task, tasks),
    [task.pri, task.zone].filter(Boolean).join(' · '),
    task.deps?.length && 'Зависит от · ' + task.deps.join(', '),
    task.note,
    task.evidence && 'Проверено · ' + task.evidence,
  ].filter(Boolean).join('\n');
}

export function summary(db) {
  const c = { total: db.tasks.length, done: 0, doing: 0, blocked: 0, todo: 0, ready: 0 };
  const m = mapOf(db);
  for (const t of db.tasks) {
    c[STATUSES.includes(t.status) ? t.status : 'todo'] += 1;
    if ((t.status === 'todo' || t.status === 'doing') && !waitingOf(t, m).length) c.ready += 1;
  }
  return c;
}

function wouldCycle(db, id, deps) {
  const m = mapOf(db);
  const seen = new Set();
  const stack = [...deps];
  while (stack.length) {
    const x = stack.pop();
    if (x === id) return true;
    if (seen.has(x)) continue;
    seen.add(x);
    for (const y of (m[x] && m[x].deps) || []) stack.push(y);
  }
  return false;
}

export const backlogTitleKey = (title) => String(title || '').trim().replace(/\s+/g, ' ').toLowerCase();

function normalizePriority(value) {
  const normalized = String(value ?? '').trim().toUpperCase();
  const pri = /^[0-4]$/.test(normalized) ? 'P' + normalized : normalized;
  if (!PRI.includes(pri)) throw new Error('Приоритет: P0–P4 или целое число от 0 до 4.');
  return pri;
}

function cleanDeps(db, id, deps) {
  const refs = (Array.isArray(deps) ? deps : String(deps || '').split(','))
    .map((value) => String(value).trim()).filter(Boolean);
  const byId = new Map((db.tasks || []).map((task) => [task.id, task]));
  const list = (refs || []).map((ref) => {
    if (byId.has(ref)) return ref;
    const matches = (db.tasks || []).filter((task) => backlogTitleKey(task.title) === backlogTitleKey(ref));
    if (matches.length === 1) return matches[0].id;
    if (matches.length > 1) throw new Error(`Неоднозначная зависимость «${ref}». Укажите ID: ${(matches || []).map((task) => task.id).join(', ')}.`);
    throw new Error(`Нет задачи для зависимости «${ref}». Передайте ID из backlog.list_tasks или точное название существующей задачи.`);
  });
  if (id && list.includes(id)) throw new Error('Задача не может зависеть от самой себя.');
  if (id && wouldCycle(db, id, list)) throw new Error('Такая зависимость создаёт цикл.');
  return [...new Set(list)];
}

function addLog(db, by, op, id, note) {
  db.log.push({ ts: new Date().toISOString().slice(0, 19).replace('T', ' '), by: by || 'stream', op, id: id || '', note: note || '' });
  if (db.log.length > 200) db.log = db.log.slice(-200);
}

export function nextId(db) {
  const archived = Array.isArray(db.archives) ? db.archives.flatMap((entry) => entry.tasks || []) : [];
  const nums = [...db.tasks, ...archived].map((t) => /^B(\d+)$/.exec(t.id)).filter(Boolean).map((m) => Number(m[1]));
  return 'B' + String(Math.max(0, ...nums) + 1).padStart(2, '0');
}

export function addTask(db, a, by) {
  const title = String(a.title || '').trim();
  if (!title) throw new Error('Нужно название задачи (title).');
  const pri = a.pri == null || a.pri === '' ? 'P2' : normalizePriority(a.pri);
  const id = nextId(db);
  const deps = cleanDeps(db, null, a.deps);
  db.tasks.push({ id, title, pri, zone: String(a.zone || 'release').trim() || 'release', deps, status: 'todo', note: String(a.note || ''), why: '', ...(a.origin ? { origin: a.origin } : {}) });
  addLog(db, by, 'add', id, title);
  return id;
}

export function enqueueTask(db, args, by) {
  const title = String(args.title ?? '').trim();
  if (!title) throw new Error('Нужно название задачи (title).');
  const key = backlogTitleKey(title);
  const existing = db.tasks.find(task => args.origin ? sameMessage(args.origin,task.origin) : task.status !== 'done' && backlogTitleKey(task.title) === key);
  if (existing) return { id: existing.id, status: existing.status, created: false };
  return { id: addTask(db, { ...args, title }, by), status: 'todo', created: true };
}

export function updateTask(db, id, patch, by) {
  if (!patch || !['title', 'pri', 'zone', 'note', 'deps'].some((key) => patch[key] !== undefined)) {
    throw new Error('Для update_task укажи поле изменения: title, pri, zone, note или deps. Для заметки передай note с полным новым текстом. Один id не изменяет задачу.');
  }
  const t = mapOf(db)[id];
  if (!t) throw new Error('Нет задачи ' + id + '.');
  const changed = [];
  if (patch.title !== undefined) {
    const v = String(patch.title).trim();
    if (!v) throw new Error('Название не может быть пустым.');
    if (v !== t.title) { t.title = v; changed.push('название'); }
  }
  if (patch.pri !== undefined) {
    const v = normalizePriority(patch.pri);
    if (v !== t.pri) { t.pri = v; changed.push('приоритет ' + v); }
  }
  if (patch.zone !== undefined && String(patch.zone).trim() && patch.zone !== t.zone) { t.zone = String(patch.zone).trim(); changed.push('зона'); }
  if (patch.note !== undefined && String(patch.note) !== t.note) { t.note = String(patch.note); changed.push('заметка'); }
  if (patch.deps !== undefined) {
    const d = cleanDeps(db, id, patch.deps);
    if (d.join() !== t.deps.join()) { t.deps = d; changed.push('зависимости'); }
  }
  if (!changed.length) return 'Без изменений.';
  addLog(db, by, 'update', id, changed.join(', '));
  return 'Изменено: ' + changed.join(', ') + '.';
}

export function setStatus(db, id, status, why, by, force, evidence = '') {
  const m = mapOf(db);
  const t = m[id];
  if (!t) throw new Error('Нет задачи ' + id + '.');
  if (!STATUSES.includes(status)) throw new Error('Статус из: ' + STATUSES.join(', '));
  if ((status === 'doing' || status === 'done') && !force) {
    const w = waitingOf(t, m);
    if (w.length) throw new Error('Нельзя сменить статус ' + id + ': сначала проверьте зависимости ' + w.join(', ') + '.');
  }
  if (status === 'blocked' && !String(why || '').trim()) throw new Error('Для статуса blocked нужна причина (why).');
  if (status === 'done' && t.status === 'done' && t.evidence && evidence && t.evidence !== evidence) {
    throw new Error('У задачи уже есть проверенный результат. Для новой приёмки сначала откройте задачу снова.');
  }
  if (t.status === status && (status !== 'blocked' || t.why === String(why || ''))
      && (status !== 'done' || !evidence || evidence === t.evidence)) return 'Без изменений.';
  t.status = status;
  t.why = status === 'blocked' ? String(why).trim() : '';
  if (status === 'done' && evidence) t.evidence = evidence;
  else if (status !== 'done') { delete t.evidence; delete t.verification; }
  addLog(db, by, 'status', id, status + (t.why ? ': ' + t.why : '') + (evidence ? '. Проверено: ' + evidence : ''));
  return id + ': ' + stateOf(t, m);
}

export function removeTask(db, id, by) {
  const t = mapOf(db)[id];
  if (!t) throw new Error('Нет задачи ' + id + '.');
  db.tasks = (db.tasks || []).filter((x) => x.id !== id);
  let fixed = 0;
  for (const x of db.tasks) {
    if (x.deps.includes(id)) { x.deps = (x.deps || []).filter((y) => y !== id); fixed += 1; }
  }
  addLog(db, by, 'remove', id, t.title);
  return 'Удалена ' + id + (fixed ? '; убрана из зависимостей у задач: ' + fixed : '') + '.';
}

export function setExecutionPlan(db, a, by) {
  const requested = String(a.current || '').trim();
  const queue = Array.isArray(a.next) ? a.next : String(a.next || '').split(',');
  const ids = [requested, ...queue].map((id) => String(id).trim()).filter(Boolean);
  const tasks = new Map((db.tasks || []).map((task) => [task.id, task]));
  const ordered = new Set();
  const visiting = new Set();
  function include(id, explicit = false) {
    if (ordered.has(id)) return;
    if (visiting.has(id)) throw new Error('Циклическая зависимость в плане: ' + id);
    const task = tasks.get(id);
    if (!task) throw new Error('Нет задачи ' + id);
    if (!explicit && task.status === 'done') return;
    if (['done', 'blocked'].includes(task.status)) throw new Error('Задача недоступна: ' + id);
    visiting.add(id);
    for (const dependency of task.deps) include(dependency);
    visiting.delete(id);
    ordered.add(id);
  }
  for (const id of ids) include(id, true);
  const next = [...ordered];
  const current = requested ? next.shift() : '';
  if (db.execution?.current === current && JSON.stringify(db.execution.next) === JSON.stringify(next)
      && (!current || tasks.get(current).status === 'doing')) return 'Без изменений. План уже сохранён.';
  if (current) setStatus(db, current, 'doing', '', by, false);
  db.execution = { current, next, updated: new Date().toISOString() };
  addLog(db, by, 'execution', current, next.join(', '));
  return 'План сохранён. Сейчас: ' + (current || 'не выбрана') + '. Далее: ' + (next.join(', ') || 'нет');
}

export function setResume(db, a, by) {
  db.resume = { file: String(a.file || ''), line: Number(a.line) || 0, note: String(a.note || '') };
  addLog(db, by, 'resume', '', db.resume.note || db.resume.file);
  return 'Точка продолжения записана.';
}

export function findTasks(db, q) {
  const m = mapOf(db);
  let r = db.tasks;
  if (q.status === 'open') r = (r || []).filter((t) => t.status !== 'done');
  else if (q.status) r = (r || []).filter((t) => t.status === q.status);
  if (q.pri) r = (r || []).filter((t) => t.pri === String(q.pri).toUpperCase());
  if (q.zone) r = (r || []).filter((t) => t.zone === q.zone);
  if (q.query) {
    const s = String(q.query).toLowerCase();
    r = (r || []).filter((t) => (t.id + ' ' + t.title + ' ' + t.note).toLowerCase().includes(s));
  }
  return (r || []).map((t) => ({ t, state: stateOf(t, m) }));
}

export const taskLine = (t, state) => `[${t.id}] ${t.pri} ${t.title} (зона ${t.zone || 'не указана'}${t.deps?.length ? ', после ' + t.deps.join(', ') : ''}) — ${state}${t.note ? '. Заметка: ' + t.note : ''}`;
