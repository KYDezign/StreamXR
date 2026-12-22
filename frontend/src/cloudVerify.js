// cloudVerify.js — облачная сверка локальных ответов.
// Локальная модель отвечает, облако проверяет. Если всё верно, СТРИМ говорит «Делаем так!».
// Если локальной модели не хватило знаний, облако даёт исправленный ответ.
import { invoke } from '@tauri-apps/api/core';
import { sanitizeRequest } from './pipeline';

const KEY = 'streamxr.cloudVerify';
export function cloudVerifyOn() { try { return localStorage.getItem(KEY) === '1'; } catch (e) { return false; } }
export function setCloudVerify(v) { try { localStorage.setItem(KEY, v ? '1' : '0'); } catch (e) { void e; } }

const GIGA = ['GigaChat-2-Max', 'GigaChat-2-Pro', 'GigaChat-2'];
const PREFER = /claude|sonnet|opus|gpt-5|gpt-4|gemini.*pro|deepseek/i;

// Какое облако подключено сейчас: сначала роутер, потом GigaChat.
export async function cloudTargets() {
  const out = [];
  try {
    if (await invoke('router_status')) {
      const ids = (await invoke('router_models').catch(() => [])) || [];
      if (ids.length) out.push({ cmd: 'router_chat', model: ids.find((i) => PREFER.test(i)) || ids[0], label: ids.find((i) => PREFER.test(i)) || ids[0] });
    }
  } catch (e) { void e; }
  try {
    const st = await invoke('connection_status');
    if (st && st.configured) GIGA.forEach((m) => out.push({ cmd: 'gigachat_chat', model: m, label: m }));
  } catch (e) { void e; }
  return out;
}

const SYS = [
  'Ты независимый проверяющий. Локальная модель ответила на запрос пользователя. Проверь ответ.',
  'Правила: оценивай только то, что можно проверить по тексту запроса, ответа и фактам инструментов. Не придирайся к стилю.',
  'Если ответ верный и полный, ответь РОВНО в формате:',
  'ВЕРДИКТ: OK',
  'ЗАМЕЧАНИЯ: нет',
  'Если ответ неверный, неполный или модель написала, что не знает, ответь в формате:',
  'ВЕРДИКТ: ИСПРАВИТЬ',
  'ЗАМЕЧАНИЯ: одна-две фразы, что именно не так',
  'ОТВЕТ: полный правильный ответ на запрос пользователя',
  'Если ты сам не уверен, так и напиши в замечаниях и не выдумывай.',
].join('\n');

function parse(text) {
  const t = String(text || '');
  const v = t.match(/ВЕРДИКТ:\s*(OK|ОК|ИСПРАВИТЬ)/i);
  if (!v) return null;
  const ok = /^(OK|ОК)$/i.test(v[1]);
  const notes = ((t.match(/ЗАМЕЧАНИЯ:\s*([\s\S]*?)(?:\n\s*ОТВЕТ:|$)/i) || [])[1] || '').trim();
  const corrected = ((t.match(/ОТВЕТ:\s*([\s\S]*)$/i) || [])[1] || '').trim();
  return { verdict: ok ? 'ok' : 'fix', notes: /^нет\.?$/i.test(notes) ? '' : notes, corrected };
}

const withTimeout = (p, ms) => Promise.race([p, new Promise((_, rej) => setTimeout(() => rej(new Error('таймаут проверки')), ms))]);

export async function verifyWithCloud({ question, answer, facts }) {
  if (!cloudVerifyOn()) return { ran: false, reason: 'off' };
  const targets = await cloudTargets();
  if (!targets.length) return { ran: false, reason: 'no-cloud' };
  // В облако уходят только запрос, ответ и краткие факты, после фильтра секретов.
  const q = sanitizeRequest(String(question || '')).clean.slice(0, 4000);
  const a = sanitizeRequest(String(answer || '')).clean.slice(0, 8000);
  const f = facts
    ? 'Факты инструментов: выполнено ' + (facts.done || []).length + ', ошибок ' + (facts.fail || []).length
      + ((facts.fail || []).length ? '. Ошибки: ' + sanitizeRequest(facts.fail.slice(0, 4).join('; ')).clean.slice(0, 600) : '')
    : '';
  const messages = [
    { role: 'system', content: SYS },
    { role: 'user', content: 'ЗАПРОС ПОЛЬЗОВАТЕЛЯ:\n' + q + '\n\nОТВЕТ ЛОКАЛЬНОЙ МОДЕЛИ:\n' + a + (f ? '\n\n' + f : '') },
  ];
  let lastErr = '';
  for (const t of targets) {
    try {
      const r = await withTimeout(invoke(t.cmd, { messages, model: t.model }), 90000);
      const p = parse(r && r.text);
      if (p) return { ran: true, via: t.label, ...p };
      lastErr = 'облако ответило не в формате проверки';
    } catch (e) { lastErr = String(e); }
  }
  return { ran: false, reason: 'error', error: lastErr };
}
