import { useEffect, useState } from 'react';
import { live } from './liveStatus';
import './live.css';

// Прелоадер в чате: фаза с бегущим блеском, таймер, агенты и список шагов с галочками.
export default function LivePreloader({diagnostics}) {
  const [s, setS] = useState(live.get());
  const [, tick] = useState(0);
  useEffect(() => live.subscribe(setS), []);
  useEffect(() => { const t = setInterval(() => tick((n) => n + 1), 500); return () => clearInterval(t); }, []);
  const sec = s.active && s.startedAt ? Math.max(0, Math.round((Date.now() - s.startedAt) / 1000)) : 0;
  const steps = s.active ? s.steps : [];
  const errors = steps.filter(step => step.state === 'fail').length;
  return (
    <details className="sx-live chat-work">
      <summary className="sx-live-head">
        <span className="sx-orb" />
        <span className="sx-shimmer" role="status">{s.active && s.phase || 'Обрабатываю запрос'}…</span>
        {errors > 0 && <strong>Ошибок · {errors}</strong>}
        <span className="sx-live-time" role="timer">{sec} с</span>
      </summary>
      {diagnostics?.length>0 && <ol>{diagnostics}</ol>}
      {s.active && s.model && <span className="sx-chip">{s.model}</span>}
      {s.active && s.phases?.length > 0 && <ol>{s.phases.map((phase, index) => <li key={index}>{phase.label}</li>)}</ol>}
      {s.active && s.agents.length > 0 && (
        <div className="sx-live-agents">
          {s.agents.slice(0, 8).map((a) => <span key={a} className="sx-chip sx-chip-agent">{a}</span>)}
        </div>
      )}
      {steps.length > 0 && (
        <ul className="sx-steps">
          {steps.map((x) => (
            <li key={x.id} className={x.state}>
              <i className="sx-step-ico" />
              <span className="sx-step-label">{x.label}</span>
              {x.state !== 'run' && <em>{x.ms >= 1000 ? (x.ms / 1000).toFixed(1) + ' с' : x.ms + ' мс'}</em>}
            </li>
          ))}
        </ul>
      )}
    </details>
  );
}

// A single disclosure for historical turns, live agent work and MCP tickets.
export function WorkSummary({question, answer, notes=[], active=false, match}) {
  const t=question?.mcpChat;
  const [now,setNow]=useState(Date.now);
  const waiting=t?.status==='pending' && now<t.expires;
  useEffect(()=>{
    if(!waiting)return;
    const timer=setInterval(()=>setNow(Date.now()),500);
    return ()=>clearInterval(timer);
  },[waiting]);
  const end=t ? (t.ended || (t.status==='pending'?Math.min(now,t.expires):undefined)) : answer?.time;
  const status=!t ? (answer?'Ответ получен':'Сведения о запросе') :
    t.status==='answered'?'Ответ получен':t.status==='cancelled'?'Отменено':t.status==='failed'?'Ошибка':
    !waiting?'Время вышло':!t.auto?'Ожидает клиента':t.responded?'Доставка ответа':t.received?(t.stage||'Думаю…'):'Передача через MCP…';
  const details=notes.map(({index,message})=><li key={index} data-message-index={index}
    data-message-id={message.id} data-found={index===match}>{message.content}</li>);
  if(active)return <LivePreloader diagnostics={details}/>;
  return <div className="chat-progress">
    <details className="chat-work">
      <summary>
        {waiting && <span className="sx-orb"/>}
        <span role="status" className={waiting && t.auto?'sx-shimmer':undefined}>{status}</span>
        {end>=question?.time && <small>{((end-question.time)/1000).toFixed(1).replace('.',',')} с</small>}
      </summary>
      <ol>
        {t && <li>MCP · {t.client} · {t.model}</li>}
        {t?.received && <li>Вопрос получен клиентом</li>}
        {t?.progress?.map(step=><li key={step.ids.join(',')}>
          <details><summary>{step.ids.join(', ')} · {step.states.every(s=>s==='done')?'Подтверждено':step.states.every(s=>s==='blocked')?'Заблокировано':'На проверке'}</summary>
            <p style={{whiteSpace:'pre-wrap'}}>{step.summary}</p>
          </details>
        </li>)}
        {t?.responded && <li>Ответ передан в СТРИМ</li>}
        {details}
        {answer?.phases?.map((label,i)=><li key={'p'+i}>{label}</li>)}
        {answer?.meta && <li>{answer.meta}</li>}
      </ol>
    </details>
    {waiting && !t.auto && <small>Клиент должен сам получить вопрос через MCP.{t.client==='Qwen'?' Для автоматического ответа выберите Qwen Code.':''}</small>}
    {t?.error && <div role="alert">{t.error}</div>}
  </div>;
}
