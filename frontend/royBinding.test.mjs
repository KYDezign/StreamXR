import test from 'node:test';
import assert from 'node:assert/strict';
import {
  allowedClarification, boundHistory, clarification, requestBinding, requestLive,
  REQUEST_TTL, royView, sameRoyView, royInput, sensitiveRoy, projectRequest, dispatchLive,
} from './src/royBinding.js';
import { openChatArchive } from './src/chatArchive.js';
import { exactBrief, briefExpiry, checkedRequest, checkWorkIntent, conversation, projectQuotes, resolveTurn, ROY_SCOPE } from './src/royChat.js';

const a = {id:'a', name:'Маяк', path:'PRIVATE_A'};
const b = {id:'b', name:'Экран', path:'PRIVATE_B'};
const projects = [a,b];
const view = royView(ROY_SCOPE,null,projects,'first');
const task = 'Прочитай задачу B7. Ничего не меняй.';
const follow = 'В Маяке, только чтение';
const accept = JSON.stringify({decision:'previous',work_type:'backlog'});
const clock = () => Date.now() - 1000;
const msg = (role,id,time,content,binding) => ({
  role,id,time,content,engine:'ollama',privateTurn:true,...binding,
  ...(role === 'assistant' ? {royClarify:true} : {}),
});
function pair(scope=view, prompt=task, start=clock(), asked=start+100) {
  const binding = requestBinding(scope,'initial',prompt,projects,start);
  return [msg('user','initial',start,prompt,binding), msg('assistant','question',asked,'Какой проект?',binding)];
}
function check(rows, text=follow, target=a, frame=view, active=null, directory=projects) {
  return checkWorkIntent(target,text,rows,active,frame,directory);
}
const continuation = (...args) => checkedRequest(accept,check(...args),args[1] || follow);

test('Личный чат позволяет явно уточнить проект в той же беседе', () => {
  const rows = pair();
  const ticket = check(rows);
  assert.equal(ticket.binding.request_id,'initial');
  assert.equal(ticket.binding.requested_at,rows[0].time);
  assert.equal(ticket.binding.chat_id,ROY_SCOPE);
  assert.equal(ticket.binding.project_key,'personal');
  assert.equal(ticket.binding.goal_id,null);
  assert.ok(Object.isFrozen(ticket.binding));
  assert.equal(ticket.previous,task);
  assert.equal(continuation(rows).text,task+'\n\nУточнение пользователя\n'+follow);
  assert.doesNotMatch(JSON.stringify(ticket.messages),/PRIVATE_A|PRIVATE_B|view_id|request_id/u);
  assert.equal(continuation(rows,'Только чтение').text,undefined);
});

test('Возраст отсчитывается от исходной просьбы, даже если уточнение только появилось', () => {
  const now=Date.now();
  const expired=pair(view,task,now-REQUEST_TTL,now-1);
  assert.equal(clarification(expired,view,now),null);
  assert.equal(continuation(expired).text,undefined);
  assert.equal(clarification(expired,view,now-1)?.previous,task);
  assert.equal(requestLive(expired[0],view,now-REQUEST_TTL-1),false);
  assert.equal(clarification(pair(view,task,now+1,now+2),view,now),null);
  assert.doesNotMatch(JSON.stringify(conversation(expired,follow,null,'',projects,view)),/задачу B7/u);
  const old=pair();
  old[0].time-=REQUEST_TTL;
  assert.equal(continuation(old).text,undefined);
});

test('Повторное уточнение сохраняет ограничения и не обнуляет срок или выбор проекта', () => {
  const rows=pair(), {binding}=clarification(rows,view);
  rows.push(msg('user','second',binding.requested_at+200,follow,binding),
    msg('assistant','more',binding.requested_at+300,'Что сверить?',binding));
  assert.equal(continuation(rows,'Только название').text,task+'\n\nУточнение пользователя\n'+follow+
    '\n\nУточнение пользователя\nТолько название');
  assert.equal(continuation(rows,'В проекте Экран',b).text,undefined);
  assert.equal(clarification(rows,view,binding.requested_at+REQUEST_TTL),null);
});

test('Отсутствующее или подменённое поле в любой из двух записей закрывает предыдущую просьбу', () => {
  for (const index of [0,1]) for (const field of ['request_id','chat_id','project_key','requested_at','view_id','goal_id']) {
    const rows=pair();
    delete rows[index][field];
    assert.equal(continuation(rows).text,undefined,field);
    rows[index][field]='wrong';
    assert.equal(continuation(rows).text,undefined,field);
    assert.ok(!check(rows).format.properties.decision.enum.includes('previous'));
  }
  for(const extra of [{royContext:true},{engine:'router'},{privateTurn:false},{mcpChat:{}},{images:['x']}]) {
    const [user,ask]=pair();
    assert.equal(continuation([{...user,...extra},ask]).text,undefined);
  }
  const [user,ask]=pair();
  assert.equal(continuation([user,{role:'tool'},ask]).text,undefined);
  assert.equal(checkedRequest(accept,checkWorkIntent(a,follow,[user,ask],null),follow).text,undefined);
});

test('Смена окна или чата в полёте аннулирует привязку, включая уход и возврат', () => {
  const rows=pair(), pending=clarification(rows,view);
  for (const frame of [royView(ROY_SCOPE,null,projects,'returned'),royView(ROY_SCOPE+':other',null,projects,'first')]) {
    assert.equal(requestLive(pending.binding,frame),false);
    assert.equal(continuation(rows,follow,a,frame).text,undefined);
    assert.equal(allowedClarification(pending,frame,a,follow,projects),false);
  }
});

test('Изменение каталога, пути и проекта не позволяет перенести рабочую просьбу в другой проект', () => {
  const rows=pair();
  const moved={...a,path:'DIFFERENT_ROOT'};
  assert.equal(sameRoyView(view,ROY_SCOPE,null,[moved,b]),false);
  assert.equal(continuation(rows,follow,moved,view,null,[moved,b]).text,undefined);
  assert.equal(continuation(rows,follow,moved).text,undefined);
  assert.equal(continuation(rows,follow,a,view,null,[a,a,b]).text,undefined);
  const frame=royView('a:dev:roy-topic',a,projects,'project');
  const bound=pair(frame);
  assert.ok(continuation(bound,'Без изменений',a,frame,a).text);
  assert.equal(continuation(bound,'Экран',b,frame,a).text,undefined);
  assert.equal(continuation(bound,'Экран',b,frame,b).text,undefined);
  assert.equal(continuation(pair(view,'В проекте Маяк прочитай B7'),'Экран',b).text,undefined);
});

test('Предыдущее упоминание не даёт разрешения. Цитата привязана к проекту, окну и времени', () => {
  const line='Маяк. Не менять размеры панели.';
  const [row]=pair(view,line);
  const route=JSON.stringify({intent:'work',project:a.name,mention:a.name,quote:task,brief:'',reply:''});
  assert.equal(resolveTurn(route,projects,task,null,[row],false,view).intent,'clarify');
  assert.equal(resolveTurn(route,projects,task,null,[],true,view).project,undefined);
  assert.deepEqual(projectQuotes([row],a,projects,view),[line]);
  assert.deepEqual(projectQuotes([row],b,projects,view),[]);
  assert.deepEqual(projectQuotes([row],a,projects),[]);
  assert.deepEqual(projectQuotes(pair(view,line),a,projects,view),[]);
  assert.deepEqual(projectQuotes([pair(view,task)[0]],a,projects,view),[]);
  const expired=pair(view,line,Date.now()-REQUEST_TTL)[0];
  assert.deepEqual(projectQuotes([expired],a,projects,view),[]);
  const reopened=royView(ROY_SCOPE,null,projects,'reopened');
  assert.deepEqual(projectQuotes([row],a,projects,reopened),[]);
  assert.deepEqual(boundHistory([{...row,request_id:'other'}],view),[]);
});


test('Отмена и новая тема закрывают старую просьбу до вызова модели', () => {
  const rows=pair();
  for (const text of ['/cancel','/stop','Отмена','не запускай','Маяк, стоп!']) {
    assert.equal(royInput(rows,view,text,projects).cancel,true);
  }
  for (const text of ['/cancel','/stop','Как дела?','В Маяке теперь напиши отчёт','Новая тема. Маяк',
      'В Маяке. Теперь почитай новости','Маяк и Экран','В Маяке и Экран']) {
    const input=royInput(rows,view,text,projects);
    assert.deepEqual(input.history,[],text);
    assert.equal(input.pending,null);
    assert.equal(continuation(rows,text).text,undefined,text);
    assert.doesNotMatch(JSON.stringify(conversation(rows,text,null,'',projects,view)),/задачу B7/u,text);
  }
  const [line]=pair(view,'Маяк. Показывать список задач.');
  assert.deepEqual(projectQuotes([line,{royBoundary:true,role:'user',royDiscarded:true}],a,projects,view),[]);
});

test('Исполнитель получает привязку только выбранного человеком проекта и соответствующей сессии', () => {
  const pending=clarification(pair(),view);
  const binding=pending.binding;
  const destination=royView('a:dev:roy-next',a,projects,'second');
  const request = projectRequest(binding,view,destination,a,follow,projects,pending);
  assert.equal(request.project_key,'project:a');
  assert.equal(request.chat_id,destination.chat_id);
  assert.equal(request.goal_id,null);
  assert.equal(request.request_id,binding.request_id);
  assert.equal(request.requested_at,binding.requested_at);
  assert.equal(binding.project_key,'personal');
  assert.ok(Object.isFrozen(request));
  const assignment={request,binding,sourceView:view,nextView:destination,key:request.chat_id,projectId:'a'};
  assert.ok(dispatchLive(assignment));
  for (const field of ['request_id','chat_id','project_key','goal_id','requested_at','view_id']) {
    assert.equal(dispatchLive({...assignment, request:{...request,[field]:'other'}}),false,field);
  }
  assert.equal(dispatchLive({...assignment, projectId:'b'}),false);
  assert.equal(dispatchLive({...assignment,key:'b:dev:roy-next'}),false);
  assert.equal(projectRequest(binding,view,destination,a,'В Экране',projects,pending),null);
  assert.equal(projectRequest(binding,view,destination,a,'В Экране',projects),null);
  assert.equal(projectRequest(binding,view,destination,a,'Только статус',projects),null);
  assert.equal(projectRequest(binding,view,destination,a,follow,[{...a,path:'new'},b],pending),null);
  const wrong=royView('b:dev:roy-next',a,projects,'second');
  assert.equal(projectRequest(binding,view,wrong,a,follow,projects,pending),null);
  const raw=JSON.stringify({intent:'work',project:a.name,quote:'В Экране',brief:'',reply:''});
  assert.equal(resolveTurn(raw,projects,'В Экране',a).project,undefined);
});

test('Секреты и маски не попадают в историю модели и выжимку проекта', () => {
  for (const value of ['token = sample','Bearer example','скрыто]','***','person@example.test',
      'ghp_'+'a'.repeat(36),'пароль', '12345678:'+'a'.repeat(32),'sk-'+'x'.repeat(36)]) {
    const line='Маяк. '+value;
    assert.ok(sensitiveRoy(line));
    const [row]=pair(view,line);
    assert.deepEqual(boundHistory([row],view),[]);
    assert.deepEqual(projectQuotes([row],a,projects,view),[]);
    assert.equal(exactBrief([line],[line]),'');
    assert.throws(()=>conversation([],line,null,'',projects,view));
  }
});

test('В выжимке только три последние выбранные реплики целиком из последних двенадцати', () => {
  const rows=Array.from({length:15},(_,i)=>{
    const line='Маяк. Пункт '+i+' остаётся как есть.';
    const id='line'+i, time=clock()+i;
    return msg('user',id,time,line,requestBinding(view,id,line,projects,time));
  });
  const selected=rows.map(row=>row.content);
  const candidates=projectQuotes(rows,a,projects,view);
  assert.deepEqual(candidates,selected.slice(-12));
  assert.equal(exactBrief(candidates,selected),selected.slice(-3).join('\n'));
  assert.equal(briefExpiry(rows,a,projects,view,selected.slice(-3)),rows.at(-3).time+REQUEST_TTL);
  const long='Маяк. '+'я'.repeat(311);
  assert.equal(exactBrief([long],[long]),'');
  assert.deepEqual(projectQuotes([pair(view,long)[0]],a,projects,view),[]);
  assert.throws(()=>conversation([],'я'.repeat(4001),null,'',projects,view));
});

test('Архивы не восстанавливают и не сохраняют переносимую выжимку', async () => {
  const context={...pair()[0],role:'assistant',royContext:true,content:'PRIVATE_EXCERPT'};
  const keep={id:'keep',role:'assistant',content:'Ответ'};
  const original={a:[context,keep]};
  let stored;
  const browser=await openChatArchive(original,null,{setItem:(key,value)=>{stored=JSON.parse(value);}});
  assert.deepEqual(browser.initial.a,[keep]);
  await browser.persist(original);
  assert.deepEqual(stored.a,[keep]);
  const native=await openChatArchive({},async (command,args)=>{
    if (command==='sx_chat_sessions') return [{session:'a',rows:original.a,revision:10}];
    assert.equal(command,'sx_chat_save');
    assert.equal(args.expected,10);
    stored=args.rows;
    return 11;
  });
  assert.deepEqual(native.initial.a,[keep]);
  await native.persist({a:[context,keep]});
  assert.deepEqual(stored,[keep]);
});
