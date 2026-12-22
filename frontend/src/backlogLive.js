// Живой бэклог в собственном хранилище приложения.
// Перенос в разработку выполняется снимком, без обращения к исходникам во время работы.
import { invoke } from '@tauri-apps/api/core';
import {
  normDb, backlogTitleKey, addTask, enqueueTask, updateTask, setStatus, removeTask, setResume, findTasks, taskLine, describeTask, mapOf, stateOf, summary, nextReadyTask, setExecutionPlan,
} from './backlogOps';
import { extractFigmaDocumentName, isContextualRevision } from './pipeline';

// Бэклог хранится в профиле СТРИМа; папка проекта служит только идентификатором.
const LOG_NAME = 'backlog_log.json';
let pendingMutation = Promise.resolve();
const norm = (p) => String(p || '').replace(/\\/g, '/').replace(/\/+$/, '');
export async function findRoot() { return 'project:streamxr'; }

export async function readDb(root) {
  const r = norm(root) || await findRoot();
  const text = await invoke('sx_project_read', { projectRoot: r, name: 'backlog.json' });
  const db = normDb(JSON.parse(text));
  db.log = [];
  return { root: r, db, raw: text };
}

export async function createProjectBacklog(root) {
  const projectRoot = norm(root) || await findRoot();
  await invoke('sx_project_write', { projectRoot, name: 'backlog.json', content: '{"tasks":[],"resume":{}}', expectedContent: null });
  window.dispatchEvent(new Event('streamxr-backlog'));
}

export async function readLog(root) {
  try { return JSON.parse(await invoke('sx_project_read', { projectRoot: norm(root) || await findRoot(), name: LOG_NAME })); }
  catch (error) { if (/os error 2\b/i.test(String(error))) return []; throw error; }
}

async function writeFile(path, content, expectedContent, removeTaskId) {
  const split = path.lastIndexOf('/');
  await invoke('sx_project_write', { projectRoot: path.slice(0, split), name: path.slice(split + 1), content, expectedContent, removeTaskId });
}

export function normalizeApprovedWork(draft) {
  if (!draft || typeof draft.goal !== 'string' || !draft.goal.trim() || !Array.isArray(draft.steps)
      || !draft.steps.length || draft.steps.length > 10) throw new Error('Не получен план с целью и конкретными задачами.');
  const steps = new Map();
  const titles = new Set();
  for (const item of draft.steps) {
    const { key, title, pri, deps, source, check, pages = [] } = item || {};
    if (typeof key !== 'string' || !key.trim() || steps.has(key) || typeof title !== 'string' || !title.trim()
        || titles.has(backlogTitleKey(title)) || !/^P[0-4]$/.test(pri) || !Array.isArray(deps)
        || typeof source !== 'string' || !source.trim() || typeof check !== 'string' || !check.trim()
        || !Array.isArray(pages) || pages.length > 12 || pages.some((page) => typeof page !== 'string' || !page.trim() || page.length > 180)) {
      throw new Error('В плане есть задачи без уникального ключа, приоритета, источника или проверки.');
    }
    steps.set(key, { key, title: title.trim().slice(0, 240), pri, deps: [...new Set(deps)], source: source.trim().slice(0, 320), check: check.trim().slice(0, 320), pages: [...new Set((pages || []).map((page) => page.trim()))] });
    titles.add(backlogTitleKey(title));
  }
  const ordered = [];
  const done = new Set();
  for (const step of steps.values()) {
    const missing = step.deps.filter((dep) => !steps.has(dep));
    if (missing.length) throw new Error(`Шаг «${step.key}» ссылается на отсутствующие ключи плана: ${missing.map(String).join(', ')}.`);
  }
  while (ordered.length < steps.size) {
    const ready = [...steps.values()].filter((step) => !done.has(step.key) && step.deps.every((dep) => done.has(dep)))
      .sort((left, right) => left.pri.localeCompare(right.pri));
    if (!ready.length) throw new Error('Циклическая зависимость между шагами: '
      + [...steps.keys()].filter((key) => !done.has(key)).join(', ') + '.');
    ordered.push(ready[0]);
    done.add(ready[0].key);
  }
  return { goal: draft.goal.trim().slice(0, 600), steps: ordered };
}

function activeApproval(db, key) {
  const saved = db.approvedWork?.find((entry) => entry.key === key);
  if (!saved) return null;
  const ids = new Set((db.tasks || []).map(({ id }) => id));
  return saved.tasks.every(({ id }) => ids.has(id)) ? saved : null;
}

export async function readApprovedProgress(receipt, root) {
  const { db } = await readDb(root);
  const byId = mapOf(db);
  return (receipt.tasks || []).map(({ id, title }) => ({ id, title: byId[id]?.title || title, zone: byId[id]?.zone, note: byId[id]?.note, priority: byId[id]?.pri,
    status: byId[id]?.status || 'missing', deps: byId[id]?.deps || [],
    waiting: (byId[id]?.deps || []).filter((dep) => byId[dep]?.status !== 'done'), evidence: byId[id]?.evidence || '', verification: byId[id]?.verification,
  }));
}

export async function readApprovedWork(key, root) {
  try { return activeApproval((await readDb(root)).db, key); }
  catch (error) { if (/os error 2\b/i.test(String(error))) return null; throw error; }
}

function currentApprovedWork(db) {
  const byId = mapOf(db);
  const queue = [db.execution?.current, ...(db.execution?.next || [])].filter(Boolean);
  const approvals = (db.approvedWork || []).filter(({ key }) => activeApproval(db, key));
  const active = approvals.find(({ key }) => key === db.execution?.approvedKey)
    || (queue || []).map((id) => approvals.findLast(({ tasks }) => tasks.some((task) => task.id === id))).find(Boolean);
  if (!active) return null;
  const alias = isContextualRevision(active.prompt) ? active : null;
  const aliasIds = new Set((alias?.tasks || []).map(({ id }) => id));
  let receipt = active;
  if (alias) {
    receipt = approvals.slice(0, approvals.indexOf(alias)).reverse().find((candidate) => {
      if (isContextualRevision(candidate.prompt)) return false;
      const overlap = (candidate.tasks || []).filter(({ id }) => aliasIds.has(id)).length;
      return overlap > 0 && overlap * 2 >= Math.max(alias.tasks.length, candidate.tasks.length);
    });
    if (!receipt) return null;
  }
  const ids = new Set((receipt.tasks || []).map(({ id }) => id));
  const open = (id) => byId[id] && !['done', 'blocked'].includes(byId[id].status);
  const currentId = queue.find((id) => ids.has(id) && open(id))
    || receipt.tasks.find(({ id }) => open(id))?.id || queue.find((id) => ids.has(id));
  const expectedFile = extractFigmaDocumentName(receipt.prompt);
  let editorScope = null;
  if (!receipt.outputPages?.length && /\bfigma_bridge\./u.test(receipt.detail || '') && !expectedFile) {
    editorScope = approvals.slice(0, approvals.indexOf(receipt)).reverse().find((candidate) =>
      candidate.outputPages?.length && extractFigmaDocumentName(candidate.prompt)
      && candidate.tasks.some(({ id }) => ids.has(id))
      && candidate.outputPages.some((name) => (receipt.detail || '').includes(name))) || null;
  }
  return currentId ? { receipt, current: byId[currentId], alias, editorScope } : null;
}

export async function readCurrentApprovedWork(root) {
  try { return currentApprovedWork((await readDb(root)).db); }
  catch (error) { if (/os error 2\b/i.test(String(error))) return null; throw error; }
}

export function restoreApprovedQueue(expected, root) {
  return mutate((db, by) => {
    const work = currentApprovedWork(db);
    if (!work?.alias || work.receipt.key !== expected.receipt.key || work.alias.key !== expected.alias.key) return false;
    const tasks = mapOf(db);
    const original = new Set((work.receipt.tasks || []).map(({ id }) => id));
    const queue = [...original]
      .filter((id) => !['done', 'blocked'].includes(tasks[id].status));
    if (!queue.length) return false;
    setExecutionPlan(db, { current: queue[0], next: queue.slice(1) }, by);
    db.execution.approvedKey = work.receipt.key;
    const otherTasks = new Set((db.approvedWork || []).filter(({ key, prompt }) => key !== work.alias.key && !isContextualRevision(prompt))
      .flatMap(({ tasks: rows }) => (rows || []).map(({ id }) => id)));
    for (const { id } of work.alias.tasks) {
      if (!otherTasks.has(id) && !original.has(id) && !tasks[id].evidence && ['doing', 'todo'].includes(tasks[id].status)
          && !db.tasks.some((task) => task.deps.includes(id))) {
        setStatus(db, id, 'blocked', 'Повторная задача из запроса на проверку уже согласованного поручения.', by, false);
      }
    }
    return true;
  }, 'stream', root);
}

export function applyApprovedWork({ key, prompt, plan, detail, archiveKey, editor, outputPages = [] }, root) {
  return mutate((db, by) => {
    const previous = activeApproval(db, key);
    if (previous) return previous;
    if (plan.binding) {
      const {id,title}=plan.binding;
      const matches=db.tasks.filter(t=>backlogTitleKey(t.title)===backlogTitleKey(title));
      const task=matches[0];
      if(matches.length!==1 || task.id!==id || !['todo','doing'].includes(task.status) || task.deps.length ||
         db.execution?.current || db.execution?.next?.length || plan.steps.length!==1 || plan.steps[0].title!==title || archiveKey)
        throw Error('Проверьте текущую задачу, очередь и зависимости перед привязкой.');
    }
    if (archiveKey) archiveBacklog(db, by, 'План ' + archiveKey);
    const tasksByKey = new Map();
    for (const step of plan.steps) {
      const deps = (step.deps || []).map((dependency) => tasksByKey.get(dependency));
      const match = db.tasks.find((task) => backlogTitleKey(task.title) === backlogTitleKey(step.title));
      if (match && match.status !== 'done') {
        updateTask(db, match.id, { pri: step.pri, ...(step.zone ? { zone: step.zone } : {}), deps: [...new Set([...match.deps, ...deps])] }, by);
      }
      const id = match?.id || addTask(db, { title: step.title, pri: step.pri, deps, zone: step.zone || 'проект',
        note: `Источник: ${step.source}. Проверка: ${step.check}.` }, by);
      tasksByKey.set(step.key, id);
    }
    const tasks = (plan.steps || []).map((step) => ({ id: tasksByKey.get(step.key), title: step.title, pri: step.pri }));
    const byId = mapOf(db);
    const queue = (tasks || []).map(({ id }) => id).filter((id) => !['done', 'blocked'].includes(byId[id].status));
    if (queue.length) {
      setExecutionPlan(db, { current: queue[0], next: queue.slice(1) }, by);
      db.execution.approvedKey = key;
    }
    const receipt = { key, prompt, detail, tasks, ...(plan.binding ? {binding:plan.binding}:{}), ...(plan.ordered ? { ordered: true } : {}), outputPages, editor, goal: plan.goal, approvedAt: new Date().toISOString() };
    db.approvedWork = [...(db.approvedWork || []).filter((entry) => entry.key !== key), receipt];
    db.log.push({ ts: receipt.approvedAt, by, op: 'approve_plan', id: tasks[0].id, note: plan.goal });
    return receipt;
  }, 'stream', root, true);
}

function friendly(e) {
  const s = String(e);
  if (/только для чтения/.test(s)) return 'Папка проекта открыта только для чтения. Нажмите «Разрешить запись» в разделе «Бэклог проекта» или выдайте запись в «Коннекторы → Доступ к файлам».';
  return s;
}

async function save(root, db, raw) {
  const { log, ...rest } = db;
  const removeTaskId = log.find((item) => item.op === "remove")?.id;
  await writeFile(`${root}/backlog.json`, `${JSON.stringify(rest, null, 1)}\n`, raw, removeTaskId);
  if (log && log.length) {
    try {
      const old = await readLog(root);
      await writeFile(`${root}/${LOG_NAME}`, `${JSON.stringify([...old, ...log].slice(-80), null, 1)}\n`);
    } catch { /* Бэклог уже записан. Сбой вспомогательного журнала не отменяет сохранение. */ }
  }
  // Экспорт в репозиторий выполняется отдельно при подготовке выпуска.
  try { window.dispatchEvent(new Event('streamxr-backlog')); } catch { /* окно недоступно */ }
}

/** Читает свежий файл, применяет правку, записывает. fn(db) возвращает текст результата. */
export function mutate(fn, by = 'user', projectRoot, createIfMissing = false) {
  const operation = pendingMutation.then(async () => {
    const root = projectRoot ? norm(projectRoot) : await findRoot();
    let db;
    let raw = null;
    try {
      ({ db, raw } = await readDb(root));
    } catch (error) {
      if (!projectRoot || !createIfMissing || !/\bos error 2\b/i.test(String(error))) throw error;
      db = normDb({});
    }
    const msg = fn(db, by);
    if (db.log.length) {
      try { await save(root, db, raw); } catch (e) { throw new Error(friendly(e)); }
    }
    return msg;
  });
  pendingMutation = operation.catch(() => {});
  return operation;
}

export function enqueueBacklogTask(root, task, by = 'user') {
  return mutate((db) => enqueueTask(db, task, by), by, root, true);
}

/** Выдать запись в папку проекта (по явному нажатию пользователя). */
export async function enableWrite() {
  await invoke('sx_knowledge_info');
}

// ---------- инструменты для СТРИМ ----------
const obj = (properties, required = []) => ({ type: 'object', properties, required });
const priority = { type: ['string', 'integer'], description: 'P0–P4. Также принимаются числа 0–4 и их строковая запись.' };
const dependsOn = { type: ['string', 'array'], items: { type: 'string' },
  description: 'ID через запятую или массив ID либо точных, однозначных названий уже добавленных задач.' };
export const BACKLOG_TOOLS = [
  { name: 'archive_current', description: 'Сохраняет полный снимок активного списка и начинает новый бэклог. Используй только при явном запросе пользователя и после исследования, если задан этот порядок. На один запрос указывай одну и ту же метку.', inputSchema: obj({ label: { type: 'string' } }, ['label']) },
  { name: 'list_archives', description: 'Список архивных снимков с ID и числом задач.', inputSchema: obj({}) },
  { name: 'read_archive', description: 'Читает архив по ID из list_archives. offset — смещение, limit — число задач, до 30.', inputSchema: obj({ id: { type: 'string' }, offset: { type: 'integer' }, limit: { type: 'integer' } }, ['id']) },
  { name: 'set_plan', description: 'Сохраняет текущую задачу и упорядоченную очередь дальнейшей работы. Сначала прочитай бэклог и добавь недостающие задачи. Используй реальные ID. Зависимости должны быть готовы либо стоять раньше в плане. current пустой при ожидании выбора, next — массив ID или список ID через запятую. СТРИМ ставит незакрытые зависимости раньше задач.', inputSchema: obj({ current: { type: 'string' }, next: { type: ['array', 'string'], items: { type: 'string' } } }, ['current', 'next']) },
  { name: 'list_tasks', description: 'Список задач бэклога. Фильтры: status (open, todo, doing, done, blocked), pri (P0-P4), zone, query.', inputSchema: obj({ status: { type: 'string' }, pri: { type: 'string' }, zone: { type: 'string' }, query: { type: 'string' }, limit: { type: 'number' } }) },
  { name: 'get_task', description: 'Одна задача бэклога по id со статусом и зависимостями.', inputSchema: obj({ id: { type: 'string' } }, ['id']) },
  { name: 'next_task', description: 'Следующая готовая задача по приоритету P0–P4. Пропускает закрытые, заблокированные и задачи с незакрытыми зависимостями.', inputSchema: obj({}) },
  { name: 'add_task', description: 'Добавляет задачу в бэклог: title, pri (P0-P4, по умолчанию P2), zone, deps (id через запятую), note.', inputSchema: obj({ title: { type: 'string' }, pri: priority, zone: { type: 'string' }, deps: dependsOn, note: { type: 'string' } }, ['title']) },
  { name: 'update_task', description: 'Меняет название, приоритет, зону, заметку или зависимости задачи (не статус). Обязательны id и хотя бы одно поле изменения. Для note передай полный новый текст заметки; при дополнении сохрани прежние требования.', inputSchema: obj({ id: { type: 'string' }, title: { type: 'string' }, pri: priority, zone: { type: 'string' }, note: { type: 'string' }, deps: dependsOn }, ['id']) },
  { name: 'set_status', description: 'Статус: todo, doing, done, blocked. Для blocked укажи why, для done укажи проверенный результат в evidence.', inputSchema: obj({ id: { type: 'string' }, status: { type: 'string' }, why: { type: 'string' }, evidence: { type: 'string' } }, ['id', 'status']) },
  { name: 'remove_task', description: 'Удаляет задачу из бэклога (пользователь подтверждает).', inputSchema: obj({ id: { type: 'string' } }, ['id']) },
  { name: 'set_resume', description: 'Записывает точку продолжения: file, line, note.', inputSchema: obj({ file: { type: 'string' }, line: { type: 'number' }, note: { type: 'string' } }) },
];

function archiveBacklog(db, by, label) {
  if (!label || label.length > 120) throw new Error('Название архива: от 1 до 120 символов.');
  if (!Array.isArray(db.archives)) db.archives = [];
  const previous = db.archives.find((entry) => entry.label.toLowerCase() === label.toLowerCase());
  if (previous) return 'Без изменений. Архив уже существует: ' + previous.id;
  if (!db.tasks.length) return 'Без изменений. Активный бэклог пуст.';
  const savedAt = new Date().toISOString();
  const id = 'archive-' + Date.now() + '-' + (db.archives.length + 1);
  db.archives.push({ id, label, savedAt, tasks: db.tasks, resume: db.resume, execution: db.execution });
  db.tasks = [];
  db.resume = {};
  delete db.execution;
  db.log.push({ ts: savedAt, by, op: 'archive', id, note: label });
  return 'Архив ' + id + ' сохранён. Активный бэклог готов для нового плана.';
}

export async function backlogCall(tool, a, projectPath, verification, expected) {
  const args = a || {};
  const root = projectPath ? norm(projectPath) : undefined;
  if (tool === 'list_archives' || tool === 'read_archive') {
    const { db } = await readDb(root);
    const archives = Array.isArray(db.archives) ? db.archives : [];
    if (tool === 'list_archives') return JSON.stringify((archives || []).map(({ id, label, savedAt, tasks }) => ({ id, label, savedAt, count: tasks.length })));
    const item = archives.find(({ id }) => id === args.id);
    if (!item) throw new Error('Архив не найден.');
    const offset = Math.max(0, args.offset || 0);
    const limit = Math.max(1, Math.min(30, args.limit || 10));
    return JSON.stringify({ ...item, count: item.tasks.length, tasks: item.tasks.slice(offset, offset + limit) });
  }
  if (tool === 'next_task') {
    const { db } = await readDb(root);
    const task = nextReadyTask(db);
    return task ? taskLine(task, stateOf(task, mapOf(db))) : 'Готовых задач нет.';
  }
  if (tool === 'list_tasks') {
    const { db } = await readDb(root);
    const rows = findTasks(db, args);
    const s = summary(db);
    const lim = Math.min(Number(args.limit) || 40, 100);
    const head = `Всего ${s.total}: готово ${s.done}, в работе ${s.doing}, заблокировано ${s.blocked}, не начато ${s.todo}. Найдено: ${rows.length}.`;
    const rs = db.resume && (db.resume.file || db.resume.note) ? `\nТочка продолжения: ${db.resume.file || ''}${db.resume.line ? `:${db.resume.line}` : ''} ${db.resume.note || ''}` : '';
    return `${head}${rs}\n${rows.slice(0, lim).map((r) => taskLine(r.t, r.state)).join('\n')}${rows.length > lim ? `\n… и ещё ${rows.length - lim}` : ''}`;
  }
  if (tool === 'get_task') {
    const { db } = await readDb(root);
    return describeTask(db, String(args.id).toUpperCase());
  }
  const ops = {
    archive_current: (db, by) => archiveBacklog(db, by, String(args.label || '').trim()),
    add_task: (db, by) => {
      const task = enqueueTask(db, args, by);
      return task.created ? `Добавлена задача ${task.id}.` : `Такая открытая задача уже есть: ${task.id}.`;
    },
    update_task: (db, by) => updateTask(db, String(args.id), args, by),
    set_status: (db, by) => {
      const evidence = String(args.evidence || '').trim().slice(0, 500);
      if (args.status === 'done' && !evidence) throw new Error('Для статуса done укажите проверенный результат.');
      const id = String(args.id);
      if (args.status === 'done' && db.execution?.next?.includes(id) && db.execution.current !== id)
        throw new Error('Дождитесь очереди задачи. Сначала проверьте текущую карточку.');
      const editorReceipt = verification?.source === 'unreal_receipt';
      const approvals = (db.approvedWork || []).filter(plan => (plan.ordered || editorReceipt) && plan.tasks.some(t => t.id === id));
      if ((approvals.length || editorReceipt) && args.status === 'done') {
        if (!verification || verification.id !== id || !verification.turn
            || !approvals.some(plan => plan.key === verification.key && plan.key === db.execution?.approvedKey)
            || verification.evidence !== evidence || !verification.criterion || db.execution?.current !== id)
          throw new Error('Нужно подтверждение текущего шага по его критерию. Проверь результат инструментом.');
      }
      if (editorReceipt) {
        const tasks = mapOf(db);
        const task = tasks[id];
        if (task?.title !== verification.title || task?.note !== verification.note ||
            !['doing', 'todo'].includes(task.status) || task.deps.some(dep => tasks[dep]?.status !== 'done'))
          throw new Error('Шаг изменился после получения ответа редактора.');
      }
      const result = setStatus(db, id, String(args.status), args.why, by, false, evidence);
      if (approvals.length && args.status === 'done') mapOf(db)[id].verification = { ...verification, at: new Date().toISOString() };
      const execution = db.execution;
      if (args.status === 'done' && execution?.current === id) {
        const tasks = mapOf(db);
        const remaining = [execution.current, ...(execution.next || [])].filter(key => key && tasks[key]?.status !== 'done');
        if ((execution.current || '') !== (remaining[0] || '')) {
          db.execution = { ...execution, current: remaining[0] || '', next: remaining.slice(1), updated: new Date().toISOString() };
          db.log.push({ ts: db.execution.updated, by, op: 'execution', id: db.execution.current, note: 'Следующая задача очереди' });
        }
      }
      return result;
    },
    remove_task: (db, by) => removeTask(db, String(args.id), by),
    set_resume: (db, by) => setResume(db, args, by),
    set_plan: (db, by) => setExecutionPlan(db, args, by),
  };
  if (!ops[tool]) throw new Error(`Нет инструмента «${tool}» в программе backlog.`);
  return mutate((db, by) => {
    if (expected && Object.hasOwn(expected, 'plan') && JSON.stringify(db.execution ?? null) !== JSON.stringify(expected.plan)) {
      throw new Error('Очередь изменилась. Повторите read_queue.');
    }
    if (expected?.task && JSON.stringify(mapOf(db)[expected.task.id]) !== JSON.stringify(expected.task)) {
      throw new Error('Карточка изменилась. Повторите list_tasks.');
    }
    if (expected?.ordinary && db.approvedWork?.some(plan => plan.ordered && plan.tasks.some(task => task.id === args.id))) {
      throw new Error('Шаг согласованной программы принимает её проверяющий.');
    }
    return ops[tool](db, by);
  }, 'stream', root, tool === 'add_task');
}
