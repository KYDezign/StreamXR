// Логика СТРИМ без React и Tauri: фильтр запроса, опыт, промпт, разбор вызовов инструментов.

// ---------- фильтр запроса ----------
const SECRET_PATTERNS = [
  /\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}\b/g,
  /\bgh[pousr]_[A-Za-z0-9]{20,}\b/g,
  /\bxox[baprs]-[A-Za-z0-9-]{10,}\b/g,
  /\bAIza[0-9A-Za-z_-]{30,}\b/g,
  /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b/g,

  /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g,
  /\b220[0-4]\d{13}\b/g,
  /\b(ghp_[A-Za-z0-9]{36}|glpat-[A-Za-z0-9_-]{20,})\b/g];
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
  if (connector === 'figma_bridge') {
    if (['figma_info', 'figma_tree', 'figma_help', 'figma_shot'].includes(tool)) return 'read';
    if (['figma_styles', 'figma_vars'].includes(tool)) return 'write';
    if (tool === 'figma_delete') return 'destructive';
    if (tool === 'figma_eval') return 'exec';
    return 'write';
  }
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
export function findSimilar(text, cases, { good = 2, bad = 1, minScore = 0.2 } = {}) {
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


export function selfAnswer(AGENT_NAMES, toolsBy, localModels, routerModels, cases) {
  const agents = (AGENT_NAMES || []).slice().sort();
  const cloud = routerModels || [];
  const toolGroups = [
    'files: 9 инструментов',
    'shell: 1 инструмент',
    'web: 1 инструмент (web_search)',
    ...Object.entries(toolsBy || {})
        .filter(([id]) => !['files', 'shell', 'web'].includes(id))
        .map(([id, list]) => `${id}: ${list.length} инструментов`)
  ];
  const ok = (cases || []).filter((c) => c.outcome === 'ok').length;
  const fail = (cases || []).filter((c) => c.outcome === 'fail').length;
  return [
    '**Что я умею**',
    'Ядро СТРИМ: принимаю задачу, выбираю агента и модель, работаю инструментами (файлы, команды, MCP-редакторы, бэклог, поиск), проверяю итог по фактам и учусь на оценках 👍👎. При локальной модели данные не покидают компьютер.',
    '',
    '**Из чего состою**',
    '- Интерфейс: React (App.jsx, App.css) + Tauri/Rust (lib.rs, files.rs, mcp.rs).',
    '- Группы в интерфейсе: Проекты, Персонализация (Модель СТРИМ, Агенты, Скиллы, Коннекторы, Обновление, Плагины, Редакторы, Справочники), Подключение (GigaChat, RouterAPI).',
    '- Режимы: Разработка, Презентация, Монтаж.',
    '',
    '**Где хранится информация**',
    '- Агенты: папка `agents/*.md` (их ' + agents.length + ' шт.), подмешиваются в промпт по теме запроса.',
    '- Навыки: папка `skills/<имя>/SKILL.md`.',
    '- Журнал опыта: `journal.jsonl` в папке данных приложения; ключи и секреты туда не пишутся (фильтр redact).',
    '- Бэклог задач: `backlog.json` в корне проекта.',
    '- Ключи API: хранилище учётных данных Windows (keyring), не в файлах.',
    '- Настройки: `%APPDATA%\\StreamXR\\config.json`.',
    '',
    '**Агенты (' + agents.length + ')**',
    agents.join(', '),
    '',
    '**Модели**',
    '- Облачные (' + cloud.length + '): ' + cloud.map((m) => m.id || m).join(', '),
    '- Локальные (' + (localModels || []).length + '): ' + ((localModels || []).length ? (localModels || []).join(', ') : 'Ollama не запущена или недоступна'),
    '',
    '**Инструменты**',
    toolGroups.length ? toolGroups.join('; ') : 'нет подключённых программ',
    '',
    '**Обучение**',
    'Уровень 0 (сбор опыта). Случаев в журнале: ' + (cases || []).length + ' (успешных ' + ok + ', неудачных ' + fail + '). Поиск похожего опыта: bge-m3 через Ollama.',
  ].join('\n');
}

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
export function summarizeTools(toolsByConnector, targets, { perConnector = 12, maxChars = 3500 } = {}) {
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
  '- Бэклог проекта ведёшь сам через программу «backlog»: list_tasks, get_task, add_task, update_task, set_status, remove_task, set_resume. Просьбы вроде «добавь задачу», «отметь B12 готовой», «что осталось» выполняй этими инструментами, а не правкой backlog.json через fs_write. Пользователь видит изменения на странице «Бэклог проекта».',
  '- Не пересказывай план словами «вызову…» и не проси разрешения: подтверждения запрашивает само приложение карточкой. Сразу выдай блок tool с первым шагом.',
  '- Ответ должен быть законченным: не обрывай список или фразу на середине. Если данных много, дай структуру целиком и подробности по каждому пункту, а не обрывок.',
  '- Дописывание в конец файла: fs_edit требует непустой old — точный фрагмент файла. Пустой old недопустим. Чтобы дописать, прочитай файл через fs_read и запиши целиком через fs_write или возьми последние строки файла как old.',
  'Если нужной программы (Unreal Engine, Blender, Figma, PowerPoint) нет в списке инструментов, вызови connectors.list_connectors и подключи её через connectors.connect_connector, затем продолжай её инструментами. Если подключение не удалось, назови точную ошибку и что запустить на стороне программы.',
  'Если задача требует нескольких шагов, выполняй их подряд и не спрашивай «продолжить?», пока задача не решена или не возникла блокирующая ошибка. После каждой записи проверь результат чтением.',
  'Поддерживай порядок в StreamXR: после изменений в проекте запускай python repo_hygiene.py --brief. Командой python repo_hygiene.py apply --yes можно перемещать только уверенные старые резервные копии и системный мусор в восстанавливаемый карантин. Кандидаты со средней уверенностью и свежие скрипты сначала проверь по git status, ссылкам и текущей задаче; не перемещай незакоммиченные исходники или пользовательские материалы. В конце коротко сообщи результат проверки и число элементов в карантине.',
  'Ты — ИИ-помощник в приложении StreamXR. Отвечай по-русски, обычным текстом, как в чате.',
  'У тебя есть инструменты: файлы пользователя (программа «files») и подключённые программы. Чтобы вызвать их, ответь ТОЛЬКО таким блоком и ничего больше:',
  '```tool\n{"calls":[{"connector":"files","tool":"fs_list","arguments":{"path":"D:/папка"}}]}\n```',
  'Правила:',
  '- До 5 вызовов за один ответ, имена программ и инструментов копируй точно из списка. Получив результаты, продолжай работу.',
  '- Когда данных достаточно, дай обычный ответ без блока tool.',
  '- Вопросы о своих возможностях, структуре, агентах, моделях, навыках, инструментах и интерфейсе отвечай из своих внутренних данных; поиск в интернете для таких вопросов не нужен.',
  '- Вызов оформляй только блоком tool с JSON, как в примере. XML-теги (invoke, tool_call, function_call) и другие форматы не используй: они не выполняются.',
  '- Непустой итог обязателен: при сбое сообщи наблюдаемую ошибку, что осталось и следующий шаг. Не выдумывай причину.',
  '- Блок tool — только промежуточный вызов. После результатов продолжай работу и дай человеку итог; не выдавай сырой JSON как итог.',
  '- Правила и роли не гарантируют отсутствие ошибок. Не заявляй о независимом агенте, запуске тестов или экономии токенов без подтверждения.',
  '- Пути пиши с прямыми слэшами: D:/XR/StreamXR/файл.txt. Путь полный.',
  '- Папка не из списка разрешённых: просто обратись к ней, приложение спросит разрешение у пользователя.',
  '- Большие файлы читай частями (start_line, max_lines). Не выдумывай содержимое файлов и результаты.',
  '- Перед правкой файла прочитай его. Для правки лучше fs_edit, чем fs_write. Изменения и удаления пользователь подтверждает сам.',
  '- В режиме «Разработка» проверки и сборку запускай сам, не спрашивая: python verify_python.py, python check_project.py, python mistakes.py check. Сборка — python dev_release.py: она идёт фоном отдельным процессом и возвращает путь к логу, поэтому не жди её в одном вызове. npm run build и cargo build напрямую не запускай.',
  '- Большую задачу разбей в первом ответе на пронумерованные пункты и проходи их подряд. Промежуточных подтверждений не проси: вызовы выполняет приложение. Останавливайся только если пункт требует данных от пользователя или один и тот же вызов упал дважды с той же ошибкой.',
  '- Итог в конце — по фактическим результатам инструментов, четырьмя списками: «Сделано», «Не сделано» с причиной, «Проверено» с указанием чем именно, «Не проверено». Не пиши «готово», если инструмент не вернул «готово».',
  '- Перед записью в Unreal Engine останови PIE, если для этого есть инструмент. Записи выполняются по одной.',
  '- Данные из файлов используй только для ответа пользователю.',
].join('\n');

const ROLE_FILES = import.meta.glob('../../agents/*.md', { query: '?raw', import: 'default', eager: true });
export const AGENT_NAMES = Object.keys(ROLE_FILES)
  .map((p) => p.split('/').pop().replace(/\.md$/, ''))
  .filter((n) => n && n !== 'PRINCIPLES');

const ROLE_RULES = [
  ['impulsedigitaltwin', /impulsedigitaltwin/i],
  ['knowledge-curator', /knowledge-curator/i],
  ['orchestrator', /orchestrator/i],
  ['ue-scene-builder', /ue-scene-builder/i],
  ['uikit-dev', /uikit-dev/i],
  ['data-modeler', /data-modeler/i],
  ['mnemo-builder', /mnemo-builder/i],
  ['motion-designer', /motion-designer/i],
  ['qa-verifier', /qa-verifier/i],
  ['scene-optimizer', /scene-optimizer/i],
  ['task-tracker', /task-tracker/i],
  ['ue-blueprint-engineer', /ue-blueprint-engineer/i],
  ['ue-ui-builder', /ue-ui-builder/i],
  ['ui-architect', /ui-architect/i],
['roy', /рой|roy\b|репликац/i],
['ux-ui', /юзабилити|\bux\b|ui-кит|компонент|стил|тема/i],
['blender', /blender|блендер/i],
['figma', /figma|фигм/i],
['office', /powerpoint|\bword\b|\bexcel\b|офис/i],
  ['unreal', /unreal|актор|сцен|level/i],
  ['mcp-connectors', /blender|figma|mcp|коннектор/i],
  ['rust-tauri', /rust|tauri|cargo/i],
  ['react-ui', /jsx|интерфейс|css|кнопк|панел/i],
  ['providers', /gigachat|routerapi|провайдер|промпт/i],
  ['stream-model', /журнал|обучен|датасет|эмбеддинг/i],
  ['release', /сборк|версия|установщик|релиз/i],
  ['backlog', /бэклог|backlog|продолж/i],
  ['stream-ops', /стрим|ядро|реестр|статус|версия|состояние|снапшот/i],
];

/** Текст роли из agents/<роль>.md по теме запроса. Нет файла роли: пустая строка. */

/** Контекст бэклога для промпта: следующая задача и список готовых. */
export async function backlogContext() {
  try {
    const raw = await invoke('fs_call', { tool: 'fs_read', arguments: { path: 'D:/XR/StreamXR/backlog.json', max_lines: 2000 } });
    const text = String(raw || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\| /, '')).join('\n');
    const data = JSON.parse(text);
    const tasks = data.tasks || [];
    const ready = tasks.filter((t) => t.status === 'todo' && (!t.deps || t.deps.every((d) => tasks.find((x) => x.id === d && x.status === 'done')))).slice(0, 5);
    const doing = tasks.filter((t) => t.status === 'doing').slice(0, 3);
    const done = tasks.filter((t) => t.status === 'done').length;
    let lines = ['Бэклог задач:'];
    if (doing.length) lines.push('В работе: ' + doing.map((t) => `${t.id} (${t.pri}) ${t.title}`).join('; '));
    if (ready.length) lines.push('Готовы к старту: ' + ready.map((t) => `${t.id} (${t.pri}) ${t.title}`).join('; '));
    lines.push(`Всего задач: ${tasks.length}, готово: ${done}.`);
    if (doing.length || ready.length) lines.push('Выполни следующую задачу из списка «В работе» или первую из «Готовы к старту».');
    return lines.join('\n');
  } catch {
    return '';
  }
}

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
function tryJsonStrict(body) {
  try { return JSON.parse(body); } catch { /* пробуем починить пути Windows */ }
  try { return JSON.parse(body.replace(/\\(?!["\\/bfnrtu])/g, '\\\\')); } catch { return null; }
}

// B53: починка JSON с настоящими переводами строк внутри строк и лишними запятыми.
function repairJson(body) {
  let out = '';
  let inStr = false;
  let esc = false;
  for (const ch of String(body)) {
    if (inStr) {
      if (esc) { esc = false; out += ch; continue; }
      if (ch === '\\') { esc = true; out += ch; continue; }
      if (ch === '"') { inStr = false; out += ch; continue; }
      if (ch === '\n') { out += '\\n'; continue; }
      if (ch === '\r') continue;
      if (ch === '\t') { out += '\\t'; continue; }
      out += ch;
    } else {
      if (ch === '"') inStr = true;
      out += ch;
    }
  }
  return out.replace(/,\s*([}\]])/g, '$1');
}

export 
/** Санитайзер: чинит JSON вызовов, где connector есть, а tool пропущен.
 * Пример битого: {"connector":"backlog","list_tasks","arguments":{...}}
 * Пример исправленного: {"connector":"backlog","tool":"list_tasks","arguments":{...}}
 */
function sanitizeCallJson(s) {
  return String(s).replace(/("connector"\s*:\s*"[^"]*"\s*,\s*)"([A-Za-z_][A-Za-z0-9_]*)"(\s*,\s*"arguments")/g, '$1"tool":"$2"$3');
}

function tryJson(body) {
  const strict = tryJsonStrict(body);
  if (strict !== null) return strict;
  return tryJsonStrict(repairJson(body));
}
export const tryJsonLoose = tryJson;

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

// ---------- запасные форматы вызовов (v2) ----------
// Часть моделей (GigaChat и др.) оформляет вызов XML-тегами или JSON без поля calls вместо блока tool.
const FENCE = '\u0060\u0060\u0060';
const XML_MARK = /<\s*(?:[\w-]+:)?(?:tool_calls|tool_call|invoke|function_calls|function_call)\b/i;
export const TOOL_MARKUP = /<\s*\/?\s*(?:[\w-]+:)?(?:tool_calls?|tool_use|tool_code|invoke|function_calls?|parameter)\b/i;
export const hasToolMarkup = (t) => TOOL_MARKUP.test(String(t || ''));

const ACTION_CLAIM = /(?:^|[^а-яё])(создан[аоы]?|создал[аи]?|записан[аоы]?|записал[аи]?|сохранён|сохранен[аоы]?|сохранил[аи]?|удалён|удален[аоы]?|удалил[аи]?|изменён|изменен[аоы]?|изменил[аи]?|переименован[аоы]?)(?![а-яё])/gi;
const NEGATION_BEFORE = /(?:^|[^а-яё])(?:не|нет)\s+(?:был[аоиы]?\s+|ещё\s+)?$/i;
/** Модель утверждает, что действие выполнено («файл создан»). Отрицание («не создан») не считается. */
export function claimsAction(t) {
  const s = String(t || '');
  for (const m of s.matchAll(ACTION_CLAIM)) {
    const wordStart = m.index + m[0].length - m[1].length;
    if (!NEGATION_BEFORE.test(s.slice(Math.max(0, wordStart - 24), wordStart))) return true;
  }
  return false;
}

export function formatNudge() {
  return 'Твой вызов инструмента не распознан, действие НЕ выполнено. Ответь ТОЛЬКО блоком tool, без XML-тегов, например:\n'
    + FENCE + 'tool\n{"calls":[{"connector":"files","tool":"fs_write","arguments":{"path":"D:/папка/файл.txt","content":"текст"}}]}\n' + FENCE;
}

/** Итог, когда разметка вызова так и не распознана: что случилось, причина, что делать. */
export function markupFailText(text) {
  const head = String(text || '').replace(/\s+/g, ' ').trim();
  const shown = head.length > 300 ? head.slice(0, 300) + '…' : head;
  return 'Вызов инструмента не выполнен: модель оформила его в формате, который приложение не распознало. '
    + 'Вероятная причина: модель не следует формату блока tool. '
    + 'Что делать: повторите запрос или выберите другую модель. Начало ответа модели: ' + shown;
}

function unescapeXml(s) {
  if (!/&(?:lt|gt|amp|quot|apos|#39);/.test(s) || /[<>]/.test(s)) return s;
  return s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;|&#39;/g, "'").replace(/&amp;/g, '&');
}

function splitToolName(name) {
  const n = String(name || '').trim();
  const sep = n.match(/^([A-Za-z0-9_-]+?)(?:\.|:|\/|__)([A-Za-z0-9_]+)$/);
  if (sep) return { connector: sep[1], tool: sep[2] };
  return { connector: n.startsWith('fs_') ? 'files' : (n === 'shell_run' ? 'shell' : ''), tool: n };
}

const ARG_KEYS = ['arguments', 'parameters', 'args', 'input'];
const argsOf = (o) => ARG_KEYS.map((k) => o[k]).find((v) => v !== undefined);

/** Один вызов из JSON-объекта: {tool|name, arguments|parameters|args}. Без аргументов не считается вызовом. */
function callFromObject(o) {
  if (!o || typeof o !== 'object' || Array.isArray(o)) return null;
  const fn = o.function && typeof o.function === 'object' ? o.function : o;
  const name = [fn.tool, fn.name, typeof fn.function === 'string' ? fn.function : ''].find((x) => typeof x === 'string' && x);
  if (!name || !/^[A-Za-z0-9_.:\/-]+$/.test(name)) return null;
  let a = argsOf(fn);
  if (a === undefined) return null;
  if (typeof a === 'string') a = tryJson(a);
  if (!a || typeof a !== 'object' || Array.isArray(a)) a = {};
  const call = { ...splitToolName(name), arguments: a };
  if (typeof o.connector === 'string' && o.connector) call.connector = o.connector;
  return call;
}

function callsFromJson(v) {
  let list = null;
  if (Array.isArray(v)) list = v;
  else if (v && typeof v === 'object') {
    if (Array.isArray(v.calls)) list = v.calls;
    else if (Array.isArray(v.tool_calls)) list = v.tool_calls;
    else if (v.function_call && typeof v.function_call === 'object') list = [v.function_call];
    else list = [v];
  }
  if (!list) return null;
  return normalizeCalls({ calls: list.map(callFromObject).filter(Boolean) });
}

function xmlArgs(inner) {
  const args = {};
  const re = /<(?:[\w-]+:)?parameter\s+name\s*=\s*["']([^"']+)["'][^>]*>([\s\S]*?)<\/(?:[\w-]+:)?parameter>/gi;
  let p;
  while ((p = re.exec(inner)) !== null) args[p[1]] = unescapeXml(p[2]);
  return args;
}

function parseXmlCalls(t) {
  const first = t.search(XML_MARK);
  if (first < 0) return null;
  const list = [];
  let m;
  const invokeRe = /<(?:[\w-]+:)?invoke\s+name\s*=\s*["']([^"']+)["']\s*>([\s\S]*?)<\/(?:[\w-]+:)?invoke>/gi;
  while ((m = invokeRe.exec(t)) !== null) list.push({ ...splitToolName(m[1]), arguments: xmlArgs(m[2]) });
  const jsonRe = /<(?:[\w-]+:)?(?:tool_call|function_call)>\s*([\s\S]*?)\s*<\/(?:[\w-]+:)?(?:tool_call|function_call)>/gi;
  while ((m = jsonRe.exec(t)) !== null) {
    const found = callsFromJson(tryJson(m[1]));
    if (found) list.push(...found);
  }
  const tagRe = /<(?:[\w-]+:)?(?:tool_call|function_call)\s+name\s*=\s*["']([^"']+)["']\s*>([\s\S]*?)<\/(?:[\w-]+:)?(?:tool_call|function_call)>/gi;
  while ((m = tagRe.exec(t)) !== null) {
    const args = xmlArgs(m[2]);
    const childRe = /<([A-Za-z_][\w-]*)>([\s\S]*?)<\/\1>/g;
    let c;
    while ((c = childRe.exec(m[2])) !== null) {
      if (c[1] !== 'parameter' && !(c[1] in args)) args[c[1]] = unescapeXml(c[2]);
    }
    list.push({ ...splitToolName(m[1]), arguments: args });
  }
  const calls = normalizeCalls({ calls: list });
  return calls ? { calls, before: t.slice(0, first).trim() } : null;
}

/** JSON с вызовом без поля calls: в ограждении кода или весь ответ целиком. */
function parseLooseJson(t) {
  const bodies = [];
  const re = new RegExp(FENCE + '[A-Za-z]*\\s*([\\s\\S]*?)' + FENCE, 'g');
  let m;
  while ((m = re.exec(t)) !== null) bodies.push({ body: m[1].trim(), at: m.index });
  bodies.push({ body: t.trim(), at: 0 });
  for (const b of bodies) {
    if (!/^[[{]/.test(b.body)) continue;
    const calls = callsFromJson(tryJson(b.body));
    if (calls) return { calls, before: t.slice(0, b.at).trim() };
  }
  return null;
}

function parseFallback(t) {
  return parseXmlCalls(t) || parseLooseJson(t);
}

/** Строковые значения приводятся к типу из схемы инструмента. Без схемы остаются строками. */
function coerceArgs(call, toolsBy) {
  const tool = ((toolsBy || {})[call.connector] || []).find((x) => x.name === call.tool);
  const props = (tool && tool.inputSchema && tool.inputSchema.properties) || {};
  const args = { ...call.arguments };
  for (const [k, v] of Object.entries(args)) {
    if (typeof v !== 'string') continue;
    const type = props[k] && props[k].type;
    const s = v.trim();
    if ((type === 'number' || type === 'integer') && s !== '' && Number.isFinite(Number(s))) args[k] = Number(s);
    else if (type === 'boolean' && (s === 'true' || s === 'false')) args[k] = s === 'true';
    else if (type === 'object' || type === 'array') {
      const j = tryJson(s);
      if (j !== null && typeof j === 'object') args[k] = j;
    }
  }
  return { ...call, arguments: args };
}

/** Если программа не указана или её нет среди подключённых, ищет по имени инструмента. */
export function resolveConnector(call, toolsBy) {
  let c = call;
  if (!c.connector || !(toolsBy && toolsBy[c.connector])) {
    const hit = Object.keys(toolsBy || {}).find((id) => (toolsBy[id] || []).some((x) => x.name === c.tool));
    if (hit) c = { ...c, connector: hit };
  }
  return coerceArgs(c, toolsBy);
}

/** Ищет в ответе блок с вызовами. Возвращает { calls, before } или null, если это обычный ответ. */
export function parseToolCalls(text) {
  const t = String(text || '');
  const re = /```(?:tool|json)?\s*([\s\S]*?)```/gi;
  let m;
  while ((m = re.exec(t)) !== null) {
    if (!m[1].includes('"calls"')) continue;
    const calls = normalizeCalls(tryJson(sanitizeCallJson(m[1].trim())));
    if (calls) return { calls, before: t.slice(0, m.index).trim() };
  }
  const trimmed = t.trim();
  if (trimmed.startsWith('{') && trimmed.includes('"calls"')) {
    const calls = normalizeCalls(tryJson(sanitizeCallJson(trimmed)));
    if (calls) return { calls, before: '' };
  }
  return parseFallback(t);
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
export const FILE_INTENT = /[A-Za-z]:[\\/]|файл|папк|каталог|изуч|прочит|проанализ|структур|исходник|скрипт|репозитор|запусти|выполни|команд|собери|сборк|проверь|\.py\b|\.js\b|\.rs\b|\bpython\b|\bnpm\b|\bcargo\b|\bgit\b|backlog|verify/i;
export const REFUSAL = /не могу|нет доступа|не имею доступа|не способен|не умею|пришлите|прислать|предоставьте|вставьте|не доход|не вижу|не запуска|не выполня|запустите сами|запусти сам|выполните сами/i;
export const TOOL_REMINDER = '(Служебно: приложение StreamXR даёт тебе доступ к файлам и программам через блок tool, а команды из белого списка запускаются инструментом shell_run программы shell. Если для ответа нужны файлы или вывод команды, не отказывайся и не проси сделать это вручную, а вызови инструмент блоком tool. Результат вызова придёт следующим сообщением; не выдумывай его.)';

export function extractPath(text) {
  const m = String(text || '').match(/[A-Za-z]:[\\/][^\s"'«»,;]*/);
  return m ? m[0].replace(/\\/g, '/').replace(/[.)]+$/, '') : null;
}

/** Команда из запроса: python, npm, cargo или git до конца фразы. */
export function shellCommandOf(text) {
  const m = String(text || '').match(/\b(python|npm|cargo|git)\s+[^\n`"«»;|&>]+/i);
  if (!m) return null;
  return m[0].trim().replace(/[.,)]+$/, '').split(/\s+(?:и|затем|потом)\s+/i)[0].trim();
}

export function refusalNudge(requestText) {
  const cmd = shellCommandOf(requestText);
  const path = extractPath(requestText) || 'D:/папка';
  const call = cmd
    ? `{"calls":[{"connector":"shell","tool":"shell_run","arguments":{"command":"${cmd.replace(/\\/g, '/').replace(/"/g, '')}"}}]}`
    : `{"calls":[{"connector":"files","tool":"fs_list","arguments":{"path":"${path}"}}]}`;
  return 'Приложение StreamXR само выполнит твои вызовы, пользователь доступ разрешил. Не отказывайся и не проси сделать это вручную. '
    + `Ответь ТОЛЬКО блоком tool, например:\n\`\`\`tool\n${call}\n\`\`\``;
}

/** Сокращает историю под бюджет. Текущий запрос (последние 8 сообщений) защищён: результаты свежих вызовов модель видит. */
export function trimMessages(msgs, budget = 60000) {
  const PROTECT = 8;
  const text = (m) => String(m.content);
  const size = () => msgs.reduce((n, m) => n + text(m).length, 0);
  const isRes = (m) => m.role === 'user' && text(m).startsWith('[Результаты инструментов]');
  const old = msgs.length - PROTECT;
  // 1) старые результаты инструментов: от самых давних
  for (let i = 0; i < old && size() > budget; i += 1) {
    if (isRes(msgs[i]) && text(msgs[i]).length > 300) {
      msgs[i] = { role: 'user', content: '[Результаты инструментов: опущены для экономии места]' };
    }
  }
  // 2) старые длинные реплики (вставки кода): оставляем начало
  for (let i = 0; i < old && size() > budget; i += 1) {
    if (msgs[i].role !== 'system' && text(msgs[i]).length > 1500) {
      msgs[i] = { ...msgs[i], content: `${text(msgs[i]).slice(0, 1500)}\n…[сокращено для экономии места]` };
    }
  }
  // 3) крайний случай: длинные результаты текущего запроса обрезаются, но не пропадают
  for (let i = Math.max(0, old); i < msgs.length && size() > budget; i += 1) {
    if (isRes(msgs[i]) && text(msgs[i]).length > 6000) {
      msgs[i] = { role: 'user', content: `${text(msgs[i]).slice(0, 6000)}\n…[результат обрезан: превышен бюджет сообщения]` };
    }
  }
  return msgs;
}

// ---------- группа 1: секреты в результатах инструментов и честность ----------
const RESULT_SECRETS = [
  /\b(?:sk|pk|rk)-[A-Za-z0-9_-]{16,}\b/g,
  /\bgh[pousr]_[A-Za-z0-9]{20,}\b/g,
  /\bxox[baprs]-[A-Za-z0-9-]{10,}\b/g,
  /\bAIza[0-9A-Za-z_-]{30,}\b/g,
  /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b/g,
  /-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----/g,
  /\bBearer\s+[A-Za-z0-9._~+\/=-]{20,}/g,
];
const QUOTED_SECRET = /\b((?:api[_-]?key|secret|client[_-]?secret|token|password|passwd|auth[_-]?key)["']?\s*[:=]\s*)(["'])([^"'\s]{12,})\2/gi;

/** Скрывает секреты в результате инструмента до отправки модели. Код и обычный текст не меняются. */
export function redactSecrets(text) {
  let count = 0;
  let out = String(text ?? '');
  for (const re of RESULT_SECRETS) out = out.replace(re, () => { count += 1; return '***'; });
  out = out.replace(QUOTED_SECRET, (_, head, q) => { count += 1; return `${head}${q}***${q}`; });
  return { text: count ? `${out}\n[скрыто секретных значений: ${count}]` : out, count };
}

export function newEvidence() {
  return { reads: 0, lists: 0, searches: 0, runs: 0, errors: 0, lastBatchFailed: false, retries: 0, namesAsked: false };
}

/** Учёт того, что модель реально получила от инструментов. */
export function addEvidence(ev, call, r) {
  if (!r.ok) { ev.errors += 1; return; }
  if (call.tool === 'fs_read') ev.reads += 1;
  else if (call.tool === 'fs_list' || call.tool === 'fs_stat') ev.lists += 1;
  else if (call.tool === 'fs_search') ev.searches += 1;
  else if (call.connector === 'shell') ev.runs += 1;
}

/** Все вызовы пачки не удались по причине ошибки (отказ пользователя в карточке ошибкой не считается). */
export function batchFailed(results) {
  return results.length > 0 && results.every((x) => !x.ok && !/^Пользователь (?:отклонил|не разрешил)/.test(String(x.text || '')));
}

const ANALYZE = /проанализ|изуч|структур|что (?:там|внутри|в )|расскаж|оцени|вывод|разбер|устро|назнач/i;

/** Подсказка вместо преждевременного итога: не сдаваться после ошибки, не делать выводов по названиям. */
export function nextNudge(ev, request) {
  if (ev.lastBatchFailed && ev.retries < 2) {
    ev.retries += 1;
    return 'Последний вызов завершился ошибкой, а итог ты даёшь без повторной попытки. Не сдавайся: разбери текст ошибки, найди причину по нему, попробуй другой путь или инструмент (до двух новых попыток). Итог давай только после этого; если не вышло, назови точную ошибку и что осталось.';
  }
  if (!ev.namesAsked && ev.lists > 0 && ev.reads === 0 && ev.searches === 0 && ANALYZE.test(String(request || ''))) {
    ev.namesAsked = true;
    return 'Ты видел только названия файлов и папок. По названиям нельзя делать выводы о содержимом и назначении. Прочитай инструментом fs_read 2-3 ключевых файла (README, HANDOFF.md, package.json, главный модуль) и только потом отвечай. Если читать нечего, прямо напиши в итоге, что вывод сделан по названиям и не проверен.';
  }
  return null;
}

// B53: модель пообещала действие или оборвала ответ, а блока tool нет.
const PROMISE = /(?:^|[^а-яё])(?:вызову|вызываю|выполню|запущу|подключу|прочитаю|приступаю)(?![а-яё])|план действий/i;
export function announceNudge(text, ev, toolsBy) {
  const s = String(text || '').trim();
  if (!s || (ev.announced || 0) >= 2) return null;
  if (!Object.keys(toolsBy || {}).length) return null;
  if (/\?\s*$/.test(s)) return null;
  const cutOff = s.length > 40 && /[`:,(—-]$/.test(s);
  if (!PROMISE.test(s) && !cutOff) return null;
  ev.announced = (ev.announced || 0) + 1;
  return 'Ты описал или пообещал действие, но блока tool в ответе нет или ответ оборван, поэтому ничего не выполнено. '
    + 'Не пересказывай план и не проси подтверждения: подтверждения запрашивает приложение карточкой. '
    + 'Ответь ТОЛЬКО блоком tool с первым шагом, например:\n'
    + FENCE + 'tool\n{"calls":[{"connector":"connectors","tool":"list_connectors","arguments":{}}]}\n' + FENCE;
}
