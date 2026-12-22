import { useEffect, useMemo, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import './TrustGraph.css';

const COLS = [
  { kind: 'layer', x: 16, cap: 'СЛОИ ЗАЩИТЫ' },
  { kind: 'actor', x: 246, cap: 'АКТОРЫ' },
  { kind: 'capability', x: 476, cap: 'РЕШЕНИЯ ШЛЮЗА' },
];
const W = 196; const H = 40; const GAP = 14;

function grantLabel(grant) {
  if (typeof grant === 'string') return grant;
  const end = grant?.expiresAtMs;
  const valid = Number.isSafeInteger(end) && end >= 0 && end <= 8640000000000000;
  return (grant?.capability || 'Неизвестное право') + (valid
    ? ' · до ' + new Date(end).toLocaleString('ru-RU') : ' · срок указан неверно');
}

export default function TrustGraph() {
  const [graph, setGraph] = useState(null);
  const [sel, setSel] = useState(null);
  const [error, setError] = useState('');

  const load = async () => {
    try { setGraph(await invoke('core_graph', { kind: 'trust' })); setError(''); }
    catch (e) { setError(String(e)); }
  };
  useEffect(() => { load(); const t = setInterval(load, 30000); return () => clearInterval(t); }, []);

  const layout = useMemo(() => {
    if (!graph) return null;
    const pos = {}; let height = 90;
    COLS.forEach((col) => {
      const list = (graph.nodes || []).filter((n) => n.kind === col.kind);
      list.forEach((n, i) => { pos[n.id] = { x: col.x, y: 36 + i * (H + GAP) }; });
      height = Math.max(height, 36 + list.length * (H + GAP) + 16);
    });
    return { pos, height };
  }, [graph]);

  if (error) return <section className="sx-tg"><div className="sx-tg-sub">{error}</div></section>;
  if (!graph || !layout) return <section className="sx-tg"><div className="sx-tg-empty">Собираю граф…</div></section>;

  const nodes = graph.nodes || [];
  const edges = graph.edges || [];
  const chosen = nodes.find((n) => n.id === sel);
  const denials = edges.filter((e) => e.kind === 'decision' && Number(e.denied) > 0).length;

  return (
    <section className="sx-tg">
      <header className="sx-tg-head">
        <div>
          <div className="sx-tg-title">Границы доверия</div>
          <div className="sx-tg-sub">Зелёный узел — подтверждённый замер. Красная связь — фактический отказ шлюза. Нажми узел, чтобы увидеть замер и права.</div>
        </div>
        <span className="sx-tg-spacer" />
        <span className="sx-tg-tag">{'аудит: ' + graph.auditSize}</span>
        <span className={'sx-tg-tag ' + (denials ? 'is-bad' : 'is-ok')}>{'отказов: ' + denials}</span>
      </header>
      <div className="sx-tg-body">
        <svg className="sx-tg-canvas" viewBox={'0 0 700 ' + layout.height} role="img">
          {COLS.map((c) => <text key={c.kind} className="sx-tg-colcap" x={c.x} y={20}>{c.cap}</text>)}
          {edges.map((e, i) => {
            const a = layout.pos[e.from]; const b = layout.pos[e.to];
            if (!a || !b) return null;
            const x1 = a.x + W; const y1 = a.y + H / 2; const x2 = b.x; const y2 = b.y + H / 2;
            const mid = (x1 + x2) / 2;
            const cls = e.kind === 'pipe' ? 'is-pipe' : (Number(e.denied) > 0 ? 'is-deny' : (Number(e.allowed) > 0 ? 'is-allow' : ''));
            return <path key={i} className={'sx-tg-edge ' + cls} d={'M' + x1 + ',' + y1 + ' C' + mid + ',' + y1 + ' ' + mid + ',' + y2 + ' ' + x2 + ',' + y2} />;
          })}
          {nodes.map((n) => {
            const p = layout.pos[n.id];
            if (!p) return null;
            const cls = (n.ok ? 'is-ok' : 'is-bad') + (sel === n.id ? ' is-sel' : '');
            return (
              <g key={n.id} className={'sx-tg-node ' + cls} onClick={() => setSel(n.id)}>
                <rect className="sx-tg-box" x={p.x} y={p.y} width={W} height={H} rx="9" />
                <circle className="sx-tg-led" cx={p.x + 14} cy={p.y + 15} r="4" />
                <text className="sx-tg-label" x={p.x + 26} y={p.y + 19}>{String(n.label).slice(0, 23)}</text>
                <text className="sx-tg-measure" x={p.x + 14} y={p.y + 33}>{String(n.measure).slice(0, 30)}</text>
              </g>
            );
          })}
        </svg>
        <aside className="sx-tg-side">
          {chosen ? (
            <div>
              <h4>{chosen.label}</h4>
              <dt>Замер</dt><dd>{chosen.measure}</dd>
              <dt>Состояние</dt><dd>{chosen.ok ? 'подтверждено' : 'требует внимания'}</dd>
              {chosen.grants ? (<div><dt>Права</dt><dd className="sx-tg-list">{chosen.grants.map((g, i) => <span key={i} className="sx-tg-chip">{grantLabel(g)}</span>)}</dd></div>) : null}
              {chosen.denied && chosen.denied.length ? (<div><dt>Запрещено</dt><dd className="sx-tg-list">{chosen.denied.map((g, i) => <span key={i} className="sx-tg-chip is-deny">{String(g)}</span>)}</dd></div>) : null}
            </div>
          ) : <div className="sx-tg-empty">Выбери узел: слева слои защиты, в середине акторы, справа фактические решения шлюза.</div>}
        </aside>
      </div>
    </section>
  );
}
