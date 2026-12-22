// SXWIRE_FIGMA_V3
// Режимы автономности СТРИМ: что можно без вопроса, что только с подтверждением, плюс подключение программ.
// Принцип: ИИ не меняет молча собственные границы (ядро приложения, белый список, защиту секретов), не удаляет,
// не делает git commit и не ставит релиз без вашего «Разрешить». Всё остальное зависит от режима.
import { invoke } from '@tauri-apps/api/core';

const MODE_KEY = 'streamxr.autonomy';
const TRUST_KEY = 'streamxr.trusted';
const CONN_KEY = 'streamxr.connectors';

export const MODES = [
  { id: 'careful', label: 'Осторожно', iter: 10, hint: 'Каждое изменение, команду и подключение подтверждаете вы.' },
  { id: 'work', label: 'Рабочий', iter: 16, hint: 'Правки в папках с правом записи, проверки, бэклог и сборка в песочнице без вопросов; остальное с подтверждением.' },
  { id: 'auto', label: 'Автономный', iter: 24, hint: 'Как «Рабочий», плюс запись в базу ошибок, до 24 шагов за запрос. Удаление, git commit и защищённое ядро всегда с вопросом.' },
];

// Дублирует CONNECTOR_DEFS из App.jsx (адреса по умолчанию); пользовательские адреса берутся из настроек.
export const CONNECTOR_DEFAULTS = [


  { id: 'figma', name: 'Figma', transport: 'stdio', target: 'node figma-bridge/bridge/server.js --stdio', hint: 'Мост StreamXR запускается автоматически по требованию.' },

];

function readJson(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch { return fallback; }
}
function writeJson(key, value) {
  try { window.localStorage.setItem(key, JSON.stringify(value)); } catch { /* хранилище недоступно */ }
}

export function getMode() {
  try {
    const m = window.localStorage.getItem(MODE_KEY);
    if (MODES.some((x) => x.id === m)) return m;
    // режим не выбран: сохраняем прежнее поведение (streamxr_autorun = 0 выключал автономность)
    return window.localStorage.getItem('streamxr_autorun') === '0' ? 'careful' : 'work';
  } catch { return 'careful'; }
}
export function setMode(id) {
  if (!MODES.some((x) => x.id === id)) return;
  try { window.localStorage.setItem(MODE_KEY, id); } catch { /* ничего */ }
  window.dispatchEvent(new Event('streamxr-autonomy'));
}
export function iterLimitFor() {
  return (MODES.find((m) => m.id === getMode()) || MODES[0]).iter;
}

// ---------- стоп ----------
let stopFlag = false;
const localTurns=new Set();
export async function invokeTurn(command,options){
  if(command!=='sx_ollama_chat')return invoke(command,options);
  if(stopFlag)throw Error('Поручение остановлено пользователем.');
  const id=crypto.randomUUID();
  localTurns.add(id);
  try {return await invoke('sx_local_turn',{...options,id});}
  finally {localTurns.delete(id);}
}
export function requestStop() {
  stopFlag = true;
  for(const id of localTurns)void invoke('sx_cancel_chat',{id}).catch(console.warn);
}
export function clearStop() { stopFlag = false; }
export function takeStop() { const v = stopFlag; stopFlag = false; return v; }

// ---------- доверенные программы ----------
export function isTrusted(id) { return readJson(TRUST_KEY, []).includes(id); }
export function trustConnector(id) {
  const list = readJson(TRUST_KEY, []);
  if (!list.includes(id)) writeJson(TRUST_KEY, [...list, id]);
}
export function setAutoConnect(id, on = true) {
  const cfg = readJson(CONN_KEY, {});
  writeJson(CONN_KEY, { ...cfg, [id]: { ...(cfg[id] || {}), auto: on } });
}

// ---------- политика ----------
const norm = (p) => String(p || '').replace(/\\/g, '/').toLowerCase();
// ядро приложения: границы доступа, список команд, промпт и защита секретов, сборочные скрипты
const CORE = [
  /src-tauri\/src\//, /src-tauri\/capabilities\//, /src-tauri\/tauri\.conf\.json$/, /src-tauri\/cargo\.toml$/,
  /(^|\/)agentchat\.js$/, /(^|\/)autonomy\.js$/, /(^|\/)pipeline\.js$/,
  /(^|\/)(auto_builder|dev_release|ai_harness|repo_hygiene|mistakes)\.py$/, /(^|\/)\.git(\/|$)/,
  /(^|\/)agents\.md$/, /(^|\/)agents\/[^/]+\.md$/,
];
export const isCorePath = (p) => CORE.some((rx) => rx.test(norm(p)));

// безопасные команды: чтение, проверки, бэклог и сборка в песочнице (target\\release, установка только после вашего «Принять релиз»)
const SAFE_READ = [
  /^python ai_harness\.py (state|read|find|verify|log|build|resume|show|next|add|done|at)\b/,
  /^python backlog\.py (show|next|resume|md|start|done|block|add|at|task)\b/,
  /^python mistakes\.py (brief|check|list)\b/,
  /^python (verify_python|check_project|dev_release)\.py$/,
  /^python repo_hygiene\.py( audit)?( --brief)?$/,
  /^python -m py_compile \S+$/,
  /^cargo check$/,
  /^git (status|log|diff)\b/,
];
// ai_harness.py edit здесь нет: он правит любой файл по AI_PATCH.json, в том числе ядро, поэтому всегда с вопросом
const SAFE_WRITE = [
  /^python repo_hygiene\.py apply --yes$/,
  /^python mistakes\.py (add|learn|ingest|seen)\b/,
];
const DESTRUCTIVE_NAME = /(delete|remove|destroy|clear|reset|drop|purge|wipe|erase|kill)/i;

export const commandClass = (cmd) => {
  const c = String(cmd || '').trim().replace(/\s+/g, ' ');
  if (SAFE_READ.some((rx) => rx.test(c))) return 'safe';
  if (SAFE_WRITE.some((rx) => rx.test(c))) return 'safe-write';
  return 'other';
};

/**
 * Решение по вызову. ctx: { mode, risk, call, rootWritable, trusted, autoConnect }.
 * Возвращает { ask: false } либо { ask: true, title?, detail?, options?, trustId? }.
 */
export function decideCall(ctx) {
  const { mode, risk, call } = ctx;
  const a = call.arguments || {};
  if (risk === 'read') return { ask: false };

  if (call.connector === 'connectors') {
    if (call.tool === 'connect_connector') {
      const def = CONNECTOR_DEFAULTS.find((d) => d.id === a.id);
      if (mode !== 'careful' && ctx.autoConnect) return { ask: false };
      return {
        ask: true,
        title: 'Подключить программу?',
        detail: def ? `${def.name} (${def.transport}: ${ctx.target || def.target || 'адрес не указан'})\n${def.hint}` : `Неизвестная программа: ${a.id}`,
        options: [{ id: 'yes', label: 'Подключить' }, { id: 'auto', label: 'Подключить и подключать при запуске' }, { id: 'no', label: 'Отклонить' }],
      };
    }
    return mode === 'careful' ? { ask: true } : { ask: false };
  }

  if (mode === 'careful') return { ask: true, trustId: null };
  if (risk === 'destructive') return { ask: true };

  if (call.connector === 'files') {
    const patchTargets = /ai_patch\.json$/i.test(norm(a.path)) ? [...String(a.content || '').matchAll(/"file"\s*:\s*"([^"]+)"/g)].map((m) => m[1]) : [];
    if (isCorePath(a.path) || patchTargets.some(isCorePath)) return { ask: true, title: 'Изменение защищённого ядра', detail: 'Файл относится к ядру приложения (границы доступа, список команд, промпт, сборка). Такие правки всегда подтверждаете вы.' };
    if (!ctx.rootWritable) return { ask: true };
    return { ask: false };
  }

  if (call.connector === 'shell') {
    const cls = commandClass(a.command);
    if (cls === 'safe') return { ask: false };
    if (cls === 'safe-write' && mode === 'auto') return { ask: false };
    return { ask: true };
  }

  if (call.connector === 'backlog') {
    if (/^remove/i.test(String(call.tool))) return { ask: true, title: 'Удалить задачу из бэклога?', detail: `Задача ${a.id || ''}` };
    return { ask: false };
  }

  // программы MCP (Unreal, Blender, Figma, ...)
  if (DESTRUCTIVE_NAME.test(String(call.tool))) return { ask: true };
  if (ctx.trusted) return { ask: false };
  return { ask: true, trustId: call.connector };
}

// ---------- подключение программ ----------
export const CONNECTOR_TOOLS = [
  { name: 'list_connectors', description: 'Показывает программы, к которым можно подключиться (Unreal Engine, Blender, Figma, PowerPoint): подключены ли они и сколько у них инструментов.', inputSchema: { type: 'object', properties: {} } },
  { name: 'connect_connector', description: 'Подключает программу по id: unreal, blender, figma или powerpoint. Пользователь подтверждает. Инструменты программы доступны сразу после подключения.', inputSchema: { type: 'object', properties: { id: { type: 'string' } }, required: ['id'] } },
  { name: 'disconnect_connector', description: 'Отключает программу по id.', inputSchema: { type: 'object', properties: { id: { type: 'string' } }, required: ['id'] } },
];

export function connectorSettings(id) {
  const def = CONNECTOR_DEFAULTS.find((d) => d.id === id);
  const cfg = readJson(CONN_KEY, {});
  const target = String(cfg[id]?.target ?? def?.target ?? '').trim();
  return { def, target, auto: !!cfg[id]?.auto };
}

export async function connectorsCall(tool, args, toolsBy, summarize) {
  const id = String(args?.id || '');
  if (tool === 'list_connectors') {
    let on = [];
    try { on = await invoke('mcp_status'); } catch { /* MCP не запущен */ }
    const desktop = await invoke('figma_bridge_status').catch(() => null);
    return (CONNECTOR_DEFAULTS || []).map((d) => {
      const s = connectorSettings(d.id);
      return `${d.id} (${d.name}): ${on.includes(d.id) ? `подключено, инструментов ${(toolsBy?.[d.id] || []).length}` : 'не подключено'}; адрес: ${s.target || 'не указан'}; при запуске: ${s.auto ? 'да' : 'нет'}`;
    }).concat(desktop ? [`figma_bridge (StreamXR Bridge в Figma Desktop): ${desktop.plugin ? 'плагин отвечает' : 'плагин не отвечает'}. Инструменты figma_bridge работают через этот мост.`] : []).join('\n');
  }
  const { def, target } = connectorSettings(id);
  if (!def) throw new Error(`Неизвестная программа «${id}». Доступны: ${(CONNECTOR_DEFAULTS || []).map((d) => d.id).join(', ')}.`);
  if (tool === 'disconnect_connector') {
    await invoke('mcp_disconnect', { id });
    if (toolsBy) delete toolsBy[id];
    return `Программа «${def.name}» отключена.`;
  }
  if (tool !== 'connect_connector') throw new Error(`Нет инструмента «${tool}».`);
  if (!target) throw new Error(`Для «${def.name}» не указан адрес или команда запуска. Заполните поле в разделе Коннекторы.`);
  let r;
  try {
    r = await invoke('mcp_connect', { id, transport: def.transport, target });
  } catch (e) {
    throw new Error(`Не удалось подключить «${def.name}»: ${String(e)}. ${def.hint}`);
  }
  if (toolsBy) toolsBy[id] = r.tools || [];
  const sum = summarize ? summarize({ [id]: r.tools || [] }, [id]).text : '';
  const transport = id === 'figma' ? ' Это Dev Mode MCP. Состояние StreamXR Bridge проверяется отдельно.' : '';
  return `Подключено «${def.name}»${r.serverName ? ` (${r.serverName})` : ''}, инструментов: ${(r.tools || []).length}. Они доступны сразу.${transport}\n${sum}`;
}

/** При запуске приложения подключает программы с флагом «подключать при запуске»; повторы с паузой. */
export async function autoConnectAll() {
  const cfg = readJson(CONN_KEY, {});
  const want = (CONNECTOR_DEFAULTS || []).filter((d) => cfg[d.id]?.auto);
  if (!want.length) return;
  for (const def of want) {
    const delays = [0, 3000, 8000, 20000];
    for (const wait of delays) {
      if (wait) await new Promise((r) => setTimeout(r, wait));
      try {
        const on = await invoke('mcp_status');
        if (on.includes(def.id)) break;
        const { target } = connectorSettings(def.id);
        if (!target) break;
        await invoke('mcp_connect', { id: def.id, transport: def.transport, target });
        break;
      } catch { /* программа ещё не запущена, пробуем позже */ }
    }
  }
}
