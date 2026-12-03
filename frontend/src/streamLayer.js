// Слой СТРИМ: локальная модель (Ollama) работает до обращения к облачной.
// Всё происходит на этом компьютере. Любая ошибка тихо возвращает обычный поиск по опыту.
import { invoke } from '@tauri-apps/api/core';
import { isGood, isBad, experienceBlock, roleTextFor, roleTextById } from './pipeline';

const CFG_KEY = 'streamxr.stream';
const DEFAULTS = { enabled: true, embedModel: 'bge-m3', routeModel: '', figmaAutoLaunch: false };
const PREFERRED_ROUTE = ['qwen3.5', 'stream-1'];

const ROLES = {
  unreal: 'сцены, акторы и инструменты Unreal Engine',
  'mcp-connectors': 'подключение Blender, Figma и других программ по MCP',
  'rust-tauri': 'Rust и Tauri',
  'react-ui': 'интерфейс на React, стили, панели',
  providers: 'провайдеры ИИ, GigaChat, RouterAPI, промпты',
  'stream-model': 'журнал опыта и обучение модели СТРИМ',
  release: 'сборка, версия, установщик',
  backlog: 'бэклог и продолжение работы',
};

export function streamConfig() {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(CFG_KEY) || '{}') };
  } catch {
    return { ...DEFAULTS };
  }
}

export function setStreamConfig(patch) {
  try {
    localStorage.setItem(CFG_KEY, JSON.stringify({ ...streamConfig(), ...patch }));
  } catch { /* настройки не критичны */ }
}

const withTimeout = (p, ms) => Promise.race([
  p,
  new Promise((_, reject) => setTimeout(() => reject(new Error('timeout')), ms)),
]);

let stateCache = { t: 0, v: null };
let warned = false;

export async function localState() {
  if (stateCache.v && Date.now() - stateCache.t < 30000) return stateCache.v;
  let v;
  try {
    v = await withTimeout(invoke('local_status'), 4000);
  } catch (e) {
    v = { available: false, models: [], error: String(e) };
  }
  stateCache = { t: Date.now(), v };
  return v;
}

function findModel(models, wanted) {
  if (!wanted) return '';
  return (models || []).find((m) => m === wanted || m.startsWith(`${wanted}:`) || m.startsWith(wanted)) || '';
}

function pickRouteModel(models, cfg) {
  const own = findModel(models, cfg.routeModel);
  if (own) return own;
  for (const name of PREFERRED_ROUTE) {
    const hit = findModel(models, name);
    if (hit) return hit;
  }
  return '';
}

function cosine(a, b) {
  if (!a || !b || a.length === 0 || a.length !== b.length) return 0;
  let dot = 0;
  let na = 0;
  let nb = 0;
  for (let i = 0; i < a.length; i += 1) {
    dot += a[i] * b[i];
    na += a[i] * a[i];
    nb += b[i] * b[i];
  }
  return na && nb ? dot / Math.sqrt(na * nb) : 0;
}

// Векторы живут в памяти до перезапуска; при старте считаются заново только для недавних случаев.
const vecs = new Map();
const keyOf = (model, c) => `${model}|${c.id}|${String(c.text).length}`;

async function semanticSimilar(text, cases, model, { good = 3, bad = 2, min = 0.5, maxCases = 200 } = {}) {
  const pool = (cases || [])
    .filter((c) => c.text && (isGood(c) || isBad(c)))
    .sort((a, b) => b.t - a.t)
    .slice(0, maxCases);
  if (pool.length === 0) return { good: [], bad: [], pool: 0 };
  const need = (pool || []).filter((c) => !vecs.has(keyOf(model, c)));
  const texts = [text, ...need.map((c) => String(c.text).slice(0, 1000))];
  const out = await withTimeout(invoke('local_embed', { model, texts }), 45000);
  if (!Array.isArray(out) || out.length !== texts.length) throw new Error('неверный ответ эмбеддингов');
  need.forEach((c, i) => vecs.set(keyOf(model, c), out[i + 1]));
  const q = out[0];
  const scored = pool
    .map((c) => ({ c, s: cosine(q, vecs.get(keyOf(model, c))) }))
    .filter((x) => x.s >= min)
    .sort((a, b) => b.s - a.s);
  return {
    good: (scored || []).filter(({ c }) => isGood(c) && !isBad(c)).slice(0, good).map((x) => x.c),
    bad: (scored || []).filter(({ c }) => isBad(c)).slice(0, bad).map((x) => x.c),
    pool: pool.length,
  };
}

function mergeCases(first, second, limit) {
  const seen = new Set();
  const out = [];
  for (const c of [...first, ...second]) {
    if (seen.has(c.id)) continue;
    seen.add(c.id);
    out.push(c);
    if (out.length >= limit) break;
  }
  return out;
}

async function routeRole(text, model) {
  const list = Object.entries(ROLES).map(([id, d]) => `- ${id}: ${d}`).join('\n');
  const messages = [
    {
      role: 'system',
      content: `Ты маршрутизатор запросов. Выбери одну роль из списка только если запрос явно относится к её теме. Общие вопросы, проверка связи, просьбы создать или прочитать файл, обычный разговор: none. Ответь только JSON вида {"role":"<id>"}.\nРоли:\n${list}`,
    },
    { role: 'user', content: String(text).slice(0, 1500) },
  ];
  const raw = await withTimeout(invoke('local_chat', { model, messages, jsonMode: true }), 40000);
  const m = String(raw).match(/\{[\s\S]*\}/);
  if (!m) return null;
  let id = '';
  try { id = String(JSON.parse(m[0]).role || ''); } catch { return null; }
  return ROLES[id] ? id : null;
}

/**
 * Готовит запрос к облачной модели с помощью локальной.
 * Возвращает { experience, roleText, notes }. roleText undefined: роль подберёт обычная логика.
 */
export async function prepareWithStream({ text, cases, lexical }) {
  const result = { experience: experienceBlock(lexical), roleText: undefined, notes: [] };
  const cfg = streamConfig();
  if (!cfg.enabled) return result;

  const st = await localState();
  if (!st.available) {
    if (!warned) {
      warned = true;
      result.notes.push('локальный слой выключен: Ollama не отвечает, использован обычный поиск по опыту');
    }
    return result;
  }
  warned = false;

  const embedModel = findModel(st.models, cfg.embedModel);
  if (embedModel) {
    try {
      const sem = await semanticSimilar(text, cases, embedModel);
      const merged = {
        good: mergeCases(sem.good, lexical.good, 3),
        bad: mergeCases(sem.bad, lexical.bad, 2),
      };
      result.experience = experienceBlock(merged);
      if (sem.good.length + sem.bad.length > 0) {
        result.notes.push(`опыт найден локально (${embedModel}): удачных ${sem.good.length}, неудачных ${sem.bad.length}`);
      }
    } catch { /* остаётся обычный поиск */ }
  }

  if (!roleTextFor(text) && String(text).length >= 15) {
    const routeModel = pickRouteModel(st.models, cfg);
    if (routeModel) {
      try {
        const id = await routeRole(text, routeModel);
        if (id) {
          const body = roleTextById(id);
          if (body) {
            result.roleText = body;
            result.notes.push(`роль «${id}» выбрана локальной моделью ${routeModel}`);
          }
        }
      } catch { /* роль подберёт обычная логика */ }
    }
  }
  return result;
}
