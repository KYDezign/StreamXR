import { sxOrchestrate, sxVerdict, sxLearn } from './streamOrchestrator';
function sxChatCommand(p) {
  const v = String(p || '').toLowerCase();
  if (v === 'router') return 'router_chat';
  if (v === 'ollama' || v === 'local') return 'sx_ollama_chat';
  return 'gigachat_chat';
}
// Обычный чат с моделью, у которой есть инструменты. Цикл: ответ модели → вызовы → результаты → ответ.
// Чтение внутри разрешённых папок идёт сразу, доступ к новой папке и любые изменения подтверждает пользователь.
// Каждый обмен пишется в журнал: так СТРИМ учится на запросах и их исходах.
import { useEffect, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { BACKLOG_TOOLS, backlogCall } from './backlogLive';
import { CONNECTOR_TOOLS, clearStop, connectorsCall, iterLimitFor, takeStop, getMode, decideCall, isTrusted, trustConnector, setAutoConnect, connectorSettings } from './autonomy';
import { mistakesBlock, mistakeHints, noteMistake } from './mistakes';
import {
  sanitizeRequest, detectTargets, foldJournal, findSimilar, experienceBlock, summarizeTools,
  buildSystem, parseToolCalls, formatToolResults, riskOf, guessFolder, rootFor,
  FILE_INTENT, REFUSAL, TOOL_REMINDER, refusalNudge, trimMessages,
  resolveConnector, hasToolMarkup, claimsAction, formatNudge, markupFailText,
  redactSecrets, newEvidence, addEvidence, batchFailed, nextNudge,
  tryJsonLoose, announceNudge,
} from './pipeline';
import { prepareWithStream } from './streamLayer';
import { live } from './liveStatus';
import { verifyWithCloud } from './cloudVerify';
import { pickLocalModel } from './modelAdvisor';
import { hardwareLine } from './hardware';

const MAX_ITER = 24;

// Терпимый разбор вызовов: голый JSON с calls и текст вида Tool call имя.инструмента.
function jsonAt(t, start) {
  let depth = 0, inStr = false, esc = false;
  for (let i = start; i < t.length; i++) {
    const ch = t[i];
    if (inStr) {
      if (esc) esc = false;
      else if (ch === '\\') esc = true;
      else if (ch === '"') inStr = false;
      continue;
    }
    if (ch === '"') { inStr = true; continue; }
    if (ch === '{') depth++;
    else if (ch === '}') { depth--; if (depth === 0) return { end: i + 1 }; }
  }
  return null;
}
function mkCalls(arr, before) {
  const calls = [];
  for (const c of Array.isArray(arr) ? arr : []) {
    if (!c || typeof c !== 'object') continue;
    let tool = String(c.tool || c.name || '').trim();
    if (!tool) continue;
    let connector = String(c.connector || '').trim();
    const args = c.arguments ?? c.args ?? c.parameters ?? {};
    if (!connector && tool.includes('.')) {
      const dot = tool.indexOf('.');
      connector = tool.slice(0, dot);
      tool = tool.slice(dot + 1);
    }
    calls.push({ connector, tool, arguments: args });
  }
  return calls.length ? { calls, before: String(before || '').trim() } : null;
}
function parseLoose(text) {
  const t = String(text || '');
  const idx = t.search(/\{\s*"calls"\s*:/);
  if (idx >= 0) {
    const box = jsonAt(t, idx);
    if (box) {
      try {
        const obj = tryJsonLoose(t.slice(idx, box.end));
        const r = mkCalls(obj.calls, t.slice(0, idx));
        if (r) return r;
      } catch (e) { void e; }
    }
  }
  const re = /Tool call\s+([A-Za-z0-9_.\-]+)/gi;
  let m, first = -1;
  const arr = [];
  while ((m = re.exec(t)) !== null) {
    if (first < 0) first = m.index;
    const rest = t.slice(m.index + m[0].length);
    const j = rest.indexOf('{');
    let args = {};
    if (j >= 0 && j < 200) {
      const box = jsonAt(rest, j);
      if (box) {
        try { args = (tryJsonLoose(rest.slice(j, box.end)) || {}); } catch (e) { void e; }
      }
    }
    arr.push({ name: m[1], arguments: args });
  }
  return arr.length ? mkCalls(arr, t.slice(0, first)) : null;
}
function parseAny(text) {
  const strict = parseToolCalls(text);
  return strict || parseLoose(text);
}

let toolsCache = null;
let toolsCacheAt = 0;
const TOOLS_TTL_MS = 5 * 60 * 1000;
async function loadToolsCached() {
  const now = Date.now();
  if (toolsCache && now - toolsCacheAt < TOOLS_TTL_MS) return toolsCache;
  toolsCache = await loadTools();
  toolsCacheAt = now;
  return toolsCache;
}
const short = (s, n) => (String(s).length > n ? `${String(s).slice(0, n)}…` : String(s));

function describeCall(call) {
  const a = call.arguments || {};
  if (call.connector === 'files') {
    if (call.tool === 'fs_edit') return `Файл: ${a.path}\nЗаменить:\n${short(a.old, 400)}\nНа:\n${short(a.new, 400)}`;
    if (call.tool === 'fs_write') return `Файл: ${a.path}${a.overwrite ? ' (перезапись, копия сохранится)' : ' (новый)'}\n${short(a.content, 400)}`;
    return `${call.tool}: ${a.path}`;
  }
  return `${call.connector}.${call.tool}\n${short(JSON.stringify(a), 500)}`;
}

function callLabel(call) {
  const a = call.arguments || {};
  const target = a.path || a.query || '';
  return `${call.connector}.${call.tool}${target ? ` ${short(target, 80)}` : ''}`;
}

const SHELL_TOOLS = [{
  name: 'shell_run',
  description: 'Запускает команду из белого списка в папке проекта. Основные: python ai_harness.py (state, read, find, edit, verify, build, log), python backlog.py (resume, show, next, add, done), python mistakes.py, python verify_python.py, python repo_hygiene.py --brief или apply --yes (только уверенные находки уходят в восстанавливаемый карантин), python stream_self.py (all, doctor), python stream_selfknowledge.py, python auto_builder.py, python programs.py (scan, status, launch, ready), python check_project.py. Точный список смотри в AI_STATE.md, раздел «Белый список shell_run». Символы |, >, &, ;, --output и перевод строки запрещены. Одна команда на вызов, без кавычек и знаков в конце.',
}];

async function loadTools() {
  const out = {};
  out.shell = SHELL_TOOLS;
  out.connectors = CONNECTOR_TOOLS;
  out.backlog = BACKLOG_TOOLS;
try { out.figma_bridge = await invoke('figma_tools'); } catch { /* мост не поднят */ }
  try { out.files = await invoke('fs_tools'); } catch { /* нет файлового коннектора */ }
  try {
    for (const id of await invoke('mcp_status')) {
      try { out[id] = await invoke('mcp_tools', { id }); } catch { /* пропускаем */ }
    }
  } catch { /* нет MCP */ }
  return out;
}


// --- Автораспределение моделей по типу задачи (model_routing.json), без пауз: ---
// --- все текстовые классы указывают на одну резидентную модель. ---
const ROUTE_CLASSES = [
  ['vision', /скрин|png|картин|фото|снимок|сверь визуально/i],
  ['design', /figma|фигм|макет|экран|компонент|токен|дизайн|отрисуй|библиотек|спектр/i],
  ['code', /код|скрипт|python|rust|javascript|функци|баг|ошибк|правк|рефактор|compile|build/i],
  ['reason', /бэклог|backlog|план|задач|проанализ|сравни|архитект|причин|вывод|исслед/i],
];
function routeClass(text) {
  const s = String(text || '');
  for (const [id, re] of ROUTE_CLASSES) { if (re.test(s)) return id; }
  return 'chat';
}
let routingCache = null;
let routingCacheAt = 0;
async function loadRouting() {
  const now = Date.now();
  if (routingCache && now - routingCacheAt < 60000) return routingCache;
  try {
    const raw = await invoke('fs_call', { tool: 'fs_read', arguments: { path: 'D:/XR/StreamXR/model_routing.json', max_lines: 200 } });
    const body = String(raw || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n');
    routingCache = JSON.parse(body);
  } catch (e) { routingCache = {}; }
  routingCacheAt = now;
  return routingCache;
}

export function useAgent({ provider, model, providerLabel, projectName, modeLabel }) {
  const [events, setEvents] = useState([]);
  const [asks, setAsks] = useState({});
  const [journalPath, setJournalPath] = useState('');
  const resolvers = useRef({});

  useEffect(() => {
    invoke('journal_read', { limit: 800 }).then(setEvents).catch(() => {});
    invoke('journal_info').then(setJournalPath).catch(() => {});
    invoke('figma_bridge_start').catch(() => {});
    invoke('figma_bridge_start').catch(() => {});
  }, []);

  
// Фильтр секретов из событий журнала: те же паттерны, что и в sanitizeRequest.
function redactEvent(event) {
  const SECRET_PATTERNS = [
    /sk-[A-Za-z0-9]{20,}/g,
    /ghp_[A-Za-z0-9]{36}/g,
    /glpat-[A-Za-z0-9_-]{20,}/g,
    /eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/g,
    /\b220[0-4]\d{13}\b/g,
    /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/g,
    /(?:password|passwd|secret|token|api[_-]?key)\s*[:=]\s*\S+/gi,
  ];
  const USER_PATH = /\b([A-Z]:\\Users\\)[^\\/\s]+/g;
  function clean(s) {
    if (typeof s !== 'string') return s;
    let out = s;
    for (const re of SECRET_PATTERNS) out = out.replace(re, '***');
    out = out.replace(USER_PATH, '$1<user>');
    return out;
  }
  function walk(v) {
    if (typeof v === 'string') return clean(v);
    if (Array.isArray(v)) return v.map(walk);
    if (v && typeof v === 'object') {
      const out = {};
      for (const k of Object.keys(v)) out[k] = walk(v[k]);
      return out;
    }
    return v;
  }
  return walk(event);
}

async function log(taskId, type, data) {
    const event = { taskId, type, t: Date.now(), ...data };
    setEvents((e) => [...e, event]);
    try { await invoke('journal_append', { event: redactEvent(event) }); } catch { /* журнал не должен ломать работу */ }
  }

  /** Вопрос пользователю прямо в чате. Возвращает id выбранной кнопки. */
  function askUser(spec, append) {
    const id = `a${Date.now()}${Math.floor(Math.random() * 1000)}`;
    setAsks((a) => ({ ...a, [id]: { ...spec, id, choice: null } }));
    append({ role: 'ask', askId: id });
    return new Promise((resolve) => { resolvers.current[id] = resolve; });
  }

  function answer(id, choice) {
    setAsks((a) => ({ ...a, [id]: { ...a[id], choice } }));
    const r = resolvers.current[id];
    delete resolvers.current[id];
    if (r) r(choice);
  }

  async function invokeCall(call, toolsBy) {
if (call.connector === 'figma_bridge') {
return invoke('figma_call', { tool: call.tool, arguments: call.arguments || {} });
}
    if (call.connector === 'backlog') {
      return backlogCall(call.tool, call.arguments || {});
    }
    if (call.connector === 'connectors') {
      return connectorsCall(call.tool, call.arguments, toolsBy, summarizeTools);
    }
    if (call.connector === 'shell') {
      return invoke('shell_run', { command: String(call.arguments?.command || '') });
    }
    return call.connector === 'files'
      ? invoke('fs_call', { tool: call.tool, arguments: call.arguments })
      : invoke('mcp_call', { id: call.connector, tool: call.tool, arguments: call.arguments });
  }

  /** Выполняет один вызов с нужными разрешениями. Возвращает { ok, text }. */
  let currentTurnRoles = [];
async function runCall(call, toolsBy, append, turnId) {
    const label = callLabel(call);
    const list = toolsBy[call.connector];
    if (!list) return { label, ok: false, text: `Программа «${call.connector}» не подключена.` };
    if (!list.some((t) => t.name === call.tool)) return { label, ok: false, text: `В программе «${call.connector}» нет инструмента «${call.tool}».` };

    const risk = riskOf(call.connector, call.tool);
    const rootsNow = call.connector === 'files' ? await invoke('fs_roots_get').catch(() => []) : [];
    const rootNow = call.connector === 'files' ? rootFor(call.arguments?.path, rootsNow) : null;
    const cs = call.connector === 'connectors' ? connectorSettings(String(call.arguments?.id || '')) : null;
    const policy = decideCall({
      mode: getMode(), risk, call, rootWritable: !!(rootNow && rootNow.write), trusted: isTrusted(call.connector),
      autoConnect: !!(cs && cs.auto), target: cs ? cs.target : '',
    });
    // совместимость с кодом ниже: auto — команда без вопроса, autoWrite — запись без вопроса
    const auto = !policy.ask && call.connector !== 'files' && risk !== 'read';
    const autoWrite = !policy.ask && call.connector === 'files' && risk !== 'read';
    if (policy.ask) {
      const choice = await askUser({
        title: policy.title || (risk === 'destructive'
          ? 'Модель хочет удалить'
          : risk === 'exec' ? 'Модель хочет выполнить команду' : 'Модель хочет изменить'),
        detail: `${policy.detail ? `${policy.detail}\\n\\n` : ''}${call.connector === 'shell' ? `Команда: ${call.arguments?.command || ''}\\n\\n` : ''}${describeCall(call)}${call.connector === 'files' && !(rootNow && rootNow.write) ? '\\n\\nЕсли папка открыта только для чтения, она будет открыта для записи.' : ''}`,
        danger: risk === 'destructive',
        options: policy.options || [
          { id: 'yes', label: 'Разрешить' },
          ...(policy.trustId ? [{ id: 'trust', label: `Разрешить и не спрашивать для «${policy.trustId}»` }] : []),
          { id: 'no', label: 'Отклонить' },
        ],
      }, append);
      await log(turnId, 'decision', { kind: choice === 'no' ? 'reject' : 'approve', note: label });
      if (choice === 'no') return { label, ok: false, text: 'Пользователь отклонил это действие.' };
      if (choice === 'trust') trustConnector(policy.trustId);
      if (choice === 'auto') setAutoConnect(String(call.arguments?.id || ''), true);
    } else if (risk !== 'read') {
      await log(turnId, 'decision', { kind: 'approve', note: label, by: `авто (${getMode()})` });
    }

    const attempt = async () => {
      try { return { ok: true, text: await invokeCall(call, toolsBy) }; } catch (e) { return { ok: false, text: String(e) }; }
    };
    const t0call = Date.now();
  let res = await attempt();

    if (!res.ok && call.connector === 'files') {
      if (/вне разрешённых|не выдан/.test(res.text)) {
        const folder = guessFolder(call.arguments.path);
        if (!folder) return { label, ok: false, text: `${res.text} Укажите полный путь вида D:/папка.` };
        const forWrite = risk !== 'read';
        const choice = await askUser({
          title: forWrite ? 'Разрешить запись в папку?' : 'Разрешить изучить папку?',
          detail: folder,
          options: forWrite
            ? [{ id: 'write', label: 'Читать и править' }, { id: 'no', label: 'Отказать' }]
            : [{ id: 'read', label: 'Только читать' }, { id: 'write', label: 'Читать и править' }, { id: 'no', label: 'Отказать' }],
        }, append);
        await log(turnId, 'decision', { kind: choice === 'no' ? 'reject' : 'approve', note: `доступ к папке` });
        if (choice === 'no') return { label, ok: false, text: 'Пользователь не разрешил доступ к этой папке.' };
        try {
          await invoke('fs_root_add', { path: folder, write: choice === 'write' });
          res = await attempt();
        } catch (e) {
          res = { ok: false, text: String(e) };
        }
      } else if (/только для чтения/.test(res.text) && risk !== 'read') {
        try {
          const roots = await invoke('fs_roots_get');
          const root = rootFor(call.arguments.path, roots);
          if (root) {
            await invoke('fs_root_set_write', { path: root.path, write: true });
            res = await attempt();
          }
        } catch (e) {
          res = { ok: false, text: String(e) };
        }
      }
    }
    const safe = redactSecrets(res.text);
    return { label, ok: res.ok, text: safe.text, ms: Date.now() - t0call };
  }

  /** Один запрос пользователя: цикл «модель → инструменты → модель», пока не будет обычного ответа. */
  async function runCore({ payload, text, append }) {
    const turnId = `t${Date.now()}`;
    const MAX_ITER = iterLimitFor();
    clearStop();
    live.phase('Разбираю запрос');
    const command = sxChatCommand(provider);
    const { clean: cleanRaw, redacted } = sanitizeRequest(text);
    // B53: короткое подтверждение («да», «давай», «продолжай») продолжает предыдущий запрос, а не начинает новый
    const CONFIRM = /^\s*(?:да|ок|окей|ok|okay|давай|делай|продолжай|продолжи|поехали|хорошо|согласен|согласна|подтверждаю|разрешаю|yes|y)[\s.!)]*$/i;
    const prevUser = (() => {
      const us = (payload || []).filter((m) => m && m.role === 'user');
      return us.length > 1 ? String(us[us.length - 2].content || '') : '';
    })();
    const clean = CONFIRM.test(cleanRaw) && prevUser
      ? `${sanitizeRequest(prevUser).clean}\n\n(Пользователь подтвердил: «${cleanRaw}». Выполняй план из предыдущего запроса сейчас, вызывая инструменты блоком tool.)`
      : cleanRaw;
    if (redacted > 0) append({ role: 'system', content: `Из запроса убрано секретных данных: ${redacted}.` });

    const toolsBy = await loadToolsCached();
    const figmaTask = /figma|фигм/i.test(clean);
    const localTask = provider === 'ollama' || provider === 'local';
  // === САМОЗНАНИЕ v3: доступ к своему проекту и ответ из паспорта, без модели и облака ===
  const SELF_ROOT3 = 'D:/XR/StreamXR';
  const SELF_INTENT3 = /streamxr|стрим|систем|интерфейс|приложен|из чего|состав|архитектур|компонент|модул|версия|агент|навык|инструмент|коннектор|паспорт|обуча|учишься|твой|твоя|твои|состояни/i;
  let selfBody3 = '';
  // (блок самознания перенесён ниже маршрутизации, см. САМОЗНАНИЕ v4)

  const routeCfg = await loadRouting();
  const routeCls = routeClass(clean);
  let routedModel = model;
  const provTable = (routeCfg && routeCfg[provider]) || {};
  const isLocalProv = provider === 'ollama' || provider === 'local';
  const autoLocal = isLocalProv ? await pickLocalModel(routeCls).catch(() => '') : '';
  const wantModel = autoLocal || provTable[routeCls] || provTable.chat || model;
  if (wantModel && wantModel !== model) {
    let allowed = true;
    if (provider === 'ollama' || provider === 'local') {
      const tags = await invoke('sx_ollama_tags').catch(() => null);
      allowed = !!tags && (tags.models || []).some((m) => (m.name || m) === wantModel);
    } else if (provider === 'router') {
      const ids = await invoke('router_models').catch(() => []);
      allowed = (ids || []).indexOf(wantModel) >= 0;
    }
    if (allowed) routedModel = wantModel;
  }
  if (routedModel !== model) {
    try { window.dispatchEvent(new CustomEvent('sx-model-routed', { detail: { model: routedModel, role: routeCls } })); } catch (e) { void e; }
    append({ role: 'system', content: 'Маршрутизация: тип задачи «' + routeCls + '» → модель ' + routedModel + (autoLocal ? ' (авто, подбор под ваш компьютер).' : ' (авто, model_routing.json).') });
  }


  // === SELF-PATH v2: короткие вопросы о себе — из реестра, без модели и веб-поиска ===
  const SELF_REGISTRY = 'D:/XR/StreamXR/stream_registry.md';
  const selfNorm = (s) => String(s || '').toLowerCase().replace(/ё/g, 'е')
    .replace(/\s+/g, ' ').replace(/[?!.\s]+$/, '').trim();
  const SELF_ASKS = [
    /^(а )?что (ты )?умеешь$/,
    /^что ты можешь$/,
    /^кто ты$/,
    /^расскажи о себе$/,
    /^из чего (ты )?состоишь$/,
    /^какие (у тебя )?(есть )?агенты$/,
    /^какие (у тебя )?(есть )?модели$/,
    /^какие (у тебя )?(есть )?навыки$/,
    /^какие (у тебя )?(есть )?инструменты$/,
    /^какая (у тебя )?версия$/,
    /^(покажи|дай) (реестр|статус|состояние)( ядра| стрим)?$/
  ];
  if (SELF_ASKS.some((re) => re.test(selfNorm(clean)))) {
    const strip = (raw) => String(raw || '').split('\n')
      .filter((l) => !l.startsWith('— строки'))
      .map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n').trim();
    let body = '';
    let err = '';
    try {
      body = strip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: SELF_REGISTRY, max_lines: 400 } }));
    } catch (e) { err = String(e); }
    if (!body) {
      const rootsNow = await invoke('fs_roots_get').catch(() => []);
      for (const r of (rootsNow || [])) {
        if (body) break;
        try {
          const p = String(r.path).replace(/[\\/]+$/, '') + '/stream_registry.md';
          body = strip(await invoke('fs_call', { tool: 'fs_read', arguments: { path: p, max_lines: 400 } }));
        } catch (e) { err = String(e); }
      }
    }
    if (!body) {
      const groups = Object.entries(toolsBy || {}).map(([id, list]) => '- ' + id + ': ' + ((list || []).length) + ' инстр.');
      const oll = await invoke('sx_ollama_tags').catch(() => null);
      const loc = ((oll && oll.models) || []).map((m) => m.name || m);
      const cs = foldJournal(events);
      body = [
        'Реестр ядра не прочитан: ' + SELF_REGISTRY + (err ? ' — ' + err : ''),
        'Обновите его командой: python stream_status.py',
        '',
        'Что известно сейчас:',
        'Инструменты:',
        (groups.join('\n') || '- нет подключённых'),
        'Локальные модели: ' + (loc.join(', ') || 'Ollama недоступна'),
        'Журнал опыта: случаев ' + cs.length
          + ', успешно ' + cs.filter((c) => c.outcome === 'ok').length
          + ', неудачно ' + cs.filter((c) => c.outcome === 'fail').length
      ].join('\n');
    }
    await log(turnId, 'request', { text: clean, project: projectName || '' });
    append({ role: 'assistant', content: body, meta: providerLabel + ' · реестр ядра', turnId });
    return;
  }


  

    
  // === САМОЗНАНИЕ v4: живая сводка состояния, паспорт по запросу ===
  if (!figmaTask && SELF_INTENT3.test(clean)) {
    const strip4 = (raw) => String(raw || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n').trim();
    const roots4 = await invoke('fs_roots_get').catch(() => []);
    const norm4 = (s) => String(s || '').toLowerCase().replace(/\\/g, '/').replace(/\/+$/, '');
    let has4 = (roots4 || []).some((r) => norm4(SELF_ROOT3).startsWith(norm4(r.path)));
    if (!has4) {
      const ch4 = await askUser({
        title: 'Разрешить читать папку проекта StreamXR?',
        detail: SELF_ROOT3 + '\n\nБез доступа я не могу прочитать свой паспорт и снять состояние. Выдумывать не буду.',
        options: [{ id: 'read', label: 'Только читать' }, { id: 'write', label: 'Читать и править' }, { id: 'no', label: 'Отказать' }],
      }, append);
      await log(turnId, 'decision', { kind: ch4 === 'no' ? 'reject' : 'approve', note: 'доступ к своему проекту' });
      if (ch4 !== 'no') { try { await invoke('fs_root_add', { path: SELF_ROOT3, write: ch4 === 'write' }); has4 = true; } catch (e) { void e; } }
    }
    if (!has4) {
      await log(turnId, 'request', { text: clean, project: projectName || '' });
      append({ role: 'assistant', content: 'Доступ к папке проекта не выдан. Разрешите чтение ' + SELF_ROOT3 + ' — и я покажу версию, подключённые редакторы, модели, задачи и уровень обучения по фактам.', meta: providerLabel + ' · нет доступа', turnId });
      return;
    }
    let pass4 = '';
    try { pass4 = strip4(await invoke('fs_call', { tool: 'fs_read', arguments: { path: SELF_ROOT3 + '/STREAM_SELF.md', max_lines: 400 } })); } catch (e) { void e; }
    if (/паспорт целиком|полный паспорт|весь паспорт|все разделы/i.test(clean) && pass4) {
      await log(turnId, 'request', { text: clean, project: projectName || '' });
      append({ role: 'assistant', content: pass4, meta: providerLabel + ' · паспорт целиком', turnId });
      return;
    }
    const ver4 = await invoke('app_version').catch(() => '');
    const lvl4 = await invoke('journal_level').catch(() => null);
    const tags4 = await invoke('sx_ollama_tags').catch(() => null);
    const mcp4 = await invoke('mcp_status').catch(() => []);
    const fb4 = await invoke('figma_bridge_status').catch(() => null);
    const ag4 = await invoke('sx_agents').catch(() => []);
    const sk4 = await invoke('sx_skills').catch(() => []);
    let tasks4 = [];
    try { const raw4 = await backlogCall('list_tasks', {}); const o4 = typeof raw4 === 'string' ? JSON.parse(raw4) : raw4; tasks4 = Array.isArray(o4) ? o4 : ((o4 && (o4.tasks || o4.items)) || []); } catch (e) { void e; }
    let doc4 = '';
    try { doc4 = strip4(await invoke('fs_call', { tool: 'fs_read', arguments: { path: SELF_ROOT3 + '/docs/SELF_REPORT.md', max_lines: 40 } })); } catch (e) { void e; }
    const cnt4 = (st) => tasks4.filter((t) => String(t.status || 'todo') === st).length;
    const loc4 = (tags4 && tags4.models) || [];
    const L4 = [];
    L4.push('**Состояние StreamXR сейчас**');
    L4.push('Версия в окне: ' + (ver4 || 'не определена') + '. Отвечает: ' + providerLabel + ' · ' + routedModel + ' (тип задачи «' + routeCls + '»).');
    L4.push('Ollama: ' + ((tags4 && tags4.available) ? ('работает, моделей ' + loc4.length) : 'не отвечает') + (loc4.length ? ' — ' + loc4.slice(0, 8).join(', ') : '') + '.');
    L4.push('Редакторы: ' + ((mcp4 && mcp4.length) ? mcp4.join(', ') : 'ни один не подключён') + '; мост Figma: ' + ((fb4 && fb4.plugin) ? 'плагин на связи' : 'плагин не запущен') + '.');
    L4.push('Агентов ' + ((ag4 || []).length) + ', навыков ' + ((sk4 || []).length) + ' — те же числа, что в панели «Ядро СТРИМ».');
    if (tasks4.length) L4.push('Бэклог: ' + tasks4.length + ' задач — готово ' + cnt4('done') + ', в работе ' + cnt4('doing') + ', осталось ' + (tasks4.length - cnt4('done') - cnt4('doing')) + '.');
    if (lvl4) L4.push('Обучение: уровень ' + lvl4.level + ', оценок ' + lvl4.total + ' (удачных ' + lvl4.ok + ', неудачных ' + lvl4.fail + '), до следующего уровня ' + Math.max(0, (lvl4.next_at || 0) - (lvl4.total || 0)) + '.');
    const head4 = doc4.split('\n').find((l) => /Ошибок:/.test(l)) || '';
    if (head4) L4.push('Самодиагностика: ' + head4.trim());
    const warn4 = doc4.split('\n').filter((l) => /ВНИМАНИЕ|ОШИБКА/.test(l)).slice(0, 3);
    if (warn4.length) L4.push('Требует внимания:\n' + warn4.map((l) => '- ' + l.replace(/^[-\s]*/, '')).join('\n'));
    if (!pass4) L4.push('Паспорт STREAM_SELF.md не найден — соберите: python stream_selfknowledge.py');
    if (/из чего|состав|интерфейс|модул|компонент|архитектур/i.test(clean) && pass4) {
      const secs4 = pass4.split('\n## ').filter((s) => /^[23]\./.test(s)).map((s) => '## ' + s.trim());
      if (secs4.length) L4.push('', secs4.join('\n\n'));
    }
    L4.push('', 'Скажи «паспорт целиком» — выведу все разделы: интерфейс, модули, инструменты, модели, обучение, команды самопроверки.');
    await log(turnId, 'request', { text: clean, project: projectName || '' });
    append({ role: 'assistant', content: L4.join('\n'), meta: providerLabel + ' · живое состояние (команды и файлы)', turnId });
    return;
  }

  const sxRoots = await invoke('fs_roots_get').catch(() => []);
    live.phase('Подбираю агентов и модель');
    const sxRes = await sxOrchestrate({ text: clean, provider, model, toolsBy, roots: sxRoots, append });
    const sxPlanRef = sxRes.plan;
  currentTurnRoles = (sxPlanRef && (sxPlanRef.agents || sxPlanRef.roles || sxPlanRef.targets)) || [];
    live.agents(currentTurnRoles);
    live.route({ cls: routeCls, model: routedModel, auto: !!autoLocal });
    let sxInjected = false;

    const roots = await invoke('fs_roots_get').catch(() => []);
    const sum = summarizeTools(toolsBy, detectTargets(clean), { perConnector: 12, maxChars: 3500 });
    const known = foldJournal(events);
    const prep = await prepareWithStream({ text: clean, cases: known, lexical: findSimilar(clean, known) });
    if (prep.notes.length) append({ role: 'system', content: `СТРИМ: ${prep.notes.join('; ')}.` });
    
  const system = buildSystem({ toolsText: sum.text, experience: prep.experience, roleText: prep.roleText, project: projectName, mode: modeLabel, roots, request: clean });

    const msgs = [{ role: 'system', content: system + mistakesBlock(clean) }, ...payload];
    for (let i = msgs.length - 1; i >= 0; i -= 1) {
      if (msgs[i].role === 'user') {
        msgs[i] = { role: 'user', content: FILE_INTENT.test(clean) ? `${clean}\n\n${TOOL_REMINDER}` : clean };
        break;
      }
    }
    if (/устанавливай|релиз|проверяй/i.test(clean) && !/бэклог|backlog/i.test(clean)) {
    append({ role: 'system', content: 'Задача требует проверки и установки: после изменений вызови shell_run с командой «python auto_builder.py» и приведи вердикт из вывода.' });
  }
  
  await log(turnId, 'request', { text: clean, project: projectName || '' });

    let lastModel = model;
    let nudged = false;
    let emptyRetried = false;
    let lastSig = '';
    let repeats = 0;
    let stopLoop = false;
    const evidence = newEvidence();
    let formatRetried = false;
    let changed = 0;
    const createdFigmaIds = [];
    // Автономность: факты по вызовам инструментов, а не по словам модели.
    const factsDone = [];
    const factsFail = [];
    let failKey = '';
    let failRepeat = 0;
 let skips = 0;
    const factsReport = () => {
      if (!factsDone.length && !factsFail.length) return;
      const cut = (s, n) => (String(s).length > n ? String(s).slice(0, n) + '…' : String(s));
      const rows = ['Приложение, по фактическим результатам инструментов:'];
      rows.push(`изменений: ${factsDone.length}, ошибок: ${factsFail.length}.`);
      if (factsDone.length) rows.push('Изменено: ' + factsDone.slice(0, 12).map((x) => cut(x, 80)).join('; '));
      if (factsFail.length) rows.push('Не выполнено: ' + factsFail.slice(0, 8).map((x) => cut(x, 160)).join('; '));
      rows.push('Сборка и работа в окне этим отчётом не проверены.');
      append({ role: 'system', content: rows.join('\n') });
    };
    const sxFallbackCalls = (text) => {
      const s = String(text || '');
      const one = (raw) => { try { const o = JSON.parse(raw); if (o && (o.tool || o.connector)) return o; } catch (e) {} return null; };
      const grab = (raw) => { try { const o = JSON.parse(raw); if (o && Array.isArray(o.calls)) return o.calls; if (Array.isArray(o)) return o; } catch (e) {} return null; };
      const repair = (frag) => {
        let inStr = false, esc = false; const stack = [];
        for (let i = 0; i < frag.length; i++) { const ch = frag[i];
          if (esc) { esc = false; continue; }
          if (ch === '\\' && inStr) { esc = true; continue; }
          if (ch === '"') { inStr = !inStr; continue; }
          if (inStr) continue;
          if (ch === '{' || ch === '[') stack.push(ch);
          else if (ch === '}' || ch === ']') stack.pop();
        }
        let base = frag;
        if (inStr) base += '"';
        base = base.replace(/[,,:\s]+$/, '');
        let tail = '';
        for (let i = stack.length - 1; i >= 0; i--) tail += stack[i] === '{' ? '}' : ']';
        return one(base + tail);
      };
      const fences = s.match(/```[a-z]*\s*[\s\S]*?```/g) || [];
      for (const f of fences) { const body = f.replace(/^```[a-z]*\s*/, '').replace(/```$/, ''); const c = grab(body.trim()); if (c && c.length) return c; }
      const ci = s.indexOf('"calls"');
      if (ci < 0) return null;
      const ai = s.indexOf('[', ci);
      if (ai < 0) return null;
      const calls = []; let depth = 0, start = -1;
      for (let i = ai + 1; i < s.length; i++) { const ch = s[i];
        if (ch === '{') { if (depth === 0) start = i; depth += 1; }
        else if (ch === '}') { depth -= 1; if (depth === 0 && start >= 0) { const c = one(s.slice(start, i + 1)); if (c) calls.push(c); start = -1; } }
        else if (ch === ']' && depth === 0) break;
      }
      if (calls.length) return calls;
      const objStart = s.lastIndexOf('{', ci);
      if (objStart >= 0) { const whole = repair(s.slice(objStart)); if (whole) { const inner = grab(JSON.stringify({ calls: [whole] })); if (inner && inner.length) return inner; } }
      if (start >= 0) { const c = repair(s.slice(start)); if (c) return [c]; }
      return null;
    };
    let autoSearched = false;
    
    
 // === ФАКТЫ ВМЕСТО ДОГАДОК: реальные задачи, папки и аргументы инструментов ===
 let factsInjected = false;
 const injectFacts = async () => {
   if (factsInjected) return;
   factsInjected = true;
   const L = [];
   try {
     const bl = await backlogCall('list_tasks', {});
     const obj = typeof bl === 'string' ? JSON.parse(bl) : bl;
     const arr = Array.isArray(obj) ? obj : ((obj && (obj.tasks || obj.items)) || []);
     if (arr.length) {
       L.push('ЗАДАЧИ БЭКЛОГА — используй РОВНО эти id, других не существует:');
       for (const t of arr.slice(0, 40)) {
         L.push('- ' + (t.id || '?') + ' [' + (t.pri || '-') + '] ' + (t.status || 'todo') + ' :: ' + (t.title || '') + ((t.deps && t.deps.length) ? ' (deps: ' + t.deps.join(', ') + ')' : ''));
       }
     }
   } catch (e) { L.push('Бэклог не прочитан: ' + String(e)); }
   const rootPath = (roots && roots[0] && roots[0].path) || 'D:/XR/StreamXR';
   try {
     const ls = await invoke('fs_call', { tool: 'fs_list', arguments: { path: rootPath, depth: 1 } });
     const dirs = String(ls || '').split('\n').map((s) => s.trim()).filter((s) => s.endsWith('/')).slice(0, 40);
     if (dirs.length) L.push('РЕАЛЬНЫЕ ПАПКИ в ' + rootPath + ' (зоны агентов rust-tauri, react-ui, release — это НЕ папки, таких путей нет):\n' + dirs.join('\n'));
   } catch (e) { L.push('Список папок не получен: ' + String(e)); }
   const A = [];
   for (const cid of Object.keys(toolsBy || {})) {
     for (const t of (toolsBy[cid] || []).slice(0, 14)) {
       const props = (t.inputSchema && t.inputSchema.properties) || (t.parameters && t.parameters.properties) || null;
       A.push('- ' + cid + '.' + t.name + (props ? ' аргументы: ' + Object.keys(props).join(', ') : ''));
     }
   }
   if (A.length) L.push('ИНСТРУМЕНТЫ И ИХ АРГУМЕНТЫ — имена аргументов бери только отсюда:\n' + A.join('\n'));
   L.push('РЕЖИМ РАБОТЫ: если запрос требует действий — выполняй задачи по очереди до конца в этом же ходе. Не останавливайся ради промежуточного отчёта и не спрашивай подтверждения между задачами. Если шаг невозможен (нет папки, нет связи с редактором) — пометь его заблокированным и перейди к СЛЕДУЮЩЕЙ задаче, не повторяй тот же вызов. Итог дай один раз, когда очередь исчерпана или упёрся в лимит.');
   msgs.push({ role: 'system', content: 'ФАКТЫ ПРОЕКТА. Опирайся только на них; не выдумывай id задач, пути и имена аргументов.\n\n' + L.join('\n\n') });
 };
 await injectFacts();

const STREAM_DESC = [
'## КАК РАБОТАЕТ СТРИМ (внутренний процесс, отвечай по этим фактам)',
'',
'1. Разбор запроса: определяю тип задачи (chat, code, reason, vision, design) по ключевым словам.',
'2. Выбор агентов и модели: оркестратор подбирает роли под задачу, модель берётся из model_routing.json по типу задачи; локальные модели Ollama не уходят в облако.',
'3. Сбор фактов: читаю реальные данные инструментами backlog, fs_list, fs_read, sx_agents, sx_ollama_tags, mcp_status, figma_bridge.',
'4. План и выполнение: строю план из шагов и выполняю по одному шагу за ход; вызовы оформляю блоком tool с JSON вида calls.',
'5. Проверка результата: читаю ответ инструмента и сверяю по фактам, а не по словам модели.',
'6. Итог: даю один финальный ответ с фактами из инструментов; промежуточные отчёты не вывожу.',
'7. Обучение: каждый обмен пишется в journal.jsonl; оценки пользователя поднимают уровень СТРИМ и подмешивают похожий прошлый опыт.',
'8. Правила рассуждения: не выдумываю id, пути и аргументы; не повторяю провалившийся вызов с теми же аргументами; ничего не удаляю, лишнее уходит в карантин.',
].join('\n');
const SELF_PROCESS_RE = /опиши процесс|как ты работаешь|как ты думаешь|как ты анализируешь|твой процесс|твоя логика|как работает стрим|процесс работы|алгоритм работы|рассуждени/i;
if (SELF_PROCESS_RE.test(clean)) {
  msgs.push({ role: 'system', content: 'ПРАВИЛА РАССУЖДЕНИЯ (ответь по этим фактам, не выдумывай):\n' + STREAM_DESC });
}

  // === САМОЗНАНИЕ: паспорт приложения вместо догадок и веб-поиска ===
  const SELF_INTENT = /streamxr|стрим|систем|интерфейс|приложен|из чего|состав|архитектур|компонент|модул|версия|агент|навык|инструмент|коннектор|паспорт|сам себя|свои|твой|твоя|твои/i;
  if (SELF_INTENT.test(clean)) {
    try {
      const rawSelf = await invoke('fs_call', { tool: 'fs_read', arguments: { path: 'D:/XR/StreamXR/STREAM_SELF.md', max_lines: 300 } });
      const bodySelf = String(rawSelf || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n').trim();
      if (bodySelf) {
        msgs.push({ role: 'system', content: 'ПАСПОРТ ПРИЛОЖЕНИЯ (прочитан с диска, источник правды о себе). Отвечай по этим фактам. В интернете есть ДРУГИЕ продукты с именем StreamXR (3D-стриминг, расширение Chrome, Google Immersive Stream) — они к этому приложению не относятся. Не подменяй эти факты веб-поиском и не считай их выдумкой: они получены чтением файлов проекта.\n\n' + bodySelf });
      }
    } catch (e) { void e; }
  }

 { const hl = hardwareLine(); if (hl) msgs.push({ role: 'system', content: hl }); }
 if (/figma|фигм|макет|обложк|фрейм|компонент|токен|спектр|дизайн/i.test(clean) && toolsBy.figma_bridge) {
   try {
     const rawSkill = await invoke('fs_call', { tool: 'fs_read', arguments: { path: 'D:/XR/StreamXR/skills/figma-spektr/SKILL.md', max_lines: 200 } });
     const bodySkill = String(rawSkill || '').split('\n').filter((l) => !l.startsWith('— строки')).map((l) => l.replace(/^\s*\d+\|\s?/, '')).join('\n').trim();
     if (bodySkill) msgs.push({ role: 'system', content: 'НАВЫК FIGMA (подмешан по запросу):\n' + bodySkill });
   } catch (e) { void e; }
 }


 let traceShown = false;
    
    // ПРАВИЛО ПОЛНОЙ АВТОНОМНОСТИ: если пользователь просит сделать задачи, модель обязана выполнить их до конца без остановок.
    if (/задач|беклог|по порядку|сделай|выполняй|продолжай|p[0-4]|автономн/i.test(clean)) {
      msgs.push({ 
        role: 'system', 
        content: 'КРИТИЧЕСКОЕ ПРАВИЛО АВТОНОМНОСТИ: Пользователь приказал выполнить задачи. Твоя цель — выполнить ВСЕ шаги до самого конца в этом же запросе. НЕ останавливайся для промежуточных отчётов. НЕ спрашивай подтверждения между шагами. Вызывай инструменты блоком tool последовательно, пока задачи не будут выполнены или не исчерпан лимит итераций. Промежуточные итоги не выводи, выведи только финальный результат после завершения всех шагов.' 
      });
    }

for (let iter = 0; iter <= MAX_ITER; iter += 1) {
      if (takeStop()) {
        append({ role: 'system', content: 'Остановлено вами. Уже выполненные шаги не отменены.' });
        return;
      }
      if (failRepeat >= 2) {
        append({ role: 'system', content: 'Два одинаковых провала подряд: этот шаг пропускаю, иду дальше по очереди задач.' });
        const sxV = sxVerdict({ plan: sxPlanRef, text: 'повтор одного провала: ' + failKey, changed, error: failKey });
        sxLearn(sxPlanRef, sxV, { changed });
        if (!sxV.ok) append({ role: 'system', content: 'СТРИМ: ' + sxV.reason });
        skips += 1;
     failRepeat = 0; failKey = '';
     if (skips >= 4 && changed === 0) {
       factsReport();
       append({ role: 'assistant', content: 'Остановлено: четыре шага подряд заблокированы и ни одного изменения. Выше — что выполнено и что упало по фактическим результатам инструментов. Устрани причину (запусти редактор, уточни путь) и повтори запрос.', meta: `${providerLabel} · ${lastModel}`, turnId });
       return;
     }
     append({ role: 'system', content: 'Шаг заблокирован: пропускаю его и перехожу к следующей задаче.' });
     msgs.push({ role: 'user', content: 'Предыдущий шаг невозможен, повторять его нельзя. Возьми СЛЕДУЮЩУЮ задачу из ФАКТОВ ПРОЕКТА и продолжай работу. Промежуточный отчёт не выводи.' });
     continue;
      }

      let reply;
      try {
        if (!sxInjected) { sxInjected = true; msgs.push({ role: 'system', content: sxRes.context }); }
        if (!traceShown) { traceShown = true; append({ role: 'system', content: 'РАССУЖДЕНИЕ\n1. Разобрал запрос: «' + String(clean).slice(0, 140) + '».\n2. Выбрал агентов и модель под задачу; локальная модель держит данные на компьютере.\n3. План: собрать факты инструментами, выполнить по одному шагу за ход, прочитать результаты.\n4. Итог проверю по фактическим результатам инструментов, не по словам модели.' }); }
        // Роль и нужные сведения берутся из уже собранного контекста.
        msgs.push({ role: 'system', content: 'ПРАВИЛА ХОДА. (1) Для задач-ОБЪЯСНЕНИЙ (что умеешь, какие агенты, опиши модель): 2–3 коротких абзаца + вопрос «Что углубить?». Никаких списков длиннее 5 пунктов. (2) Для задач-ДЕЙСТВИЙ: 1–2 предложения ДО ОДНОГО блока вызовов ```tool\n{"calls":[…]}\n``` и НИЧЕГО после блока. (3) Максимум 6 предложений за ход. (4) Если ответ длинный — закончи мысль, пользователь спросит дальше. (5) Один шаг за ход.' });
        live.phase('Думаю', routedModel);
        const options = { messages: trimMessages(msgs, 32000), model: routedModel };
        if (figmaTask && localTask) options.maxTokens = formatRetried ? 1024 : 3072;
        reply = await invoke(command, options);
        if (takeStop()) {
          append({ role: 'system', content: 'Остановлено вами. Уже выполненные шаги не отменены.' });
          return;
        }
      } catch (error) {
        append({ role: 'assistant', content: `Запрос к провайдеру завершился ошибкой: ${String(error)}. Продолжение остановлено; уже выполненные действия не отменены. Проверьте подключение и повторите запрос.`, meta: `${providerLabel} · ${lastModel}`, turnId });
        return;
      }
      if (!String(reply?.text || '').trim()) {
        if (!emptyRetried && iter < MAX_ITER) {
          emptyRetried = true;
          append({ role: 'system', content: 'Провайдер вернул пустой ответ. Выполняется одна повторная попытка; её токены могут тарифицироваться.' });
          msgs.push({ role: 'user', content: 'Предыдущий ответ был пустым. Продолжи по уже полученным результатам, не повторяя выполненные действия. Дай непустой ответ: итог либо наблюдаемая ошибка и следующий шаг.' });
          continue;
        }
        append({ role: 'assistant', content: 'Провайдер вернул пустой ответ; причина неизвестна. Автоматическое продолжение остановлено. Уже выполненные действия не отменены. Проверьте подключение или выберите другую модель и повторите запрос.', meta: `${providerLabel} · ${lastModel}`, turnId });
        return;
      }
      lastModel = reply.model || model;
      let parsed = iter < MAX_ITER && !stopLoop ? parseAny(reply.text) : null;
      if (!parsed && iter < MAX_ITER && !stopLoop) {
        const fb = sxFallbackCalls(reply.text);
        if (fb && fb.length) parsed = parseAny('```tool\n' + JSON.stringify({ calls: fb }) + '\n```');
      }
      if (!parsed && iter === 0 && !nudged && FILE_INTENT.test(clean) && REFUSAL.test(reply.text) && (toolsBy.files || toolsBy.shell)) {
        // слабая модель отказалась от инструментов: один раз напоминаем, как их вызвать
        nudged = true;
        msgs.push({ role: 'assistant', content: reply.text });
        msgs.push({ role: 'user', content: refusalNudge(clean) });
        continue;
      }
      if (!parsed && (hasToolMarkup(reply.text) || /"calls"\s*:/.test(reply.text))) {
        if (!formatRetried && iter < MAX_ITER) {
          formatRetried = true;
          msgs.push({ role: 'user', content: figmaTask
            ? 'Последний вызов не выполнен: недопустимый JSON. Пересобери один короткий вызов в блоке tool. В координатах только числа, без выражений. У RECTANGLE нет children. Начни с небольшого фрейма и продолжай по фактическому ID.'
            : formatNudge() });
          continue;
        }
        factsReport();
        append({ role: 'assistant', content: 'Вызов не выполнен: модель повторно вернула некорректный формат. Запрошенное этим вызовом действие не подтверждено.', meta: providerLabel, turnId });
        return;
      }
      if (!parsed && iter < MAX_ITER) {
        const an = announceNudge(reply.text, evidence, toolsBy);
        if (an) {
          msgs.push({ role: 'assistant', content: reply.text });
          msgs.push({ role: 'user', content: an });
          continue;
        }
      }
      if (!parsed && iter < MAX_ITER) {
        const nudge = nextNudge(evidence, clean);
        if (nudge) {
          msgs.push({ role: 'assistant', content: reply.text });
          msgs.push({ role: 'user', content: nudge });
          continue;
        }
      }
      if (!parsed && !autoSearched && toolsBy.web && !SELF_INTENT.test(clean) && /не знаю|не уверен|недостаточно|не удалось найти|нет данных/i.test(reply.text)) { autoSearched = true; msgs.push({ role: 'user', content: 'Ответ неточный: выполни web_search по запросу пользователя и уточни ответ фактами с источниками.' }); continue; }
      if (!parsed) {
        const stuck = parseAny(reply.text);
        let finalText = stuck ? (stuck.before || 'Модель не смогла завершить ответ: исчерпан лимит вызовов.') : reply.text;
        if (hasToolMarkup(finalText)) finalText = markupFailText(finalText);
        if (changed === 0 && claimsAction(finalText) && (FILE_INTENT.test(clean) || detectTargets(clean).length > 0)) {
          append({ role: 'system', content: 'В этом запросе не выполнено ни одного изменения: подтверждения, что файл создан или изменён, нет. Проверьте результат сами или повторите запрос.' });
        }
        factsReport();
        if (createdFigmaIds.length) {
          append({ role: 'system', content: 'Figma подтвердила создание узлов: ' + createdFigmaIds.join(', ') });
        }
        let outText = finalText || 'Модель не сформировала итог. Выполненные действия не отменены; следующий шаг — проверить журнал и продолжить с последнего подтверждённого результата.';
        let outMeta = `${providerLabel} · ${lastModel}`;
        // Локальный ответ сначала проходит облачную сверку. Всё верно: «Делаем так!». Не хватило знаний: исправленный облачный ответ.
        if (localTask && !figmaTask && finalText && !SELF_INTENT3.test(clean) && String(finalText).trim().length >= 40) {
          live.phase('Проверяю ответ в облаке');
          const v = await verifyWithCloud({ question: clean, answer: finalText, facts: { done: factsDone, fail: factsFail } }).catch(() => ({ ran: false, reason: 'error' }));
          if (v.ran && v.verdict === 'ok') {
            outText = `${finalText}\n\nПроверено в облаке (${v.via}): ответ верный. Делаем так!`;
            outMeta += ' · проверено облаком';
          } else if (v.ran && v.verdict === 'fix' && v.corrected) {
            outText = `${v.corrected}\n\nЛокальный ответ не прошёл проверку в облаке${v.notes ? ': ' + v.notes : ''}. Выше исправленный ответ (${v.via}).`;
            outMeta += ' · исправлено облаком';
          } else if (v.ran) {
            outText = `${finalText}\n\nОблако нашло замечания: ${v.notes || 'без пояснений'}.`;
            outMeta += ' · есть замечания облака';
          } else if (v.reason === 'no-cloud') {
            append({ role: 'system', content: 'Облако не подключено: ответ не проверен. Подключите GigaChat или роутер, чтобы СТРИМ сверял локальные ответы.' });
          } else if (v.reason === 'error') {
            append({ role: 'system', content: 'Проверка в облаке не удалась, ответ показан без неё.' });
          }
        }
        append({ role: 'assistant', content: outText, meta: outMeta, turnId });
        return;
      }

      parsed.calls = parsed.calls.map((c) => resolveConnector(c, toolsBy));
      await log(turnId, 'plan', { steps: parsed.calls.map((c) => ({ connector: c.connector, tool: c.tool, risk: riskOf(c.connector, c.tool) })) });
      const results = [];
      for (const call of parsed.calls) {
        const sid = live.stepStart(callLabel(call));
        const r = await runCall(call, toolsBy, append, turnId);
        live.stepEnd(sid, r.ok, r.ms);
        results.push(r);
        if (r.ok && call.connector === 'figma_bridge' && call.tool === 'figma_create') {
          const created = tryJsonLoose(r.text)?.created;
          if (Array.isArray(created)) {
            createdFigmaIds.push(...created.map((node) => node.id).filter((id) => typeof id === 'string'));
          }
        }
        addEvidence(evidence, call, r);
        if (!r.ok) noteMistake(r, log, turnId);
        if (r.ok && riskOf(call.connector, call.tool) !== 'read') factsDone.push(r.label);
        if (!r.ok) {
          const txt = String(r.text || '');
          factsFail.push(`${r.label}: ${txt}`);
          const key = `${call.connector}.${call.tool}|${txt.slice(0, 120)}`;
          failRepeat = key === failKey ? failRepeat + 1 : 1;
          failKey = key;
        }
        if (r.ok && riskOf(call.connector, call.tool) !== 'read') changed += 1;
        append({ role: 'tool', content: `${r.label} — ${r.ok ? 'готово' : 'ошибка'}`, failed: !r.ok });
        await log(turnId, 'exec', { connector: call.connector, tool: call.tool, status: r.ok ? 'ok' : 'error', ms: r.ms || 0, roles: currentTurnRoles });
      }
      msgs.push({ role: 'assistant', content: reply.text });
      live.phase('Читаю результаты инструментов');
      evidence.lastBatchFailed = batchFailed(results);
      {
        const sig = JSON.stringify(parsed.calls.map((c) => [c.connector, c.tool, c.arguments]));
        repeats = sig === lastSig ? repeats + 1 : 1;
        lastSig = sig;
        if (repeats >= 3 && results.length) {
          stopLoop = true;
          results[results.length - 1].text += '\n\nОдин и тот же вызов повторён 3 раза подряд без прогресса. Остановись: объясни причину и предложи другой путь, без блока tool.';
        }
      }
      msgs.push({
        role: 'user',
        content: formatToolResults(results) + mistakeHints(results) + (iter + 1 >= MAX_ITER ? '\n\nЛимит вызовов исчерпан. Дай итоговый ответ по полученным данным без блока tool.' : ''),
      });
    }
  }

  async function run(args) {
    live.begin();
    try { return await runCore(args); } finally { live.end(); }
  }

  function rate(turnId, outcome) {
    return log(turnId, 'outcome', { outcome, note: '' });
  }

  const cases = foldJournal(events);
  const stats = {
    total: cases.length,
    ok: cases.filter((c) => c.outcome === 'ok').length,
    partial: cases.filter((c) => c.outcome === 'partial').length,
    fail: cases.filter((c) => c.outcome === 'fail').length,
    withTools: cases.filter((c) => c.steps.length > 0).length,
  };

  return { asks, answer, run, rate, stats, journalPath };
}
