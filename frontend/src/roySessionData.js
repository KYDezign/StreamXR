import { ROY_SCOPE, isRoyProject } from './royChat.js';
import { royRouteLabel } from './royBrainRoute.js';

const labels = new Map([
  ['answered', 'Ответ получен'], ['blocked', 'Заблокировано'], ['error', 'Ошибка'],
  ['failed', 'Ошибка'], ['denied', 'Отказано'], ['cancelled', 'Отменено'],
  ['canceled', 'Отменено'], ['stopped', 'Остановлено'], ['expired', 'Срок истёк'],
  ['paused', 'На паузе'], ['pending', 'Ожидание'], ['running', 'В работе'],
  ['done', 'Завершено'], ['ok', 'Успешно'],
]);
const issues = new Set(['blocked', 'denied', 'error', 'failed', 'expired']);
const visible = new Set(['assistant', 'user', 'tool', 'system']);

export function responseLabel(ms) {
  if (!Number.isFinite(ms) || ms < 0) return '';
  if (ms < 1000) return Math.round(ms) + ' мс';
  const rounded = Math.round(ms);
  const minutes = Math.floor(rounded / 60000);
  const seconds = String((rounded % 60000) / 1000).replace('.', ',');
  return (minutes ? minutes + ' мин ' : '') + seconds + ' с';
}

export function roySessionKey(key, scopeKey, project) {
  if (typeof key !== 'string' || typeof scopeKey !== 'string') return false;
  if (!project) {
    return scopeKey === ROY_SCOPE && (key === ROY_SCOPE ||
      (key.startsWith(ROY_SCOPE + ':') && /^[^:\s]+$/u.test(key.slice(ROY_SCOPE.length + 1))));
  }
  if (!project.id || !scopeKey.startsWith(project.id + ':') ||
      !/^[^:\s]+$/u.test(scopeKey.slice(String(project.id).length + 1))) return false;
  return isRoyProject(key, scopeKey) && /^[^:\s]+$/u.test(key.slice(scopeKey.length + 5));
}

const snippet = text => typeof text === 'string' ? text.slice(0, 480).replace(/\*\*([^*]+)\*\*/gu, '$1').replace(/\s+/gu, ' ').trim() : '';
const timestamp = t => Number.isFinite(t) && t > 0 && t <= 8.64e15 ? t : null;
const identifier = id => typeof id === 'string' && id.trim() ? id : null;

function asMessage(row, index) {
  const role = row.role;
  const text = snippet(row.content);
  const status = identifier(row.turnStatus);
  const duration = role === 'assistant' ? responseLabel(row.responseMs) : '';
  const issue = row.failed === true || issues.has(status);
  if (!text && !status && !duration && !issue) return null;
  return {
    id: identifier(row.id), index, role, text, time: timestamp(row.time),
    turnId: identifier(row.turnId), duration, route: royRouteLabel(row), context: row.royContext === true,
    issue, status: row.failed === true ? 'Ошибка' : labels.get(status) || snippet(status),
  };
}

// A turn ID takes precedence over adjacency, including delayed tool receipts.
// The user's question often arrives before the executor allocates the ID.
function groupTurns(rows) {
  const turns = [];
  const byId = new Map();
  let active;
  function create(goal = null) {
    const turn = { goal, turnId: null, answers: [], events: [] };
    turns.push(turn);
    return turn;
  }
  for (const row of rows) {
    if (row.context) continue;
    if (row.role === 'user') active = create(row);
    let turn = byId.get(row.turnId);
    if (!turn) {
      if (!active || (row.turnId && active.turnId && active.turnId !== row.turnId)) active = create();
      turn = active;
      if (row.turnId) {
        turn.turnId = row.turnId;
        byId.set(row.turnId, turn);
      }
    }
    if (row.role === 'assistant') turn.answers.push(row);
    if (row.role === 'tool' || row.role === 'system') turn.events.push(row);
  }
  return turns.reverse();
}

export function roySessionData(chats, scopeKey, chatKey, project) {
  const sessions = [];
  const messages = [];
  for (const [key, rows] of Object.entries(chats || {})) {
    if (!roySessionKey(key, scopeKey, project) || !Array.isArray(rows)) continue;
    let first, last, count = 0;
    rows.forEach((row, i) => {
      if (!visible.has(row?.role)) return;
      const message = asMessage(row, i);
      if (!message) return;
      if (!first && row.role === 'user' && !message.context && message.text) first = message;
      last = message;
      count++;
      if (key === chatKey) messages.push(message);
    });
    if (count) sessions.push({
      key, title: first?.text || last.text || last.status, time: last.time, count, current: key === chatKey,
    });
  }
  sessions.sort((a, b) => Number(b.current) - Number(a.current) || (b.time || 0) - (a.time || 0));
  const events = messages.filter(m => !m.context &&
    (m.role === 'tool' || m.role === 'system' || m.status || m.duration || m.issue));
  return {
    sessions, turns: groupTurns(messages), events: events.reverse(), messages: messages.reverse(),
    tools: events.filter(m => m.role === 'tool').length,
    problems: events.filter(m => m.issue).length,
  };
}
