import { useEffect, useMemo, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import { live } from './liveStatus';
import RoyAvatar, { royPortrait } from './RoyAvatar';
import './live.css';
import {team, stageLabel, stageGroup} from './royResponsibilities.js';
import {useRoyAssignment} from './RoyProgress';
import './RoyTeamPanel.css';

const W = 1000;
const H = 720;
const CX = W / 2;
const CY = H / 2;

function layout(agents) {
  const zones = [];
  for (const a of agents) {
    const z = a.zone || 'прочее';
    let g = zones.find((x) => x.name === z);
    if (!g) { g = { name: z, items: [] }; zones.push(g); }
    g.items.push(a);
  }
  const Z = Math.max(zones.length, 1);
  const rx = 360;
  const ry = 250;
  const per = (2 * Math.PI * ((rx + ry) / 2)) / Z;
  const outer = Math.min(104, per * 0.42);
  zones.forEach((g, zi) => {
    const ang = -Math.PI / 2 + (zi / Z) * Math.PI * 2;
    g.x = CX + Math.cos(ang) * rx;
    g.y = CY + Math.sin(ang) * ry;
    g.hue = Math.round((200 + (zi * 360) / Z) % 360);
    const n = g.items.length;
    const twoRings = n > 8;
    g.items.forEach((a, i) => {
      const inner = twoRings && i % 2 === 0;
      const ring = twoRings ? (inner ? outer * 0.55 : outer) : outer * 0.7;
      const cnt = twoRings ? Math.ceil(n / 2) : n;
      const k = twoRings ? Math.floor(i / 2) : i;
      const a2 = ang + Math.PI + (k / Math.max(cnt, 1)) * Math.PI * 2 + (inner ? Math.PI / cnt : 0);
      a.x = g.x + Math.cos(a2) * ring;
      a.y = g.y + Math.sin(a2) * ring;
      a.hue = g.hue;
      a.delay = (i * 173 + zi * 311) % 2400;
    });
  });
  return zones;
}

function TeamOverview({agents, order, open}) {
  const current = order && stageGroup(order);
  const registry = new Map(agents.map(a => [a.id,a]));
  return <section className="roy-team" aria-label="Команда Роя">
    <header>
      <div>
        <h3><RoyAvatar id="roy" size={36}/>Команда Роя</h3>
        <p className="sx-note">На выбранной модели Рой подбирает профили под задачу. Права проверяет ядро.</p>
      </div>
      <button type="button" className="ghost" onClick={()=>open(null)}>Все профили на карте →</button>
    </header>
    {order && <div role="status" className="rt-live">
      <b>Цель №{order.id} · {stageLabel(order)}</b>
      {[order.stageLabel,order.object].filter(Boolean).join(' · ')}
    </div>}
    <div className="rt-grid">
      {team.groups.map((group,i)=>{
        const enabled = group.profiles.filter(p=>registry.get(p.id)?.enabled === true).length;
        const active = current?.id === group.id;
        return <article key={group.id} data-current={active}>
          <h3><span>0{i+1}</span>{group.title}{active && <small>Текущий этап</small>}</h3>
          <p>{group.mission}</p>
          <details>
            <summary>Профили · включено {enabled} из {group.profiles.length}</summary>
            {group.profiles.map(p=>{
              const a = registry.get(p.id);
              return <button key={p.id} type="button" className="ghost" disabled={!a}
                onClick={()=>open(p.id)}>{p.title}{!a ? ' · нет в реестре' : a.enabled===true ? '' : ' · выключен'}</button>;
            })}
          </details>
        </article>;
      })}
    </div>
  </section>;
}

export default function AgentGraph() {
  const order = useRoyAssignment();
  const [profilesOpen,showProfiles] = useState(false);
  const [agents, setAgents] = useState([]);
  const [err, setErr] = useState('');
  const [sel, setSel] = useState(null);
  const [q, setQ] = useState('');
  const [lv, setLv] = useState(live.get());
  const [vb, setVb] = useState({ x: 0, y: 0, w: W, h: H });
  const drag = useRef(null);

  useEffect(() => {
    invoke('sx_agents').then((l) => setAgents((l || []).map((a) => ({ ...a, id: String(a.id) })))).catch((e) => setErr(String(e)));
    return live.subscribe(setLv);
  }, []);

  const zones = useMemo(() => layout(agents.map((a) => ({ ...a }))), [agents]);
  const all = zones.flatMap((z) => z.items);
  const activeSet = new Set((lv.active ? lv.agents : []).map((s) => s.toLowerCase()));
  const isOn = (a) => activeSet.has(a.id.toLowerCase()) || activeSet.has(String(a.zone || '').toLowerCase());
  const zoneOn = (z) => z.items.some(isOn) || activeSet.has(z.name.toLowerCase());
  const match = (a) => !q || (a.id + (a.id === 'roy' ? ' Рой ' : ' ') + (a.name || '') + ' ' + (a.zone || '') + ' ' + (a.mission || a.desc || '')).toLowerCase().includes(q.toLowerCase());
  const roy = all.find((a) => a.id === 'roy');
  const cur = sel ? all.find((a) => a.id === sel) : null;

  function zoom(f) {
    setVb((v) => { const w = Math.min(W * 2, Math.max(W / 4, v.w * f)); const h = (w * H) / W; return { x: v.x + (v.w - w) / 2, y: v.y + (v.h - h) / 2, w, h }; });
  }
  function down(e) { drag.current = { x: e.clientX, y: e.clientY, vb }; e.currentTarget.setPointerCapture(e.pointerId); }
  function move(e) {
    const d = drag.current;
    if (!d) return;
    const k = d.vb.w / e.currentTarget.clientWidth;
    setVb({ ...d.vb, x: d.vb.x - (e.clientX - d.x) * k, y: d.vb.y - (e.clientY - d.y) * k });
  }

  if (err) return <div className="sx-note sx-bad">Агенты не прочитаны: {err}</div>;
  if (!profilesOpen) return <TeamOverview agents={agents} order={order} open={id=>{
    setQ(''); setSel(id); showProfiles(true);
  }}/>;
  return (
    <div className="ag-wrap">
      <div className="ag-bar">
        <button type="button" className="ghost" onClick={()=>showProfiles(false)}>← К команде</button>
        <input className="ag-search" data-stream-action="fill" placeholder="Найти агента или зону" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="ghost" onClick={() => zoom(0.8)}>+</button>
        <button className="ghost" onClick={() => zoom(1.25)}>−</button>
        <button className="ghost" onClick={() => setVb({ x: 0, y: 0, w: W, h: H })}>Сброс</button>
        <span className="sx-note">{agents.length} профилей · {zones.length} зон{lv.active ? ' · идёт задача' : ''}</span>
      </div>
      <div className="ag-stage">
        <svg viewBox={`${vb.x} ${vb.y} ${vb.w} ${vb.h}`} className="ag-svg" onPointerDown={down} onPointerMove={move} onPointerUp={() => { drag.current = null; }}>
          <defs>
            <radialGradient id="agCore"><stop offset="0%" stopColor="#22d3ee" /><stop offset="100%" stopColor="#3b82f6" /></radialGradient>
            <filter id="agGlow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="4" result="b" /><feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge></filter>
          </defs>
          {zones.map((z) => (
            <path key={'c' + z.name} className={'ag-edge' + (zoneOn(z) ? ' on' : '')} style={{ stroke: `hsl(${z.hue} 70% 60%)` }}
              d={`M${CX},${CY} Q${(CX + z.x) / 2 + (z.y - CY) * 0.12},${(CY + z.y) / 2 - (z.x - CX) * 0.12} ${z.x},${z.y}`} />
          ))}
          {zones.map((z) => z.items.map((a) => (
            <line key={'e' + a.id} className={'ag-edge thin' + (isOn(a) ? ' on' : '')} style={{ stroke: `hsl(${a.hue} 70% 60%)`, opacity: match(a) ? undefined : 0.08 }} x1={z.x} y1={z.y} x2={a.x} y2={a.y} />
          )))}
          <g className={'ag-core' + (lv.active ? ' busy' : '')} transform={`translate(${CX},${CY})`}>
            <circle className="ag-core-halo" r="46" />
            <circle r="34" fill="url(#agCore)" filter="url(#agGlow)" />
            <text className="ag-core-t" textAnchor="middle" y="4">СТРИМ</text>
          </g>
          {zones.map((z) => (
            <g key={'h' + z.name} transform={`translate(${z.x},${z.y})`} className={'ag-hub' + (zoneOn(z) ? ' on' : '')}>
              <circle r="15" style={{ fill: `hsl(${z.hue} 70% 18%)`, stroke: `hsl(${z.hue} 70% 60%)` }} />
              <text className="ag-hub-t" textAnchor="middle" y="-22">{z.name}</text>
            </g>
          ))}
          {all.map((a) => (
            <g key={a.id} transform={`translate(${a.x},${a.y})`} className={'ag-node' + (isOn(a) ? ' on' : '') + (sel === a.id ? ' sel' : '')}
              style={{ opacity: match(a) ? 1 : 0.15, '--h': a.hue }} onClick={(e) => { e.stopPropagation(); setSel(sel === a.id ? null : a.id); }}>
              <circle className="ag-ring" r={a.id === 'roy' ? 17 : 11} />
              {a.id === 'roy'
                ? <image href={royPortrait} x="-15" y="-15" width="30" height="30" />
                : <circle className="ag-dot" r="6.5" style={{ fill: `hsl(${a.hue} 75% 62%)`, animationDelay: a.delay + 'ms' }} />}
              {(isOn(a) || sel === a.id) && <text className="ag-label" textAnchor="middle" y={a.id === 'roy' ? -21 : -14}>{a.id}</text>}
              <title>{a.id}{a.zone ? ' · ' + a.zone : ''}</title>
            </g>
          ))}
        </svg>
        <aside className="ag-side">
          {lv.active && lv.agents.length > 0 && (
            <div className="ag-block">
              <b>Назначены в сеансе</b>
              <div className="sx-live-agents">{lv.agents.map((a) => <span key={a} className="sx-chip sx-chip-agent">{a}</span>)}</div>
              {lv.phase && <div className="sx-note">{lv.phase}</div>}
            </div>
          )}
          {roy && !cur && match(roy) && (
            <button type="button" className="ag-block ag-roy" onClick={() => setSel(roy.id)}>
              <RoyAvatar id={roy.id} size={64} />
              <span><b>Рой</b><span className="sx-note">Карточка агента</span></span>
            </button>
          )}
          {cur ? (
            <div className="ag-block">
              <b><RoyAvatar id={cur.id} size={64} />{cur.id === 'roy' ? 'Рой' : cur.id}</b>
              <div className="sx-note">Зона: {cur.zone || 'прочее'}</div>
              <p>{cur.mission || cur.desc || 'Описание не задано в реестре.'}</p>
            </div>
          ) : <div className="sx-note">Нажмите на узел, чтобы увидеть агента. Колесо не нужно: масштаб кнопками, карта двигается перетаскиванием.</div>}
          {lv.history.length > 0 && (
            <div className="ag-block">
              <b>Недавно участвовали</b>
              <div className="sx-live-agents">{lv.history.map((a) => <button key={a} className="sx-chip" onClick={() => setSel(a)}>{a}</button>)}</div>
            </div>
          )}
          <div className="sx-note">Подсветка показывает назначения в текущем сеансе. Результаты проверяйте в журнале проекта.</div>
        </aside>
      </div>
    </div>
  );
}
