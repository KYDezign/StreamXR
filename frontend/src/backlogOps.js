// Живой бэклог: чистые операции над содержимым backlog.json (без доступа к файлам).
// Формат совместим с backlog.py: { tasks: [{id,title,pri,zone,deps,status,note,why}], resume: {file,line,note}, log: [...] }.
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

export const mapOf = (db) => Object.fromEntries(db.tasks.map((t) => [t.id, t]));
export const waitingOf = (t, m) => (t.deps || []).filter((x) => m[x] && m[x].status !== 'done');

export function stateOf(t, m) {
  if (t.status === 'done') return 'готово';
  if (t.status === 'blocked') return 'заблокирована: ' + (t.why || 'причина не указана');
  const w = waitingOf(t, m);
  if (w.length) return 'ждёт ' + w.join(', ');
  return t.status === 'doing' ? 'в работе' : 'готова к старту';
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

function cleanDeps(db, id, deps) {
  const list = (Array.isArray(deps) ? deps : String(deps || '').split(','))
    .map((x) => String(x).trim()).filter(Boolean);
  const m = mapOf(db);
  const miss = list.filter((x) => !m[x]);
  if (miss.length) throw new Error('Нет задач для зависимости: ' + miss.join(', '));
  if (id && list.includes(id)) throw new Error('Задача не может зависеть от самой себя.');
  if (id && wouldCycle(db, id, list)) throw new Error('Такая зависимость создаёт цикл.');
  return [...new Set(list)];
}

function addLog(db, by, op, id, note) {
  db.log.push({ ts: new Date().toISOString().slice(0, 19).replace('T', ' '), by: by || 'stream', op, id: id || '', note: note || '' });
  if (db.log.length > 200) db.log = db.log.slice(-200);
}

export function nextId(db) {
  const nums = db.tasks.map((t) => /^B(\d+)$/.exec(t.id)).filter(Boolean).map((m) => Number(m[1]));
  return 'B' + String(Math.max(0, ...nums) + 1).padStart(2, '0');
}

export function addTask(db, a, by) {
  const title = String(a.title || '').trim();
  if (!title) throw new Error('Нужно название задачи (title).');
  const pri = a.pri ? String(a.pri).toUpperCase() : 'P2';
  if (!PRI.includes(pri)) throw new Error('Приоритет из: ' + PRI.join(', '));
  const id = nextId(db);
  const deps = cleanDeps(db, null, a.deps);
  db.tasks.push({ id, title, pri, zone: String(a.zone || 'release').trim() || 'release', deps, status: 'todo', note: String(a.note || ''), why: '' });
  addLog(db, by, 'add', id, title);
  return id;
}

export function updateTask(db, id, patch, by) {
  const t = mapOf(db)[id];
  if (!t) throw new Error('Нет задачи ' + id + '.');
  const changed = [];
  if (patch.title !== undefined) {
    const v = String(patch.title).trim();
    if (!v) throw new Error('Название не может быть пустым.');
    if (v !== t.title) { t.title = v; changed.push('название'); }
  }
  if (patch.pri !== undefined) {
    const v = String(patch.pri).toUpperCase();
    if (!PRI.includes(v)) throw new Error('Приоритет из: ' + PRI.join(', '));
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

export function setStatus(db, id, status, why, by, force) {
  const m = mapOf(db);
  const t = m[id];
  if (!t) throw new Error('Нет задачи ' + id + '.');
  if (!STATUSES.includes(status)) throw new Error('Статус из: ' + STATUSES.join(', '));
  if (status === 'doing' && !force) {
    const w = waitingOf(t, m);
    if (w.length) throw new Error('Нельзя начать ' + id + ': сначала закройте ' + w.join(', ') + '.');
  }
  if (status === 'blocked' && !String(why || '').trim()) throw new Error('Для статуса blocked нужна причина (why).');
  t.status = status;
  t.why = status === 'blocked' ? String(why).trim() : '';
  addLog(db, by, 'status', id, status + (t.why ? ': ' + t.why : ''));
  return id + ': ' + stateOf(t, m);
}

export function removeTask(db, id, by) {
  const t = mapOf(db)[id];
  if (!t) throw new Error('Нет задачи ' + id + '.');
  db.tasks = db.tasks.filter((x) => x.id !== id);
  let fixed = 0;
  for (const x of db.tasks) {
    if (x.deps.includes(id)) { x.deps = x.deps.filter((y) => y !== id); fixed += 1; }
  }
  addLog(db, by, 'remove', id, t.title);
  return 'Удалена ' + id + (fixed ? '; убрана из зависимостей у задач: ' + fixed : '') + '.';
}

export function setResume(db, a, by) {
  db.resume = { file: String(a.file || ''), line: Number(a.line) || 0, note: String(a.note || '') };
  addLog(db, by, 'resume', '', db.resume.note || db.resume.file);
  return 'Точка продолжения записана.';
}

export function findTasks(db, q) {
  const m = mapOf(db);
  let r = db.tasks;
  if (q.status === 'open') r = r.filter((t) => t.status !== 'done');
  else if (q.status) r = r.filter((t) => t.status === q.status);
  if (q.pri) r = r.filter((t) => t.pri === String(q.pri).toUpperCase());
  if (q.zone) r = r.filter((t) => t.zone === q.zone);
  if (q.query) {
    const s = String(q.query).toLowerCase();
    r = r.filter((t) => (t.id + ' ' + t.title + ' ' + t.note).toLowerCase().includes(s));
  }
  return r.map((t) => ({ t, state: stateOf(t, m) }));
}

export const taskLine = (t, state) => `[${t.id}] ${t.pri} ${t.title} (зона ${t.zone}${t.deps.length ? ', после ' + t.deps.join(', ') : ''}) — ${state}${t.note ? '. Заметка: ' + t.note : ''}`;