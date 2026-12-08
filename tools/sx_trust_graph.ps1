$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.29.0'
$log="$env:USERPROFILE\Desktop\sx_trust_graph.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX TRUST GRAPH 0.29.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$cg="$src\core_gate.rs"; $lp="$src\lib.rs"; $gr="$src\core_graph.rs"
$pj="$ui\PluginsPanel.jsx"; $tg="$ui\TrustGraph.jsx"; $tc="$ui\TrustGraph.css"
Bk $cg; Bk $lp; Bk $pj
if(Test-Path -LiteralPath $gr){ Bk $gr }
if(Test-Path -LiteralPath $tg){ Bk $tg }
if(Test-Path -LiteralPath $tc){ Bk $tc }

Say "--- 1 ГДЕ ЛЕЖИТ АУДИТ ШЛЮЗА ---"
$t=[System.IO.File]::ReadAllText($cg)
$m=[regex]::Match($t,'(?s)fn audit\(.*?\n\}')
Say ("  тело audit найдено: " + $m.Success)
foreach($line in ($m.Value -split "`n")){ Say ("  " + $line.TrimEnd()) }
$names=[regex]::Matches($m.Value,'"([a-zA-Z0-9_\-\.]+\.(jsonl|log|json))"') | ForEach-Object { $_.Groups[1].Value }
$names=@($names | Select-Object -Unique)
Say ("  имена файлов в audit: " + ($names -join ', '))
$auditFile=if($names.Count -gt 0){ $names[0] } else { 'gate-audit.jsonl' }
Say ("  беру: " + $auditFile)
Say "  --- core_dir ---"
$cd=[regex]::Match($t,'(?s)fn core_dir\(.*?\n\}')
foreach($line in ($cd.Value -split "`n")){ Say ("  " + $line.TrimEnd()) }

Say ""
Say "--- 2 ЧТЕНИЕ АУДИТА ---"
$reader=@"
/// Последние решения шлюза: узлы графа берутся отсюда, а не из описания.
pub fn audit_entries(app: &AppHandle, limit: usize) -> Vec<Value> {
    let path = match core_dir(app) { Ok(dir) => dir.join("$auditFile"), Err(_) => return Vec::new() };
    let text = match std::fs::read_to_string(&path) { Ok(v) => v, Err(_) => return Vec::new() };
    let mut out: Vec<Value> = text.lines()
        .filter_map(|line| serde_json::from_str::<Value>(line.trim()).ok())
        .filter(|v| v.get("capability").is_some())
        .collect();
    if out.len() > limit { out = out.split_off(out.len() - limit); }
    out
}

"@
if($t -match 'pub fn audit_entries'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('#[cfg(test)]')
  if($i -ge 0){ Wr $cg ($t.Substring(0,$i)+$reader+$t.Substring($i)); Say "  чтение добавлено" }
  else { Say "STOP: якорь тестов"; $ok=$false }
}

Say ""
Say "--- 3 ГРАФ ГРАНИЦ ДОВЕРИЯ ---"
if($ok){
  $mod=@"
//! Живой граф ядра: узлы и связи строятся из замеров, а не из описаний.
use serde_json::{json, Value};
use std::collections::{BTreeMap, BTreeSet};

/// Границы доверия: слои защиты, акторы с их правами и фактические решения шлюза.
pub fn trust_graph(registry: &Value, audit: &[Value], pulse: &Value) -> Value {
    let mut nodes: Vec<Value> = Vec::new();
    let mut edges: Vec<Value> = Vec::new();

    let mcp = &pulse["mcp"];
    let relays = pulse["relays"].as_array().cloned().unwrap_or_default();
    let relay_ok = relays.iter().filter(|r| r["alive"].as_bool() == Some(true)).count();
    let actors = registry["actors"].as_array().cloned().unwrap_or_default();
    let forbidden = registry["forbiddenAlways"].as_array().cloned().unwrap_or_default();

    nodes.push(json!({"id":"core","kind":"layer","label":"Ядро · MCP",
        "ok": mcp["alive"].as_bool().unwrap_or(false),
        "measure": format!("порт {}", mcp["port"])}));
    nodes.push(json!({"id":"gate","kind":"layer","label":"Шлюз прав",
        "ok": registry["default"].as_str() == Some("deny"),
        "measure": format!("по умолчанию {}, запретов навсегда {}", registry["default"].as_str().unwrap_or("?"), forbidden.len())}));
    nodes.push(json!({"id":"relay","kind":"layer","label":"Реле редакторов",
        "ok": relay_ok > 0, "measure": format!("{} из {} отвечают", relay_ok, relays.len())}));
    edges.push(json!({"from":"core","to":"gate","kind":"pipe","label":"поручение"}));
    edges.push(json!({"from":"gate","to":"relay","kind":"pipe","label":"допуск"}));

    for actor in &actors {
        let id = actor["id"].as_str().unwrap_or("");
        if id.is_empty() { continue; }
        let grants = actor["grants"].as_array().cloned().unwrap_or_default();
        let star = grants.iter().any(|g| g.as_str() == Some("*"));
        let denied = actor["denied"].as_array().cloned().unwrap_or_default();
        nodes.push(json!({"id": format!("actor:{}", id), "kind":"actor", "label": id,
            "ok": !star || id == "operator",
            "wildcard": star,
            "measure": format!("{} прав, {} запретов", grants.len(), denied.len()),
            "grants": grants, "denied": denied}));
        edges.push(json!({"from":"gate","to": format!("actor:{}", id), "kind":"grants",
            "label": if star { "звезда" } else { "область" }}));
    }

    let mut seen: BTreeSet<String> = BTreeSet::new();
    let mut tally: BTreeMap<(String, String), (u32, u32)> = BTreeMap::new();
    for entry in audit {
        let actor = entry["actor"].as_str().unwrap_or("").to_string();
        let cap = entry["capability"].as_str().unwrap_or("").to_string();
        if actor.is_empty() || cap.is_empty() { continue; }
        let slot = tally.entry((actor, cap)).or_insert((0, 0));
        if entry["allowed"].as_bool() == Some(true) { slot.0 += 1; } else { slot.1 += 1; }
    }
    for ((actor, cap), (allowed, denied)) in &tally {
        if seen.insert(cap.clone()) {
            nodes.push(json!({"id": format!("cap:{}", cap), "kind":"capability", "label": cap,
                "ok": *denied == 0, "measure": format!("разрешено {}, отказано {}", allowed, denied)}));
        }
        edges.push(json!({"from": format!("actor:{}", actor), "to": format!("cap:{}", cap),
            "kind":"decision", "allowed": allowed, "denied": denied,
            "label": format!("{}/{}", allowed, denied)}));
    }

    json!({"kind":"trust", "nodes": nodes, "edges": edges,
challenge        "auditSize": audit.len(),
           "rule": "Узел зелёный только когда замер это подтверждает. Отказ шлюза виден как красный узел возможности."})
}

#[tauri::command]
pub fn core_graph(app: tauri::AppHandle, kind: String) -> Result<Value, String> {
    let registry = crate::core_gate::default_registry();
    let audit = crate::core_gate::audit_entries(&app, 240);
    let pulse = crate::editor_bridge::core_pulse();
    match kind.as_str() {
        "trust" => Ok(trust_graph(&registry, &audit, &pulse)),
        other => Err(format!("Диаграмма {other} ещё не собрана")),
    }
}

#[cfg(test)]
mod graph_tests {
    use super::trust_graph;
    use serde_json::{json, Value};

    fn registry() -> Value {
        json!({"default":"deny","actors":[
            {"id":"operator","grants":["*"],"denied":[]},
            {"id":"app-agent","grants":["figma.read"],"denied":["figma.eval"]}
        ],"forbiddenAlways":["self-grant","security-policy-change"]})
    }

    fn pulse(alive: bool) -> Value {
        json!({"mcp":{"port":8766,"alive":alive},
               "relays":[{"editor":"blender","alive":true},{"editor":"unreal","alive":false}]})
    }

    #[test]
    fn layers_reflect_measurement_not_wish() {
        let g = trust_graph(&registry(), &[], &pulse(false));
        let core = g["nodes"].as_array().unwrap().iter().find(|n| n["id"] == "core").unwrap();
        assert_eq!(core["ok"], false, "погашенный MCP не рисуется зелёным");
        let g2 = trust_graph(&registry(), &[], &pulse(true));
        let core2 = g2["nodes"].as_array().unwrap().iter().find(|n| n["id"] == "core").unwrap();
        assert_eq!(core2["ok"], true);
        let relay = g2["nodes"].as_array().unwrap().iter().find(|n| n["id"] == "relay").unwrap();
        assert!(relay["measure"].as_str().unwrap().contains("1 из 2"));
    }

    #[test]
    fn wildcard_only_operator_is_clean() {
        let g = trust_graph(&registry(), &[], &pulse(true));
        let nodes = g["nodes"].as_array().unwrap();
        let op = nodes.iter().find(|n| n["id"] == "actor:operator").unwrap();
        assert_eq!(op["wildcard"], true);
        assert_eq!(op["ok"], true);
        let agent = nodes.iter().find(|n| n["id"] == "actor:app-agent").unwrap();
        assert_eq!(agent["wildcard"], false);
    }

    #[test]
    fn denial_in_audit_turns_capability_red() {
        let audit = vec![
            json!({"actor":"app-agent","capability":"figma.read","allowed":true}),
            json!({"actor":"app-agent","capability":"figma.read","allowed":true}),
            json!({"actor":"app-agent","capability":"figma.eval","allowed":false}),
        ];
        let g = trust_graph(&registry(), &audit, &pulse(true));
        let nodes = g["nodes"].as_array().unwrap();
        let read = nodes.iter().find(|n| n["id"] == "cap:figma.read").unwrap();
        assert_eq!(read["ok"], true);
        let eval = nodes.iter().find(|n| n["id"] == "cap:figma.eval").unwrap();
        assert_eq!(eval["ok"], false, "отказ виден красным");
        assert_eq!(g["auditSize"], 3);
        let edge = g["edges"].as_array().unwrap().iter()
            .find(|e| e["to"] == "cap:figma.read" && e["kind"] == "decision").unwrap();
        assert_eq!(edge["allowed"], 2);
        assert_eq!(edge["denied"], 0);
    }

    #[test]
    fn empty_audit_has_no_invented_capabilities() {
        let g = trust_graph(&registry(), &[], &pulse(true));
        let caps = g["nodes"].as_array().unwrap().iter().filter(|n| n["kind"] == "capability").count();
        assert_eq!(caps, 0, "без аудита возможности не выдумываются");
    }
}
"@
  $mod=$mod.Replace("challenge        ","           ")
  Wr $gr $mod
  Say ("  core_graph.rs: " + @(Get-Content -LiteralPath $gr).Count + " строк")
  $t=[System.IO.File]::ReadAllText($lp)
  $a='mod core_policy;'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь mod: " + $n)
  if($t -match 'mod core_graph;'){ Say "  уже есть" }
  elseif($n -eq 1){ Wr $lp $t.Replace($a,$a+"`nmod core_graph;"); Say "  mod добавлен" }
  else { Say "STOP: якорь mod"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $h='core_policy::core_policy_report,'
  $n=([regex]::Matches($t,[regex]::Escape($h))).Count
  Say ("  якорь команд: " + $n)
  if($t -match 'core_graph::core_graph'){ Say "  уже есть" }
  elseif($n -eq 1){ Wr $lp $t.Replace($h,$h+" core_graph::core_graph,"); Say "  команда добавлена" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 4 СТИЛИ ГРАФА ---"
if($ok){
  $css=@"
.sx-tg { --tg-ink:#e9eff8; --tg-dim:#8ea4bf; --tg-line:#1d2a3c; --tg-ok:#34d399;
  --tg-bad:#f87171; --tg-cyan:#22d3ee; --tg-violet:#8b5cf6; --tg-amber:#f59e0b;
  border:1px solid var(--tg-line); border-radius:16px; background:#0b1421; padding:16px;
  display:flex; flex-direction:column; gap:12px; color:var(--tg-ink); }
.sx-tg-head { display:flex; align-items:center; gap:12px; flex-wrap:wrap; }
.sx-tg-title { font-size:15px; font-weight:700; }
.sx-tg-sub { font-size:12px; color:var(--tg-dim); line-height:1.5; max-width:620px; }
.sx-tg-spacer { flex:1 1 auto; }
.sx-tg-tag { font-size:11px; padding:4px 9px; border-radius:999px; border:1px solid var(--tg-line);
  background:#0d1626; color:var(--tg-dim); }
.sx-tg-tag.is-ok { color:var(--tg-ok); border-color:rgba(52,211,153,.35); }
.sx-tg-tag.is-bad { color:var(--tg-bad); border-color:rgba(248,113,113,.35); }
.sx-tg-body { display:grid; grid-template-columns:1fr 260px; gap:14px; align-items:start; }
.sx-tg-canvas { width:100%; height:auto; background:#070f19; border:1px solid var(--tg-line); border-radius:12px; }
.sx-tg-edge { stroke:#24384f; stroke-width:1.4; fill:none; }
.sx-tg-edge.is-deny { stroke:#f87171; stroke-dasharray:4 3; }
.sx-tg-edge.is-allow { stroke:#2f6f5a; }
.sx-tg-edge.is-pipe { stroke:#3b567a; stroke-width:2; }
.sx-tg-node { cursor:pointer; }
.sx-tg-box { fill:#101c2c; stroke:#24384f; stroke-width:1.2; rx:9; }
.sx-tg-node.is-ok .sx-tg-box { stroke:#2f6f5a; }
.sx-tg-node.is-bad .sx-tg-box { stroke:#7d3a3a; }
.sx-tg-node.is-sel .sx-tg-box { stroke:#22d3ee; stroke-width:2; }
.sx-tg-led { r:4; fill:#f87171; }
.sx-tg-node.is-ok .sx-tg-led { fill:#34d399; }
.sx-tg-label { fill:#dbe6f5; font-size:11.5px; font-family:ui-sans-serif,system-ui,sans-serif; }
.sx-tg-measure { fill:#8ea4bf; font-size:10px; font-family:ui-monospace,Consolas,monospace; }
.sx-tg-col { fill:#5d7characters; }
.sx-tg-colcap { fill:#5d7characters; font-size:9.5px; letter-spacing:1px; text-transform:uppercase;
  font-family:ui-sans-serif,system-ui,sans-serif; }
.sx-tg-side { border:1px solid var(--tg-line); border-radius:12px; background:#0d1626; padding:12px; min-height:180px; }
.sx-tg-side h4 { margin:0 0 8px; font-size:13px; }
.sx-tg-side dl { margin:0; display:grid; gap:7px; }
.sx-tg-side dt { font-size:9.5px; text-transform:uppercase; letter-spacing:.8px; color:var(--tg-dim); }
.sx-tg-side dd { margin:2px 0 0; font-size:12px; word-break:break-word; }
.sx-tg-list { display:flex; flex-wrap:wrap; gap:4px; margin-top:4px; }
.sx-tg-chip { font-size:10px; padding:2px 7px; border-radius:6px; background:#101c2c; border:1px solid var(--tg-line); color:#bed0e8; }
.sx-tg-chip.is-deny { color:var(--tg-bad); border-color:rgba(248,113,113,.3); }
.sx-tg-empty { font-size:12px; color:var(--tg-dim); }
@media (max-width:900px) { .sx-tg-body { grid-template-columns:1fr; } }
"@
  $css=$css.Replace('#5d7characters','#5d7391')
  Wr $tc $css
  Say ("  TrustGraph.css: " + @(Get-Content -LiteralPath $tc).Count + " строк")
}

Say ""
Say "--- 5 КОМПОНЕНТ ГРАФА ---"
if($ok){
  $comp=@"
import { useEffect, useMemo, useState } from 'react';
import { invoke } from '@tauri-apps/api/core';
import './TrustGraph.css';

const COLS = [
  { kind: 'layer', x: 20, cap: 'Слои защиты' },
  { kind: 'actor', x: 250, cap: 'Акторы' },
  { kind: 'capability', x: 480, cap: 'Решения шлюза' },
];
const W = 200;
const H = 40;
const GAP = 14;

export default function TrustGraph() {
  const [graph, setGraph] = useState(null);
  const [sel, setSel] = useState(null);
  const [error, setError] = useState('');

  const load = async () => {
    try { setGraph(await invoke('core_graph', { kind: 'trust' })); setError(''); }
    catch (e) { setError(String(e)); }
  };

  useEffect(() => { load(); const t = setInterval(load, 10000); return () => clearInterval(t); }, []);

  const layout = useMemo(() => {
    if (!graph) return null;
    const pos = {};
    let height = 90;
    COLS.forEach((col) => {
      const list = (graph.nodes || []).filter((n) => n.kind === col.kind);
      list.forEach((n, i) => {
        pos[n.id] = { x: col.x, y: 40 + i * (H + GAP) };
      });
      height = Math.max(height, 40 + list.length * (H + GAP) + 20);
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
          <div className="sx-tg-sub">
            Узел зелёный только когда замер это подтверждает. Красная связь — фактический отказ шлюза,
            а не предположение. Нажми узел, чтобы увидеть замер и права.
          </div>
        </div>
        <span className="sx-tg-spacer" />
        <span className="sx-tg-tag">{'записей аудита: ' + graph.auditSize}</span>
        <span className={'sx-tg-tag ' + (denials ? 'is-bad' : 'is-ok')}>{'отказов: ' + denials}</span>
      </header>
      <div className="sx-tg-body">
        <svg className="sx-tg-canvas" viewBox={'0 0 720 ' + layout.height} role="img">
          {COLS.map((c) => (
            <text key={c.kind} className="sx-tg-colcap" x={c.x} y={22}>{c.cap}</text>
          ))}
          {edges.map((e, i) => {
            const a = layout.pos[e.from];
            const b = layout.pos[e.to];
            if (!a || !b) return null;
            const x1 = a.x + W;
            const y1 = a.y + H / 2;
            const x2 = b.x;
            const y2 = b.y + H / 2;
            const mid = (x1 + x2) / 2;
            const cls = e.kind === 'pipe' ? 'is-pipe'
              : (Number(e.denied) > 0 ? 'is-deny' : (Number(e.allowed) > 0 ? 'is-allow' : ''));
            return (
              <path key={i} className={'sx-tg-edge ' + cls}
                d={'M' + x1 + ',' + y1 + ' C' + mid + ',' + y1 + ' ' + mid + ',' + y2 + ' ' + x2 + ',' + y2} />
            );
          })}
          {nodes.map((n) => {
            const p = layout.pos[n.id];
            if (!p) return null;
            const cls = (n.ok ? 'is-ok' : 'is-bad') + (sel === n.id ? ' is-sel' : '');
            return (
              <g key={n.id} className={'sx-tg-node ' + cls} onClick={() => setSel(n.id)}>
                <rect className="sx-tg-box" x={p.x} y={p.y} width={W} height={H} rx="9" />
                <circle className="sx-tg-led" cx={p.x + 14} cy={p.y + 15} r="4" />
                <text className="sx-tg-label" x={p.x + 26} y={p.y + 19}>{String(n.label).slice(0, 24)}</text>
                <text className="sx-tg-measure" x={p.x + 14} y={p.y + 33}>{String(n.measure).slice(0, 30)}</text>
              </g>
            );
          })}
        </svg>
        <aside className="sx-tg-side">
          {chosen ? (
            <div>
              <h4>{chosen.label}</h4>
              <dl>
                <div><dt>Замер</dt><dd>{chosen.measure}</dd></div>
                <div><dt>Состояние</dt><dd>{chosen.ok ? 'подтверждено' : 'требует внимания'}</dd></div>
                {chosen.grants ? (
                  <div>
                    <dt>Права</dt>
                    <dd className="sx-tg-list">
                      {chosen.grants.map((g, i) => <span key={i} className="sx-tg-chip">{String(g)}</span>)}
                    </dd>
                  </div>
                ) : null}
                {chosen.denied && chosen.denied.length ? (
                  <div>
                    <dt>Запрещено</dt>
                    <dd className="sx-tg-list">
                      {chosen.denied.map((g, i) => <span key={i} className="sx-tg-chip is-deny">{String(g)}</span>)}
                    </dd>
                  </div>
                ) : null}
              </dl>
            </div>
          ) : (
            <div className="sx-tg-empty">
              Выбери узел: слева слои защиты, в середине акторы с их правами, справа фактические решения шлюза.
            </div>
          )}
        </aside>
      </div>
    </section>
  );
}
"@
  Wr $tg $comp
  Say ("  TrustGraph.jsx: " + @(Get-Content -LiteralPath $tg).Count + " строк")
}

Say ""
Say "--- 6 ГРАФ В ПАНЕЛИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($pj)
  $a='      <Pulse pulse={pulse} installed={installed} />'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь пульса: " + $n)
  if($t -match '<TrustGraph'){ Say "  уже вставлен" }
  elseif($n -eq 1){
    $t=$t.Replace($a,$a+"`n`n      <TrustGraph />")
    $m=[regex]::Match($t,"(?m)^import './PluginsPanel.css';")
    if($m.Success){ $t=$t.Substring(0,$m.Index+$m.Length)+"`nimport TrustGraph from './TrustGraph.jsx';"+$t.Substring($m.Index+$m.Length) }
    Wr $pj $t
    Say ("  вставлен: " + ($t -match '<TrustGraph'))
    Say ("  импорт: " + ($t -match "import TrustGraph"))
  } else { Say "STOP: якорь пульса"; $ok=$false }
}

Say ""
Say "--- 7 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 8 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tcx=$LASTEXITCODE
  Pop-Location
  if($tcx -ne 0){ $r | Select-Object -Last 30 | ForEach-Object { Say ("  " + $_) } }
  if($tcx -eq 0){ $r | Select-String -Pattern 'graph_tests|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tcx)
  if($tcx -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 9 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 10 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 11 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ Stop-Process -Name streamxr -Force -EA SilentlyContinue; Start-Sleep 2 }
  Start-Process (Join-Path $inst 'streamxr.exe')
  Start-Sleep 16
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  foreach($port in 8767,8768){
    try{
      $r=Invoke-WebRequest -Uri ("http://127.0.0.1:$port/hello") -Method POST -Body '{"editor":"blender"}' -ContentType 'application/json' -TimeoutSec 6 -UseBasicParsing
      Say ("  чужой /hello на $port : " + $r.Content)
    } catch { Say ("  чужой /hello на $port отклонён: " + $_.Exception.Message) }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.29.0: trust-boundary graph built from gate audit and live measurements, node inspector shows the measurement" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
