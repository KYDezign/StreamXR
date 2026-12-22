import test from 'node:test';
import assert from 'node:assert/strict';
import { requestBinding, royView } from './src/royBinding.js';
import { taskLine } from './src/backlogOps.js';
import { chatScope, sessionRows } from './src/chatSessions.js';
import { historyFor } from './src/localPolicy.js';
import {
  ROY_SCOPE, inScope, isRoyProject, continuation, conversation, royModel, royFormat, resolveTurn, checkWorkIntent, checkedRequest, projectQuotes, exactBrief,
} from './src/royChat.js';

const projects = [
  { id: 'alpha', name: 'Эскиз', path: 'PRIVATE_PATH' },
  { id: 'beta', name: 'Макет' },
];
const local = (role, content, extra = {}) => ({ role, content, engine: 'ollama', privateTurn: true, ...extra });

const personalView = royView(ROY_SCOPE,null,projects,'test-window');
function stamp(rows, view=personalView, catalog=projects) {
  let binding;
  const start = Date.now() - 300;
  return rows.map((row,i) => {
    const id = row.id || 'row-' + i;
    const time = start+i;
    if (!binding || row.role === 'user') binding = requestBinding(view,id,row.content,catalog,time);
    return {...row,id,time,...binding};
  });
}

test('Roy personal chat, free chat and project sessions have distinct scopes', () => {
  const personal = ROY_SCOPE + ':session';
  const free = chatScope(null, 'dev');
  const work = chatScope('alpha', 'dev');
  const chats = { [personal]: [], [ROY_SCOPE]: [], [free]: [], [work]: [], [work + ':roy-a']: [] };
  assert.notEqual(ROY_SCOPE, free);
  assert.deepEqual(sessionRows(chats, ROY_SCOPE).map(s => s.key).sort(), [ROY_SCOPE, personal]);
  assert.ok(inScope(ROY_SCOPE, ROY_SCOPE));
  assert.ok(inScope(personal, ROY_SCOPE));
  for (const candidate of [undefined, null, 2, '', free, work, work + ':roy-a', ROY_SCOPE + '-other']) {
    assert.equal(inScope(candidate, ROY_SCOPE), false);
  }
  assert.equal(inScope(personal, work), false);
});

test('each continuation opens a fresh Roy session only in the resolved project', () => {
  const a = continuation(projects, 'alpha', 'Идея', 'first');
  const b = continuation(projects, 'alpha', 'Другая идея', 'second');
  const c = continuation(projects, 'beta', 'Идея', 'first');
  assert.equal(a.project.id, 'alpha');
  assert.equal(a.scope, chatScope('alpha', 'dev'));
  assert.ok(inScope(a.key, a.scope));
  assert.ok(isRoyProject(a.key, a.scope));
  assert.notEqual(a.key, b.key);
  assert.notEqual(a.key, c.key);
  for (const key of [a.scope, a.scope + ':other', c.key, ROY_SCOPE, 'alpha:other:roy-first']) {
    assert.equal(isRoyProject(key, a.scope), false);
  }
  assert.equal(inScope(a.key, c.scope), false);
  assert.equal(inScope(a.key, ROY_SCOPE), false);
});

test('the target must still identify one available project at the time of transfer', () => {
  for (const target of ['', 'missing', 'Эскиз', 'alpha:dev', 'constructor']) {
    assert.throws(() => continuation(projects, target, 'Идея', 'id'));
  }
  assert.throws(() => continuation([...projects, { id: 'alpha', name: 'Дубликат' }], 'alpha', '', 'id'));
  assert.throws(() => continuation(projects.slice(1), 'alpha', 'Идея', 'id'));
});

test('only the compact context is carried over and it stays local', () => {
  const note = 'Рабочая гипотеза о компоновке экрана';
  const { project, message } = continuation(projects, 'alpha', note, 'id');
  assert.ok(message.content.includes(note));
  assert.equal(message.privateTurn, true);
  assert.equal(message.engine, 'ollama');
  assert.equal(message.royContext, true);
  assert.deepEqual(historyFor([message], 'ollama', true), [message]);
  for (const provider of ['qwen', 'router', 'ollama']) {
    assert.deepEqual(historyFor([message], provider, false), []);
  }
  const view = royView('alpha:dev:roy-id',project,projects,'test-window');
  const input = conversation(stamp([message],view), 'Уточни идею', project,'',projects,view);
  assert.ok(input.some(m => m.content.includes(note)));
  assert.ok(input[0].content.includes(project.name));
  assert.doesNotMatch(JSON.stringify(input), /PRIVATE_PATH/u);
  assert.deepEqual(input.at(-1), { role: 'user', content: 'Уточни идею' });
});

test('a continuation can start empty and oversized context is rejected', () => {
  const { message } = continuation(projects, 'beta', '  ', 'id');
  assert.equal(message.role, 'assistant');
  assert.equal(message.privateTurn, true);
  assert.ok(message.content.includes('Макет'));
  assert.throws(() => continuation(projects, 'beta', 'я'.repeat(4001), 'id'));
});

test('ordinary conversation only includes the local text dialogue, never commands or attachments', () => {
  const rows = [
    local('user', 'Первый вопрос', { id: 'PRIVATE_ID' }),
    local('assistant', 'Ответ', { review: { note: 'PRIVATE_REVIEW' } }),
    ...['system', 'tool', 'ask'].map(role => local(role, 'PRIVATE_COMMAND')),
    ...[{ mcpChat: {} }, { mcpSource: 'external' }, { engine: 'router' }, { images: ['image'] },
      { drawing: {} }].map(extra => local('user', 'PRIVATE_DATA', extra)),
    local('user', '  '),
  ];
  const before = structuredClone(rows);
  const input = conversation(stamp(rows), 'Продолжим', null, '',projects,personalView);
  assert.equal(input[0].role, 'system');
  assert.doesNotMatch(JSON.stringify(input), /PRIVATE_/u);
  assert.deepEqual(input.slice(1), [
    { role: 'user', content: 'Первый вопрос' },
    { role: 'assistant', content: 'Ответ' },
    { role: 'user', content: 'Продолжим' },
  ]);
  assert.deepEqual(rows, before);
});

test('conversation bounds old history and keeps the new turn and chronological order', () => {
  const rows = Array.from({ length: 20 }, (_, i) => local(i % 2 ? 'assistant' : 'user', String(i)));
  const input = conversation(stamp(rows), 'Вопрос', null, '',projects,personalView);
  assert.deepEqual(input.slice(1, -1).map(m => m.content), rows.slice(-12).map(m => m.content));
  const large = rows.map(r => ({ ...r, content: 'я'.repeat(5000) }));
  const items = conversation(stamp(large), 'Новый вопрос', null, '',projects,personalView).slice(1);
  assert.ok(items.reduce((sum, m) => sum + m.content.length, 0) <= 11000);
  assert.ok(items.slice(0, -1).every(m => m.content.length <= 4000));
  assert.deepEqual(items.at(-1), { role: 'user', content: 'Новый вопрос' });
});

test('Roy prefers the installed conversational model and never falls back to remote or embedding models', () => {
  const excluded = [
    'qwen3:cloud', 'cloud/model', 'bge-m3:latest', 'nomic-embed-text',
    { name: 'qwen3.5:9b', remote_model: 'remote' },
    { name: 'other:3b', remote_host: 'remote' },
  ];
  assert.equal(royModel([]), null);
  assert.equal(royModel(excluded), null);
  assert.equal(royModel([...excluded, 'coder:1b', 'chat:4b']), 'chat:4b');
  assert.equal(royModel(['chat:4b', { name: 'qwen3.5:9b' }]), 'qwen3.5:9b');
});

const decision = (intent, fields = {}) => JSON.stringify({
  intent, project: '', mention:'', quote: '', brief: '', reply: 'Ответ', ...fields,
});

test('semantic output schema restricts decisions and project names, without exposing paths or IDs', () => {
  const format = royFormat([...projects, { id: 'dup', name: 'Эскиз' }]);
  assert.equal(format.type, 'object');
  assert.equal(format.additionalProperties, false);
  assert.deepEqual(format.required.slice().sort(), ['brief', 'intent', 'knowledge', 'mention', 'project', 'quote', 'reply']);
  assert.deepEqual(format.properties.intent.enum.slice().sort(), ['chat', 'clarify', 'move', 'work']);
  assert.deepEqual(format.properties.project.enum, ['', 'Эскиз', 'Макет']);
  assert.deepEqual(royFormat([]).properties.project.enum, ['']);
  for (const [field, limit] of Object.entries({ mention: 120, quote: 400, brief: 950, reply: 3600 })) {
    assert.equal(format.properties[field].maxLength, limit);
    assert.equal(format.properties[field].type, 'string');
  }
  assert.doesNotMatch(JSON.stringify(format), /PRIVATE_PATH|alpha|beta/u);
});

test('the classifier receives a follow-up in context and only project names from the directory', () => {
  const rows = [local('user', 'Где мы остановились?'), local('assistant', 'В каком проекте?', { royClarify: true })];
  const unusual = { id: 'gamma', name: 'Проба "А"\nВторая строка', path: 'PRIVATE_PATH' };
  const pool = [...projects, unusual];
  const view = royView('gamma:dev:roy-case',unusual,pool,'test-window');
  const input = conversation(stamp(rows,view,pool), 'В '+unusual.name, unusual, '', pool,view);
  assert.ok(input[0].content.includes(JSON.stringify(projects.map(p => p.name).concat(unusual.name))));
  assert.ok(input[0].content.includes(JSON.stringify(unusual.name)));
  assert.doesNotMatch(JSON.stringify(input), /PRIVATE_PATH|alpha|beta|gamma|royClarify/u);
  assert.deepEqual(input.slice(1).map(m => m.content), ['Где мы остановились?', 'В каком проекте?', 'В '+unusual.name]);
});

test('chat and clarification never switch projects or route work even if the model supplies extra fields', () => {
  const text = 'Как тебе название проекта «Эскиз»?';
  for (const intent of ['chat', 'clarify']) {
    const raw = decision(intent, { project: 'Эскиз', quote: text, brief: 'Лишнее', reply: '  Пример  ' });
    assert.deepEqual(resolveTurn(raw, projects, text), { intent, reply: 'Пример' });
    assert.throws(() => resolveTurn(decision(intent, { reply: '  ' }), projects, text));
  }
});

test('invalid JSON, unsupported decisions and incomplete or wrong types fail before routing', () => {
  const malformed = ['not JSON', '{}', 'null', '[]', decision('execute'), decision('WORK')];
  for (const field of ['project', 'brief', 'quote', 'reply']) {
    malformed.push(decision('move', { [field]: undefined }), decision('work', { [field]: 42 }));
  }
  for (const raw of malformed) assert.throws(() => resolveTurn(raw, projects, 'Проверь макет'), raw);
});

test('move and work ask for clarification when the target is missing, inexact or ambiguous', () => {
  const duplicate = [...projects, { id: 'other', name: 'Эскиз' }];
  const text = 'Перенеси обсуждение';
  for (const intent of ['move', 'work']) {
    for (const [pool, project] of [[[], 'Эскиз'], [projects, ''], [projects, 'alpha'],
      [projects, 'эскиз'], [projects, 'Эски'], [duplicate, 'Эскиз']]) {
      const result = resolveTurn(decision(intent, { project, quote: text }), pool, text, projects[0]);
      assert.equal(result.intent, 'clarify');
      assert.ok(result.reply.trim());
      assert.equal(result.project, undefined);
    }
  }
});

test('a project move carries a bounded brief from personal chat and none between projects', () => {
  for (const size of [0, 949, 950, 951]) {
    const raw = decision('move', { project: 'Макет', mention: 'Макете', brief: '  ' + 'а'.repeat(size) + '  ' });
    const moved = resolveTurn(raw, projects, 'Дальше обсудим в Макете');
    assert.equal(moved.intent, 'move');
    assert.equal(moved.project, projects[1]);
    assert.equal(moved.brief, size>950 ? '' : 'а'.repeat(size));
    const fromProject = resolveTurn(raw, projects, 'Дальше обсудим в Макете', projects[0]);
    assert.equal(fromProject.brief, '');
  }
});

test('work requires a nonempty verbatim quote from the latest human message', () => {
  const content = 'В Эскизе проверь размеры кнопки';
  for (const quote of ['', 'В', 'ро', ' \n ', 'проверь все размеры', 'проверь размеры кнопки!', 'прошлое поручение']) {
    const result = resolveTurn(decision('work', { project: 'Эскиз', quote }), projects, content);
    assert.equal(result.intent, 'clarify');
    assert.equal(result.project, undefined);
  }
  const raw = decision('work', { project: 'Эскиз', mention: 'Эскизе', quote: ' проверь размеры кнопки ', brief: 'Другая тема',
    command: 'Не передавать исполнителю', projectId: 'beta' });
  const result = resolveTurn(raw, projects, content, projects[1]);
  assert.equal(result.intent, 'work');
  assert.equal(result.project, projects[0]);
  assert.equal(result.brief, '');
  for (const field of ['command', 'projectId', 'quote', 'task']) assert.equal(Object.hasOwn(result, field), false);
});

test('a project guessed only from system or assistant text cannot start work', () => {
  const request = 'Проверь, что реально сделано';
  const ask = decision('work', {project:'Макет', quote: request, mention:'Макет'});
  for (const prior of [[],[local('assistant','Макет')],[local('user','Макет',{royContext:true})],
     [local('user','Макет',{engine:'remote'})]]) {
    assert.equal(resolveTurn(ask,projects,request,null,prior).intent,'clarify');
  }
  assert.equal(resolveTurn(ask,projects,request,projects[1]).intent,'work');
  assert.equal(resolveTurn(ask,projects,request,null,[local('user','Обсудим Макет')]).intent,'clarify');
  assert.equal(resolveTurn(ask,projects,request+' в проекте Эскиз',null,[local('user','Макет')]).intent,'clarify');
});
test('a malformed model answer does not echo private text to the UI', () => {
  assert.throws(()=>resolveTurn('PRIVATE_TOKEN',projects,'?'),/^Error: Не удалось разобрать ответ Роя\.$/);
});

test('a follow-up binds the exact initial user task with its latest restriction only after verification', () => {
  const prior='Проверь, что уже сделано';
  const ask=local('assistant','Где?',{royClarify:true,time:Date.now()-1});
  const history=stamp([local('user',prior),ask]), text='В Эскизе, без изменений';
  const check=checkWorkIntent(projects[0],text,history,null,personalView,projects);
  assert.equal(check.previous,prior);
  const active=checkedRequest('{"decision":"previous"}',check,text);
  assert.equal(active.text,prior+'\n\nУточнение пользователя\n'+text);
  assert.equal(checkedRequest('{"decision":"current"}',check,text).text,text);
  assert.equal(checkedRequest('{"decision":"cancel"}',check,text).cancelled,true);
  for (const raw of ['{}','garbage','{"decision":"unclear"}','{"decision":"cancel"}']) {
    assert.equal(checkedRequest(raw,check,text).text,undefined);
  }
  const route=decision('work',{project:'Эскиз',mention:'Эскизе',quote:prior});
  assert.equal(resolveTurn(route,projects,text,null,history,false,personalView).intent,'clarify');
  assert.equal(resolveTurn(route,projects,text,null,history,active.continued,personalView).intent,'work');
  for(const rows of [[],[history[0],{...ask,time:Date.now()-1000000}],[{...history[0],royContext:true},ask],
    [{...history[0],engine:'remote'},ask]]) {
    const blocked=checkWorkIntent(projects[0],text,rows,null,personalView,projects);
    assert.equal(checkedRequest('{"decision":"previous"}',blocked,text).text,undefined);
  }
});

test('backlog evidence never sends undefined area or missing dependencies to the model', () => {
  const text=taskLine({id:'B7',pri:'P1',title:'Проверка'},'todo');
  assert.match(text,/зона не указана/u);
  assert.doesNotMatch(text,/undefined|null/u);
});

test('project context is extractive, never fabricated, never a new command and never drops a negation', () => {
  const line='Эскиз. Не менять размеры главной панели.';
  const rows=[local('assistant','Поменял размеры'),local('user',line),
    local('user','Макет — отчёт из другого проекта'),local('user','Адрес private@example.com'),
    local('user','credentials: token = 123'),local('user','1'.repeat(951)),local('user','Ранее передано',{royContext:true})];
  const options=projectQuotes(stamp(rows),projects[0],projects,personalView);
  assert.deepEqual(options,[line]);
  assert.equal(exactBrief(options,['менять размеры главной панели.','Поменял размеры','Описание задачи B7']), '');
  assert.equal(exactBrief(options,[line,line]),line);
  assert.equal(continuation(projects,'alpha',line,'id').message.role,'assistant');
  assert.equal(exactBrief(options,'не список'),'');
  assert.equal(exactBrief([],['Только приветствие']),'');
});
