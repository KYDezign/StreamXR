import { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { profile, subscribeProgress, lessonView } from './projectActivity.js';
import { readout } from './royReadout.js';
import { angles, createPreviewReader, selectedView, selectVersion, versionId, versions, versionTitle, watchPreview } from './royPreview.js';
import RoyAvatar from './RoyAvatar';
import RoySemantic from './RoySemantic';
import { stageLabel } from './royResponsibilities.js';
import './RoyProgress.css';

const Progress = createContext(null);
const waiting = {goals:[], status:'loading'};
const notice = {loading:'Сверяю журнал Роя…', denied:'Рою закрыт доступ к проекту',
  offline:'Журнал Роя недоступен. Состояние неизвестно.'};

const clock = stamp => new Date(stamp * 1000).toLocaleTimeString('ru-RU');
const date = stamp => new Date(stamp * 1000).toLocaleString('ru-RU');

export function RoyProgressProvider({project,call,children}) {
  const key = project == null ? '' : String(project);
  const [snapshot, set] = useState(waiting);
  const [selected,select] = useState({});
  const pinBuild=(id,version,scroll=false)=>{
    select(prev=>({...prev,[key+':'+id]:version}));
    if (scroll) requestAnimationFrame(()=>{
      const card=document.querySelector('[data-roy-order="'+id+'"]');
      if(!card) return;
      const group=card.closest('details');
      if(group) group.open=true;
      card.querySelector('[data-open-preview]')?.click();
      requestAnimationFrame(()=>card.querySelector('.rpf-preview')?.scrollIntoView({block:'center'}));
    });
  };
  const selection=Object.fromEntries(snapshot.goals.map(g=>[g.id,selected[key+':'+g.id] || '']));
  const preview = useMemo(()=>createPreviewReader(call,key),[call,key]);
  const [tick,setTick] = useState(0);
  const active = snapshot.goals.some(g=>g.state==='active');
  useEffect(()=>{
    if (!active) return;
    function update() {
      if (!document.hidden) setTick(Math.floor(Date.now()/1000));
    }
    update();
    const timer=setInterval(update,1000);
    return ()=>clearInterval(timer);
  },[active]);
  useEffect(() => {
    set(waiting);
    if (key) return subscribeProgress(key,call,set);
  },[key,call]);
  const value = !key ? null : snapshot.project === key ?
    {...snapshot,call,preview,selection,pinBuild,clock:Math.max(snapshot.now,tick)} : waiting;
  return <Progress.Provider value={value}>{children}</Progress.Provider>;
}

export function useRoyAssignment() {
  const feed = useContext(Progress);
  return feed?.goals.find(g=>readout(g,feed.now,feed.clock).running) || null;
}

export function useRoyActivity() {
  const feed = useContext(Progress);
  if (!feed) return {};
  if (notice[feed.status]) return {label:notice[feed.status]};
  const g = feed.goals[0];
  if (!g || ['done','stopped'].includes(g.state)) return {};
  const status = readout(g,feed.now,feed.clock);
  const text = !status.stale && g.workLabel ? g.workLabel : status.running ? g.stageLabel || g.object || status.label : status.label;
  return {...status,goal:g,stale:!!status.stale,label:['Рой №'+g.id,text,status.timer].filter(Boolean).join(' · ')};
}

function Events({events,full}) {
  const [all,toggle] = useState(false);
  if (!events.length) return <p>В журнале пока нет событий.</p>;
  return <>
    <ol className="rpf-log" aria-label="Последние события, сначала новые">
      {(all || full ? events : events.slice(0,4)).map(e =>
        <li key={e.id} data-result={e.status}>
          <time title={date(e.stamp)} dateTime={new Date(e.stamp*1000).toISOString()}>{clock(e.stamp)}<small>№{e.id}</small></time>
          <div><b>{{ok:'✓ Шаг завершён',start:'Запуск',error:'Ошибка',return:'Возврат'}[e.status] || 'Событие'}</b>
            {' · '}{e.label || e.stage}{e.detail && <small>{e.detail}</small>}</div>
        </li>)}
    </ol>
    {!full && events.length>4 && <button type="button" className="rpf-toggle" onClick={()=>toggle(!all)}
      aria-expanded={all}>{all ? 'Свернуть журнал ↑' : 'Последние события ('+events.length+') ↓'}</button>}
  </>;
}

export function BuildPreview({items,title,goal,read,g}) {
  const feed=useContext(Progress);
  const [local,choose]=useState('');
  const pinned=feed?.selection?.[goal] ?? local;
  const pin=id=>feed ? feed.pinBuild(goal,id) : choose(id);
  const [choice,changeView] = useState('');
  const [frame,setFrame] = useState(null);
  const [enlarged,enlarge] = useState(false);
  const [retry,repeat] = useState(0);
  const box = useRef(null), zoom = useRef(null);
  const build = selectVersion(items,pinned);
  const view = selectedView(build,choice);
  const {version,revision} = build;
  const current = versionId(build);
  const primary=selectVersion(items);
  const historical=current!==versionId(primary);
  const record=g?.history?.find(row=>versionId(row)===current);
  const back=()=>pin('');
  const key = [goal,current,view,retry].join(':');
  const ready = frame?.key===key;
  const image = ready && frame.image;
  useEffect(()=>watchPreview(box.current,()=>read(goal,version,revision,view),
    image=>setFrame({key,image})),[read,goal,version,revision,view,key]);

  const status = build.rework ? 'На доработке' : build.reviewed ? 'Есть рецензия' : 'Без рецензии';
  const alt = [title,versionTitle(build),angles[view]].join(' · ');
  const controls = <div className="rpf-views">
    <select aria-label="Сборка и состояние объекта" value={current} title={versionTitle(build)}
      onChange={e=>pin(e.target.value===versionId(selectVersion(items)) ? '' : e.target.value)}>
      {items.map(b=><option key={versionId(b)} value={versionId(b)}>{versionTitle(b)}</option>)}
    </select>
    <div role="group" aria-label="Ракурс" className="rpf-angles" data-render={build.hasBeauty===true}>
      {Object.entries(angles).filter(([id])=>id!=='beauty'||build.hasBeauty===true).map(([id,label])=><button type="button" key={id}
        aria-pressed={id===view} onClick={()=>changeView(id)}>{label}</button>)}
    </div>
  </div>;
  const photo = image ? <img key={key} src={image} alt={alt} draggable={false}
    onError={()=>setFrame(f=>f?.key===key ? {key,image:null} : f)}/> : <div className="rpf-placeholder" role="status">
    {!ready ? 'Загружаю снимок…' : <>Снимок недоступен
      <button type="button" className="rpf-toggle" onClick={()=>repeat(n=>n+1)}>Повторить</button></>}
  </div>;
  return <figure className="rpf-preview" ref={box}>
    <figcaption className="rpf-line">
      <strong>{build.archived || historical?'Архив':'Сборка Blender'} · №{version}</strong>
      {historical && <button className="rpf-toggle" type="button" onClick={back}>К основной №{primary.version}</button>}
      {build.archived && !historical && <span>Предыдущая компоновка · нового снимка пока нет</span>}
      <span className="rpf-verdict" data-rework={build.rework}>{build.rework?'↺ ':''}{status}</span>
    </figcaption>
    {g && <ReviewActions key={current+':'+(g.decision?.receipt||'')} g={g} build={build}
      record={record} archived={historical} back={back}/>}
    {controls}
    {image ? <button type="button" className="rpf-picture" aria-label={'Увеличить · '+alt}
      aria-haspopup="dialog" onClick={()=>{enlarge(true);zoom.current.showModal();}}>
      {photo}
      <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8">
        <path d="M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6"/>
      </svg>
    </button> : photo}
    <dialog className="rpf-zoom" ref={zoom} aria-label={'Сборка Blender · '+title} onClose={()=>enlarge(false)}>
      <div className="rpf-line"><strong>{title}</strong>
        <button type="button" className="rpf-toggle" onClick={()=>zoom.current.close()}>Закрыть</button>
      </div>
      {enlarged && <>{controls}{photo}</>}
    </dialog>
  </figure>;
}

export function WorkshopLessons({items}) {
  if (!Array.isArray(items)) return null;
  const lessons = [...new Set(items.filter(t=>typeof t==='string' && t.trim()).map(t=>t.trim()))];
  if (!lessons.length) return <p className="rpf-meta">Подтверждённых уроков пока нет.</p>;
  const list = rows=><ul>{rows.map(text=><li key={text}>{text}</li>)}</ul>;
  return <section className="rpf-learned" aria-label="Подтверждённые уроки">
    <strong>Подтверждённые уроки · {lessons.length}</strong>
    {list(lessons.slice(0,2))}
    {lessons.length>2 && <details><summary>Ещё {lessons.length-2}</summary>{list(lessons.slice(2))}</details>}
  </section>;
}

export function StepStatus({g,status}) {
  const channel=profile({provider:g.provider});
  const role=stageLabel(g);
  const step = g.state==='active' ? g.stageLabel : '';
  return <>
    {step && <div className="rpf-stage">
      {!status.running && <span>{status.stale ? 'Последний шаг' : 'В очереди'} · </span>}{step}
    </div>}
    {status.reason && <div className="rpf-wait">{status.reason}</div>}
    {(channel || g.model || g.effort) && <div className="rpf-profile">
      {g.model && <span>Модель шага <strong>{g.model}</strong></span>}
      {g.effort && <span>Глубина <strong>{g.effort}</strong></span>}
      {channel && <span>{channel}</span>}
    </div>}
    {role && <div className="rpf-meta">{role}</div>}
  </>;
}

const describeError = e => typeof e==='string' && e.length<300 ? e : 'Не удалось подтвердить действие. Сверьте журнал.';
const sha = value => typeof value==='string' && /^[a-f0-9]{64}$/.test(value);

function FileFacts({row}) {
  if (!row) return null;
  return <div className="rpf-facts">
    <strong>{row.file} · №{row.version}</strong>
    {row.stamp>0 && <span> · {date(row.stamp)}</span>}
    <p>{row.verdict}{row.module && ' · '+row.module} · {row.observation}</p>
    <details><summary>SHA-256 · {row.hash.slice(0,12)}…</summary>
      <code>{row.hash}</code>
      <p>Папка · <code>{row.run}</code></p>
      {row.logRow>0 && <p>Журнал goal_log · запись {row.logRow}</p>}
      <p>Ревизия превью · <code>{row.revision}</code></p>
    </details>
  </div>;
}

function LessonRecord({item,goal}) {
  const {project,call}=useContext(Progress);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState('');
  async function toggle() {
    if (busy) return;
    setBusy(true);
    try {
      const result=await call({action:'workshop_lesson',project,goal,scope:item.scope,
        version:item.version,enabled:!item.enabled,confirm:true});
      if(!result?.ok || result.goal!==goal || result.enabled!==!item.enabled) throw Error();
      setMessage('Изменение сохранено. Жду сверки.');
    } catch (e) {setMessage(describeError(e));setBusy(false);}
  }
  return <div className="rpf-record">
    <strong>{item.enabled?'✓ Включён':'Ⅱ Отключён'}</strong>
    {item.stamp>0 && ' · '+date(item.stamp)}
    <p>{item.text}</p>
    <details><summary>Что проверено и что изменилось</summary>
      <p>Исправление подтверждено после повторного открытия сцены. Единица проверки — {item.unit}.</p>
      {[['До',item.before],['После',item.after],['Файл Blender',item.blend]].map(([label,v])=>
        <p key={label}>{label} · SHA-256<br/><code>{v}</code></p>)}
      {item.changes.map(c=><p key={c.version}>{date(c.stamp)} · {c.enabled?'Включён':'Отключён'}</p>)}
    </details>
    {item.writable && <button className="rpf-control" type="button" disabled={busy} onClick={toggle}>
      {item.enabled?'Отключить урок':'Включить урок'}</button>}
    {message && <p role="status">{message}</p>}
  </div>;
}

export function ReviewActions({g,build,record,archived,back}) {
  const feed=useContext(Progress);
  const [mode,setMode]=useState('');
  const [comment,write]=useState('');
  const [busy,lock]=useState(false);
  const [msg,report]=useState('');
  const d=g.decision;
  const choices=g.state==='paused' && sha(d?.receipt) && Array.isArray(d?.choices) ? d.choices : [];
  const modules=choices.filter(key=>/^m(0[1-9]|1[0-2])$/.test(key));
  const pending=(g.returnReasons||[]).join(' ').match(/\bm\d\d\b/)?.[0] || record?.module;
  const primary=modules.includes(pending)?pending:modules[0];
  const actions={research:'Найти новые ракурсы',replan:'Отклонить и переделать',redesign:'Пересобрать узлы',accept:'Принять'};
  const moduleName=id=>g.modulesInfo?.find(x=>x.id===id)?.name;
  const label=key=>actions[key] || 'Исправить '+key;
  const [show,inspect]=useState(false);
  const submit=async()=>{
    if (busy || !choices.includes(mode) || (mode!=='accept' && !comment.trim())) return;
    lock(true);
    report('Сверяю квитанцию и файлы…');
    try {
      const result=await feed.call({action:'workshop_review',project:feed.project,goal:g.id,subject:d.subject,
        receipt:d.receipt,decision:mode,comment:comment.trim(),confirm:true});
      if (!result?.ok || result.goal!==g.id || result.decision!==mode) throw Error();
      report('Решение записано. Жду обновления статуса.');
    } catch (e) {lock(false);report(describeError(e));}
  };
  if (!record && !choices.length && !g.returnedObject) return null;
  return <section className="rpf-actions" aria-label="Проверка сборки">
    {g.returnedObject && !archived && <p className="rpf-warning">↺ На доработке · {g.returnedObject}
      {g.returnReasons?.length ? ' — '+g.returnReasons.join(', ') : ''}</p>}
    <div className="rpf-buttons">
      {record && <button className="rpf-control" aria-expanded={show} type="button" onClick={()=>inspect(!show)}>
        {show?'Скрыть наблюдение':'Открыть наблюдение'}</button>}
      {!archived && [primary,'replan','research','redesign','accept'].filter(k=>choices.includes(k)).map(k=>
        <button type="button" key={k} className="rpf-control" data-primary={k===primary || k==='accept'} disabled={busy}
          aria-pressed={k===mode} onClick={()=>{setMode(k);report('');}}>{label(k)}</button>)}
    </div>
    {show && <FileFacts row={record}/>}
    {!archived && choices.length>0 && !choices.includes('accept') &&
      <p className="rpf-sub">Приёмка закрыта до устранения замечаний и сверки с исходными видами.</p>}
    {!archived && choices.includes(mode) && <div className="rpf-confirm">
      <strong>{label(mode)} · {g.object} · поручение №{g.id}</strong>
      {modules.includes(mode) && <select value={mode} disabled={busy} aria-label="Модуль для исправления"
        onChange={e=>setMode(e.target.value)}>{modules.map(k=><option key={k} value={k}>{k}{moduleName(k) && ' · '+moduleName(k)}</option>)}</select>}
      {mode==='accept' ? <p>Принять учебную версию объекта после повторной сверки. Точное совпадение не подтверждается.</p> :
        <><p>Замечание для выбранной модели. Только видимые детали, без ссылок и личных данных. Предыдущий рендер сохранится.</p>
        <textarea value={comment} disabled={busy} rows={2} maxLength={480} aria-label="Замечание по объекту"
          placeholder="Что именно изменить или проверить" onChange={e=>write(e.target.value.replace(/[\r\n]+/g,' '))}/></>}
      <div className="rpf-buttons">
        <button type="button" className="rpf-control" data-primary="true" disabled={busy || (mode!=='accept' && !comment.trim())}
          onClick={submit}>Подтвердить решение</button>
        <button type="button" className="rpf-control" disabled={busy} onClick={()=>{setMode('');report('');}}>Отмена</button>
      </div>
      {msg && <p role="status">{msg}</p>}
    </div>}
  </section>;
}

export function WorkDetails({g}) {
  const feed=useContext(Progress);
  const items=versions(g.previews);
  const current=selectVersion(items,feed?.selection?.[g.id]);
  const selected=current && versionId(current);
  const [more,setMore]=useState(false);
  const history=Array.isArray(g.history)?g.history:[];
  const lessons=Array.isArray(g.lessonHistory)?g.lessonHistory:[];
  return <section className="rpf-journal" aria-label="Детали поручения">
    {g.omitted && <p>Показана часть журнала. Сначала новые записи.</p>}
    {history.length>0 && <section>
      <h3>История сборок · {history.length}</h3>
      {(more?history:history.slice(0,4)).map(r=>{
        const id=versionId(r), available=items.some(b=>versionId(b)===id);
        return <div key={id} className="rpf-history" data-selected={id===selected}>
          <div className="rpf-line">
            <button type="button" className="rpf-toggle" disabled={!available} aria-pressed={id===selected}
              onClick={()=>feed.pinBuild(g.id,id===versionId(selectVersion(items))?'':id,true)}>
              {id===selected?'● Выбрана':'Показать'} №{r.version}</button>
            <span>{r.module || (r.phase===0?'Основная сцена':'Этап '+(r.phase+1))}</span>
            {r.stamp>0 && <time className="rpf-sync" title={date(r.stamp)}>{clock(r.stamp)}</time>}
          </div>
          <details><summary>{r.verdict} · {r.hash.slice(0,8)}</summary><FileFacts row={r}/></details>
        </div>;
      })}
      {history.length>4 && <button className="rpf-toggle" type="button" onClick={()=>setMore(!more)}>{more?'Свернуть':'Все версии ↓'}</button>}
    </section>}
    {!!g.failures?.length && <details><summary>Неудачные попытки · {g.failedAttempts}</summary>
      {g.failures.map((f,i)=><div className="rpf-record" key={i}><strong>{f.module}</strong> {f.observation}
        {f.hash && <details><summary>SHA-256 модуля</summary><code>{f.hash}</code></details>}</div>)}</details>}
    {!!g.modulesInfo?.length && <details><summary>Модули объекта · {g.modulesInfo.length}</summary>
      {g.modulesInfo.map(m=><p key={m.id}>{m.id}{m.name!==m.id && ' · '+m.name}</p>)}</details>}
    {!!g.catalogItems?.length && <details><summary>Объекты каталога · {g.catalogItems.length}</summary>
      {g.catalogItems.map((o,i)=><div key={i} className="rpf-record"><strong>{o.name}</strong> · {o.status}</div>)}</details>}
    {lessons.length ? <details><summary>Самообзор · подтверждено уроков {lessons.length}</summary>
      <p>Применение меняется со следующего запроса в этом поручении. История сохраняется.</p>
      {lessons.map(item=><LessonRecord key={item.scope+':'+item.version} item={item} goal={g.id}/>)}
    </details>: <WorkshopLessons items={g.workshopLessons}/>}
    <RoySemantic project={feed?.project} goal={g.id} call={feed?.call}/>
    <h3>Журнал этапов</h3>
    <Events events={g.events} full/>
  </section>;
}

function SideJournal() {
  const feed=useContext(Progress);
  const [id,choose]=useState(null);
  if (!feed || notice[feed.status]) return <p>{notice[feed?.status]}</p>;
  const g=feed.goals.find(x=>x.id===id) || feed.goals[0];
  if (!g) return null;
  return <div className="rpf">
    {feed.goals.length>1 && <select className="rpf-orders" value={g.id} aria-label="Журнал поручения"
      onChange={e=>choose(Number(e.target.value))}>
      {feed.goals.map(x=><option key={x.id} value={x.id}>№{x.id} · {x.object || x.title}</option>)}
    </select>}
    <WorkDetails key={feed.project+':'+g.id} g={g}/>
  </div>;
}

export function Counters({g}) {
  const fields=Array.isArray(g.workshopLessons) ?
    [['catalog','Объектов в каталоге'],['buildCount','Версий объекта'],['returned','На доработке, объектов'],
      ['review','К приёмке, объектов'],['accepted','Принято объектов']] :
    [['catalog','Объектов в каталоге'],['studies','Объектов собрано'],['returned','На доработке'],['review','К приёмке']];
  return <dl className="rpf-counts" aria-label="Объекты и сборки">
    {fields.map(([id,label])=><div key={id} title={g.definitions?.[id]}><dt>{label}</dt><dd>{g[id] ?? '—'}</dd></div>)}
  </dl>;
}

function Order({g,now,compact,full}) {
  const {preview,clock:current} = useContext(Progress);
  const status = readout(g,now,current);
  const [expanded,expand] = useState(false);
  const title = g.object || g.title || 'Поручение №'+g.id;
  const lesson = lessonView(g.lesson);
  const builds = versions(g.previews);
  const workshop=Array.isArray(g.workshopLessons);
  const moduleId=g.module?.match(/Модуль (m\d\d)/)?.[1];
  const unit=g.modulesInfo?.find(x=>x.id===moduleId);
  const titleOfUnit=unit && unit.id!==unit.name ? unit.name+' · '+moduleId : moduleId;
  const modules=workshop && g.modulesTotal ? [titleOfUnit,
    (g.module?.includes('Переработано')?'Переработано':'Проверка кода')+' '+g.modules+'/'+g.modulesTotal,
    g.failedAttempts?'Неудачных попыток в этом плане · '+g.failedAttempts:''].filter(Boolean).join(' · ') :
    [g.module,g.modulesTotal?'Модули '+g.modules+' / '+g.modulesTotal:''].filter(Boolean).join(' · ');
  return <article data-roy-order={g.id} className="rpf-card" data-run={!!status.running} data-stale={!!status.stale}>
    <div className="rpf-line">
      <RoyAvatar id="roy" size={compact ? 24 : 32}/><strong>Рой · №{g.id}</strong>
      <span className="rpf-state">{status.label}
        {status.timer && <b role="timer">{status.timer}</b>}</span>
      <span className="rpf-sync" title={date(now)}>Сверено {clock(now)}</span>
      {compact && <button className="rpf-toggle" type="button" data-open-preview={expanded?undefined:true} aria-expanded={expanded}
        onClick={()=>expand(!expanded)}>{expanded ? 'Скрыть ↑' : 'Открыть ↓'}</button>}
    </div>
    <div className="rpf-title">{title}</div>
    <StepStatus g={g} status={status}/>
    {modules && <div className="rpf-work">{modules}
      {g.modulesTotal>0 && <progress aria-label="Готовность кода модулей" max={g.modulesTotal} value={g.modules}/>}
    </div>}
    {lesson && <details className="rpf-lesson">
      <summary>{lesson.summary} · v{lesson.version}</summary>
      <dl className="rpf-counts">{lesson.metrics.map(([key,value])=>
        <div key={key}><dt>{key}</dt><dd>{value}</dd></div>)}</dl>
    </details>}
    {(!compact || expanded) && <>
      {g.catalog>0 && <Counters g={g}/>}
      {builds.length>0 ? <BuildPreview key={title} items={builds} title={title} goal={g.id} read={preview} g={g}/> :
        <ReviewActions key={g.decision?.receipt} g={g}/>}
      {full && <WorkDetails g={g}/>}
      {!full && !builds.length && g.events.length>0 && <p className="rpf-sub">Последнее событие · {clock(g.events[0].stamp)} · {g.events[0].label}</p>}
    </>}
  </article>;
}

export function RoyTaskFeed({compact=false,full=false}) {
  const feed = useContext(Progress);
  if (!feed || (feed.status==='online' && !feed.goals.length)) return null;
  if (notice[feed.status]) return <div className="rpf-notice" role="status">{notice[feed.status]}</div>;
  const [first,...rest] = feed.goals;
  return <section className={'rpf'+(compact?' rpf-strip':'')} aria-label="Ход работы Роя">
    <Order key={feed.project+':'+first.id} g={first} now={feed.now} compact={compact} full={full}/>
    {rest.length>0 && <details><summary>Другие поручения проекта · {rest.length}</summary>
      {rest.map(g=><Order key={feed.project+':'+g.id} g={g} now={feed.now} compact={true} full={full}/>)}</details>}
  </section>;
}

export function RoyWorkJournal({children,compact=false}) {
  const feed = useContext(Progress);
  const [tab,choose] = useState(null);
  if (!feed || feed.status==='denied' || (feed.status==='online' && !feed.goals.length)) return children;
  const journal = tab===null ? !['done','stopped'].includes(feed.goals[0]?.state) : tab;
  return <>
    <div className="rpf-tabs">
      <button type="button" aria-pressed={journal} onClick={()=>choose(true)}>Рой · проект</button>
      <button type="button" aria-pressed={!journal} onClick={()=>choose(false)}>Сеанс СТРИМа</button>
    </div>
    {journal ? <div className={'rpf-panel'+(compact?' rpf-side':'')}>{compact ? <SideJournal/> : <RoyTaskFeed full/>}</div> : children}
  </>;
}
