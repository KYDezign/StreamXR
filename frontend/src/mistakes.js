// Агент ошибок в приложении: правила «как надо» в системном сообщении и подсказка к ошибкам инструментов.
// База: knowledge/mistakes.json (попадает в сборку; обновляется при каждой пересборке).
import { sanitizeRequest } from './pipeline';

const RAW = import.meta.glob('../../knowledge/mistakes.json', { query: '?raw', import: 'default', eager: true });

function loadEntries() {
  try {
    const text = Object.values(RAW)[0];
    const data = JSON.parse(String(text || '{}').replace(/^\uFEFF/, ''));
    return Array.isArray(data.entries) ? data.entries : [];
  } catch {
    return [];
  }
}

const ENTRIES = loadEntries();
const cut = (s, n) => (String(s).length > n ? `${String(s).slice(0, n - 1)}…` : String(s));

function test(pattern, text) {
  try { return new RegExp(pattern, 'i').test(text); } catch { return false; }
}

/** Запись базы, чья сигнатура подходит к тексту ошибки. */
export function matchMistake(errorText) {
  const t = String(errorText || '');
  return ENTRIES.find((e) => (e.sig || []).some((s) => test(s, t))) || null;
}

/** Правила для системного сообщения: всегда-правила и подходящие по теме запроса. */
export function mistakesBlock(request) {
  const req = String(request || '');
  const picked = (ENTRIES || []).filter((e) => e.scope === 'always'
    || ((e.scope === 'chat' || e.scope === 'dev') && e.keys && test(e.keys, req) && e.scope === 'chat'));
  if (!picked.length) return '';
  const lines = [];
  let total = 0;
  for (const e of picked) {
    const line = `- [${e.id}] ${cut(e.rule, 260)}`;
    if (total + line.length > 1800) break;
    lines.push(line);
    total += line.length;
  }
  return `\n\nИзвестные ошибки (не повторяй, делай так):\n${lines.join('\n')}`;
}

/** Подсказка к неудачным вызовам: известная причина и исправление либо общее правило «не сдавайся». */
export function mistakeHints(results) {
  const out = [];
  for (const r of results || []) {
    if (r.ok) continue;
    const m = matchMistake(r.text);
    if (m) {
      out.push(`- ${r.label}: известная ошибка ${m.id} «${m.title}». Причина: ${cut(m.cause, 220)} Как исправить: ${cut(m.fix, 260)}`);
    } else {
      out.push(`- ${r.label}: такой ошибки нет в списке известных. Прочитай её текст, проверь путь и аргументы, попробуй другой способ. `
        + 'Если не получилось, назови точную ошибку и что проверил. Выводы без прочитанных данных не делай.');
    }
  }
  return out.length ? `\n\n[Подсказки по ошибкам]\n${out.join('\n')}` : '';
}

/** Записывает неудачный вызов в журнал: мы потом разберём новые ошибки командой mistakes.py learn --journal. */
export function noteMistake(r, log, turnId) {
  const known = matchMistake(r.text);
  try {
    log(turnId, 'mistake', { label: r.label, error: sanitizeRequest(r.text).clean.slice(0, 400), known: known ? known.id : '' });
  } catch { /* журнал не должен ломать работу */ }
}
