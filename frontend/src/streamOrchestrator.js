// Оркестратор СТРИМ: единая точка входа. Ядро раздаёт правила, доступы и роли рабочим моделям.
import { invoke } from '@tauri-apps/api/core';

// Инструкции загружаются из собственного профиля СТРИМа.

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
  if (/б[эе]клог|backlog|зависимост[ьи].*задач|приоритет[а-яё]*\s+задач/i.test(t)) add('backlog');
  if (/unreal|ue5|актор|blueprint|\.umap|\.uasset|\b(?:ue|ue5)\b/.test(t)) add('unreal');
  if (/blender|блендер|меш|скульпт/.test(t)) add('blender');
  if (/figma|фигм|макет|дизайн-систем|ux\/ui|юзабил|пользовательск.*интерфейс|редизайн/.test(t)) add('figma');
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
    take('roy-figma');
    take('ux-ui');
    take('figma');
    if (intent === 'поиск' || intent === 'обучение') take('researcher');
    if (intent === 'обучение') take('stream-model');
    take('reviewer');
    take('verifier');
    if (targets.includes('backlog')) take('backlog');
    return core ? [core, ...picked] : picked;
  }
  targets.forEach((t) => take(t === 'files' ? 'analyst' : t === 'shell' ? 'builder' : t === 'web' ? 'researcher' : t));
  if (intent === 'разработка') { take('architect'); take('coder'); take('verifier'); }
  if (intent === 'анализ') take('analyst');
  if (intent === 'поиск') take('researcher');
  if (intent === 'обучение') take('stream-model');
  if (intent === 'презентация') take('office');
  if (intent === 'монтаж') take('montage');
  if (!picked.length) take('analyst');
  const limit = targets.includes('figma') ? picked : picked.slice(0, 3);
  return core ? [core, ...limit] : limit;
}

function pickSkills(reg, text, targets) {
  const t = String(text || '').toLowerCase();
  const skills = (reg.skills || []).filter((s) => s.enabled);
  const figma = targets.includes('figma') ? ['figma-spektr', 'figma-verified-action'].flatMap(id => skills.filter(s => s.id === id)) : [];
  const matches = skills.filter((s) => !figma.includes(s) && s.id !== 'figma-verified-action'
    && (!s.id.startsWith('blender-') || targets.includes('blender'))
    && (s.triggers || []).some((k) => k && t.includes(String(k).toLowerCase())))
    .sort((left, right) => Number(right.source === 'learned') - Number(left.source === 'learned')
      || (right.updated || 0) - (left.updated || 0));
  return [...figma, ...matches];
}

function isDeliveryRequest(text) {
  const topic = String(text || '').toLowerCase();
  return /\bdevops\b|девопс|\bnsis\b|сборк.{0,24}(?:tauri|rust)|(?:tauri|rust).{0,24}сборк/iu.test(topic) ||
    /(?:проверь|провер|аудит|собер|подготов|выпуст|контрол|единый|свер).{0,50}(?:релиз|сборк|установщик|пайплайн)|(?:релиз|пайплайн|поставка).{0,40}(?:стрим|streamxr|tauri|фигм|figma)/iu.test(topic);
}

export function sxPlan(text, reg, toolsBy, ctx) {
  const intent = sxIntent(text);
  const targets = ctx?.internalOnly ? ['backlog'] : sxTargets(text);
  const verified = (rows, ids, cap) => [...new Set(ids || [])].flatMap((id) => {
    const match = (rows || []).find((row) => row.id === id && row.enabled);
    return match ? [match] : [];
  }).slice(0, cap);
  const pipelineReview = !ctx?.internalOnly && isDeliveryRequest(text);
  const chosen = verified(reg.agents, ctx?.selection?.agents, 7);
  const assigned = chosen.length ? chosen : pickAgents(reg, intent, targets);
  const agents = [...new Set([...verified(reg.agents, ['stream'], 1),
    ...(pipelineReview ? verified(reg.agents, ['devops'], 1) : []), ...assigned])];
  const topicSkills = pickSkills(reg, text, targets);
  const proposedSkills = verified(reg.skills, ctx?.selection?.skills, 5)
    .filter(({ id }) => !id.startsWith('blender-') || targets.includes('blender'));
  const skills = ctx?.internalOnly ? [] : [...new Set([...topicSkills, ...proposedSkills])].slice(0, 5);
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
    const body = String(a.instruction || '').trim();
    if (body) L.push('    Инструкция роли:\n' + body.slice(0, ['devops', 'figma', 'ux-ui', 'roy', 'roy-figma'].includes(a.id) ? 1200 : 500));
  });
  // Контекст инструмента добавляется после инструкций назначенных ролей.
  const keys = Object.keys(plan.names || {});
  if (keys.length) {
    L.push('Доступные инструменты (вызывать только их, имена копировать точно):');
    keys.forEach((k) => L.push('  ' + k + ': ' + plan.names[k].join(', ')));
  }
  if (plan.roots && plan.roots.length) {
    L.push('Разрешённые папки: ' + plan.roots.map((r) => (typeof r === 'string' ? r : r.path)).filter(Boolean).join('; '));
  }
  L.push('Запись и удаление — только с подтверждения пользователя. Вне разрешённых папок доступ запрашивается приложением.');
  L.push('Дай итог по факту: что сделано, что проверено, что осталось. Не выдумывай результаты и не суди по названиям папок.');
  const learned = (skillBodies || []).map((s) => '### ' + s.name + '\n' + String(s.body || '').slice(0, 900));
  return L.join('\n').slice(0, 6500)
    + (learned.length ? '\nНавыки ядра по этой задаче:\n' + learned.join('\n') : '');
}

export function sxPlanLine(plan) {
  const agents = plan.agents.map((a) => a.id).join(', ') || '—';
  const skills = plan.skills.length ? ' · навыки: ' + plan.skills.map((s) => s.name).join(', ') : '';
  return 'СТРИМ: задача «' + plan.intent + '» · агенты: ' + agents + ' · исполнитель: ' + plan.worker.provider + ' ' + (plan.worker.model || '') + skills + '. ' + plan.worker.reason;
}

export async function sxOrchestrate({ text, provider, model, internalOnly = false, toolsBy, roots, append, registry, selection }) {
  const reg = registry || await sxRegistry(false);
  const plan = sxPlan(text, reg, toolsBy, { provider, model, roots, internalOnly, selection });
  const bodies = [];
  for (const s of plan.skills) {
    try {
      const body = await invoke('sx_skill_get', { id: s.id });
      if (body) bodies.push({ id: s.id, name: s.name, body });
    } catch (e) { void e; }
  }
  if (typeof append === 'function') append({ role: 'system', diagnostic: 'route', content: sxPlanLine(plan) });
  const figmaSkill = bodies.find((s) => s.id === 'figma-spektr');
  return { plan, context: sxWorkerContext(plan, (bodies || []).filter((s) => s !== figmaSkill)), figmaSkill };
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
