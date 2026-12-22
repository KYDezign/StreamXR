// modelAdvisor.js — подбор локальных моделей под компьютер, план памяти и карта «задача → модель».
import { invoke } from '@tauri-apps/api/core';

// serves — какие классы задач СТРИМ отдаёт этой роли.
export const ROLES = [
  { role: 'chat', label: 'Диалог, рассуждения, дизайн-агент (Figma)', serves: ['chat', 'reason', 'design'], families: ['qwen3.5', 'qwen3', 'llama3.2'],
    fallback: [['qwen3.5:9b', 9], ['qwen3:14b', 14], ['qwen3.5:4b', 4], ['qwen3:4b', 4], ['llama3.2:3b', 3]] },
  { role: 'code', label: 'Код и скрипты (Blender, правки JS)', serves: ['code'], families: ['devstral-small-2', 'qwen2.5-coder'],
    fallback: [['devstral-small-2:24b', 24], ['qwen2.5-coder:14b', 14], ['qwen2.5-coder:7b', 7], ['qwen2.5-coder:3b', 3]] },
  { role: 'vision', label: 'Картинки, скриншоты, сверка макета', serves: ['vision', 'verify'], families: ['qwen3-vl'],
    fallback: [['qwen3-vl:8b', 8], ['qwen3-vl:4b', 4], ['qwen3-vl:2b', 2]] },
  { role: 'embed', label: 'Поиск опыта (эмбеддинги)', serves: ['memory'], families: ['bge-m3'], fallback: [['bge-m3', 0.6]] },
];

export const TASKS = [
  { cls: 'chat', label: 'Диалог', role: 'chat' },
  { cls: 'reason', label: 'Рассуждение', role: 'chat' },
  { cls: 'design', label: 'Дизайн / Figma', role: 'chat' },
  { cls: 'code', label: 'Код и скрипты', role: 'code' },
  { cls: 'vision', label: 'Картинки, скриншоты', role: 'vision' },
  { cls: 'verify', label: 'Сверка макета', role: 'vision' },
];

const ROLE_OF = { vision: 'vision', verify: 'vision', code: 'code', design: 'chat', reason: 'chat', chat: 'chat' };
const ROLES_KEY = 'streamxr.localRoles';
export function getRoles() { try { return JSON.parse(localStorage.getItem(ROLES_KEY) || 'null'); } catch (e) { return null; } }
export function setRoles(o) { try { localStorage.setItem(ROLES_KEY, JSON.stringify(o)); } catch (e) { void e; } }

export async function installedNames() {
  const t = await invoke('sx_ollama_tags').catch(() => null);
  return ((t && t.models) || []).map((m) => (m && m.name) || String(m));
}
export function findIn(list, name) {
  return list.find((n) => n === name || n === name + ':latest' || name === n + ':latest') || null;
}

// Автовыбор для вкладки «локально»: работает после «Применить подбор».
export async function pickLocalModel(routeCls) {
  const roles = getRoles();
  if (!roles) return '';
  const want = roles[ROLE_OF[routeCls] || 'chat'];
  if (!want) return '';
  return findIn(await installedNames(), want) || '';
}

// Веса в Q4 ≈ 0,62 ГБ на миллиард параметров плюс запас под контекст. Оценка грубая, реальный размер смотрите в `ollama ps`.
export const needGb = (b) => Math.round((b * 0.62 + 1.2) * 10) / 10;
export const RESERVE_GB = 1.5; // Windows, браузер, Figma

export function fitMode(b, hw) {
  const need = needGb(b);
  if (b <= 1) return 'gpu';
  if (hw.vramKnown && need <= (hw.vramGb - RESERVE_GB) * 0.98) return 'gpu';
  if (hw.ramGb && need <= hw.ramGb * 0.55) return hw.vramKnown ? 'cpu' : 'ram';
  if (!hw.ramGb) return 'ram';
  return 'no';
}
export const MODE_TEXT = {
  gpu: 'целиком в видеопамяти, быстро',
  cpu: 'часть слоёв уйдёт в ОЗУ: заметно медленнее, риск зависаний',
  ram: 'по объёму памяти; скорость зависит от видеокарты',
  no: 'не хватает памяти',
};

export function parseLibrary(html) {
  const items = [];
  const parts = String(html || '').split(/<li\b/i).slice(1);
  for (const p of parts) {
    const m = p.match(/href="\/library\/([A-Za-z0-9._-]+)"/);
    if (!m || items.some((i) => i.slug === m[1])) continue;
    const upd = (p.match(/x-test-updated[^>]*>\s*([^<]+?)\s*</i) || p.match(/Updated\s*([^<]{2,30}?)\s*</i) || [])[1] || '';
    const sizes = [...p.matchAll(/x-test-size[^>]*>\s*([^<\s]+)\s*</gi)].map((x) => x[1].toLowerCase());
    items.push({ slug: m[1], updated: upd, sizes, rank: items.length });
  }
  return items;
}

let libCache = null;
export function cachedLibrary() {
  if (libCache) return libCache;
  try { libCache = JSON.parse(localStorage.getItem('streamxr.lib') || 'null'); } catch (e) { libCache = null; }
  return libCache;
}
export async function fetchLibrary() {
  try {
    const html = await invoke('sxl_web_get', { url: 'https://ollama.com/library?sort=newest' });
    const items = parseLibrary(html);
    if (items.length) {
      libCache = { ok: true, items, at: Date.now() };
      try { localStorage.setItem('streamxr.lib', JSON.stringify(libCache)); } catch (e) { void e; }
      if (typeof window !== 'undefined') window.dispatchEvent(new Event('sx-advisor'));
      return libCache;
    }
    return { ok: false, error: 'каталог получен, но разметку страницы распознать не удалось' };
  } catch (e) { return { ok: false, error: String(e).slice(0, 200) }; }
}

// Возможности моделей с вашего компьютера (vision, tools, thinking) из /api/show.
export function cachedCaps() { try { return JSON.parse(localStorage.getItem('streamxr.caps') || '{}'); } catch (e) { return {}; } }
export async function loadCaps(tags) {
  const caps = cachedCaps();
  let changed = false;
  for (const tag of tags) {
    if (caps[tag]) continue;
    try {
      const j = JSON.parse(await invoke('sxl_ollama', { path: '/api/show', body: JSON.stringify({ model: tag }) }));
      caps[tag] = Array.isArray(j.capabilities) ? j.capabilities : [];
      changed = true;
    } catch (e) { void e; }
  }
  if (changed) { try { localStorage.setItem('streamxr.caps', JSON.stringify(caps)); } catch (e) { void e; } }
  return caps;
}
export async function loadPs() {
  try { return (JSON.parse(await invoke('sxl_ollama', { path: '/api/ps' })).models || []); } catch (e) { return null; }
}
export async function gpuNow() {
  try {
    const p = String(await invoke('sxl_gpu_now')).split('\n')[0].split(',').map((x) => Number(x.trim()));
    return { usedGb: p[0] / 1024, totalGb: p[1] / 1024, freeGb: p[2] / 1024, util: p[3], temp: p[4] };
  } catch (e) { return null; }
}

const VER = /^(.*?[a-z-])(\d+(?:\.\d+)?)$/;
function paramSizes(sizes) {
  return (sizes || []).map((s) => { const m = String(s).match(/^(\d+(?:\.\d+)?)b$/); return m ? { s, b: Number(m[1]) } : null; }).filter(Boolean);
}
// Сначала то, что целиком помещается в видеопамять; частичную загрузку в ОЗУ берём, только если иначе нечего.
function bestFit(item, hw, strict) {
  const ok = (m) => (strict ? m === 'gpu' || m === 'ram' : m !== 'no');
  const fits = paramSizes(item.sizes).map((x) => ({ ...x, mode: fitMode(x.b, hw) })).filter((x) => ok(x.mode)).sort((a, b) => b.b - a.b);
  return fits.length ? { tag: item.slug + ':' + fits[0].s, b: fits[0].b, mode: fits[0].mode } : null;
}

export function recommend(hw, lib, installed) {
  const live = lib && lib.ok ? lib.items : [];
  return ROLES.map((r) => {
    let base = null;
    let fam = '';
    for (const strict of [true, false]) {
      for (const f of r.families) {
        const item = live.find((i) => i.slug === f);
        const b = item && bestFit(item, hw, strict);
        if (b) { base = b; fam = f; break; }
      }
      if (base) break;
    }
    let source = 'сеть';
    if (!base) {
      source = live.length ? 'каталог не содержит семейство, взято из встроенного списка' : 'встроенный список, сеть не проверена';
      const fbs = r.fallback.map(([tag, b]) => ({ tag, b, mode: fitMode(b, hw) }));
      const fb = fbs.find((x) => x.mode === 'gpu' || x.mode === 'ram') || fbs.find((x) => x.mode !== 'no');
      base = fb || { ...fbs[fbs.length - 1], mode: 'no' };
      fam = base.tag.split(':')[0];
    }
    let newer = null;
    const vm = fam.match(VER);
    if (vm && live.length) {
      const cand = live.map((i) => ({ i, m: i.slug.match(VER) })).filter((x) => x.m && x.m[1] === vm[1] && Number(x.m[2]) > Number(vm[2])).sort((a, b) => Number(b.m[2]) - Number(a.m[2]));
      for (const c of cand) { const f = bestFit(c.i, hw, true); if (f) { newer = { ...f, slug: c.i.slug, updated: c.i.updated }; break; } }
    }
    const pick = newer ? { tag: newer.tag, b: newer.b, mode: newer.mode } : base;
    const libItem = live.find((i) => i.slug === pick.tag.split(':')[0]);
    const famSet = new Set(r.families);
    const haveAlt = installed.find((n) => famSet.has(n.split(':')[0]) && !findIn([n], pick.tag)) || '';
    return {
      role: r.role, label: r.label, serves: r.serves, tag: pick.tag, b: pick.b, mode: pick.mode, need: needGb(pick.b),
      installed: !!findIn(installed, pick.tag), have: findIn(installed, base.tag), haveAlt, replaces: newer ? base.tag : '',
      updated: libItem ? libItem.updated : '', source,
    };
  });
}

// План памяти: какие модели держим в видеопамяти постоянно, какие подгружаем по требованию.
export function buildPlan(hw, lib, installed, caps) {
  const rows = recommend(hw, lib, installed);
  const by = Object.fromEntries(rows.map((r) => [r.role, r]));
  const total = hw.vramKnown ? hw.vramGb : 0;
  const budget = total ? Math.max(0, total - RESERVE_GB) : 0;
  const assign = {};
  rows.forEach((r) => { if (r.mode !== 'no') assign[r.role] = r.tag; });
  const notes = [];
  const c = caps || {};
  if (by.chat && by.vision && by.chat.mode === 'gpu' && by.vision.mode === 'gpu' && by.chat.tag !== by.vision.tag
      && (c[by.chat.tag] || []).includes('vision') && total && by.chat.need + by.vision.need > budget * 0.85) {
    assign.vision = by.chat.tag;
    notes.push('«' + by.chat.tag + '» сама понимает картинки (по данным Ollama на этом компьютере), а вместе с «' + by.vision.tag + '» они почти заполнят видеокарту. Картинки отдаём ей: без второй модели и без переключений.');
  }
  const models = [];
  for (const role of ['chat', 'embed', 'vision', 'code']) {
    const tag = assign[role];
    if (!tag) continue;
    let m = models.find((x) => x.tag === tag);
    const row = by[role];
    if (!m) {
      const src = rows.find((r) => r.tag === tag) || row;
      m = { tag, roles: [], need: src.need, mode: src.mode, installed: src.installed, resident: false, why: '' };
      models.push(m);
    }
    m.roles.push(role);
  }
  let used = 0;
  for (const m of models) {
    if (m.mode !== 'gpu' && m.mode !== 'ram') m.why = 'не помещается в видеопамять целиком, работает через ОЗУ';
    else if (!total || used + m.need <= budget) { m.resident = true; used += m.need; }
    else m.why = 'вместе с остальными не влезает (' + (used + m.need).toFixed(1) + ' из ' + budget.toFixed(1) + ' ГБ)';
  }
  const demand = (models || []).filter((m) => !m.resident);
  const swapSec = demand.length ? Math.round(Math.max(...demand.map((m) => m.need)) / 1.2 + 2) : 0;
  const resident = (models || []).filter((m) => m.resident);
  if (demand.length) notes.push('Не держатся в памяти постоянно: ' + demand.map((m) => m.tag).join(', ') + '. При обращении к ним Ollama выгрузит остальные, пауза порядка ' + swapSec + ' с.');
  return { rows, assign, models, total, budget, used, swapSec, notes, resident, demand };
}

export function envAdvice(plan) {
  const n = Math.min(3, Math.max(1, plan.resident.length));
  return [
    ['OLLAMA_CONTEXT_LENGTH', '16384', 'контекст по умолчанию: короткий обрезает длинные спеки и ломает JSON в конце вызова'],
    ['OLLAMA_MAX_LOADED_MODELS', String(n), 'сколько моделей держать в памяти одновременно'],
    ['OLLAMA_NUM_PARALLEL', '1', 'без параллельных запросов: каждый множит кэш контекста'],
    ['OLLAMA_KEEP_ALIVE', '30m', 'не выгружать модель между шагами агента'],
    ['OLLAMA_FLASH_ATTENTION', '1', 'экономит память на длинном контексте'],
    ['OLLAMA_KV_CACHE_TYPE', 'q8_0', 'кэш контекста вдвое компактнее'],
  ];
}
