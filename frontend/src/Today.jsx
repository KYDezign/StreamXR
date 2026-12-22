import { useMemo } from 'react';
import { dayActivity } from './dayActivity.js';

const hour = at => new Date(at).toLocaleTimeString('ru-RU', { hour:'2-digit', minute:'2-digit' });

export function Today({ rows, start, end, observedAt, showEvents }) {
  const day = useMemo(() => dayActivity(rows,start,end), [rows,start,end]);
  const peak = Math.max(1,...day.buckets.map(x=>x.count));
  const latest = rows.find(e=>e.kind==='practice_verified' || (e.kind==='verification' && e.status==='verified'));
  return <section className="ldash-box ldash-today">
    <header><div><h3>Работа за сегодня</h3><small>{new Date(start).toLocaleDateString('ru-RU',{day:'numeric',month:'long'})} · местное время</small></div>
      <button onClick={()=>showEvents(null)}>Журнал за день</button></header>
    {latest ? <div className="ldash-latest"><div><small>{latest.kind === 'practice_verified' ? 'Практика подтверждена' : 'Шаг подтверждён'} · {hour(latest.at)}</small><strong>{latest.label || (latest.kind==='practice_verified' ? 'Проверка практики' : 'Проверка шага')}</strong></div>
      <button onClick={()=>showEvents(null,latest.id)}>Открыть результат</button></div> :
      <p className="ldash-empty">{rows.length?'Подтверждений за сегодня пока нет.':'За сегодня в журнале ещё нет событий.'}</p>}
    <dl className="ldash-day-metrics">{[[day.tasks,'Поручения'],[day.actions,'Ответы инструментов'],[day.verified,'Подтверждённые шаги'],[day.practices,'Проверки практики']].map(([value,label])=>
      <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
    {day.actions > 0 && <figure className="ldash-hour-chart">
      <figcaption><strong>Ответы инструментов по часам</strong><small>Максимум за час · {peak}</small></figcaption>
      <div className="ldash-hours" role="group" aria-label="Ответы инструментов по часам">{day.buckets.filter(b=>b.at<=observedAt).map(b=>
        <button key={b.at} disabled={!b.count} aria-label={hour(b.at)+' · ответов '+b.count} title={hour(b.at)+' · ответов '+b.count}
          onClick={()=>showEvents(b.at)}><i style={{height:48*b.count/peak}}/><small>{new Date(b.at).getHours()%4===0?hour(b.at).slice(0,2):''}</small></button>)}</div>
    </figure>}

  </section>;
}
