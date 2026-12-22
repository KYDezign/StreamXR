import test from 'node:test';
import assert from 'node:assert/strict';
import { ROY_SCOPE } from './src/royChat.js';
import { responseLabel, roySessionData, roySessionKey } from './src/roySessionData.js';

const project = { id: 'one', name: 'Проект' };
const scope = 'one:dev';
const work = scope + ':roy-1';
const personal = ROY_SCOPE + ':session';
const at = 1800000000000;
const msg = (role, id, fields = {}) => ({ id, role, content: 'Текст ' + id, time: at, ...fields });
const read = rows => roySessionData({ [work]: rows }, scope, work, project);

test('Личная история Роя не захватывает свободный чат и проектные беседы', () => {
  const chats = {
    [ROY_SCOPE]: [msg('assistant', 'main')],
    [personal]: [msg('user', 'hi')],
    [work]: [msg('user', 'project-only')],
    'none:dev': [msg('user', 'ordinary')],
    'none:royal:user': [msg('user', 'similar')],
  };
  const data = roySessionData(chats, ROY_SCOPE, personal, null);
  assert.deepEqual(data.sessions.map(s => s.key), [personal, ROY_SCOPE]);
  assert.deepEqual(data.messages.map(m => m.id), ['hi']);
  assert.deepEqual(roySessionData(chats, ROY_SCOPE, work, null).messages, []);
  assert.equal(roySessionKey(ROY_SCOPE, ROY_SCOPE, project), false);
  assert.equal(roySessionKey(ROY_SCOPE + ':', ROY_SCOPE, null), false);
});

test('Для проекта доступны только его беседы Роя, с активной в начале', () => {
  const keys = [work, 'one:dev:roy-2', 'one:dev:roy-3', 'one:dev:roy-', 'one:dev',
    'one:dev:other', 'one:present:roy-3', 'one-more:dev:roy-99', personal, 'one:dev:roy-x:other'];
  const chats = Object.fromEntries(keys.map((key, index) => [key, [msg('user', 'item' + index, { time: at + index })]]));
  const data = roySessionData(chats, scope, work, project);
  assert.deepEqual(data.sessions.map(s => s.key), [work, 'one:dev:roy-3', 'one:dev:roy-2']);
  assert.equal(data.sessions[0].current, true);
  assert.deepEqual(data.messages.map(m => m.id), ['item0']);
  assert.deepEqual(roySessionData(chats, scope, work, { id: 'two' }).sessions, []);
  assert.deepEqual(roySessionData(chats, scope, work, null).sessions, []);
});

test('Контекст при переносе не становится целью, а ответ не считается фактом проверки', () => {
  const data = read([msg('user', 'summary', { royContext: true }), msg('user', 'question'),
    msg('assistant', 'reply', { turnStatus: 'answered', responseMs: 1250 })]);
  assert.equal(data.sessions[0].title, 'Текст question');
  assert.equal(data.turns.length, 1);
  assert.equal(data.turns[0].goal.id, 'question');
  assert.equal(data.turns[0].answers[0].duration, '1,25 с');
  assert.equal(data.turns[0].events.length, 0);
  assert.equal(data.tools, 0);
  assert.equal(data.problems, 0);
});

test('События с turnId остаются у исходной цели при запоздалой квитанции', () => {
  const data = read([
    msg('user', 'q1'), msg('system', 'route', { turnId: 't1' }),
    msg('assistant', 'a1', { turnId: 't1', responseMs: 332 }),
    msg('user', 'q2'), msg('tool', 'action', { turnId: 't2', failed: true }),
    msg('tool', 'late', { turnId: 't1' }),
    msg('assistant', 'a2', { turnId: 't2', turnStatus: 'blocked', responseMs: 0 }),
  ]);
  assert.deepEqual(data.turns.map(t => [t.goal.id, t.turnId]), [['q2', 't2'], ['q1', 't1']]);
  assert.deepEqual(data.turns[1].events.map(m => m.id), ['route', 'late']);
  assert.deepEqual(data.turns[0].events.map(m => m.id), ['action']);
  assert.deepEqual(data.events.map(m => m.id), ['a2', 'late', 'action', 'a1', 'route']);
  assert.equal(data.turns[0].answers[0].duration, '0 мс');
  assert.equal(data.tools, 2);
  assert.equal(data.problems, 2);
  assert.equal(data.events[0].status, 'Заблокировано');
});

test('Старые сообщения без времени ответа не создают вычисленных измерений', () => {
  const rows = Object.freeze([Object.freeze(msg('user', 'q')), Object.freeze(msg('assistant', 'a', {
    time: at + 98000, content: 'В тексте упомянута ошибка', images: ['hidden'], token: 'hidden',
  }))]);
  const data = read(rows);
  assert.equal(data.messages[0].time, at + 98000);
  assert.equal(data.messages[0].duration, '');
  assert.deepEqual(data.events, []);
  assert.equal(JSON.stringify(data).includes('hidden'), false);
  assert.equal(responseLabel(62345), '1 мин 2,345 с');
  for (const ms of [undefined, null, NaN, Infinity, -20, '5']) assert.equal(responseLabel(ms), '');
});

test('Пустой архив и служебные карточки не образуют фиктивные беседы', () => {
  const data = read([null, {}, msg('ask', 'a'), msg('tool', 'b', { content: '' })]);
  assert.deepEqual(data.sessions, []);
  assert.deepEqual(data.turns, []);
  assert.deepEqual(roySessionData(null, scope, work, project).messages, []);
});
