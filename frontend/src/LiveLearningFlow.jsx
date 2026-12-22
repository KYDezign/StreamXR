import { Fragment } from 'react';

function activityTime(value) {
  const t=new Date(value);
  return value && !Number.isNaN(t.getTime()) ? t.toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit'}) : null;
}

export default function LiveLearningFlow({ flow, enabled }) {
  if (!flow?.model?.nodes || !Array.isArray(flow.lanes)) {
    return <div className="ld-flow" role="status">Ожидаю первый сигнал учебных процессов.</div>;
  }
  const labels = new Map(flow.model.nodes.map(n=>[n.id,n.label]));
  const roles = new Map(flow.model.lanes.map(r=>[r.id,r.title]));
  const stale=Date.now()-Date.parse(flow.observedAt)>1000*(flow.staleAfterSeconds || 90);
  const paused=enabled===false || flow.paused;
  const phases=new Set(flow.lanes.map(l=>l.phase));
  return <section className="ld-flow" aria-label="Ход обучения">
    <div className="ld-flow-title"><h5>Сейчас</h5><span>{paused?'Обучение на паузе':stale?'Нет свежего сигнала':'Сигнал в '+(activityTime(flow.observedAt) || '—')}</span></div>
    <div className="ld-lanes">{flow.lanes.map(lane=>{
      const phase=paused?'paused':stale?'unknown':lane.phase;
      return <div key={lane.id} className={'ld-lane ld-phase-'+phase}>
        <small>{roles.get(lane.id) || lane.id}</small><strong><i/>{labels.get(phase) || 'Нет данных'}</strong>
        <p>{paused?'Сохранено до продолжения':stale?'Последние сведения · '+lane.detail:lane.detail}</p>
      </div>;
    })}</div>
    <details className="ld-flow-model"><summary>Схема обучения · версия {flow.model.version}</summary>
      {flow.model.paths.map(path=><div key={path.id}><b>{path.label}</b><ol>{path.nodes.map((id,index)=>
        <Fragment key={id+index}>{index>0 && <li aria-hidden="true" className="ld-arrow">→</li>}
          <li className={!paused && !stale && phases.has(id)?'is-current':''}>{labels.get(id) || id}</li></Fragment>)}</ol></div>)}
    </details>
  </section>;
}
