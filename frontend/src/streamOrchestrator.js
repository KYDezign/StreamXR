// Оркестратор СТРИМ: единая точка входа. Ядро раздаёт правила, доступы и роли рабочим моделям.
import { invoke } from '@tauri-apps/api/core';

const TTL = 60000;
let cache = null;
let at = 0;
const IN_TAURI = typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;

export async function sxRegistry(force) {
  if (!IN_TAURI) return { agents: [], skills: [] };
  const now = Date.now();
  if (!force && cache && now - at < TTL) return cache;
  const [agents, skills] = await Promise.all([
    invoke('sx_agents').catch(() => []),
    invoke('sx_skills').catch(() => []),
  ]);
  cache = { agents: agents || [], skills: skills || [] };
  at = now;
  return cache;
}

export function sxInvalidate() { cache = null; at = 0; }

const INTENTS = [
  ['обучение', /науч|обуч|запомни|опыт|навык|датасет/i],
  ['поиск', /найди в интернете|погугли|источник|ссылк|актуальн/i],
  ['анализ', /изучи|проанализ|разбер|аудит|что внутри|структур|почему/i],
  ['презентация', /презентац|слайд|powerpoint|питч/i],
  ['монтаж', /монтаж|ролик|видео|раскадров/i],
  ['разработка', /сделай|исправ|почини|добав|реализу|напиши|создай|правк|рефактор|собер/i],
];

export function sxIntent(text) {
  const t = String(text || '');
  for (const [name, re] of INTENTS) if (re.test(t)) return name;
  return 'общение';
}

export function sxTargets(text) {
  const t = String(text || '').toLowerCase();
  const out = [];
  const add = (x) => { if (!out.includes(x)) out.push(x); };
  if (/unreal|ue5|актор|blueprint|\.umap|\.uasset|\b(?:ue|ue5)\b/.test(t)) add('unreal');
  if (/blender|блендер|меш|скульпт/.test(t)) add('blender');
  if (/figma|фигм|макет|дизайн-систем/.test(t)) add('figma');
  if (/powerpoint|презентац|слайд|word|excel|документ/.test(t)) add('office');
  if (/файл|папк|диск|репозитори|код|проект|скрипт|\.js|\.rs|\.py|\.jsx/.test(t)) add('files');
  if (/собер|сборк|тест|запусти|команд|терминал|cargo|npm/.test(t)) add('shell');
  if (/интернет|сайт|ссылк|источник|погугли/.test(t)) add('web');
  return out;
}

function pickAgents(reg, intent, targets) {
  const on = (reg.agents || []).filter((a) => a.enabled);
  const core = on.find((a) => a.id === 'stream');
  const picked = [];
  const take = (id) => {
    const a = on.find((x) => x.id === id);
    if (a && !picked.includes(a)) picked.push(a);
  };
  if (targets.includes('figma')) {
    take('ux-ui');
    take('figma');
    take('verifier');
  }
  targets.forEach((t) => take(t === 'files' ? 'analyst' : t === 'shell' ? 'builder' : t === 'web' ? 'researcher' : t));
  if (intent === 'разработка') { take('architect'); take('coder'); take('verifier'); }
  if (intent === 'анализ') take('analyst');
  if (intent === 'поиск') take('researcher');
  if (intent === 'обучение') take('stream-model');
  if (intent === 'презентация') take('office');
  if (intent === 'монтаж') take('montage');
  if (!picked.length) take('analyst');
  const limit = picked.slice(0, 3);
  return core ? [core, ...limit] : limit;
}

function pickSkills(reg, text) {
  const t = String(text || '').toLowerCase();
  return (reg.skills || [])
    .filter((s) => s.enabled && (s.triggers || []).some((k) => k && t.includes(String(k).toLowerCase())))
    .slice(0, 3);
}

export function sxPlan(text, reg, toolsBy, ctx) {
  const intent = sxIntent(text);
  const targets = sxTargets(text);
  const agents = pickAgents(reg, intent, targets);
  const skills = pickSkills(reg, text);
  const local = ctx && ctx.provider === 'ollama';
  const privacy = /приватн|секрет|не отправляй|локально только|без облака/i.test(String(text || ''));
  const worker = {
    provider: ctx ? ctx.provider : 'gigachat',
    model: ctx ? ctx.model : '',
    reason: privacy
      ? 'Запрос помечен как приватный: работа остаётся на локальной модели.'
      : local
        ? 'Локальная модель: данные не покидают компьютер, контекст 16k.'
        : 'Облачная модель: сильнее в сложных рассуждениях и большом контексте.',
  };
  const names = {};
  Object.keys(toolsBy || {}).forEach((k) => {
    names[k] = (toolsBy[k] || []).map((t) => t.name).filter(Boolean).slice(0, 14);
  });
  return { intent, targets, agents, skills, worker, privacy, names, roots: (ctx && ctx.roots) || [] };
}

export function sxWorkerContext(plan, skillBodies) {
  const L = [];
  L.push('ЯДРО СТРИМ — единая точка входа. Пользователь общается с ядром; ты рабочая модель и отвечаешь через ядро по его правилам.');
  L.push('Задача: ' + plan.intent + '. Цели: ' + (plan.targets.join(', ') || 'не определены') + '.');
  L.push('Назначенные агенты и их правила:');
  plan.agents.forEach((a) => {
    L.push('- ' + a.name + ' [' + a.id + ']: ' + (a.mission || ''));
    (a.rules || []).slice(0, 6).forEach((r) => L.push('    * ' + r));
  });
  const keys = Object.keys(plan.names || {});
  if (keys.length) {
    L.push('Доступные инструменты (вызывать только их, имена копировать точно):');
    keys.forEach((k) => L.push('  ' + k + ': ' + plan.names[k].join(', ')));
  }
  if (plan.roots && plan.roots.length) {
    L.push('Разрешённые папки: ' + plan.roots.map((r) => (typeof r === 'string' ? r : r.path)).filter(Boolean).join('; '));
  }
  L.push('Запись и удаление — только с подтверждения пользователя. Вне разрешённых папок доступ запрашивается приложением.');
  if (skillBodies && skillBodies.length) {
    L.push('Навыки ядра по этой задаче:');
    skillBodies.forEach((s) => L.push('### ' + s.name + '\n' + String(s.body || '').slice(0, 900)));
  }
  L.push('Дай итог по факту: что сделано, что проверено, что осталось. Не выдумывай результаты и не суди по названиям папок.');
  return L.join('\n').slice(0, 4200);
}

export function sxPlanLine(plan) {
  const agents = plan.agents.map((a) => a.id).join(', ') || '—';
  const skills = plan.skills.length ? ' · навыки: ' + plan.skills.map((s) => s.name).join(', ') : '';
  return 'СТРИМ: задача «' + plan.intent + '» · агенты: ' + agents + ' · исполнитель: ' + plan.worker.provider + ' ' + (plan.worker.model || '') + skills + '. ' + plan.worker.reason;
}

export async function sxOrchestrate({ text, provider, model, toolsBy, roots, append }) {
  const reg = await sxRegistry(false);
  const plan = sxPlan(text, reg, toolsBy, { provider, model, roots });
  const bodies = [];
  for (const s of plan.skills) {
    try {
      const body = await invoke('sx_skill_get', { id: s.id });
      bodies.push({ name: s.name, body });
    } catch (e) { void e; }
  }
  if (typeof append === 'function') append({ role: 'system', content: sxPlanLine(plan) });
  return { plan, context: sxWorkerContext(plan, bodies) };
}

export function sxVerdict({ plan, text, changed, error }) {
  const t = String(text || '').trim();
  if (error) return { ok: false, outcome: 'fail', reason: 'Ошибка исполнителя: ' + String(error).slice(0, 200) };
  if (!t) return { ok: false, outcome: 'fail', reason: 'Исполнитель не дал итога.' };
  const needsChange = plan && (plan.intent === 'разработка' || plan.intent === 'презентация');
  if (needsChange && !changed) return { ok: false, outcome: 'partial', reason: 'Изменений не подтверждено: результат не достигнут.' };
  return { ok: true, outcome: 'ok', reason: 'Итог дан, правила ядра соблюдены.' };
}

export function sxLearn(plan, verdict, extra) {
  const entry = {
    t: Date.now(),
    intent: plan ? plan.intent : '',
    targets: plan ? plan.targets : [],
    agents: plan ? plan.agents.map((a) => a.id) : [],
    worker: plan ? plan.worker : null,
    outcome: verdict ? verdict.outcome : 'unknown',
    reason: verdict ? verdict.reason : '',
    changed: extra && extra.changed ? extra.changed : 0,
  };
  try { invoke('sx_decision_log', { entry }).catch(() => {}); } catch (e) { void e; }
  return entry;
}
