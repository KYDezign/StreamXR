import {useEffect,useRef,useState} from 'react';
import {live} from './liveStatus.js';
import './RoyPulse.css';

const seconds=()=>Math.floor(Date.now()/1000);
const stamp=t=>new Date(t*1000).toLocaleTimeString('ru-RU');
const count=n=>Number.isSafeInteger(n) && n>=0;
const time=t=>count(t) && t>0;
const model=a=>[a.model,a.effort].filter(Boolean).join(' · ');
const elapsed=n=>[Math.floor(n/3600),Math.floor(n/60)%60,n%60].map(x=>String(Math.max(0,x)).padStart(2,'0')).join(':');

export function pulseState(data,now) {
  if (data===undefined) return {notice:'Сверяю данные…'};
  if (!time(data?.now) || !Array.isArray(data.active) || !count(data.lessons) ||
      !count(data.unavailable) || !['active','paused','blocked','done'].every(k=>count(data.goals?.[k])) ||
      !data.active.every(a=>time(a?.started) && a.started<=data.now && typeof a.model==='string' && a.model &&
        typeof a.effort==='string' && typeof a.provider==='string')) return {notice:'Нет связи со службой Роя'};
  if (data.now>now+2 || now-data.now>=15) return {notice:'Данные Роя устарели',stamp:data.now};
  return {data,stamp:data.now};
}

export function followPulse(call,publish,page=document) {
  let closed=false, busy=false, timer, watchdog;
  async function refresh() {
    if (busy || closed || page.hidden) return;
    clearTimeout(timer);
    busy=true;
    watchdog=setTimeout(()=>{if (!closed && !page.hidden) publish(null);},15000);
    let data=null;
    try { data=await call({action:'pulse'}); } catch { /* Не показываем содержимое системной ошибки. */ }
    clearTimeout(watchdog);
    busy=false;
    if (!closed && !page.hidden) {
      publish(data || null);
      timer=setTimeout(refresh,data ? 3000 : 8000);
    }
  }
  function resume() {
    clearTimeout(timer);
    publish(undefined);
    refresh();
  }
  page.addEventListener('visibilitychange',resume);
  refresh();
  return ()=>{ closed=true; clearTimeout(timer); clearTimeout(watchdog); page.removeEventListener('visibilitychange',resume); };
}

function Details({data,now,personal}) {
  const {active,last,latest,goals,delivery}=data;
  return <>
    <h3>Запросы службы Роя · {active.length}</h3>
    {!active.length && <p>Сейчас нет зарегистрированных запросов.</p>}
    {active.map((a,i)=><p key={i}><strong>{model(a)}</strong> · {a.provider} · с {stamp(a.started)} · {elapsed(now-a.started)}</p>)}
    {last && time(last.ended) && typeof last.ok==='boolean' && <p>Последний запрос · {model(last)} · {stamp(last.ended)} · {last.ok?'выполнен':'ошибка'}</p>}
    <h3>Доступные поручения</h3>
    <dl>{[['active','В работе'],['paused','Пауза'],['blocked','Нужна проверка'],['done','Завершено']].map(([key,title])=>
      <div key={key}><dt>{title}</dt><dd>{goals[key]}</dd></div>)}</dl>
    {latest && time(latest.stamp) && typeof latest.label==='string' && <p>Последнее событие · {stamp(latest.stamp)} · №{latest.id}
      {{start:' · Запуск',ok:' · Результат',error:' · Ошибка'}[latest.status]} · {latest.label}
      {latest.model && ' · '+model(latest)}</p>}
    <p>Подтверждённые уроки мастерской · <strong>{data.lessons}</strong></p>
    {data.unavailable>0 && <p className="rp-warn">Неполная сводка · недоступно {data.unavailable}</p>}
    {personal && data.reviews?.length>0 && <details><summary>Консультации с Ноликом</summary>
      {data.reviews.map(r=><p key={r.stamp}>{stamp(r.stamp)} · {r.verified?'Проверен локальный приём':r.mid?'Ответ №'+r.mid+' · требуется сверка':'Запрос зарегистрирован'}</p>)}
    </details>}
    {personal && Array.isArray(data.methods) && <details>
      <summary>Самообзор поиска · {data.methods.length} последних подтверждений</summary>
      {data.methods.length===0 && <p>Новых подтверждений пока нет.</p>}
      {data.methods.map(m=><p key={m.id}>№{m.id} · {m.kind} · v{m.rev} · {new Date(m.stamp*1000).toLocaleString('ru-RU')}<br/>
        Два независимых примера по общей теме · применений {m.uses}</p>)}
      <p>Управление в личном чате Telegram · /skills</p>
    </details>}
    {personal && delivery?.status==='sent' && time(delivery.sent_at) && count(delivery.message_id) &&
      <p>Telegram · отправлено {stamp(delivery.sent_at)} · сообщение №{delivery.message_id}</p>}
  </>;
}

export function PulsePanel({snapshot,now,local,personal,onJournal,chatRoute}) {
  const dialog=useRef(null);
  const {data,stamp:asOf,notice}=pulseState(snapshot,now);
  const first=data?.active[0];
  const work=data?.work;
  const tool=work?.state==='running' && time(work.started) && work.started<=now && work.until>now;
  const waiting=work?.state==='waiting';
  const action=tool ? work.label : waiting ? work.label : work?.state==='blocked' ? work.label : '';
  const other=chatRoute && first && first.model!==chatRoute.model;
  const shown=other ? 'Фоновый запрос службы · '+model(first) : first ? 'Обрабатываю · '+model(first) : action || (data?.goals.active ? 'Цель в очереди · нет запроса к модели' : 'Нет запросов');
  const start=first?.started || (tool && work.started);
  const step=local.active && local.steps.findLast(s=>s.state==='run');
  const phase=local.active ? step?.label || local.phase || 'В работе' : 'Нет активного шага';
  return <div className="roy-pulse">
    <button className="rp-summary" type="button" aria-haspopup="dialog" onClick={()=>dialog.current.showModal()}>
      <span className="rp-request" data-live={!!first || !!tool} data-wait={!!action && !tool && !first} title={notice || shown}>
        <b>Рой{!first && action ? ' №'+work.id : ''}</b>
        <span role="status">{notice || shown}</span>
        {!!start && <strong>{elapsed(now-start)}{first && data.active.length>1 && ' +'+(data.active.length-1)}</strong>}
      </span>
      <span>Активных целей <b>{data?.goals.active ?? '—'}</b></span>
      <span>Уроков <b>{data?.lessons ?? '—'}</b></span>
      <span className="rp-window">{chatRoute ? 'Чат · '+chatRoute.client+' · '+(chatRoute.model||'не выбрана') : local.active ? 'Окно · '+phase : work && time(work.stamp) ? 'Событие · '+stamp(work.stamp) : 'Окно · '+phase}</span>
      <span className="rp-asof" data-warning={!!notice || data?.unavailable>0}>
        {data?.unavailable>0 && 'Неполные данные · '}{asOf ? 'Сверено '+stamp(asOf) : 'Нет сводки'} <b>⌄</b>
      </span>
    </button>
    <dialog ref={dialog} aria-label="Сводка работы Роя и СТРИМа">
      <div className="rp-head"><strong>Сводка работы</strong>
        <button type="button" onClick={()=>dialog.current.close()}>Закрыть</button></div>
      {asOf && <p>Сверено {new Date(asOf*1000).toLocaleString('ru-RU')}</p>}
      {action && <p><strong>Цель №{work.id} · {action}</strong> · {stamp(work.stamp)}{work.detail && ' · '+work.detail}</p>}
      {data ? <Details data={data} now={now} personal={personal}/> : <p className="rp-warn">{notice}</p>}
      <h3>Это окно СТРИМа</h3>
      <p>{phase}{local.active && local.model && ' · '+local.model}
        {local.active && time(local.startedAt) && ' · '+elapsed(Math.max(0,now-Math.floor(local.startedAt/1000)))}</p>
      <button type="button" onClick={()=>{dialog.current.close();onJournal();}}>Открыть журнал работы</button>
    </dialog>
  </div>;
}

export default function RoyPulse(props) {
  const [snapshot,publish]=useState();
  const [now,setNow]=useState(seconds);
  const [local,setLocal]=useState(live.get);
  useEffect(()=>live.subscribe(setLocal),[]);
  useEffect(()=>followPulse(props.call,value=>{setNow(seconds());publish(value);}),[props.call]);
  useEffect(()=>{
    const timer=setInterval(()=>{if (!document.hidden) setNow(seconds());},1000);
    return ()=>clearInterval(timer);
  },[]);
  return <PulsePanel {...props} snapshot={snapshot} now={now} local={local}/>;
}
