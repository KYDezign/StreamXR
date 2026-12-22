$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ui="$repo\frontend\src"
$ver='0.51.0'
$log="$env:USERPROFILE\Desktop\sx_ontology_core.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX ONTOLOGY CORE 0.51.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$app="$ui\App.jsx"; $pj="$ui\PluginsPanel.jsx"; $om="$ui\OntologyModel.jsx"; $oc="$ui\OntologyModel.css"
Bk $app; Bk $pj; Bk $om; Bk $oc

Say "--- 1 ГДЕ ЯДРО И КАК ОНО РИСУЕТСЯ ---"
$a=[System.IO.File]::ReadAllText($app)
$al=Get-Content -LiteralPath $app -Encoding UTF8
for($i=0;$i -lt $al.Count;$i++){
  if($al[$i] -match "'stream-core'|Ядро и обучение|Ядро СТРИМ"){
    $x=$al[$i]; if($x.Length -gt 210){$x=$x.Substring(0,210)+' …'}
    Say ("  " + ($i+1) + ": " + $x.Trim())
  }
}
Say ("  OntologyModel в App: " + ($a -match 'OntologyModel'))
Say ("  OntologyModel в плагинах: " + ([System.IO.File]::ReadAllText($pj) -match 'OntologyModel'))

Say ""
Say "--- 2 УБИРАЮ ИЗ ПЛАГИНОВ ---"
$t=[System.IO.File]::ReadAllText($pj)
$before=([regex]::Matches($t,'OntologyModel')).Count
$t=[regex]::Replace($t,"(?m)^[ \t]*import OntologyModel[^\r\n]*\r?\n",'')
$t=[regex]::Replace($t,"(?m)^[ \t]*<OntologyModel\s*/>\r?\n",'')
$t=$t.Replace('<OntologyModel />','')
Wr $pj $t
Say ("  упоминаний было: " + $before + "  стало: " + ([regex]::Matches($t,'OntologyModel')).Count)

Say ""
Say "--- 3 ПУНКТ В ЯДРЕ ---"
$t=[System.IO.File]::ReadAllText($app)
if($t -match "'ontology'"){ Say "  пункт уже есть" }
else {
  $m=[regex]::Match($t,"\['stream-core',\s*'[^']+'\]")
  Say ("  якорь nav-пары: " + $m.Success)
  if($m.Success){ $t=$t.Replace($m.Value,"['ontology', 'Онтология ядра'], "+$m.Value); Say "  nav-пара добавлена перед ядром" }
  $m2=[regex]::Match($t,"\{\s*id:\s*'stream-core',\s*label:\s*'[^']+'\s*\}")
  Say ("  якорь секции: " + $m2.Success)
  if($m2.Success){ $t=$t.Replace($m2.Value,"{ id: 'ontology', label: 'Онтология ядра' }, "+$m2.Value); Say "  секция добавлена" }
  Wr $app $t
}

Say ""
Say "--- 4 ВЕТКА ОТРИСОВКИ НА ВСЮ ШИРИНУ ---"
$t=[System.IO.File]::ReadAllText($app)
if($t -match "=== 'ontology'"){ Say "  ветка уже есть" }
else {
  $lines=$t -split "`n"
  $idx=-1
  for($i=0;$i -lt $lines.Count;$i++){ if($lines[$i] -match "===\s*'stream-core'"){ $idx=$i; break } }
  Say ("  строка образца: " + ($idx+1))
  if($idx -ge 0){
    $line=$lines[$idx]
    Say ("  образец: " + $line.Trim())
    $var=([regex]::Match($line,"(\w+)\s*===\s*'stream-core'")).Groups[1].Value
    Say ("  переменная раздела: " + $var)
    if($var){
      $indent=([regex]::Match($line,'^\s*')).Value
      $branch=$indent+"{"+$var+" === 'ontology' && <div className='sx-onto-page'><OntologyModel /></div>}"
      if($line -match '\?' -and $line -notmatch '&&'){
        $lines[$idx]=[regex]::Replace($line,"(\b$var\s*===\s*'stream-core')",($var+" === 'ontology' ? <div className='sx-onto-page'><OntologyModel /></div> : "+'$1'),1)
        Say "  ветка в тернарник"
      } else {
        $lines[$idx]=$branch+"`n"+$line
        Say "  ветка через &&"
      }
      $t=$lines -join "`n"
      if($t -notmatch 'import OntologyModel'){
        $im=[regex]::Match($t,"(?m)^import\s")
        if($im.Success){ $t=$t.Substring(0,$im.Index)+"import OntologyModel from './OntologyModel.jsx';`n"+$t.Substring($im.Index) }
      }
      Wr $app $t
      Say ("  ветка есть: " + ($t -match "=== 'ontology'"))
      Say ("  импорт есть: " + ($t -match 'import OntologyModel'))
    } else { Say "STOP: переменная не найдена"; $ok=$false }
  } else { Say "STOP: образец не найден"; $ok=$false }
}

Say ""
Say "--- 5 СТИЛИ: ВСЯ ШИРИНА, ПОЛНЫЙ ЭКРАН, СКРЫТИЕ ПАНЕЛИ ---"
if($ok){
  $css=@"
.sx-onto-page { width:100%; max-width:none; padding:0; margin:0; }
.sx-om {
  --om-void:#070c14; --om-deep:#0b1320; --om-surface:#101c2c; --om-raise:#15243a;
  --om-line:#1e334b; --om-ink:#e8f0fa; --om-dim:#8ba3c2; --om-faint:#5d7794;
  --om-amber:#ffb020; --om-cyan:#22d3ee; --om-violet:#a78bfa; --om-acid:#a3e635;
  --om-ok:#34d399; --om-bad:#ff5470;
  width:100%; box-sizing:border-box;
  border:1px solid var(--om-line); border-radius:18px; overflow:hidden;
  background:
    radial-gradient(1100px 460px at 10% -10%, rgba(167,139,250,.16), transparent 62%),
    radial-gradient(900px 420px at 90% 2%, rgba(34,211,238,.13), transparent 60%),
    radial-gradient(800px 520px at 50% 110%, rgba(163,230,53,.09), transparent 64%),
    linear-gradient(168deg, var(--om-deep), var(--om-void));
  color:var(--om-ink); display:flex; flex-direction:column;
}
.sx-om.full { position:fixed; inset:0; z-index:120; border-radius:0; border:none; }
.sx-om-top { display:flex; align-items:center; gap:14px; flex-wrap:wrap; padding:14px 18px;
  border-bottom:1px solid var(--om-line);
  background:linear-gradient(100deg, rgba(255,176,32,.07), rgba(34,211,238,.06) 42%, rgba(167,139,250,.08)); }
.sx-om-mark { width:34px; height:34px; border-radius:11px; display:grid; place-items:center; flex:none;
  background:conic-gradient(from 210deg, var(--om-amber), var(--om-cyan), var(--om-violet), var(--om-acid), var(--om-amber));
  color:#050a12; font-weight:900; font-size:14px; box-shadow:0 0 22px rgba(34,211,238,.32); }
.sx-om-h { font-size:16px; font-weight:750; letter-spacing:.2px; }
.sx-om-sub { font-size:11.5px; color:var(--om-dim); line-height:1.5; max-width:620px; margin-top:3px; }
.sx-om-grow { flex:1 1 auto; }
.sx-om-stat { display:flex; gap:7px; flex-wrap:wrap; }
.sx-om-pill { font-size:11px; padding:5px 11px; border-radius:999px; border:1px solid var(--om-line);
  background:rgba(13,24,38,.72); color:var(--om-dim); white-space:nowrap; }
.sx-om-pill b { color:var(--om-ink); font-weight:700; }
.sx-om-pill.ok { color:var(--om-ok); border-color:rgba(52,211,153,.4); background:rgba(52,211,153,.1); }
.sx-om-pill.bad { color:var(--om-bad); border-color:rgba(255,84,112,.42); background:rgba(255,84,112,.1); }
.sx-om-body { display:grid; grid-template-columns:250px minmax(0,1fr) 264px; }
.sx-om.norail .sx-om-body { grid-template-columns:minmax(0,1fr) 264px; }
.sx-om.norail .sx-om-rail { display:none; }
.sx-om.noinspect .sx-om-body { grid-template-columns:250px minmax(0,1fr); }
.sx-om.noinspect .sx-om-inspect { display:none; }
.sx-om.norail.noinspect .sx-om-body { grid-template-columns:minmax(0,1fr); }
.sx-om-rail { border-right:1px solid var(--om-line); background:rgba(7,12,20,.6);
  padding:14px; display:flex; flex-direction:column; gap:13px; overflow-y:auto; max-height:74vh; }
.sx-om-inspect { border-left:1px solid var(--om-line); background:rgba(7,12,20,.6);
  padding:14px; overflow-y:auto; max-height:74vh; }
.sx-om.full .sx-om-rail, .sx-om.full .sx-om-inspect { max-height:calc(100vh - 210px); }
.sx-om-stage { position:relative; min-width:0; background:
  linear-gradient(rgba(30,51,75,.26) 1px, transparent 1px) 0 0 / 100% 36px,
  linear-gradient(90deg, rgba(30,51,75,.26) 1px, transparent 1px) 0 0 / 36px 100%,
  radial-gradient(700px 460px at 50% 42%, rgba(34,211,238,.05), transparent 70%); }
.sx-om-svg { display:block; width:100%; height:74vh; min-height:460px; touch-action:none; }
.sx-om.full .sx-om-svg { height:calc(100vh - 210px); min-height:0; }
.sx-om-grp { font-size:9px; letter-spacing:1.4px; text-transform:uppercase; color:var(--om-faint);
  font-weight:700; margin-bottom:7px; }
.sx-om-field { display:flex; flex-direction:column; gap:5px; }
.sx-om-field label { font-size:11px; color:var(--om-dim); display:flex; justify-content:space-between; gap:8px; }
.sx-om-field label span { color:var(--om-cyan); font-family:ui-monospace,Consolas,monospace; }
.sx-om input[type=range] { -webkit-appearance:none; appearance:none; width:100%; height:4px; border-radius:4px;
  background:linear-gradient(90deg, var(--om-cyan), var(--om-violet)); outline:none; }
.sx-om input[type=range]::-webkit-slider-thumb { -webkit-appearance:none; width:14px; height:14px; border-radius:50%;
  background:var(--om-ink); border:2px solid var(--om-cyan); cursor:pointer; box-shadow:0 0 8px rgba(34,211,238,.6); }
.sx-om select, .sx-om input[type=text] { width:100%; padding:7px 9px; border-radius:9px; font-size:12px;
  background:var(--om-surface); border:1px solid var(--om-line); color:var(--om-ink); outline:none; box-sizing:border-box; }
.sx-om select:focus, .sx-om input[type=text]:focus { border-color:var(--om-cyan); }
.sx-om-sw { display:flex; align-items:center; justify-content:space-between; gap:9px; font-size:11.5px; color:var(--om-dim); cursor:pointer; }
.sx-om-sw i { width:32px; height:17px; border-radius:999px; background:var(--om-raise); border:1px solid var(--om-line);
  position:relative; flex:none; transition:background .16s ease, border-color .16s ease; }
.sx-om-sw i::after { content:''; position:absolute; top:2px; left:2px; width:11px; height:11px; border-radius:50%;
  background:var(--om-faint); transition:transform .16s ease, background .16s ease; }
.sx-om-sw.on i { background:rgba(34,211,238,.24); border-color:var(--om-cyan); }
.sx-om-sw.on i::after { transform:translateX(15px); background:var(--om-cyan); }
.sx-om-layers { display:flex; flex-direction:column; gap:5px; }
.sx-om-lay { display:flex; align-items:center; gap:8px; padding:6px 9px; border-radius:9px; cursor:pointer;
  border:1px solid var(--om-line); background:var(--om-surface); font-size:11.5px; }
.sx-om-lay:hover { border-color:var(--om-faint); }
.sx-om-lay.off { opacity:.4; }
.sx-om-lay em { width:9px; height:9px; border-radius:3px; flex:none; }
.sx-om-lay b { margin-left:auto; font-size:10px; color:var(--om-faint); font-weight:600; }
.sx-om-btns { display:grid; grid-template-columns:1fr 1fr; gap:6px; }
.sx-om-btn { padding:8px 10px; border-radius:9px; font-size:11.5px; cursor:pointer; text-align:center;
  background:var(--om-raise); border:1px solid var(--om-line); color:var(--om-ink); white-space:nowrap;
  transition:transform .13s ease, border-color .13s ease, background .13s ease; }
.sx-om-btn:hover { transform:translateY(-1px); border-color:var(--om-cyan); background:#1b2f4a; }
.sx-om-btn.wide { grid-column:1 / -1; }
.sx-om-btn.primary { background:linear-gradient(135deg, var(--om-cyan), var(--om-violet)); color:#050a12; font-weight:750; border-color:transparent; }
.sx-om-btn.on { border-color:var(--om-acid); color:var(--om-acid); }
.sx-om-edge { fill:none; stroke-linecap:round; }
.sx-om-edge.flow { stroke-dasharray:5 7; animation:omFlow 1.6s linear infinite; }
@keyframes omFlow { to { stroke-dashoffset:-24; } }
.sx-om-elabel { font-size:8.5px; fill:var(--om-faint); font-family:ui-sans-serif,system-ui,sans-serif; pointer-events:none; }
.sx-om-node { cursor:grab; }
.sx-om-box { rx:11; stroke-width:1.4; }
.sx-om-node:hover .sx-om-box { stroke-width:2.2; }
.sx-om-node.sel .sx-om-box { stroke-width:2.6; }
.sx-om-nlabel { font-size:11.5px; font-weight:650; fill:var(--om-ink); font-family:ui-sans-serif,system-ui,sans-serif; pointer-events:none; }
.sx-om-nid { font-size:8.5px; fill:var(--om-faint); font-family:ui-monospace,Consolas,monospace; pointer-events:none; }
.sx-om-nprop { font-size:8px; fill:var(--om-dim); font-family:ui-monospace,Consolas,monospace; pointer-events:none; }
.sx-om-led { animation:omLed 2.6s ease-in-out infinite; }
@keyframes omLed { 0%,100%{opacity:1} 50%{opacity:.35} }
.sx-om-dim { opacity:.16; }
.sx-om-enter { animation:omIn .42s cubic-bezier(.2,.8,.25,1) both; }
@keyframes omIn { from { opacity:0; transform:translateY(9px); } to { opacity:1; transform:none; } }
.sx-om-ih { font-size:14px; font-weight:700; margin:0 0 3px; }
.sx-om-itag { font-size:10px; padding:3px 8px; border-radius:999px; display:inline-block; margin-bottom:10px; }
.sx-om-sec { font-size:9px; letter-spacing:1.2px; text-transform:uppercase; color:var(--om-faint); margin:13px 0 6px; font-weight:700; }
.sx-om-chips { display:flex; flex-wrap:wrap; gap:4px; }
.sx-om-chip { font-size:10px; padding:3px 8px; border-radius:7px; background:var(--om-surface);
  border:1px solid var(--om-line); color:#c3d6ee; font-family:ui-monospace,Consolas,monospace; }
.sx-om-rel { font-size:11px; padding:6px 9px; border-radius:8px; background:var(--om-surface);
  border:1px solid var(--om-line); margin-bottom:5px; line-height:1.45; cursor:pointer; }
.sx-om-rel:hover { border-color:var(--om-cyan); }
.sx-om-rel b { color:var(--om-cyan); font-weight:650; }
.sx-om-rel span { color:var(--om-faint); font-size:9.5px; }
.sx-om-empty { font-size:11.5px; color:var(--om-dim); line-height:1.6; }
.sx-om-axioms { border-top:1px solid var(--om-line); padding:12px 18px; display:flex; gap:8px;
  overflow-x:auto; background:rgba(7,12,20,.55); }
.sx-om-ax { flex:1 1 190px; min-width:190px; padding:9px 11px; border-radius:11px; background:var(--om-surface);
  border:1px solid var(--om-line); }
.sx-om-ax.bad { border-color:rgba(255,84,112,.45); background:rgba(255,84,112,.08); }
.sx-om-ax-id { font-size:10px; font-weight:800; color:var(--om-cyan); font-family:ui-monospace,Consolas,monospace; }
.sx-om-ax.bad .sx-om-ax-id { color:var(--om-bad); }
.sx-om-ax-t { font-size:11px; font-weight:650; margin:3px 0 2px; }
.sx-om-ax-r { font-size:9.5px; color:var(--om-dim); line-height:1.45; }
.sx-om-err { margin:12px 18px; padding:10px 13px; border-radius:11px; font-size:12px;
  background:rgba(255,84,112,.1); border:1px solid rgba(255,84,112,.4); color:#ffd0d8; }
.sx-om-rail::-webkit-scrollbar, .sx-om-inspect::-webkit-scrollbar, .sx-om-axioms::-webkit-scrollbar { width:10px; height:10px; }
.sx-om-rail::-webkit-scrollbar-track, .sx-om-inspect::-webkit-scrollbar-track, .sx-om-axioms::-webkit-scrollbar-track { background:var(--om-void); border-radius:10px; }
.sx-om-rail::-webkit-scrollbar-thumb, .sx-om-inspect::-webkit-scrollbar-thumb, .sx-om-axioms::-webkit-scrollbar-thumb {
  background:linear-gradient(180deg, var(--om-cyan), var(--om-violet)); border-radius:10px; border:2px solid var(--om-void); }
.sx-om-rail::-webkit-scrollbar-thumb:hover, .sx-om-inspect::-webkit-scrollbar-thumb:hover, .sx-om-axioms::-webkit-scrollbar-thumb:hover { background:var(--om-acid); }
@media (max-width:1100px) {
  .sx-om-body { grid-template-columns:220px minmax(0,1fr); }
  .sx-om-inspect { grid-column:1 / -1; border-left:none; border-top:1px solid var(--om-line); max-height:none; }
  .sx-om.norail .sx-om-body { grid-template-columns:minmax(0,1fr); }
}
@media (max-width:760px) {
  .sx-om-body { grid-template-columns:minmax(0,1fr); }
  .sx-om-rail { border-right:none; border-bottom:1px solid var(--om-line); max-height:none; }
  .sx-om-svg { height:56vh; }
}
"@
  Wr $oc $css
  Say ("  OntologyModel.css: " + @(Get-Content -LiteralPath $oc).Count + " строк")
}

Say ""
Say "--- 6 КОМПОНЕНТ: ПОЛНЫЙ ЭКРАН, ВПИСАТЬ, СКРЫТИЕ ПАНЕЛЕЙ ---"
if($ok){
  $jsx=@"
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

export default function OntologyModel() {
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
          <span className="sx-om-pill"><b>{graph.nodes.length}</b> классов</span>
          <span className="sx-om-pill"><b>{graph.edges.length}</b> связей</span>
          <span className="sx-om-pill"><b>{axioms.length}</b> аксиом</span>
          <span className={'sx-om-pill ' + (violations.length ? 'bad' : 'ok')}>{violations.length ? 'нарушений: ' + violations.length : 'соответствует'}</span>
        </div>
        <div className={'sx-om-btn' + (rail ? ' on' : '')} onClick={function () { setRail(!rail); }}>Панель</div>
        <div className={'sx-om-btn' + (inspect ? ' on' : '')} onClick={function () { setInspect(!inspect); }}>Инспектор</div>
        <div className="sx-om-btn" onClick={fit}>Вписать</div>
        <div className="sx-om-btn primary" onClick={function () { setFull(!full); }}>{full ? 'Свернуть · Esc' : 'На весь экран'}</div>
      </header>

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
"@
  Wr $om $jsx
  Say ("  OntologyModel.jsx: " + @(Get-Content -LiteralPath $om).Count + " строк")
}

Say ""
Say "--- 7 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
  else {
    $js=@(Get-ChildItem -LiteralPath "$repo\frontend\dist\assets" -Filter '*.js' -File -EA SilentlyContinue)
    $t1=0;$t2=0
    foreach($x in $js){ $c=[System.IO.File]::ReadAllText($x.FullName); if($c -match 'Онтологическая модель'){$t1++}; if($c -match 'Онтология ядра'){$t2++} }
    Say ("  модель в бандле: " + $t1)
    Say ("  пункт ядра в бандле: " + $t2)
    if($t1 -eq 0){ Say "STOP: модель не в бандле"; $ok=$false }
  }
}

Say ""
Say "--- 8 ТЕСТЫ ЯДРА ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 18 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ $ok=$false }
}

if($ok){
Say ""
Say "--- 9 СБОРКА $ver ---"
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $t=[System.IO.File]::ReadAllText($app)
  Say ("  пункт в ядре: " + ($t -match 'Онтология ядра'))
  Say ("  ветка отрисовки: " + ($t -match "=== 'ontology'"))
  Say ("  в плагинах убрано: " + (-not ([System.IO.File]::ReadAllText($pj) -match 'OntologyModel')))
  $m=[System.IO.File]::ReadAllText($om)
  Say ("  полный экран: " + ($m -match 'На весь экран'))
  Say ("  скрытие панелей: " + ($m -match 'setRail'))
  Say ("  вписать: " + ($m -match 'const fit'))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 14 }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.51.0: ontology moved to core as full-width page with fullscreen, collapsible rails and fit-to-view" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  git push 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
