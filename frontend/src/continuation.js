// An explicit plan always takes precedence over the fallback selection.
export function continuation(db, attempted=new Set()) {
  const tasks=db.tasks||[], byId=new Map(tasks.map(t=>[t.id,t]));
  const ready=t=>t && ['doing','todo'].includes(t.status) &&
    (t.deps||[]).every(id=>byId.get(id)?.status==='done');
  const current=db.execution?.current;
  const explicit=byId.get(current);
  if(current && !ready(explicit))return {blocked:current};
  const build=t=>/^(прочитать|считать)\s/iu.test(t.title) &&
    /tauri\.conf\.json/i.test(t.title) && /верс/i.test(t.title) &&
    !/измен|обнов|запис|закры|установ|ветк/i.test(t.title);
  const session=t=>/^прочитать (?:файл )?SESSION\.md\b/i.test(t.title) && /files\.fs_read/.test(t.note||'');
  const candidates=tasks.filter(ready).filter(t=>!attempted.has(t.id)).filter(t=>!db.approvedWork?.some(p=>p.ordered&&p.tasks.some(x=>x.id===t.id)));
  candidates.sort((a,b)=>(a.pri||'P4').localeCompare(b.pri||'P4') ||
    Number(b.status==='doing')-Number(a.status==='doing') || Number(build(b))-Number(build(a)) || Number(session(b))-Number(session(a)));
  const task=explicit||candidates[0];
  if(!task)return {empty:true};
  const brief=({id,title,status,note})=>({id,title,status,criterion:(note||'').slice(0,380)});
  if(session(task)){
    const group=explicit?[task]:candidates.filter(session).slice(0,6);
    return {action:'read_session',tasks:group.map(brief)};
  }
  if(build(task)){
    const group=explicit?[task]:candidates.filter(build).slice(0,6);
    return {action:'read_build',tasks:group.map(brief)};
  }
  return {tasks:(explicit?[task]:candidates.slice(0,3)).map(brief)};
}

export function wantsRun(text){
  return /до (?:полного )?завершения|по порядку|все задачи|пока не (?:законч|выполн|сдела)|без останов/i.test(text);
}

export function sessionEvidence(task,content,reply,db){
  if(!reply.includes(task.id)||!content||!/^Прочитать (?:файл )?SESSION\.md\b/i.test(task.title))return '';
  const next=content.split(/^## Следующие шаги\s*$/m)[1]?.split(/^## /m)[0]?.trim();
  const current=content.split(/^## Текущая задача\s*$/m)[1]?.split(/^## /m)[0]?.trim();
  const first=next?.match(/^B\d+/m)?.[0];
  if(!next||!current||!first||!reply.includes(first)||/не удалось прочитать|ошибка чтения/i.test(reply)||!db.tasks.some(t=>t.id===first&&['doing','todo'].includes(t.status)))return '';
  // Only these four reviewed read criteria can be verified from the same snapshot.
  if(task.id==='B244' && /полем content/i.test(task.note))return 'files.fs_read SESSION.md · получено поле content, символов '+content.length;
  if(task.id==='B251' && /выбран первый/i.test(task.note))return 'Первый открытый шаг '+first+'.\n'+next;
  if(task.id==='B252' && /дословно/i.test(task.note))return next;
  if(task.id==='B262' && /Текущая задача/i.test(task.note))return 'Текущая задача\n'+current+'\nСледующие шаги\n'+next;
  return '';
}

export function backgroundRequest(text) {
  if (!/^(?:продолж|выполн|делай|сделай|запусти|работай)/iu.test(text.trim()) ||
      !/(?:в фоне|в фоновом режиме|при заблокированном экране)/iu.test(text) ||
      !/(?:б[эе]клог|задач|очеред)/iu.test(text)) return null;
  return [...new Set((text.match(/\bB\d+\b/gi) || []).map(id => id.toUpperCase()))];
}

function requiredDocument(task) {
  if (task.id === 'B433') return 'Stream DS';
  const description = [task.title, task.zone, task.note].join(' ');
  if (!/figma|фигм/iu.test(description)) return '';
  if (/stream design/iu.test(description)) return 'Stream Design';
  if (/stream\s*ds\b/iu.test(description)) return 'Stream DS';
  return 'Figma';
}

// Only defer work before dispatch. A lost receipt after dispatch always requires verification.
async function nextBackground(db, attempts, background) {
  const excluded = new Set(attempts);
  const requested = background.ids;
  if (requested.length) {
    for (const task of db.tasks) {
      if (!requested.includes(task.id)) excluded.add(task.id);
    }
    if (db.execution?.current && excluded.has(db.execution.current)) {
      return {blocked: db.execution.current};
    }
  }
  const unavailable = new Set();
  const waiting = [];
  while (background.active()) {
    const queue = continuation(db, excluded);
    if (queue.blocked) return queue;
    if (queue.empty) return waiting.length ? {waiting} : queue;
    const id = queue.tasks[0].id;
    if (attempts.has(id)) return queue;
    const task = db.tasks.find(t => t.id === id);
    const file = requiredDocument(task);
    if (!file || (!unavailable.has(file) && await background.connected(file))) {
      return {...queue, file, deferred: waiting};
    }
    unavailable.add(file);
    waiting.push({id, file});
    if (db.execution?.current) return {waiting};
    excluded.add(id);
  }
  return {empty:true};
}

export async function runQueue({snapshot,execute,active,continuous,onStage,onResult=()=>{},background}){
  let previousWait = '';
  const attempts=new Set(), reports=[], waiting=[], done=[], blocked=[];
  const initial=await snapshot();
  const scope=new Set(initial.tasks.map(t=>t.id));
  while(active()){
    const db=await snapshot();
    const scoped = {...db, tasks:db.tasks.filter(t => scope.has(t.id))};
    const q = background
      ? await nextBackground(scoped, attempts, {...background, active})
      : continuation(scoped, attempts);
    if (!active()) break;
    const deferred = q.waiting || q.deferred || [];
    if (deferred.length) {
      const label = deferred.map(({id,file}) => id + ' · ' + file).join(', ');
      if (label !== previousWait) {
        await onResult({ids:deferred.map(t => t.id), states:deferred.map(() => 'waiting_editor'),
          summary:'Ожидание подключения · ' + label});
        previousWait = label;
      }
      if (q.waiting) {
        await background.wait(label);
        continue;
      }
    } else previousWait = '';
    if (!active()) break;
    if(q.blocked||q.empty){
      reports.push(q.blocked?'Требуется проверка зависимостей '+q.blocked+'.':'Доступных задач в этом проходе больше нет.');
      break;
    }
    if(!active())break;
    if(q.tasks.some(t=>attempts.has(t.id))){reports.push('Ожидание подтверждения текущего шага плана.');break;}
    if(continuous&&!q.action)q.tasks=q.tasks.slice(0,1);
    const ids=q.tasks.map(t=>t.id);
    ids.forEach(id=>attempts.add(id));
    onStage(ids);
    if (background && q.file) q.document = q.file;
    delete q.deferred;
    delete q.file;
    try {
      const result=await execute(q,db);
      if(!active())break;
      reports.push(result);
      if(!continuous)break;
      const after=await snapshot();
      const states=ids.map(id=>after.tasks.find(t=>t.id===id)?.status);
      ids.forEach((id,i)=>(states[i]==='done'?done:states[i]==='blocked'?blocked:waiting).push(id));
      await onResult({ids,states,summary:result.slice(0,700)});
      if(db.execution?.current && states[0]!=='done'){
        reports.push('Пауза на обязательном шаге плана '+ids[0]+'.');
        break;
      }
    } catch(e){
      const reason=String(e.message||e).slice(0,180);
      if(continuous && !db.execution?.current && active() && /лимит шагов|Клиент не ответил за|Qwen завершился без ответа/.test(reason)){
        waiting.push(...ids);
        reports.push(ids.join(', ')+' · '+reason);
        await onResult({ids,states:ids.map(()=> 'unconfirmed'),summary:reason});
        continue;
      }
      if(!reports.length)throw e;
      reports.push('Остановка на '+ids.join(', ')+': '+String(e.message||e).slice(0,180));
      break;
    }
  }
  if(!active())return '';
  if(done.length)reports.push('Подтверждены: '+done.join(', ')+'.');
  if(blocked.length)reports.push('Заблокированы: '+blocked.join(', ')+'.');
  if(waiting.length)reports.push('Ждут проверки: '+waiting.join(', ')+'.');
  const text=reports.join('\n\n');
  return text.length>15000?'Предыдущие результаты в ходе работы.\n'+text.slice(-14900):text;
}
