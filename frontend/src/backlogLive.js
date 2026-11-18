// Живой бэклог: чтение и запись backlog.json через файловый коннектор приложения + инструменты для СТРИМ.
// Формат файла тот же, что у backlog.py, поэтому python backlog.py show/done/add продолжают работать.
import { invoke } from '@tauri-apps/api/core';
import {
  normDb, addTask, updateTask, setStatus, removeTask, setResume, findTasks, taskLine, mapOf, stateOf, summary,
} from './backlogOps';

const ROOT_KEY = 'streamxr.backlogRoot';
const LOG_NAME = 'backlog_log.json';
let rootCache = '';

const strip = (text) => String(text || '')
  .split('\n')
  .filter((l) => !l.startsWith('— строки'))
  .map((l) => l.replace(/^\s*\d+\| /, ''))
  .join('\n');

const norm = (p) => String(p || '').replace(/\\/g, '/').replace(/\/+$/, '');

async function readText(path) {
  const raw = await invoke('fs_call', { tool: 'fs_read', arguments: { path, max_lines: 20000 } });
  return strip(raw);
}

/** Папка, где лежит backlog.json: сохранённая, затем разрешённые папки (сначала похожие на StreamXR). */
export async function findRoot(force = false) {
  if (rootCache && !force) return rootCache;
  const cands = [];
  try { const s = window.localStorage.getItem(ROOT_KEY); if (s) cands.push(norm(s)); } catch { /* хранилище недоступно */ }
  const roots = await invoke('fs_roots_get').catch(() => []);
  const paths = roots.map((r) => norm(r.path)).sort((a, b) => Number(/streamxr/i.test(b)) - Number(/streamxr/i.test(a)));
  cands.push(...paths);
  for (const p of cands) {
    try {
      JSON.parse(await readText(`${p}/backlog.json`));
      rootCache = p;
      return p;
    } catch { /* в этой папке бэклога нет */ }
  }
  throw new Error('backlog.json не найден в разрешённых папках. Разрешите папку проекта StreamXR в разделе «Коннекторы».');
}

export async function readDb(root) {
  const r = root || await findRoot();
  const text = await readText(`${r}/backlog.json`);
  const db = normDb(JSON.parse(text));
  db.log = [];
  return { root: r, db, raw: text };
}

export async function readLog(root) {
  try { return JSON.parse(await readText(`${root}/${LOG_NAME}`)); } catch { return []; }
}

async function writeFile(path, content) {
  await invoke('fs_call', { tool: 'fs_write', arguments: { path, content, overwrite: true } });
}

function friendly(e) {
  const s = String(e);
  if (/только для чтения/.test(s)) return 'Папка проекта открыта только для чтения. Нажмите «Разрешить запись» в разделе «Бэклог проекта» или выдайте запись в «Коннекторы → Доступ к файлам».';
  return s;
}

async function save(root, db) {
  const { log, ...rest } = db;
  await writeFile(`${root}/backlog.json`, `${JSON.stringify(rest, null, 1)}\n`);
  if (log && log.length) {
    const old = await readLog(root);
    try { await writeFile(`${root}/${LOG_NAME}`, `${JSON.stringify([...old, ...log].slice(-80), null, 1)}\n`); } catch { /* журнал правок не критичен */ }
  }
  try { await invoke('shell_run', { command: 'python backlog.py md' }); } catch { /* BACKLOG.md обновится при следующем запуске backlog.py */ }
  try { window.dispatchEvent(new Event('streamxr-backlog')); } catch { /* окно недоступно */ }
}

/** Читает свежий файл, применяет правку, записывает. fn(db) возвращает текст результата. */
export async function mutate(fn, by = 'user') {
  const { root, db } = await readDb();
  const msg = fn(db, by);
  try { await save(root, db); } catch (e) { throw new Error(friendly(e)); }
  return msg;
}

/** Выдать запись в папку проекта (по явному нажатию пользователя). */
export async function enableWrite() {
  const root = await findRoot();
  const roots = await invoke('fs_roots_get').catch(() => []);
  const hit = roots.find((r) => norm(r.path) === root || root.toLowerCase().startsWith(`${norm(r.path).toLowerCase()}/`));
  if (!hit) throw new Error('Папка не найдена среди разрешённых.');
  await invoke('fs_root_set_write', { path: hit.path, write: true });
}

// ---------- инструменты для СТРИМ ----------
const obj = (properties, required = []) => ({ type: 'object', properties, required });
export const BACKLOG_TOOLS = [
  { name: 'list_tasks', description: 'Список задач бэклога. Фильтры: status (open, todo, doing, done, blocked), pri (P0-P4), zone, query.', inputSchema: obj({ status: { type: 'string' }, pri: { type: 'string' }, zone: { type: 'string' }, query: { type: 'string' }, limit: { type: 'number' } }) },
  { name: 'get_task', description: 'Одна задача бэклога по id со статусом и зависимостями.', inputSchema: obj({ id: { type: 'string' } }, ['id']) },
  { name: 'add_task', description: 'Добавляет задачу в бэклог: title, pri (P0-P4, по умолчанию P2), zone, deps (id через запятую), note.', inputSchema: obj({ title: { type: 'string' }, pri: { type: 'string' }, zone: { type: 'string' }, deps: { type: 'string' }, note: { type: 'string' } }, ['title']) },
  { name: 'update_task', description: 'Меняет название, приоритет, зону, заметку или зависимости задачи (не статус).', inputSchema: obj({ id: { type: 'string' }, title: { type: 'string' }, pri: { type: 'string' }, zone: { type: 'string' }, note: { type: 'string' }, deps: { type: 'string' } }, ['id']) },
  { name: 'set_status', description: 'Статус задачи: todo, doing, done, blocked (для blocked нужна причина why).', inputSchema: obj({ id: { type: 'string' }, status: { type: 'string' }, why: { type: 'string' } }, ['id', 'status']) },
  { name: 'remove_task', description: 'Удаляет задачу из бэклога (пользователь подтверждает).', inputSchema: obj({ id: { type: 'string' } }, ['id']) },
  { name: 'set_resume', description: 'Записывает точку продолжения: file, line, note.', inputSchema: obj({ file: { type: 'string' }, line: { type: 'number' }, note: { type: 'string' } }) },
];

export async function backlogCall(tool, a) {
  const args = a || {};
  if (tool === 'list_tasks') {
    const { db } = await readDb();
    const rows = findTasks(db, args);
    const s = summary(db);
    const lim = Math.min(Number(args.limit) || 40, 100);
    const head = `Всего ${s.total}: готово ${s.done}, в работе ${s.doing}, заблокировано ${s.blocked}, не начато ${s.todo}. Найдено: ${rows.length}.`;
    const rs = db.resume && (db.resume.file || db.resume.note) ? `\nТочка продолжения: ${db.resume.file || ''}${db.resume.line ? `:${db.resume.line}` : ''} ${db.resume.note || ''}` : '';
    return `${head}${rs}\n${rows.slice(0, lim).map((r) => taskLine(r.t, r.state)).join('\n')}${rows.length > lim ? `\n… и ещё ${rows.length - lim}` : ''}`;
  }
  if (tool === 'get_task') {
    const { db } = await readDb();
    const t = mapOf(db)[String(args.id)];
    if (!t) throw new Error(`Нет задачи ${args.id}.`);
    return taskLine(t, stateOf(t, mapOf(db)));
  }
  const ops = {
    add_task: (db, by) => `Добавлена задача ${addTask(db, args, by)}.`,
    update_task: (db, by) => updateTask(db, String(args.id), args, by),
    set_status: (db, by) => setStatus(db, String(args.id), String(args.status), args.why, by),
    remove_task: (db, by) => removeTask(db, String(args.id), by),
    set_resume: (db, by) => setResume(db, args, by),
  };
  if (!ops[tool]) throw new Error(`Нет инструмента «${tool}» в программе backlog.`);
  return mutate(ops[tool], 'stream');
}