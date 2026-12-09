import { useEffect, useMemo, useRef, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import './OntologyModel.css';

const LAYERS = [
  { id: 'intent', label: 'Замысел', color: '#ffb020' },
  { id: 'action', label: 'Действие', color: '#22d3ee' },
  { id: 'agent', label: 'Исполнитель', color: '#a78bfa' },
  { id: 'knowledge', label: 'Знание', color: '#a3e635' },
];
const COLOR = {};
LAYERS.forEach(function (l) { COLOR[l.id] = l.color; });

const DEFAULTS = {
  layout: 'layers', zoom: 1, density: 1, curve: 0.55, weight: 1.6,
  glow: 0.6, labels: true, props: false, flow: true, tone: 'deep', query: '',
};

function layerOf(id) { return LAYERS.find(function (l) { return l.id === id; }) || LAYERS[0]; }

export default function OntologyModel() {
  const [model, setModel] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [sel, setSel] = useState(null);
  const [hover, setHover] = useState(null);
  const [off, setOff] = useState({});
  const [hidden, setHidden] = useState({});
  const [ctl, setCtl] = useState(DEFAULTS);
  const svgRef = useRef(null);
  const dragRef = useRef(null);

  const load = async function () {
    setBusy(true);
    try { setModel(await invoke('core_ontology')); setError(''); }
    catch (e) { setError(String(e)); }
    setBusy(false);
  };
  useEffect(function () { load(); }, []);

  const set = function (k, v) { setCtl(function (p) { const n = Object.assign({}, p); n[k] = v; return n; }); };

  const graph = (model && model.graph) || { nodes: [], edges: [] };
  const violations = (model && model.violations) || [];
  const axioms = (model && model.axioms) || [];
  const layersMeta = (model && model.layers) || [];

  const badSubjects = useMemo(function () {
    const s = {};
    violations.forEach(function (v) { s[String(v.subject || '')] = true; });
    return s;
  }, [violations]);

  const visible = useMemo(function () {
    const q = ctl.query.trim().toLowerCase();
    return graph.nodes.filter(function (n) {
      if (hidden[n.kind]) return false;
      if (!q) return true;
      return String(n.label).toLowerCase().indexOf(q) >= 0 || String(n.id).toLowerCase().indexOf(q) >= 0;
    });
  }, [graph, hidden, ctl.query]);

  const layout = useMemo(function () {
    const rowH = Math.round(56 * ctl.density);
    const colW = 208;
    const pos = {};
    let w = 900; let h = 520;
    if (ctl.layout === 'layers') {
      const cols = LAYERS.map(function (l) { return visible.filter(function (n) { return n.kind === l.id; }); });
      cols.forEach(function (list, ci) {
        list.forEach(function (n, ri) {
          pos[n.id] = { x: 26 + ci * colW, y: 34 + ri * rowH };
        });
      });
      w = 26 + LAYERS.length * colW;
      h = 34 + Math.max.apply(null, cols.map(function (c) { return c.length; }).concat([1])) * rowH + 24;
    } else if (ctl.layout === 'radial') {
      const cx = 430; const cy = 320;
      LAYERS.forEach(function (l, li) {
        const list = visible.filter(function (n) { return n.kind === l.id; });
        const r = 96 + li * 78 * ctl.density;
        list.forEach(function (n, i) {
          const a = (i / Math.max(list.length, 1)) * Math.PI * 2 - Math.PI / 2 + li * 0.3;
          pos[n.id] = { x: cx + Math.cos(a) * r - 72, y: cy + Math.sin(a) * r - 22 };
        });
      });
      w = 880; h = 660;
    } else {
      const per = 5;
      visible.forEach(function (n, i) {
        pos[n.id] = { x: 26 + (i % per) * colW, y: 34 + Math.floor(i / per) * rowH };
      });
      w = 26 + per * colW;
      h = 34 + (Math.ceil(visible.length / per) || 1) * rowH + 24;
    }
    Object.keys(off).forEach(function (id) {
      if (pos[id]) { pos[id] = { x: pos[id].x + off[id].dx, y: pos[id].y + off[id].dy }; }
    });
    return { pos: pos, w: w, h: h, rowH: rowH };
  }, [visible, ctl.layout, ctl.density, off]);

  const edges = useMemo(function () {
    return graph.edges.filter(function (e) { return layout.pos[e.from] && layout.pos[e.to]; });
  }, [graph, layout]);

  const nodeW = 168; const nodeH = Math.max(38, Math.round(44 * ctl.density));

  const neighbours = useMemo(function () {
    const key = hover || sel;
    if (!key) return null;
    const s = {}; s[key] = true;
    graph.edges.forEach(function (e) {
      if (e.from === key) s[e.to] = true;
      if (e.to === key) s[e.from] = true;
    });
    return s;
  }, [hover, sel, graph]);

  const onDown = function (e, id) {
    e.currentTarget.setPointerCapture(e.pointerId);
    const p = layout.pos[id];
    dragRef.current = { id: id, px: e.clientX, py: e.clientY, base: off[id] || { dx: 0, dy: 0 }, start: p };
    setSel(id);
  };
  const onMove = function (e) {
    const d = dragRef.current;
    if (!d) return;
    const rect = svgRef.current.getBoundingClientRect();
    const scale = (layout.w / ctl.zoom) / rect.width;
    const dx = (e.clientX - d.px) * scale;
    const dy = (e.clientY - d.py) * scale;
    setOff(function (p) { const n = Object.assign({}, p); n[d.id] = { dx: d.base.dx + dx, dy: d.base.dy + dy }; return n; });
  };
  const onUp = function () { dragRef.current = null; };

  const download = function (name, text, type) {
    const blob = new Blob([text], { type: type });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = name; a.click();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
  };
  const exportSvg = function () {
    if (!svgRef.current) return;
    const clone = svgRef.current.cloneNode(true);
    clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');
    const style = document.createElementNS('http://www.w3.org/2000/svg', 'style');
    style.textContent = '.sx-om-edge{fill:none}.sx-om-nlabel{font:650 11.5px system-ui;fill:#e8f0fa}'
      + '.sx-om-nid{font:8.5px monospace;fill:#5d7794}.sx-om-elabel{font:8.5px system-ui;fill:#5d7794}'
      + '.sx-om-nprop{font:8px monospace;fill:#8ba3c2}.sx-om-grp{font:700 9px system-ui;fill:#5d7794}';
    clone.insertBefore(style, clone.firstChild);
    download('streamxr-ontology.svg', clone.outerHTML, 'image/svg+xml');
  };
  const exportJson = function () {
    download('streamxr-ontology.json', JSON.stringify({ model: model, positions: layout.pos, controls: ctl }, null, 2), 'application/json');
  };
  const randomize = function () {
    const n = {};
    graph.nodes.forEach(function (x) { n[x.id] = { dx: (Math.random() - 0.5) * 70, dy: (Math.random() - 0.5) * 54 }; });
    setOff(n);
    set('curve', Math.round((0.25 + Math.random() * 0.7) * 100) / 100);
    set('density', Math.round((0.85 + Math.random() * 0.5) * 100) / 100);
  };
  const reset = function () { setCtl(DEFAULTS); setOff({}); setHidden({}); setSel(null); };

  const chosen = graph.nodes.find(function (n) { return n.id === sel; });
  const outRel = graph.edges.filter(function (e) { return e.from === sel; });
  const inRel = graph.edges.filter(function (e) { return e.to === sel; });
  const principle = (layersMeta.find(function (l) { return l.id === (chosen && chosen.kind); }) || {}).principle || '';
  const labelOf = function (id) { const n = graph.nodes.find(function (x) { return x.id === id; }); return n ? n.label : id; };

  return (
    <section className="sx-om" data-tone={ctl.tone}>
      <header className="sx-om-top">
        <div className="sx-om-mark">Ω</div>
        <div>
          <div className="sx-om-h">Онтологическая модель СТРИМа</div>
          <div className="sx-om-sub">
            Основание продукта: классы, связи и аксиомы. Узлы и рёбра приходят из ядра,
            соответствие проверяется на живом состоянии. Тащи узел — модель перестраивается.
          </div>
        </div>
        <span className="sx-om-grow" />
        <div className="sx-om-stat">
          <span className="sx-om-pill"><b>{graph.nodes.length}</b> классов</span>
          <span className="sx-om-pill"><b>{graph.edges.length}</b> связей</span>
          <span className="sx-om-pill"><b>{axioms.length}</b> аксиом</span>
          <span className={'sx-om-pill ' + (violations.length ? 'bad' : 'ok')}>
            {violations.length ? 'нарушений: ' + violations.length : 'соответствует'}
          </span>
        </div>
      </header>

      {error ? <div className="sx-om-err">{error}</div> : null}

      <div className="sx-om-body">
        <aside className="sx-om-rail">
          <div>
            <div className="sx-om-grp">Раскладка</div>
            <select value={ctl.layout} onChange={function (e) { set('layout', e.target.value); setOff({}); }}>
              <option value="layers">Слои</option>
              <option value="radial">Радиальная</option>
              <option value="grid">Сетка</option>
            </select>
          </div>
          <div className="sx-om-field">
            <label>Масштаб <span>{ctl.zoom.toFixed(2)}×</span></label>
            <input type="range" min="0.55" max="2.2" step="0.05" value={ctl.zoom} onChange={function (e) { set('zoom', Number(e.target.value)); }} />
          </div>
          <div className="sx-om-field">
            <label>Плотность <span>{ctl.density.toFixed(2)}</span></label>
            <input type="range" min="0.7" max="1.8" step="0.05" value={ctl.density} onChange={function (e) { set('density', Number(e.target.value)); }} />
          </div>
          <div className="sx-om-field">
            <label>Кривизна связей <span>{ctl.curve.toFixed(2)}</span></label>
            <input type="range" min="0" max="1" step="0.05" value={ctl.curve} onChange={function (e) { set('curve', Number(e.target.value)); }} />
          </div>
          <div className="sx-om-field">
            <label>Толщина <span>{ctl.weight.toFixed(1)}</span></label>
            <input type="range" min="0.6" max="4" step="0.2" value={ctl.weight} onChange={function (e) { set('weight', Number(e.target.value)); }} />
          </div>
          <div className="sx-om-field">
            <label>Свечение <span>{ctl.glow.toFixed(2)}</span></label>
            <input type="range" min="0" max="1" step="0.05" value={ctl.glow} onChange={function (e) { set('glow', Number(e.target.value)); }} />
          </div>
          <div>
            <div className="sx-om-grp">Отображение</div>
            <div className={'sx-om-sw' + (ctl.labels ? ' on' : '')} onClick={function () { set('labels', !ctl.labels); }}>
              Подписи связей <i />
            </div>
            <div className={'sx-om-sw' + (ctl.props ? ' on' : '')} onClick={function () { set('props', !ctl.props); }} style={{ marginTop: 6 }}>
              Свойства в узлах <i />
            </div>
            <div className={'sx-om-sw' + (ctl.flow ? ' on' : '')} onClick={function () { set('flow', !ctl.flow); }} style={{ marginTop: 6 }}>
              Ток по связям <i />
            </div>
          </div>
          <div>
            <div className="sx-om-grp">Слои</div>
            <div className="sx-om-layers">
              {LAYERS.map(function (l) {
                const count = graph.nodes.filter(function (n) { return n.kind === l.id; }).length;
                return (
                  <div key={l.id} className={'sx-om-lay' + (hidden[l.id] ? ' off' : '')}
                    onClick={function () { setHidden(function (p) { const n = Object.assign({}, p); n[l.id] = !n[l.id]; return n; }); }}>
                    <em style={{ background: l.color }} />{l.label}<b>{count}</b>
                  </div>
                );
              })}
            </div>
          </div>
          <div className="sx-om-field">
            <label>Поиск класса</label>
            <input type="text" value={ctl.query} placeholder="Поручение, Tool, Знание…"
              onChange={function (e) { set('query', e.target.value); }} />
          </div>
          <div className="sx-om-field">
            <label>Тон</label>
            <select value={ctl.tone} onChange={function (e) { set('tone', e.target.value); }}>
              <option value="deep">Глубокий</option>
              <option value="contrast">Контрастный</option>
            </select>
          </div>
          <div className="sx-om-btns">
            <div className="sx-om-btn" onClick={reset}>Сброс</div>
            <div className="sx-om-btn" onClick={randomize}>Случайно</div>
            <div className="sx-om-btn" onClick={exportSvg}>SVG</div>
            <div className="sx-om-btn" onClick={exportJson}>JSON</div>
            <div className="sx-om-btn primary wide" onClick={load}>{busy ? 'Читаю ядро…' : 'Обновить из ядра'}</div>
          </div>
        </aside>

        <div className="sx-om-stage">
          <svg ref={svgRef} className="sx-om-svg"
            viewBox={'0 0 ' + (layout.w / ctl.zoom) + ' ' + (layout.h / ctl.zoom)}
            onPointerMove={onMove} onPointerUp={onUp} onPointerLeave={onUp}>
            <defs>
              <filter id="omGlow" x="-60%" y="-60%" width="220%" height="220%">
                <feGaussianBlur stdDeviation={2.4 * ctl.glow} result="b" />
                <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
              </filter>
            </defs>
            {ctl.layout === 'layers' ? LAYERS.map(function (l, i) {
              return <text key={l.id} className="sx-om-grp" x={26 + i * 208} y={20} fill={l.color}>{l.label}</text>;
            }) : null}
            {edges.map(function (e, i) {
              const a = layout.pos[e.from]; const b = layout.pos[e.to];
              const x1 = a.x + nodeW; const y1 = a.y + nodeH / 2;
              const x2 = b.x; const y2 = b.y + nodeH / 2;
              const bend = (x2 - x1) * ctl.curve;
              const d = 'M' + x1 + ',' + y1 + ' C' + (x1 + bend) + ',' + y1 + ' ' + (x2 - bend) + ',' + y2 + ' ' + x2 + ',' + y2;
              const src = graph.nodes.find(function (n) { return n.id === e.from; });
              const col = COLOR[(src && src.kind) || 'action'];
              const dim = neighbours && !(neighbours[e.from] && neighbours[e.to]);
              return (
                <g key={i} className={dim ? 'sx-om-dim' : ''}>
                  <path className={'sx-om-edge' + (ctl.flow ? ' flow' : '')} d={d}
                    stroke={col} strokeWidth={ctl.weight} opacity={0.5} filter={ctl.glow > 0.2 ? 'url(#omGlow)' : null} />
                  {ctl.labels && ctl.zoom > 0.75 ? (
                    <text className="sx-om-elabel" x={(x1 + x2) / 2} y={(y1 + y2) / 2 - 4} textAnchor="middle">{e.label}</text>
                  ) : null}
                </g>
              );
            })}
            {visible.map(function (n, i) {
              const p = layout.pos[n.id];
              if (!p) return null;
              const col = COLOR[n.kind] || '#22d3ee';
              const bad = !!badSubjects[n.id] || !!badSubjects[n.label];
              const dim = neighbours && !neighbours[n.id];
              return (
                <g key={n.id}
                  className={'sx-om-node sx-om-enter' + (sel === n.id ? ' sel' : '') + (dim ? ' sx-om-dim' : '')}
                  style={{ animationDelay: (i * 14) + 'ms' }}
                  onPointerDown={function (e) { onDown(e, n.id); }}
                  onPointerEnter={function () { setHover(n.id); }}
                  onPointerLeave={function () { setHover(null); }}>
                  <rect className="sx-om-box" x={p.x} y={p.y} width={nodeW} height={nodeH}
                    fill="#101c2c" stroke={bad ? '#ff5470' : col}
                    filter={ctl.glow > 0.2 ? 'url(#omGlow)' : null} />
                  <rect x={p.x} y={p.y} width={3.5} height={nodeH} fill={bad ? '#ff5470' : col} rx="2" />
                  <circle className={bad ? 'sx-om-led' : ''} cx={p.x + nodeW - 12} cy={p.y + 12} r="3.4"
                    fill={bad ? '#ff5470' : '#34d399'} />
                  <text className="sx-om-nlabel" x={p.x + 13} y={p.y + 18}>{String(n.label).slice(0, 20)}</text>
                  <text className="sx-om-nid" x={p.x + 13} y={p.y + 30}>{n.id}</text>
                  {ctl.props && nodeH > 46 ? (
                    <text className="sx-om-nprop" x={p.x + 13} y={p.y + 41}>{(n.props || []).slice(0, 3).join(' · ')}</text>
                  ) : null}
                </g>
              );
            })}
          </svg>
        </div>

        <aside className="sx-om-inspect">
          {chosen ? (
            <div>
              <div className="sx-om-ih">{chosen.label}</div>
              <span className="sx-om-itag" style={{ background: 'rgba(34,211,238,.12)', color: COLOR[chosen.kind] }}>
                {layerOf(chosen.kind).label} · {chosen.id}
              </span>
              {principle ? <div className="sx-om-empty">{principle}</div> : null}
              <div className="sx-om-sec">Свойства</div>
              <div className="sx-om-chips">
                {(chosen.props || []).map(function (p) { return <span key={p} className="sx-om-chip">{p}</span>; })}
              </div>
              <div className="sx-om-sec">Исходящие связи</div>
              {outRel.length ? outRel.map(function (e, i) {
                return (
                  <div key={i} className="sx-om-rel" onClick={function () { setSel(e.to); }}>
                    <b>{e.label}</b> → {labelOf(e.to)}<br /><span>{e.cardinality || 'связь'}</span>
                  </div>
                );
              }) : <div className="sx-om-empty">нет</div>}
              <div className="sx-om-sec">Входящие связи</div>
              {inRel.length ? inRel.map(function (e, i) {
                return (
                  <div key={i} className="sx-om-rel" onClick={function () { setSel(e.from); }}>
                    {labelOf(e.from)} → <b>{e.label}</b>
                  </div>
                );
              }) : <div className="sx-om-empty">нет</div>}
            </div>
          ) : (
            <div className="sx-om-empty">
              Выбери класс — покажу свойства, входящие и исходящие связи и принцип слоя.
              Наведи на узел, чтобы подсветить его окружение. Тащи узел мышью, чтобы перестроить схему.
            </div>
          )}
          {violations.length ? (
            <div>
              <div className="sx-om-sec">Нарушения аксиом</div>
              {violations.map(function (v, i) {
                return <div key={i} className="sx-om-rel" style={{ borderColor: 'rgba(255,84,112,.45)' }}>
                  <b style={{ color: '#ff5470' }}>{v.axiom}</b> · {v.subject}<br /><span>{v.detail}</span>
                </div>;
              })}
            </div>
          ) : null}
        </aside>
      </div>

      <div className="sx-om-axioms">
        {axioms.map(function (a) {
          const hit = violations.filter(function (v) { return v.axiom === a.id; }).length;
          return (
            <div key={a.id} className={'sx-om-ax' + (hit ? ' bad' : '')}>
              <div className="sx-om-ax-id">{a.id}{hit ? ' · ' + hit : ' · ok'}</div>
              <div className="sx-om-ax-t">{a.label}</div>
              <div className="sx-om-ax-r">{a.rule}</div>
            </div>
          );
        })}
      </div>
    </section>
  );
}