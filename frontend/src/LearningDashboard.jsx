import { Today } from './Today';
import { localDay, isToolReply } from './dayActivity.js';
import { useEffect, useId, useMemo, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { abilities, workflow } from './arsenalCatalog';
import { makeTrends, STREAM } from './learningTrends';
import './LearningDashboard.css';

const groups = { skills:'Навыки', agents:'Агенты', models:'Профили моделей', ontology:'Классы онтологии', references:'Справочники' };
const sources = { skills:'Реестр навыков', agents:'Реестр агентов', models:'Сохранённые профили моделей', ontology:'Исполняемая схема ядра', references:'Материалы библиотеки в kb, knowledge и docs' };
const kinds = { practice_verified:'Практика подтверждена', verification:'Проверка результата', editor_observation:'Ответ редактора', preflight_reject:'Отказ до запуска', model_trace:'Журнал модели', skill_update:'Изменение навыка', agent_update:'Изменение агента', request:'Поручение', work_phase:'Этап', work_call_start:'Начало вызова', work_call_finish:'Ответ инструмента', checkpoint:'Контрольная точка', exec:'Исполнение', skill_candidate:'Подбор навыка', plan:'План', provider_stop:'Ответ модели', review:'Проверка' };
const stamp = t => Number.isFinite(new Date(t).getTime()) && t ? new Date(t).toLocaleString('ru-RU',{day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'}) : '—';
const day = at => new Date(at).toLocaleDateString('ru-RU',{day:'2-digit',month:'2-digit',timeZone:'UTC'});
const safe = x => String(x ?? '').replace(/[^\p{L}\p{N} ._:/—–,-]/gu,' ').slice(0,120);
const delta = n => n > 0 ? '+'+n : String(n);

function usePolling(command, ms, enabled = true, start, end) {
  const [result,setResult]=useState({value:null,error:'',at:0});
  useEffect(()=>{
    if (!enabled) return;
    let stopped=false, pending=false, timer;
    async function read() {
      if (pending || stopped) return;
      pending=true;
      clearTimeout(timer);
      try {
        const value=await invoke(command, start == null ? {} : { start, end });
        if (!stopped) setResult({value,error:'',at:Date.now()});
      } catch(error) {
        if (!stopped) setResult(old=>({...old,error:String(error)}));
      } finally {
        pending=false;
        if (!stopped) timer=setTimeout(read,ms);
      }
    }
    read();
    window.addEventListener('focus',read);
    return ()=>{stopped=true;clearTimeout(timer);window.removeEventListener('focus',read);};
  },[command,ms,enabled,start,end]);
  return result;
}

function Series({points, inventory}) {
  const max=Math.max(1,...points.map(p=>p.value+(p.repeat||0)));
  const width=680, height=112, gap=width/Math.max(1,points.length);
  const pos=(p,i)=>[points.length===1?width/2:12+(p.at-points[0].at)*(width-24)/Math.max(1,points.at(-1).at-points[0].at),height-6-(height-17)*p.value/max];
  const title=inventory?'Состав по наблюдениям':'Подтверждённые результаты по дням';
  return <div className="ldash-plot"><svg preserveAspectRatio="none" viewBox={'0 0 '+width+' '+height} role="img" aria-label={title}>
    <title>{title}</title>
    {[0,.5,1].map(x=><line key={x} x1="0" x2={width} y1={height-6-x*(height-17)} y2={height-6-x*(height-17)} className="ldash-gridline"/>)}
    {inventory ? <><polyline fill="none" stroke="var(--ld-teal)" strokeWidth="3" points={points.map((p,i)=>pos(p,i).join(',')).join(' ')}/>{points.map((p,i)=>{const [cx,cy]=pos(p,i);return <circle key={p.at} cx={cx} cy={cy} r="3" fill="var(--ld-teal)"><title>{stamp(p.at)} · {p.value}</title></circle>})}</> :
      points.map((p,i)=>{const h=(height-17)*p.value/max, repeat=(height-17)*p.repeat/max;return <g key={p.at}><title>{day(p.at)} · впервые {p.value}, повторно {p.repeat}</title><rect x={i*gap+gap*.15} y={height-6-h} width={gap*.7} height={h} fill="var(--ld-teal)"/><rect x={i*gap+gap*.15} y={height-6-h-repeat} width={gap*.7} height={repeat} fill="var(--ld-blue)"/></g>})}
  </svg>{points.length>0 && <div className="ldash-axis"><span>{day(points[0].at)}</span><span>UTC</span><span>{day(points.at(-1).at)}</span></div>}</div>;
}

function Feed({feed, full=false, focusId=null}) {
  const actorName = id => id === 'app-agent' ? 'СТРИМ' : id;
  const [actor,setActor]=useState(''), [limit,setLimit]=useState(40);
  const options=[...new Set(feed.map(e=>e.actor).filter(Boolean))];
  const selected=feed.filter(e=>(!focusId || e.id===focusId) && (!full || !actor || actor===e.actor));
  const shown=selected.slice(0,full?limit:3);
  return <section className="ldash-box"><header><h3>{focusId?'Подтверждение шага':full?'Журнал событий':'Последние события'}</h3>{full&&!focusId&&<select aria-label="Исполнитель" value={actor} onChange={e=>{setActor(e.target.value);setLimit(40);}}><option value="">Все исполнители</option>{options.map(x=><option key={x} value={x}>{actorName(x)}</option>)}</select>}</header>
    {!shown.length && <p>Событий по этому выбору пока нет.</p>}
    {shown.map((e,i)=><details open={focusId?true:undefined} className="ldash-event" key={(e.id||e.at)+'-'+i}><summary><time>{stamp(e.at)}</time><span>{e.actor ? actorName(e.actor)+' · ' : ''}{e.label || kinds[e.kind] || e.kind}</span></summary>
      <p>{[kinds[e.kind]||e.kind,actorName(e.actor),e.status,e.task].filter(Boolean).join(' · ')}</p>
      {e.source&&<p>{e.source}</p>}{e.detail&&<p>{e.detail}</p>}</details>)}
    {full&&selected.length>limit&&<button onClick={()=>setLimit(limit+40)}>Показать ещё</button>}</section>;
}

function EntryDetail({data,group,row}){
  const [body,setBody]=useState('');
  useEffect(()=>{
    let active=true;
    const call=group==='skills'?invoke('sx_skill_get',{id:row.id}):group==='references'?invoke('learning_dashboard_reference',{path:row.id}):null;
    if(call){setBody('Загрузка…');call.then(text=>{if(active)setBody(text||'Текст пока отсутствует.')}).catch(e=>{if(active)setBody(String(e))});}
    return ()=>{active=false};
  },[group,row.id]);
  if(group==='skills'||group==='references')return <pre>{body}</pre>;
  if(group==='ontology')return <p>{row.props.join(' · ')}<br/>{data.ontology.relations.filter(r=>r.from===row.id||r.to===row.id).map(r=>r.from+' → '+r.to+' ('+r.predicate+')').join(' · ')}</p>;
  const roles=group==='agents'?abilities.filter(a=>a.role===row.id):[];
  const events=data.feed.filter(e=>e.actor===row.id);
  const evidence=data.records.filter(r=>r.agentId===row.id && r.outcome==='passed');
  return <><p>{row.id}{roles.length?' · Навыки роли: '+roles.map(a=>a.title).join(', '):''}</p>
    {group==='agents' && <p>Записи об успешной практике · {evidence.length}</p>}
    <p>{events.length?'Последние события исполнителя':'В текущей выборке нет событий с этим идентификатором.'}</p>
    {events.slice(0,5).map((e,i)=><p key={i}>{stamp(e.at)} · {e.label || kinds[e.kind] || e.kind} {e.status}</p>)}</>;
}

function Directory({data,group,onNavigate}) {
  const [query,setQuery]=useState(''),[limit,setLimit]=useState(8),[selected,setSelected]=useState(null);
  const raw=group==='ontology'?data.ontology.classes:data[group];
  const filtered=raw.map(x=>typeof x==='string'?{id:x,name:x}:x).filter(x=>([x.id,x.name,x.label,x.provider,x.zone].join(' ')).toLocaleLowerCase().includes(query.toLocaleLowerCase()));
  return <section className="ldash-box"><header><h3>{groups[group]}</h3>{onNavigate && group!=='ontology' && <button onClick={()=>onNavigate(group==='references'?'knowledge':group)}>Открыть раздел</button>}</header>
    <label className="ldash-search"><span>Поиск</span><input value={query} onChange={e=>{setQuery(e.target.value);setLimit(8)}} placeholder="Название или идентификатор"/></label>
    {filtered.slice(0,limit).map(x=>{const id=(x.provider||'')+'/'+x.id;return <div className="ldash-entry" key={id}>
      <button aria-expanded={selected===id} onClick={()=>setSelected(selected===id?null:id)}><span>{x.name||x.label||x.id}</span><small>{x.zone||x.provider||x.layer||''} {selected===id?'−':'+'}</small></button>
      {selected===id&&<EntryDetail data={data} group={group} row={x}/>}</div>})}
    {!filtered.length&&<p>Записей по этому запросу нет.</p>}{filtered.length>limit&&<button onClick={()=>setLimit(limit+20)}>Ещё {Math.min(20,filtered.length-limit)} из {filtered.length-limit}</button>}</section>;
}

function DiagramImage({source,format}) {
  const id=useId().replace(/[^a-z0-9]/ig,'');
  const [result,setResult]=useState({}),[zoom,setZoom]=useState(false);
  useEffect(()=>{
    let active=true;setResult({});setZoom(false);
    if(!source)return;
    if(!['mermaid','mmd'].includes(format)){setResult({error:'Для этой нотации доступен исходный текст.'});return;}
    if (/^\s*---|%%\{|\bclick\s|<\s*(?:img|script|iframe)|(?:https?|javascript|data):|@\{[^}]*img\s*:/im.test(source)){setResult({error:'Диаграмма содержит внешние ресурсы или интерактивные директивы. Доступен исходный текст.'});return;}
    (async()=>{
      const {default:mermaid}=await import('mermaid');
      if(!active)return;
      mermaid.initialize({startOnLoad:false,securityLevel:'strict',theme:'dark',flowchart:{htmlLabels:false,useMaxWidth:false},suppressErrorRendering:true});
      const {svg}=await mermaid.render('uml'+id+'x'+(++renderSequence),source);
      if(active)setResult({uri:'data:image/svg+xml;charset=utf-8,'+encodeURIComponent(svg)});
    })().catch(e=>{if(active)setResult({error:String(e).slice(0,180)})});
    return ()=>{active=false;};
  },[source,format,id]);
  if(!source)return <p>Для этой схемы пока нет данных.</p>;
  return <>{result.uri?<><button className="ldash-zoom" onClick={()=>setZoom(!zoom)}>{zoom?'Вписать схему':'Увеличить схему'}</button><div className={'ldash-canvas'+(zoom?' enlarged':'')}><img src={result.uri} alt="Диаграмма выбранного представления"/></div></>:<p role="status">{result.error||'Построение схемы…'}</p>}<details><summary>Исходный текст</summary><pre>{source}</pre></details></>;
}
let renderSequence=0;

function Atlas({data}) {
  const archive=usePolling('learning_dashboard_diagrams',30000);
  const [view,setView]=useState('classes'),[item,setItem]=useState('');
  const tasks=[...new Set(data.feed.map(e=>e.task).filter(Boolean))];
  const catalogs={classes:data.ontology.classes.map(c=>[c.id,c.label]),skills:abilities.map(a=>[a.id,a.title]),
    processes:data.methods.map(s=>[s.id,s.label]),sequence:tasks.map(t=>[t,t]),workflow:workflow.map(w=>[w.id,w.title]),training:(data.flow?.model?.paths||[]).map(p=>[p.id,p.label]),archive:Object.keys(archive.value||{}).map(k=>[k,k])};
  const options=catalogs[view], key=options.some(([id])=>id===item)?item:options[0]?.[0];
  let code='',format='mermaid',caption='';
  if(key&&view==='classes'){
    const relations=data.ontology.relations.filter(r=>r.from===key||r.to===key);
    const ids=new Set([key,...relations.flatMap(r=>[r.from,r.to])]);
    code=['classDiagram',...data.ontology.classes.filter(c=>ids.has(c.id)).map(c=>'class '+c.id+' {\n'+c.props.map(p=>'  '+safe(p)).join('\n')+'\n}'),...relations.map(r=>{const [left,right]=r.cardinality.split(':');return r.from+' "'+left+'" --> "'+right+'" '+r.to+' : '+safe(r.predicate)})].join('\n');
    caption='Классы, атрибуты и кратность связей · онтология ядра';
  }else if(key&&view==='skills'){
    const a=abilities.find(a=>a.id===key);
    const links=[['Роль',a.role],...a.deps.map(d=>['Требует',abilities.find(x=>x.id===d)?.title||d]),...a.tools.map(t=>['Использует',t])];
    code=['flowchart LR','N["'+safe(a.title)+'"]',...links.map(([label,n],i)=>'N -. "'+label+'" .-> V'+i+'["'+safe(n)+'"]')].join('\n');
    caption='Роль, зависимости и инструменты · Арсенал';
  }else if(key&&view==='processes'){
    const method=data.methods.find(s=>s.id===key);
    code=['stateDiagram-v2',...method.steps.map((s,i)=>'state "'+safe(s.connector+'.'+s.tool)+'" as S'+i),'[*] --> S0',...method.steps.slice(1).map((_,i)=>'S'+i+' --> S'+(i+1)),'S'+(method.steps.length-1)+' --> [*]'].join('\n');
    caption='Порядок шагов · объявленный метод ядра';
  }else if(key&&view==='sequence'){
    const events=data.feed.filter(e=>e.task===key && ['work_call_start','work_call_finish'].includes(e.kind)).slice(0,16).reverse();
    if(events.length) code=['sequenceDiagram','participant C as СТРИМ','participant T as Инструмент',...events.map(e=>(e.kind==='work_call_start'?'C->>T: ':'T-->>C: ')+safe(e.label||e.status||e.kind))].join('\n');
    caption='Последние вызовы выбранного поручения · журнал';
  }else if(key&&view==='workflow'){
    const stage=workflow.find(w=>w.id===key);
    const deps=stage.deps.map(id=>workflow.find(w=>w.id===id)?.title||id);
    const used=stage.uses.map(id=>abilities.find(a=>a.id===id)?.title||id);
    code=['flowchart LR','P["'+safe(stage.title)+'"]',...deps.map((d,i)=>'D'+i+'["'+safe(d)+'"] --> P'),...used.map((u,i)=>'P -. "навык" .-> S'+i+'["'+safe(u)+'"]'),'P --> R["'+safe(stage.output)+'"]'].join('\n');
    caption='Этапы, зависимости и результат · процессы Арсенала';
  }else if(key&&view==='training'){
    const path=data.flow.model.paths.find(p=>p.id===key);
    const labels=new Map(data.flow.model.nodes.map(n=>[n.id,n.label]));
    code=['flowchart LR',...path.nodes.map((id,i)=>'N'+i+'["'+safe(labels.get(id)||id)+'"]'),...path.nodes.slice(1).map((_,i)=>'N'+i+' --> N'+(i+1))].join('\n');
    caption='Маршрут учебного процесса · модель курса';
  }else if(key&&view==='archive'){
    const diagram=archive.value[key];code=diagram.source;format=diagram.format;caption='Диаграмма из библиотеки знаний';
  }
  return <section className="ldash-box"><header><h3>Атлас диаграмм</h3></header><div className="ldash-filters"><label>Представление<select value={view} onChange={e=>{setView(e.target.value);setItem('')}}>{Object.entries({classes:'UML · классы и связи',skills:'Зависимости навыков',processes:'UML · процесс навыка',sequence:'UML · последовательность вызовов',workflow:'Проектные процессы',training:'Процессы обучения',archive:'Диаграммы библиотеки'}).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label><label>Объект<select disabled={!options.length} value={key||''} onChange={e=>setItem(e.target.value)}>{options.map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label></div>
    {view==='archive'&&archive.error&&<p role="alert">{archive.error}</p>}<p>{caption}</p><DiagramImage source={code} format={format}/></section>;
}

export default function LearningDashboard({embedded=false,onNavigate}){
  const snapshot=usePolling('learning_dashboard_snapshot',4000);
  const git=usePolling('learning_dashboard_development',10000);
  const [tab,setTab]=useState('overview'),[days,setDays]=useState(30),[metric,setMetric]=useState('practice'),[openError,setOpenError]=useState('');
  const data=snapshot.value;
  const {start,end}=localDay(snapshot.at || Date.now());
  const daily=usePolling('learning_dashboard_day',4000,true,start,end);
  const rows=useMemo(()=>[...(daily.value || [])].filter(row=>row.at>=start && row.at<end).sort((a,b)=>b.at-a.at),[daily.value,start,end]);
  const [scope,setScope]=useState('today'),[hour,setHour]=useState(null),[focusId,setFocusId]=useState(null);
  const showEvents=(selectedHour,id=null)=>{setHour(selectedHour);setFocusId(id);setScope('today');setTab('events');};
  const journal=scope==='today' ? rows.filter(row=>hour==null || (isToolReply(row) && row.at>=hour && row.at<hour+3600000)) : data?.feed || [];

  const trends=useMemo(()=>data&&makeTrends({activity:data.activity,records:data.records||[],control:data.control,scope:STREAM,days,clock:data.at}),[data,days]);
  const history=data?.history.filter(r=>r.at>=data.at-days*86400000)||[];
  const inventory=metric!=='practice';
  const points=inventory?history.map(r=>({at:r.at,value:r.counts[metric]})):trends?.daily.map(d=>({at:Date.parse(d.date+'T12:00:00Z'),value:d.firstVerified,repeat:d.reconfirmed}))||[];
  const windowOpen=async()=>{try{await invoke('learning_dashboard_open');}catch(e){setOpenError(String(e));}};
  return <main className={'ldash'+(embedded?' embedded':'')} aria-label="Дашборд обучения ядра"><div className="ldash-heading"><div><h2>Обучение ядра</h2><small className={snapshot.error?'issue':''}><i/>{snapshot.error?'Нет связи с источником':snapshot.at?'Обновлено '+stamp(snapshot.at):'Подключение…'}</small></div>{embedded&&<button onClick={windowOpen}>Отдельное окно ↗</button>}</div>
    {(snapshot.error||openError)&&<p className="ldash-error" role="alert">{snapshot.error||openError}</p>}
    <nav aria-label="Представление дашборда">{[['overview','Сегодня'],['lessons','Чему научили'],['catalog','Состав и практика'],['atlas','UML и связи'],['events','Журнал']].map(([k,n])=><button key={k} aria-pressed={tab===k} onClick={()=>{setHour(null);setFocusId(null);setTab(k);}}>{n}</button>)}</nav>
    {tab==='lessons' && <CoreLessons/>}
    {tab==='overview' && (daily.error?<p role="alert" className="ldash-error">{daily.error}</p>:daily.value?<><Today rows={rows} start={start} end={end} observedAt={daily.at} showEvents={showEvents}/><Feed feed={rows}/></>:<p role="status">Загружается журнал за сегодня…</p>)}
    {data&&tab==='catalog'&&<><div className="ldash-counts">{Object.entries(groups).map(([k,n])=><button key={k} aria-pressed={metric===k} onClick={()=>setMetric(k)}><span>{n}</span><b>{data.counts[k]}</b></button>)}</div>
    <section className="ldash-box"><header><h3>{inventory?groups[metric]+' · динамика':'Результаты практики'}</h3><select aria-label="Период" value={days} onChange={e=>setDays(Number(e.target.value))}>{[7,30,90].map(n=><option key={n} value={n}>{n} дней</option>)}</select></header>
    {inventory?<><div className="ldash-metrics"><b>{data.counts[metric]}</b><span>{points.length>1?delta(points.at(-1).value-points[0].value)+' с первого замера периода':'Первый замер'}</span></div><p>{sources[metric]} · наблюдения при открытом дашборде</p></>:<><div className="ldash-metrics"><b>{trends.totals.firstVerified}</b><span className="ldash-first">впервые подтверждено</span><b>{trends.totals.reconfirmed}</b><span className="ldash-repeat">повторных проверок</span></div><p>{data.activity?.asOf?'Отчёт курса от '+stamp(data.activity.asOf):'Отчёт курса отсутствует'} · реестр практических проверок</p></>}
    <Series inventory={inventory} points={points}/>{inventory&&<button className="ldash-text" onClick={()=>setMetric('practice')}>Вернуться к результатам практики</button>}</section>
    {inventory?<Directory key={metric} data={data} group={metric} onNavigate={onNavigate}/>:<Feed feed={data.feed}/>}</>}
    {data&&tab==='atlas'&&<Atlas data={data}/>}
    {data&&tab==='events'&&<><div className="ldash-filters"><label>Период<select value={scope} onChange={e=>{setScope(e.target.value);setHour(null);setFocusId(null);}}><option value="today">Сегодня</option><option value="recent">Последние события всех источников</option></select></label>
    {(focusId||hour!=null)&&<button onClick={()=>showEvents(null)}>Все события за день</button>}{hour!=null&&<span>Ответы инструментов · {new Date(hour).toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit'})}–{new Date(hour+3600000).toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit'})}</span>}</div>
    {scope==='today' && (daily.error || !daily.value)?<p role="status">{daily.error||'Загружается журнал…'}</p>:<Feed key={scope+'-'+hour+'-'+focusId} feed={journal} full focusId={focusId}/>}<section className="ldash-box"><header><h3>Разработка СТРИМа</h3></header>{git.error?<p role="alert">{git.error}</p>:git.value?<><p>Последний коммит · {git.value.commit}</p><details><summary>Рабочие изменения · {git.value.files.length}</summary><pre>{git.value.files.join('\n')||'Рабочие каталоги чисты'}</pre></details></>:<p>Рабочий репозиторий не подключён.</p>}</section></>}
  </main>;
}

function CoreLessons(){
  const [rows,setRows]=useState(null),[error,setError]=useState('');
  useEffect(()=>{
    let revision=0;
    async function refresh(){
      const current=++revision;
      try {
        const items=(await invoke('sx_skills')).filter(s=>['stream-evidence','stream-queue','web-research'].includes(s.id)||s.source==='journal-candidate'||s.source==='mentor');
        const loaded=await Promise.all(items.map(async s=>({...s,body:await invoke('sx_skill_get',{id:s.id})})));
        if(current===revision){setRows(loaded);setError('');}
      } catch(e){if(current===revision)setError(String(e));}
    }
    refresh();window.addEventListener('sx-core-reload',refresh);
    return ()=>{revision++;window.removeEventListener('sx-core-reload',refresh);};
  },[]);
  return <section><h3>Чему научили СТРИМ</h3>
    {error?<p role="alert">{error}</p>:!rows?'Загрузка…':!rows.length?'Правил пока нет':rows.map(s=>
      <details key={s.id} style={{padding:'12px 0'}}>
        <summary>{s.name} · {s.enabled?'Включено':s.source==='journal-candidate'?'Ждёт проверки':'Отключено'}</summary>
        <p style={{whiteSpace:'pre-wrap',lineHeight:1.6}}>{String(s.body)}</p>
      </details>)}</section>;
}
