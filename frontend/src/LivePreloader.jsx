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
  const steps = s.steps.slice(-8);
  return (
    <div className="sx-live">
      <div className="sx-live-head">
        <span className="sx-orb" />
        <span className="sx-shimmer" role="status">{s.phase || 'Принимаю сообщение'}…</span>
        {s.model && <span className="sx-chip">{s.model}</span>}
        <span className="sx-live-time" role="timer">{sec} с</span>
      </div>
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
    </div>
  );
}
