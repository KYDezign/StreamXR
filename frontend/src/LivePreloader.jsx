import { useEffect, useState } from 'react';
import { live } from './liveStatus';
import './live.css';

// Прелоадер в чате: фаза с бегущим блеском, таймер, агенты и список шагов с галочками.
export default function LivePreloader() {
  const [s, setS] = useState(live.get());
  const [, tick] = useState(0);
  useEffect(() => live.subscribe(setS), []);
  useEffect(() => { const t = setInterval(() => tick((n) => n + 1), 500); return () => clearInterval(t); }, []);
  const sec = s.startedAt ? Math.max(0, Math.round((Date.now() - s.startedAt) / 1000)) : 0;
  const steps = s.steps;
  const errors = steps.filter(step => step.state === 'fail').length;
  return (
    <details className="sx-live chat-work">
      <summary className="sx-live-head">
        <span className="sx-orb" />
        <span className="sx-shimmer" role="status">{s.phase || 'Принимаю сообщение'}…</span>
        {errors > 0 && <strong>Ошибок · {errors}</strong>}
        <span className="sx-live-time" role="timer">{sec} с</span>
      </summary>
      {s.model && <span className="sx-chip">{s.model}</span>}
      {s.phases?.length > 0 && <ol>{s.phases.map((phase, index) => <li key={index}>{phase.label}</li>)}</ol>}
      {s.agents.length > 0 && (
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
