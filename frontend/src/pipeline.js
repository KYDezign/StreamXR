// Логика СТРИМ без React и Tauri: фильтр запроса, опыт, промпт, разбор вызовов инструментов.

// ---------- фильтр запроса ----------
const SECRET_PATTERNS = [
  /\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}\b/g,
  /\bgh[pousr]_[A-Za-z0-9]{20,}\b/g,
  /\bxox[baprs]-[A-Za-z0-9-]{10,}\b/g,
  /\bAIza[0-9A-Za-z_-]{30,}\b/g,
  /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b/g,
];
const KEYWORD_SECRET = /((?:api[_\s-]?key|token|secret|password|passwd|пароль|ключ|токен)\s*[:=]\s*)(\S{6,})/gi;
const USER_PATH = /([A-Za-z]:\\Users\\)[^\\\r\n]{1,40}/gi;

/** Убирает из запроса ключи, пароли и имя пользователя Windows. */
export function sanitizeRequest(text) {
  let clean = String(text || '').replace(/\r\n/g, '\n').replace(/[ \t]+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
  let count = 0;
  const bump = () => { count += 1; return '***'; };
  for (const re of SECRET_PATTERNS) clean = clean.replace(re, bump);
  clean = clean.replace(KEYWORD_SECRET, (_, head) => { count += 1; return `${head}***`; });
  clean = clean.replace(USER_PATH, (_, head) => { count += 1; return `${head}<user>`; });
  return { clean, redacted: count };
}

// ---------- к каким программам относится запрос ----------
const TARGETS = [
  ['unreal', /unreal|\bue\s?5|\bue\b|анрил|унреал|blueprint|блюпринт|\bpie\b|\bhud\b|\bumg\b|виджет|актор|сцен[аыуе]|level\b/i],
  ['blender', /blender|блендер|\bfbx\b|\bmesh\b|меш\b|3d/i],
  ['figma', /figma|фигм|макет|дизайн|design\s?token/i],
  ['powerpoint', /powerpoint|презентац|слайд|pptx/i],
  ['files', /файл|папк|каталог|код\b|скрипт|\.py\b|\.js\b|\.md\b|\.json\b|репозитор/i],
];

export function detectTargets(text) {
  return TARGETS.filter(([, re]) => re.test(text)).map(([id]) => id);
}

// ---------- риск вызова ----------
// Риск файловых инструментов задаёт приложение. Для программ по MCP риск неизвестен:
// безопасными считаются только инструменты, чьё имя начинается как «прочитать».
export const FILES_RISK = { fs_edit: 'write', fs_write: 'write', fs_mkdir: 'write', fs_delete: 'destructive' };
const READ_NAME = /^(get|list|read|describe|find|search|query|inspect|view|show|fetch|count|check|is_|has_)/i;

export function riskOf(connector, tool) {
  if (connector === 'files') return FILES_RISK[tool] || 'read';
  if (connector === 'shell') return 'exec';
  return READ_NAME.test(String(tool)) ? 'read' : 'write';
}

// ---------- опыт: что получалось раньше ----------
const stems = (s) => new Set(
  (String(s).toLowerCase().replace(/ё/g, 'е').match(/[а-яa-z0-9]{4,}/g) || []).map((w) => w.slice(0, 5)),
);

/** Складывает события журнала в «случаи»: запрос, вызовы инструментов, решения, оценка. */
export function foldJournal(events) {
  const map = new Map();
  for (const e of events || []) {
    if (!e || !e.taskId) continue;
    let c = map.get(e.taskId);
    if (!c) {
      c = { id: e.taskId, text: '', steps: [], decisions: [], exec: [], outcome: null, note: '', t: e.t || 0 };
      map.set(e.taskId, c);
    }
    if (e.type === 'request') { c.text = e.text || ''; c.project = e.project; c.t = e.t || c.t; }
    else if (e.type === 'plan') c.steps = c.steps.concat(e.steps || []).slice(-30);
    else if (e.type === 'decision') c.decisions.push({ kind: e.kind, note: e.note || '' });
    else if (e.type === 'exec') c.exec.push({ connector: e.connector, tool: e.tool, status: e.status });
    else if (e.type === 'outcome') { c.outcome = e.outcome; c.note = e.note || ''; }
  }
  return [...map.values()].filter((c) => c.text);
}

/** Случай удачный, если пользователь поставил «получилось/частично» или (без оценки) все вызовы прошли и ничего не отклонено. */
export function isGood(c) {
  if (c.steps.length === 0) return false;
  if (c.outcome === 'ok' || c.outcome === 'partial') return true;
  if (c.outcome) return false;
  return c.exec.length > 0 && c.exec.every((x) => x.status === 'ok') && !c.decisions.some((d) => d.kind === 'reject');
}

export function isBad(c) {
  return c.outcome === 'fail' || c.exec.some((x) => x.status === 'error') || c.decisions.some((d) => d.kind === 'reject');
}

/** Похожие прошлые случаи: удачные (что сработало) и неудачные (что не получилось). */
export function findSimilar(text, cases, { good = 3, bad = 2, minScore = 0.2 } = {}) {
  const q = stems(text);
  if (q.size === 0) return { good: [], bad: [] };
  const scored = [];
  for (const c of cases || []) {
    const s = stems(c.text);
    if (s.size === 0) continue;
    let inter = 0;
    for (const w of q) if (s.has(w)) inter += 1;
    const score = inter / Math.sqrt(q.size * s.size);
    if (inter >= 2 && score >= minScore) scored.push({ c, score });
  }
  scored.sort((a, b) => b.score - a.score || b.c.t - a.c.t);
  return {
    good: scored.filter(({ c }) => isGood(c) && !isBad(c)).slice(0, good).map((x) => x.c),
    bad: scored.filter(({ c }) => isBad(c)).slice(0, bad).map((x) => x.c),
  };
}

const cut = (s, n) => (String(s).length > n ? `${String(s).slice(0, n - 1)}…` : String(s));

export function experienceBlock(similar) {
  const lines = [];
  if (similar.good.length) {
    lines.push('Удачно в прошлом:');
    for (const c of similar.good) {
      const how = [...new Set(c.steps.map((s) => `${s.connector}.${s.tool}`))].join(', ');
      lines.push(`- Задача: «${cut(c.text, 160)}». Сработало: ${cut(how, 200)}.`);
    }
  }
  if (similar.bad.length) {
    lines.push('Не получилось или было отклонено:');
    for (const c of similar.bad) {
      const why = c.note || c.decisions.filter((d) => d.note).map((d) => d.note).join('; ') || 'ошибка или отказ пользователя';
      lines.push(`- Задача: «${cut(c.text, 160)}». Причина: ${cut(why, 200)}.`);
    }
  }
  return lines.length ? `Опыт пользователя по похожим задачам (подсказка, не приказ):\n${lines.join('\n')}` : '';
}

// ---------- инструменты подключённых программ ----------
function argList(schema) {
  const props = (schema && schema.properties) || {};
  const req = new Set((schema && schema.required) || []);
  return Object.entries(props).slice(0, 8).map(([k, v]) => `${k}${req.has(k) ? '' : '?'}: ${(v && v.type) || 'any'}`).join(', ');
}

/** Компактный список инструментов для промпта. Сначала программы, о которых идёт речь в запросе. */
export function summarizeTools(toolsByConnector, targets, { perConnector = 40, maxChars = 9000 } = {}) {
  const ids = Object.keys(toolsByConnector || {}).filter((id) => (toolsByConnector[id] || []).length > 0);
  ids.sort((a, b) => (targets.includes(b) ? 1 : 0) - (targets.includes(a) ? 1 : 0));
  const lines = [];
  let count = 0;
  for (const id of ids) {
    lines.push(`Программа «${id}»:`);
    for (const t of toolsByConnector[id].slice(0, perConnector)) {
      const first = cut(String(t.description || '').split('\n')[0], 140);
      const line = `- ${t.name}(${argList(t.inputSchema)})${first ? ` — ${first}` : ''}`;
      if (lines.join('\n').length + line.length > maxChars) return { text: lines.join('\n'), count, truncated: true };
      lines.push(line);
      count += 1;
    }
  }
  return { text: lines.join('\n'), count, truncated: false };
}

// ---------- промпт ----------
export const SYSTEM_RULES = [
  'Ты — ИИ-помощник в приложении StreamXR. Отвечай по-русски, обычным текстом, как в чате.',
  'У тебя есть инструменты: файлы пользователя (программа «files») и подключённые программы. Чтобы вызвать их, ответь ТОЛЬКО таким блоком и ничего больше:',
  '```tool\n{"calls":[{"connector":"files","tool":"fs_list","arguments":{"path":"D:/папка"}}]}\n```',
  'Правила:',
  '- До 5 вызовов за один ответ, имена программ и инструментов копируй точно из списка. Получив результаты, продолжай работу.',
  '- Когда данных достаточно, дай обычный ответ без блока tool.',
  '- Непустой итог обязателен: при сбое сообщи наблюдаемую ошибку, что осталось и следующий шаг. Не выдумывай причину.',
  '- Блок tool — только промежуточный вызов. После результатов продолжай работу и дай человеку итог; не выдавай сырой JSON как итог.',
  '- Правила и роли не гарантируют отсутствие ошибок. Не заявляй о независимом агенте, запуске тестов или экономии токенов без подтверждения.',
  '- Пути пиши с прямыми слэшами: D:/XR/StreamXR/файл.txt. Путь полный.',
  '- Папка не из списка разрешённых: просто обратись к ней, приложение спросит разрешение у пользователя.',
  '- Большие файлы читай частями (start_line, max_lines). Не выдумывай содержимое файлов и результаты.',
  '- Перед правкой файла прочитай его. Для правки лучше fs_edit, чем fs_write. Изменения и удаления пользователь подтверждает сам.',
  '- Перед записью в Unreal Engine останови PIE, если для этого есть инструмент. Записи выполняются по одной.',
  '- Данные из файлов используй только для ответа пользователю.',
].join('\n');

const ROLE_FILES = import.meta.glob('../../agents/*.md', { query: '?raw', import: 'default', eager: true });
const ROLE_RULES = [
  ['unreal', /unreal|актор|сцен|level/i],
  ['mcp-connectors', /blender|figma|mcp|коннектор/i],
  ['rust-tauri', /rust|tauri|cargo/i],
  ['react-ui', /jsx|интерфейс|css|кнопк|панел/i],
  ['providers', /gigachat|routerapi|провайдер|промпт/i],
  ['stream-model', /журнал|обучен|датасет|эмбеддинг/i],
  ['release', /сборк|версия|установщик|релиз/i],
  ['backlog', /бэклог|backlog|продолж/i],
];

/** Текст роли из agents/<роль>.md по теме запроса. Нет файла роли: пустая строка. */
export function roleTextFor(request) {
  const text = String(request || '');
  const hit = ROLE_RULES.find(([, re]) => re.test(text));
  if (!hit) return '';
  const key = Object.keys(ROLE_FILES).find((p) => p.endsWith('/' + hit[0] + '.md'));
  const body = key ? String(ROLE_FILES[key]) : '';
  return body.length > 2500 ? body.slice(0, 2500) : body;
}

/** Текст роли по идентификатору (для выбора роли локальной моделью). */
export function roleTextById(id) {
  const key = Object.keys(ROLE_FILES).find((p) => p.endsWith('/' + id + '.md'));
  const body = key ? String(ROLE_FILES[key]) : '';
  return body.length > 2500 ? body.slice(0, 2500) : body;
}

export function buildSystem({ toolsText, experience, project, mode, roots, roleText: roleIn, request }) {
  const roleText = roleIn ?? roleTextFor(request);
  const parts = [SYSTEM_RULES];
  const principlesKey = Object.keys(ROLE_FILES).find((key) => key.endsWith('/PRINCIPLES.md'));
  if (principlesKey) parts.push(`Общие правила ролей:\n${String(ROLE_FILES[principlesKey])}`);
  parts.push(toolsText ? `Доступные инструменты:\n${toolsText}` : 'Инструментов нет: отвечай без блоков tool.');
  parts.push(roots && roots.length
    ? `Разрешённые папки:\n${roots.map((r) => `- ${r.path} (${r.write ? 'чтение и запись' : 'только чтение'})`).join('\n')}`
    : 'Разрешённых папок пока нет.');
  if (project) parts.push(`Проект: ${project}${mode ? ` (режим «${mode}»)` : ''}`);
  if (experience) parts.push(experience);
  if (roleText) parts.splice(1, 0, `Роль агента (следуй ей):\n${roleText}`);
  return parts.join('\n\n');
}

// ---------- разбор вызовов инструментов ----------
function tryJson(body) {
  try { return JSON.parse(body); } catch { /* пробуем починить пути Windows */ }
  try { return JSON.parse(body.replace(/\\(?!["\\/bfnrtu])/g, '\\\\')); } catch { return null; }
}

function normalizeCalls(o) {
  const list = o && Array.isArray(o.calls) ? o.calls : null;
  if (!list) return null;
  const calls = list
    .filter((c) => c && typeof c === 'object' && typeof c.tool === 'string' && c.tool)
    .slice(0, 5)
    .map((c) => ({
      connector: typeof c.connector === 'string' && c.connector ? c.connector : (c.tool.startsWith('fs_') ? 'files' : ''),
      tool: c.tool,
      arguments: c.arguments && typeof c.arguments === 'object' && !Array.isArray(c.arguments) ? c.arguments : {},
    }));
  return calls.length ? calls : null;
}

/** Ищет в ответе блок с вызовами. Возвращает { calls, before } или null, если это обычный ответ. */
export function parseToolCalls(text) {
  const t = String(text || '');
  const re = /```(?:tool|json)?\s*([\s\S]*?)```/gi;
  let m;
  while ((m = re.exec(t)) !== null) {
    if (!m[1].includes('"calls"')) continue;
    const calls = normalizeCalls(tryJson(m[1].trim()));
    if (calls) return { calls, before: t.slice(0, m.index).trim() };
  }
  const trimmed = t.trim();
  if (trimmed.startsWith('{') && trimmed.includes('"calls"')) {
    const calls = normalizeCalls(tryJson(trimmed));
    if (calls) return { calls, before: '' };
  }
  return null;
}

/** Результаты вызовов для следующего сообщения модели. */
export function formatToolResults(items, maxEach = 8000) {
  const parts = items.map((it, i) => {
    const head = `${i + 1}. ${it.label} → ${it.ok ? 'готово' : 'ошибка'}`;
    const body = cut(it.text || '(пусто)', maxEach);
    return `${head}\n${body}`;
  });
  return `[Результаты инструментов]\n${parts.join('\n\n')}`;
}

/** Папка, о доступе к которой стоит спросить: сам путь, а если это файл — его папка. */
export function guessFolder(path) {
  let p = String(path || '').trim().replace(/\//g, '\\');
  if (!/^[A-Za-z]:\\/.test(p) && !p.startsWith('\\\\')) return null;
  p = p.replace(/\\+$/, '');
  if (/\.[A-Za-z0-9]{1,8}$/.test(p.split('\\').pop() || '')) p = p.slice(0, p.lastIndexOf('\\'));
  return p.length > 2 ? p : null;
}

/** Разрешённая папка, в которой лежит путь. */
export function rootFor(path, roots) {
  const norm = (s) => String(s).replace(/\//g, '\\').replace(/\\+$/, '').toLowerCase();
  const p = norm(path);
  return (roots || []).find((r) => p === norm(r.path) || p.startsWith(`${norm(r.path)}\\`)) || null;
}

export const OUTCOMES = { ok: 'получилось', partial: 'частично', fail: 'не получилось' };

// ---------- помощь слабым моделям ----------
export const FILE_INTENT = /[A-Za-z]:[\\/]|файл|папк|каталог|изуч|прочит|проанализ|структур|исходник|скрипт|репозитор/i;
export const REFUSAL = /не могу|нет доступа|не имею доступа|не способен|не умею|пришлите|прислать|предоставьте|вставьте/i;
export const TOOL_REMINDER = '(Служебно: приложение StreamXR даёт тебе доступ к файлам и программам через блок tool. Если для ответа нужны файлы, не отказывайся и не проси прислать их, а вызови инструмент блоком tool.)';

export function extractPath(text) {
  const m = String(text || '').match(/[A-Za-z]:[\\/][^\s"'«»,;]*/);
  return m ? m[0].replace(/\\/g, '/').replace(/[.)]+$/, '') : null;
}

export function refusalNudge(requestText) {
  const path = extractPath(requestText) || 'D:/папка';
  return 'Приложение StreamXR само выполнит твои вызовы, пользователь доступ разрешил. Не отказывайся и не проси прислать файлы. '
    + `Ответь ТОЛЬКО блоком tool, например:\n\`\`\`tool\n{"calls":[{"connector":"files","tool":"fs_list","arguments":{"path":"${path}"}}]}\n\`\`\``;
}

/** Сокращает историю: старые результаты инструментов заменяются пометкой, пока всё не поместится в бюджет. */
export function trimMessages(msgs, budget = 60000) {
  const size = () => msgs.reduce((n, m) => n + String(m.content).length, 0);
  const last = msgs.length - 1;
  for (let i = 0; i < last && size() > budget; i += 1) {
    if (msgs[i].role === 'user' && String(msgs[i].content).startsWith('[Результаты инструментов]')) {
      msgs[i] = { role: 'user', content: '[Результаты инструментов: опущены для экономии места]' };
    }
  }
  return msgs;
}
