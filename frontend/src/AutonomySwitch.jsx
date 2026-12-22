import { useEffect, useState } from 'react';
import { MODES, getMode, setMode } from './autonomy';

/** Переключатель режима автономности в шапке. */
export function AutonomySwitch() {
  const [mode, set] = useState(getMode());
  useEffect(() => {
    const h = () => set(getMode());
    window.addEventListener('streamxr-autonomy', h);
    return () => window.removeEventListener('streamxr-autonomy', h);
  }, []);
  const cur = MODES.find((m) => m.id === mode) || MODES[0];
  return (
    <label className="autonomy-switch" title={cur.hint}>
      <span>Автономность</span>
      <select value={mode} onChange={(e) => setMode(e.target.value)}>
        {MODES.map((m) => <option key={m.id} value={m.id}>{m.label}</option>)}
      </select>
    </label>
  );
}
