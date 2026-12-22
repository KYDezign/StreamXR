import { coreAreas, coreTabs, destinations, groups } from './interfaceModel';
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
const DEFAULTS = { layout: 'layers', zoom: 1, density: 1, curve: 0.55, weight: 1.6, glow: 0.6, labels: true, props: false, flow: true, query: '' };

export default function OntologyModel({onNavigate}) {
  const [model, setModel] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [sel, setSel] = useState(null);
  const [hover, setHover] = useState(null);
  const [off, setOff] = useState({});
  const [hidden, setHidden] = useState({});
  const [ctl, setCtl] = useState(DEFAULTS);
  const [full, setFull] = useState(false);
  const [rail, setRail] = useState(true);
  const [inspect, setInspect] = useState(true);
  const [planText, setPlanText] = useState('');
  const [planView, setPlanView] = useState(null);
  const svgRef = useRef(null);
  const dragRef = useRef(null);

  const load = async function () {
    setBusy(true);
    try { setModel(await invoke('core_ontology')); setError(''); }
    catch (e) { setError(String(e)); }
    setBusy(false);
  };
  useEffect(function () { load(); }, []);
  useEffect(function () {
    const onKey = function (e) { if (e.key === 'Escape') setFull(false); };
    window.addEventListener('keydown', onKey);
    return function () { window.removeEventListener('keydown', onKey); };
  }, []);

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
    const rowH = Math.round(58 * ctl.density);
    const colW = 214;
    const pos = {};
    let w = 900; let h = 520;
    if (ctl.layout === 'layers') {
      const cols = LAYERS.map(function (l) { return visible.filter(function (n) { return n.kind === l.id; }); });
      cols.forEach(function (list, ci) { list.forEach(function (n, ri) { pos[n.id] = { x: 26 + ci * colW, y: 36 + ri * rowH }; }); });
      w = 26 + LAYERS.length * colW;
      h = 36 + Math.max.apply(null, cols.map(function (c) { return c.length; }).concat([1])) * rowH + 26;
    } else if (ctl.layout === 'radial') {
      const cx = 450; const cy = 340;
      LAYERS.forEach(function (l, li) {
        const list = visible.filter(function (n) { return n.kind === l.id; });
        const r = 100 + li * 82 * ctl.density;
        list.forEach(function (n, i) {
          const a = (i / Math.max(list.length, 1)) * Math.PI * 2 - Math.PI / 2 + li * 0.3;
          pos[n.id] = { x: cx + Math.cos(a) * r - 76, y: cy + Math.sin(a) * r - 24 };
        });
      });
      w = 920; h = 700;
    } else {
      const per = 5;
      visible.forEach(function (n, i) { pos[n.id] = { x: 26 + (i % per) * colW, y: 36 + Math.floor(i / per) * rowH }; });
      w = 26 + per * colW;
      h = 36 + (Math.ceil(visible.length / per) || 1) * rowH + 26;
    }
    Object.keys(off).forEach(function (id) { if (pos[id]) { pos[id] = { x: pos[id].x + off[id].dx, y: pos[id].y + off[id].dy }; } });
    return { pos: pos, w: w, h: h };
  }, [visible, ctl.layout, ctl.density, off]);

  const edges = useMemo(function () { return graph.edges.filter(function (e) { return layout.pos[e.from] && layout.pos[e.to]; }); }, [graph, layout]);
  const nodeW = 176; const nodeH = Math.max(40, Math.round(46 * ctl.density));

  const neighbours = useMemo(function () {
    const key = hover || sel;
    if (!key) return null;
    const s = {}; s[key] = true;
    graph.edges.forEach(function (e) { if (e.from === key) s[e.to] = true; if (e.to === key) s[e.from] = true; });
    return s;
  }, [hover, sel, graph]);

  const fit = function () {
    const el = svgRef.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const byW = rect.width / layout.w;
    const byH = rect.height / layout.h;
    set('zoom', Math.max(0.55, Math.min(2.2, Math.round(Math.min(byW, byH) * 100) / 100)));
    setOff({});
  };

  const onDown = function (e, id) {
    e.currentTarget.setPointerCapture(e.pointerId);
    dragRef.current = { id: id, px: e.clientX, py: e.clientY, base: off[id] || { dx: 0, dy: 0 } };
    setSel(id);
  };
  const onMove = function (e) {
    const d = dragRef.current;
    if (!d || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const scale = (layout.w / ctl.zoom) / rect.width;
    setOff(function (p) {
      const n = Object.assign({}, p);
      n[d.id] = { dx: d.base.dx + (e.clientX - d.px) * scale, dy: d.base.dy + (e.clientY - d.py) * scale };
      return n;
    });
  };
  const onUp = function () { dragRef.current = null; };

  const download = function (name, text, type) {
    const url = URL.createObjectURL(new Blob([text], { type: type }));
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
    graph.nodes.forEach(function (x) { n[x.id] = { dx: (Math.random() - 0.5) * 80, dy: (Math.random() - 0.5) * 60 }; });
    setOff(n);
    set('curve', Math.round((0.25 + Math.random() * 0.7) * 100) / 100);
    set('density', Math.round((0.85 + Math.random() * 0.5) * 100) / 100);
  };
  const checkPlan = async function () {
    try {
      const parsed = JSON.parse(planText || '{"steps":[]}');
      setPlanView(await invoke('ontology_check_plan', { plan: parsed }));
    } catch (e) { setPlanView({ error: String(e) }); }
  };

  const reset = function () { setCtl(DEFAULTS); setOff({}); setHidden({}); setSel(null); };

  const chosen = graph.nodes.find(function (n) { return n.id === sel; });
  const outRel = graph.edges.filter(function (e) { return e.from === sel; });
  const inRel = graph.edges.filter(function (e) { return e.to === sel; });
  const principle = (layersMeta.find(function (l) { return l.id === (chosen && chosen.kind); }) || {}).principle || '';
  const labelOf = function (id) { const n = graph.nodes.find(function (x) { return x.id === id; }); return n ? n.label : id; };
  const cls = 'sx-om' + (full ? ' full' : '') + (rail ? '' : ' norail') + (inspect ? '' : ' noinspect');

  return (
    <section className={cls}>
      <header className="sx-om-top">
        <div className="sx-om-mark">Ω</div>
        <div>
          <div className="sx-om-h">Онтологическая модель СТРИМа</div>
          <div className="sx-om-sub">Основание продукта и вход оркестратора: классы, связи, аксиомы. Узлы и рёбра из ядра, соответствие проверяется на живом состоянии.</div>
        </div>
        <span className="sx-om-grow" />
        <div className="sx-om-stat">
          <span className="sx-om-pill"><b>{model ? graph.nodes.length : '…'}</b> классов</span>
          <span className="sx-om-pill"><b>{model ? graph.edges.length : '…'}</b> связей</span>
          <span className="sx-om-pill"><b>{model ? axioms.length : '…'}</b> аксиом</span>
          {model && !error && <span className={'sx-om-pill ' + (violations.length || model.registryWarning ? 'bad' : 'ok')}>
            {violations.length ? 'нарушений: ' + violations.length : model.registryWarning ? 'Профиль прав недоступен' : 'соответствует'}
          </span>}
        </div>
        <div className={'sx-om-btn' + (rail ? ' on' : '')} onClick={function () { setRail(!rail); }}>Панель</div>
        <div className={'sx-om-btn' + (inspect ? ' on' : '')} onClick={function () { setInspect(!inspect); }}>Инспектор</div>
        <div className="sx-om-btn" onClick={fit}>Вписать</div>
        <div className="sx-om-btn primary" onClick={function () { setFull(!full); }}>{full ? 'Свернуть · Esc' : 'На весь экран'}</div>
      </header>

      <details className="sx-topology">
        <summary>Карта интерфейса</summary>
        {groups.map(group=><details key={group.id}>
          <summary>{group.label}</summary>
          <ul>{destinations.filter(view=>view.group===group.id && !view.redirect).map(view=><li key={view.id}>
            <button onClick={()=>onNavigate(view.id)}>{view.label}</button>
            {view.id === 'stream-core' && coreAreas.map(area =>
              <details key={area.views[0]}><summary>{area.label}</summary><ul>
                {area.views.map(id => <li key={id}><button onClick={() => onNavigate('core-' + id)}>
                  {coreTabs.find(tab => tab.id === id).label}</button></li>)}
              </ul></details>)}
          </li>)}</ul>
        </details>)}
      </details>
      {model?.registryWarning && !error && <p role="status">Шлюз использует заводские права. {model.registryWarning}</p>}
      {error ? (
        <div className="sx-om-err">
          {error}
          <div className="sx-om-btn" style={{ marginTop: 8, display: 'inline-block' }} onClick={load}>Повторить</div>
        </div>
      ) : null}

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
            <div className={'sx-om-sw' + (ctl.labels ? ' on' : '')} onClick={function () { set('labels', !ctl.labels); }}>Подписи связей <i /></div>
            <div className={'sx-om-sw' + (ctl.props ? ' on' : '')} onClick={function () { set('props', !ctl.props); }} style={{ marginTop: 6 }}>Свойства в узлах <i /></div>
            <div className={'sx-om-sw' + (ctl.flow ? ' on' : '')} onClick={function () { set('flow', !ctl.flow); }} style={{ marginTop: 6 }}>Ток по связям <i /></div>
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
            <input type="text" value={ctl.query} placeholder="Поручение, Tool, Знание…" onChange={function (e) { set('query', e.target.value); }} />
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
              return <text key={l.id} className="sx-om-grp" x={26 + i * 214} y={22} fill={l.color}>{l.label}</text>;
            }) : null}
            {edges.map(function (e, i) {
              const a = layout.pos[e.from]; const b = layout.pos[e.to];
              const x1 = a.x + nodeW; const y1 = a.y + nodeH / 2; const x2 = b.x; const y2 = b.y + nodeH / 2;
              const bend = (x2 - x1) * ctl.curve;
              const src = graph.nodes.find(function (n) { return n.id === e.from; });
              const col = COLOR[(src && src.kind) || 'action'];
              const dim = neighbours && !(neighbours[e.from] && neighbours[e.to]);
              return (
                <g key={i} className={dim ? 'sx-om-dim' : ''}>
                  <path className={'sx-om-edge' + (ctl.flow ? ' flow' : '')}
                    d={'M' + x1 + ',' + y1 + ' C' + (x1 + bend) + ',' + y1 + ' ' + (x2 - bend) + ',' + y2 + ' ' + x2 + ',' + y2}
                    stroke={col} strokeWidth={ctl.weight} opacity={0.5} filter={ctl.glow > 0.2 ? 'url(#omGlow)' : null} />
                  {ctl.labels && ctl.zoom > 0.7 ? (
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
                <g key={n.id} className={'sx-om-node sx-om-enter' + (sel === n.id ? ' sel' : '') + (dim ? ' sx-om-dim' : '')}
                  style={{ animationDelay: (i * 14) + 'ms' }}
                  onPointerDown={function (e) { onDown(e, n.id); }}
                  onPointerEnter={function () { setHover(n.id); }}
                  onPointerLeave={function () { setHover(null); }}>
                  <rect className="sx-om-box" x={p.x} y={p.y} width={nodeW} height={nodeH}
                    fill="#101c2c" stroke={bad ? '#ff5470' : col} filter={ctl.glow > 0.2 ? 'url(#omGlow)' : null} />
                  <rect x={p.x} y={p.y} width={3.5} height={nodeH} fill={bad ? '#ff5470' : col} rx="2" />
                  <circle className={bad ? 'sx-om-led' : ''} cx={p.x + nodeW - 12} cy={p.y + 13} r="3.4" fill={bad ? '#ff5470' : '#34d399'} />
                  <text className="sx-om-nlabel" x={p.x + 13} y={p.y + 19}>{String(n.label).slice(0, 21)}</text>
                  <text className="sx-om-nid" x={p.x + 13} y={p.y + 31}>{n.id}</text>
                  {ctl.props && nodeH > 48 ? (
                    <text className="sx-om-nprop" x={p.x + 13} y={p.y + 43}>{(n.props || []).slice(0, 3).join(' · ')}</text>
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
              <span className="sx-om-itag" style={{ background: 'rgba(34,211,238,.12)', color: COLOR[chosen.kind] }}>{chosen.kind} · {chosen.id}</span>
              {principle ? <div className="sx-om-empty">{principle}</div> : null}
              <div className="sx-om-sec">Свойства</div>
              <div className="sx-om-chips">{(chosen.props || []).map(function (p) { return <span key={p} className="sx-om-chip">{p}</span>; })}</div>
              <div className="sx-om-sec">Исходящие связи</div>
              {outRel.length ? outRel.map(function (e, i) {
                return <div key={i} className="sx-om-rel" onClick={function () { setSel(e.to); }}><b>{e.label}</b> → {labelOf(e.to)}</div>;
              }) : <div className="sx-om-empty">нет</div>}
              <div className="sx-om-sec">Входящие связи</div>
              {inRel.length ? inRel.map(function (e, i) {
                return <div key={i} className="sx-om-rel" onClick={function () { setSel(e.from); }}>{labelOf(e.from)} → <b>{e.label}</b></div>;
              }) : <div className="sx-om-empty">нет</div>}
            </div>
          ) : (
            <div className="sx-om-empty">Выбери класс: свойства, входящие и исходящие связи, принцип слоя. Наведи узел — подсветится окружение. Тащи узел мышью. «На весь экран» разворачивает модель, Esc возвращает.</div>
          )}
          <div className="sx-om-sec">Проверка плана · аксиома A7</div>
          <textarea className="sx-om-plan" value={planText}
            onChange={function (e) { setPlanText(e.target.value); }}
            placeholder={'{"steps":[{"tool":"blender_create"},{"tool":"fs_write"}]}'} />
          <div className="sx-om-btn wide" onClick={checkPlan}>Проверить план</div>
          {planView ? (
            planView.error ? <div className="sx-om-empty">{planView.error}</div> : (
              <div className="sx-om-empty">
                {planView.conforms ? 'План соответствует онтологии · объявлено ' + planView.declared + ' инструментов'
                  : 'Нарушений A7: ' + planView.violations.length}
                {(planView.violations || []).map(function (v, i) {
                  return <div key={i} className="sx-om-rel" style={{ borderColor: 'rgba(255,84,112,.45)', marginTop: 5 }}>
                    <b style={{ color: '#ff5470' }}>{v.subject}</b><br /><span>{v.detail}</span>
                  </div>;
                })}
              </div>
            )
          ) : null}
          {violations.length ? (
            <div>
              <div className="sx-om-sec">Нарушения аксиом</div>
              {violations.map(function (v, i) {
                return <div key={i} className="sx-om-rel" style={{ borderColor: 'rgba(255,84,112,.45)' }}><b style={{ color: '#ff5470' }}>{v.axiom}</b> · {v.subject}<br /><span>{v.detail}</span></div>;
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