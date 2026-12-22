import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { FIGMA_LEARNER, STREAM, makeTrends } from './learningTrends.js';
import './LearningDynamics.css';

const practiceSeries = [
  ['firstVerified','Новые навыки','cyan'], ['reconfirmed','Повторная практика','violet'],
  ['revisionRequested','Возвраты','amber'],
];
const theorySeries = [['correct','Верные ответы','cyan'], ['incorrect','Ошибки','amber']];
const dayLabel = new Intl.DateTimeFormat('ru-RU',{month:'short',day:'numeric', timeZone:'UTC'});
const formatDay = day => dayLabel.format(new Date(day+'T12:00:00Z'));
const bucketName = item => item.date === item.end ? formatDay(item.date) : formatDay(item.date)+' – '+formatDay(item.end);

function chartBuckets(daily, series, period) {
  const step = period === 90 ? 7 : 1;
  const out = [];
  for (let i=0;i<daily.length;i+=step) {
    const group = daily.slice(i,i+step);
    const item = {date:group[0].date,end:group[group.length-1].date};
    for (const [key] of series) item[key] = group.reduce((n,d) => n + (d[key] || 0),0);
    out.push(item);
  }
  return out;
}

function ActivityChart({ daily, series, days, title }) {
  const plot = useRef(null);
  const [width,setWidth] = useState(620);
  const [chosen,setChosen] = useState(null);
  const keyId = useId();
  const buckets = useMemo(() => chartBuckets(daily,series,days),[daily,series,days]);
  useEffect(() => {
    const el=plot.current;
    if (!el) return;
    const resize = new ResizeObserver(([entry]) => setWidth(Math.max(200,entry.contentRect.width)));
    resize.observe(el);
    return () => resize.disconnect();
  },[]);
  const latest = buckets.reduce((found,b,i) => series.some(([k])=>b[k]>0) ? i : found, buckets.length-1);
  const pick = Math.min(buckets.length-1,Math.max(0,chosen ?? latest));
  const selected = buckets[pick];
  const left=29,right=9,top=10,bottom=126;
  const gap=(width-left-right)/buckets.length;
  const barWidth=Math.min(26,gap*.66);
  const max=Math.max(1,...buckets.map(b=>series.reduce((sum,[k])=>sum+b[k],0)));
  const step=Math.max(1,Math.ceil(max/3));
  const ceiling=Math.ceil(max/step)*step;
  const axis = Array.from({length:ceiling/step+1},(_,i)=>i*step);
  const yScale=(bottom-top)/ceiling;
  const labelIndices=[...new Set([0,Math.floor((buckets.length-1)/2),buckets.length-1])];
  function pointer(e) {
    const x=e.clientX-e.currentTarget.getBoundingClientRect().left;
    setChosen(Math.min(buckets.length-1,Math.max(0,Math.floor((x-left)/gap))));
  }
  return <div className="ld-plot" ref={plot}>
    <div className="ld-plot-caption"><span>{title}</span><span>{days===90?'По 7 дней':'По дням'} · UTC</span></div>
    <svg width="100%" height="150" viewBox={'0 0 '+width+' 150'} role="slider" tabIndex="0"
      aria-label={title+' по датам'} aria-valuemin={1} aria-valuemax={buckets.length} aria-valuenow={pick+1}
      aria-valuetext={bucketName(selected)+' · '+series.map(([k,n])=>n+' '+selected[k]).join(', ')}
      aria-describedby={keyId} onPointerMove={pointer} onPointerDown={pointer}
      onKeyDown={e=>{
        if (!['ArrowLeft','ArrowRight','Home','End'].includes(e.key)) return;
        e.preventDefault();
        const next=e.key==='Home'?0:e.key==='End'?buckets.length-1:pick+(e.key==='ArrowRight'?1:-1);
        setChosen(Math.min(buckets.length-1,Math.max(0,next)));
      }}>
      {axis.map(n=><g key={n}><line x1={left} x2={width-right} y1={bottom-n*yScale} y2={bottom-n*yScale} className="ld-grid-line"/>
        <text x={left-7} y={bottom-n*yScale+4} textAnchor="end">{n}</text></g>)}
      <rect x={left+pick*gap} y={top} width={gap} height={bottom-top} className="ld-guide"/>
      {buckets.map((bucket,i)=>{
        let cursor=bottom;
        return <g key={bucket.date}>{series.map(([k,name,color])=>{
          const h=bucket[k]*yScale;
          cursor-=h;
          return h>0 && <rect key={k} className={'ld-fill-'+color} x={left+(i+.5)*gap-barWidth/2}
            width={barWidth} y={cursor} height={h}><title>{bucketName(bucket)} · {name} · {bucket[k]}</title></rect>;
        })}</g>;
      })}
      {labelIndices.map((i,index)=><text key={i} x={index===0?left:index===2?width-right:left+(i+.5)*gap}
        y="146" textAnchor={index===0?'start':index===2?'end':'middle'}>{formatDay(buckets[i].end)}</text>)}
    </svg>
    <div className="ld-readout" id={keyId}><strong>{bucketName(selected)}</strong>
      {series.map(([k,name,color])=><span key={k}><i className={'ld-dot ld-fill-'+color}/>{name} <b>{selected[k]}</b></span>)}
    </div>
  </div>;
}

function SkillList({ skills, onShow, openAbility, lessons }) {
  const confirmed=skills.filter(s=>(s.approved || s.firstVerified || s.reconfirmed));
  if (!confirmed.length) return <p className="ld-empty">За выбранный период в журнале нет принятых практических работ этого исполнителя.</p>;
  return <div className="ld-skill-list">{confirmed.slice().sort((a,b)=>(b.approved || 0)-(a.approved || 0) || a.title.localeCompare(b.title,'ru')).map(s=>{
    const proof=s.latestProof;
    const opensLesson=Boolean(proof?.attemptId && lessons.some(l=>l.id===proof.attemptId && l.verifiedNode));
    return <details key={s.source+':'+s.id}><summary><span>{s.title}</span><small>{s.approved ?? (s.firstVerified || 0)+(s.reconfirmed || 0)} прин.</small></summary>
      <div className="ld-skill-detail"><span>{s.source==='arsenal'?'Оценка Арсенала':'Практика в Figma'}</span>
        {(s.tools || []).map(t=><span className="ld-tool" key={t.id}>{t.title} · {t.count}</span>)}
        {proof?.verifiedAt && <p>Последняя проверка · {new Date(proof.verifiedAt).toLocaleDateString('ru-RU',{timeZone:'UTC'})}</p>}
        {proof?.observation && <p>{proof.observation}</p>}
        {opensLesson && <button type="button" onClick={()=>onShow(proof.attemptId)}>Открыть работу в Figma ↗</button>}
        {s.source==='arsenal' && <button type="button" onClick={()=>openAbility(s.id)}>К навыку в Арсенале ↗</button>}
      </div></details>;
  })}</div>;
}

export default function LearningDynamics({activity,records,control,agents,lessons,onShow,openAbility,partial=false}) {
  const [days,setDays]=useState(7);
  const [scope,setScope]=useState(STREAM);
  const [mode,setMode]=useState('practice');
  const trends=useMemo(()=>makeTrends({activity,records,control,scope,days}),[activity,records,control,scope,days]);
  const {totals}=trends;
  const roles=new Map();
  for(const a of agents) if(a?.id) roles.set(a.id,a.name || a.id);
  for(const a of activity?.windows?.[String(days)]?.actors || []) if(a?.id) roles.set(a.id,a.title || a.id);
  for(const item of control?.items || []) for(const round of item.attempts || []) {
    if(round.actor && !roles.has(round.actor)) roles.set(round.actor,round.actor);
  }
  for(const r of records) if(r.agentId && !roles.has(r.agentId)) roles.set(r.agentId,r.agentId);
  if(!roles.has(FIGMA_LEARNER)) roles.set(FIGMA_LEARNER,'Ученик Figma');
  const date=activity?.asOf;
  const last=date && new Date(date);
  return <section className="learning-dynamics" aria-label="Динамика обучения">
    <header className="ld-head"><div><h4>Динамика обучения</h4>
      <span className="ld-time">{last && !Number.isNaN(last.getTime()) ? 'Данные на '+last.toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit'}) : 'По журналам обучения'}</span></div>
      <div className="ld-controls"><label>Исполнитель<select value={scope} onChange={e=>setScope(e.target.value)}>
        <option value={STREAM}>СТРИМ целиком</option>
        {[...roles].sort((a,b)=>a[1].localeCompare(b[1],'ru')).map(([id,title])=><option key={id} value={id}>{title}</option>)}
      </select></label><div className="ld-period" role="group" aria-label="Период графика">
        {[7,30,90].map(n=><button key={n} type="button" aria-pressed={n===days} onClick={()=>setDays(n)}>{n} дн.</button>)}
      </div></div>
    </header>
    <div className="ld-metrics">
      <div><span>Новые навыки</span><strong>{totals.firstVerified}</strong></div>
      <div><span>Повторная практика</span><strong>{totals.reconfirmed}</strong></div>
      <div><span>На доработку</span><strong>{totals.revisionRequested}</strong></div>
      <div><span>Верные ответы в теории</span><strong>{totals.correct}<small> / {totals.correct+totals.incorrect}</small></strong></div>
    </div>
    <div className="ld-content"><div className="ld-history"><div className="ld-switch" role="group" aria-label="Вид испытаний">
      <button type="button" aria-pressed={mode==='practice'} onClick={()=>setMode('practice')}>Практика</button>
      <button type="button" aria-pressed={mode==='theory'} onClick={()=>setMode('theory')}>Теория</button>
    </div><ActivityChart key={scope+mode+days} days={days} daily={trends.daily} series={mode==='practice'?practiceSeries:theorySeries}
      title={mode==='practice'?'Результаты проверок':'Ответы на вопросы'}/></div>
    <aside className="ld-related"><h5>{mode==='practice'?'Подтверждённые навыки':'Проверенные темы'}</h5>
      {mode==='practice'?<><SkillList skills={trends.skills} onShow={onShow} openAbility={openAbility} lessons={lessons}/>
        {trends.unclassified>0 && <p className="ld-empty">Ещё принятых работ без отметки о новизне · {trends.unclassified}</p>}</>
        : trends.theorySubjects.length?<ul className="ld-topics">{trends.theorySubjects.map(t=><li key={t.id}>{t.title}<b>{t.correct} / {t.total}</b></li>)}</ul>
        : <p className="ld-empty">За этот период у исполнителя нет зарегистрированных ответов.</p>}
    </aside></div>
    {mode === 'practice' && trends.tools.length > 0 && <div className="ld-tool-index"><h5>Освоенные операции и инструменты</h5>
      <ul>{trends.tools.map((tool,i)=><li key={tool.id+i}><span>{tool.title}</span><b>{tool.count}</b>
        {tool.isNew && <small>впервые за период</small>}</li>)}</ul></div>}
    {partial && <p className="ld-empty" role="status">Часть учебных журналов временно недоступна.</p>}
  </section>;
}
