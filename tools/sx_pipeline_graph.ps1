$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.34.0'
$log="$env:USERPROFILE\Desktop\sx_pipeline_graph.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX PIPELINE GRAPH 0.34.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$gr="$src\core_graph.rs"; $tg="$ui\TrustGraph.jsx"; $sc="$ui\StreamCorePanel.jsx"; $pj="$ui\PluginsPanel.jsx"
Bk $gr; Bk $tg; Bk $sc; Bk $pj

Say "--- 1 КОНТРАКТ ЖУРНАЛА ---"
$rs=@(Get-ChildItem -LiteralPath $src -Recurse -File -Filter '*.rs')
foreach($x in $rs){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  $m=[regex]::Match($t,'(?s)pub (async )?fn journal_read\(.*?\n\}')
  if($m.Success){
    Say ("  === " + $x.Name + " ===")
    foreach($l in ($m.Value -split "`n")){ $s=$l; if($s.Length -gt 160){$s=$s.Substring(0,160)}; Say ("  " + $s.TrimEnd()) }
  }
  $m2=[regex]::Match($t,'(?s)pub (async )?fn journal_append\(.*?\n\}')
  if($m2.Success){
    Say ("  === append в " + $x.Name + " ===")
    foreach($l in ($m2.Value -split "`n")){ $s=$l; if($s.Length -gt 160){$s=$s.Substring(0,160)}; Say ("  " + $s.TrimEnd()) }
  }
}
Say "  --- фактические записи журнала ---"
$jf=@(Get-ChildItem -LiteralPath "$inst\data" -Recurse -File -Filter '*journal*' -EA SilentlyContinue | Select-Object -First 3)
foreach($f in $jf){
  Say ("  файл: " + $f.FullName + "  " + [math]::Round($f.Length/1KB,1) + " KB")
  Get-Content -LiteralPath $f.FullName -Tail 6 -Encoding UTF8 | ForEach-Object { $s=$_; if($s.Length -gt 200){$s=$s.Substring(0,200)}; Say ("    " + $s) }
}

Say ""
Say "--- 2 ГДЕ ЖИВЁТ ЯДРО СТРИМ ---"
$t=[System.IO.File]::ReadAllText($sc)
Say ("  StreamCorePanel строк: " + @(Get-Content -LiteralPath $sc).Count)
$m=[regex]::Match($t,'(?m)^\s*return \(')
Say ("  return найден: " + $m.Success)
if($m.Success){
  $l=Get-Content -LiteralPath $sc -Encoding UTF8
  $n=($t.Substring(0,$m.Index) -split "`n").Count
  for($i=$n-1;$i -le [Math]::Min($n+8,$l.Count-1);$i++){ $s=$l[$i]; if($s.Length -gt 150){$s=$s.Substring(0,150)}; Say ("  " + ($i+1) + ": " + $s) }
}

Say ""
Say "--- 3 ГРАФ ПАЙПЛАЙНА ИЗ ЖУРНАЛА ---"
$pg=@"

/// Пайплайн поручения: этапы и переходы берутся из журнала, длительность — из фактических замеров.
pub fn pipeline_graph(entries: &[Value]) -> Value {
    let field = |e: &Value, keys: &[&str]| -> String {
        for k in keys {
            if let Some(v) = e.get(*k) {
                if let Some(s) = v.as_str() { return s.to_string(); }
                if !v.is_null() { return v.to_string(); }
            }
        }
        String::new()
    };
    let number = |e: &Value, keys: &[&str]| -> u64 {
        for k in keys {
            if let Some(v) = e.get(*k) {
                if let Some(n) = v.as_u64() { return n; }
                if let Some(n) = v.as_f64() { return n as u64; }
            }
        }
        0
    };
    let mut order: Vec<String> = Vec::new();
    let mut tally: BTreeMap<String, (u32, u64, u32)> = BTreeMap::new();
    let mut flows: BTreeMap<(String, String), (u32, u64)> = BTreeMap::new();
    let mut previous: BTreeMap<String, String> = BTreeMap::new();
    for entry in entries {
        let kind = field(entry, &["kind", "event", "type", "phase"]);
        if kind.is_empty() { continue; }
        let turn = field(entry, &["turn", "turnId", "turn_id"]);
        let ms = number(entry, &["ms", "duration", "elapsed"]);
        let level = field(entry, &["level", "status"]);
        if !order.contains(&kind) { order.push(kind.clone()); }
        let slot = tally.entry(kind.clone()).or_insert((0, 0, 0));
        slot.0 += 1;
        slot.1 += ms;
        if level.eq_ignore_ascii_case("error") || level.eq_ignore_ascii_case("fail") { slot.2 += 1; }
        if !turn.is_empty() {
            if let Some(prev) = previous.get(&turn) {
                if prev != &kind {
                    let f = flows.entry((prev.clone(), kind.clone())).or_insert((0, 0));
                    f.0 += 1;
                    f.1 += ms;
                }
            }
            previous.insert(turn, kind.clone());
        }
    }
    let mut nodes: Vec<Value> = Vec::new();
    for kind in &order {
        let (count, total, errors) = tally.get(kind).cloned().unwrap_or((0, 0, 0));
        let avg = if count > 0 { total / count as u64 } else { 0 };
        nodes.push(json!({
            "id": format!("stage:{}", kind), "kind": "stage", "label": kind,
            "ok": errors == 0,
            "measure": format!("{} раз, среднее {} мс", count, avg),
            "count": count, "totalMs": total, "errors": errors,
        }));
    }
    let mut edges: Vec<Value> = Vec::new();
    for ((from, to), (count, ms)) in &flows {
        edges.push(json!({
            "from": format!("stage:{}", from), "to": format!("stage:{}", to),
            "kind": "flow", "allowed": count, "denied": 0,
            "label": format!("{}x {} мс", count, ms),
        }));
    }
    json!({"kind":"pipeline", "nodes": nodes, "edges": edges, "auditSize": entries.len()})
}
"@
$t=[System.IO.File]::ReadAllText($gr)
if($t -match 'pub fn pipeline_graph'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('#[tauri::command]')
  if($i -ge 0){ Wr $gr ($t.Substring(0,$i)+$pg+"`n"+$t.Substring($i)); Say "  функция добавлена" }
  else { Say "STOP: якорь команды"; $ok=$false }
}

Say ""
Say "--- 4 КОМАНДА ПРИНИМАЕТ ЗАПИСИ ЖУРНАЛА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($gr)
  $a='pub async fn core_graph(app: tauri::AppHandle, kind: String) -> Result<Value, String> {'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь сигнатуры: " + $n)
  if($t -match 'entries: Option<Value>'){ Say "  уже принимает" }
  elseif($n -eq 1){
    $t=$t.Replace($a,'pub async fn core_graph(app: tauri::AppHandle, kind: String, entries: Option<Value>) -> Result<Value, String> {')
    $a2='            "trust" => Ok(trust_graph(&registry, &audit, &pulse)),'
    $n2=([regex]::Matches($t,[regex]::Escape($a2))).Count
    Say ("  якорь ветки trust: " + $n2)
    if($n2 -eq 1){
      $add=@"
            "trust" => Ok(trust_graph(&registry, &audit, &pulse)),
            "pipeline" => {
                let list = entries.and_then(|v| v.as_array().cloned()).unwrap_or_default();
                Ok(pipeline_graph(&list))
            }
"@
      Wr $gr $t.Replace($a2,$add.TrimEnd())
      Say "  ветка pipeline добавлена"
    } else { Say "STOP: якорь trust"; $ok=$false }
  } else { Say "STOP: якорь сигнатуры"; $ok=$false }
}

Say ""
Say "--- 5 ТЕСТЫ ПАЙПЛАЙНА ---"
if($ok){
  $tests=@"

    #[test]
    fn pipeline_measures_stages_and_errors() {
        let entries = vec![
            json!({"turn":"t1","kind":"request","ms":0}),
            json!({"turn":"t1","kind":"analysis","ms":98000}),
            json!({"turn":"t1","kind":"exec","ms":4,"level":"ERROR"}),
            json!({"turn":"t1","kind":"exec","ms":15847,"level":"OK"}),
        ];
        let g = super::pipeline_graph(&entries);
        let nodes = g["nodes"].as_array().unwrap();
        assert_eq!(nodes.len(), 3);
        let exec = nodes.iter().find(|n| n["label"] == "exec").unwrap();
        assert_eq!(exec["count"], 2);
        assert_eq!(exec["errors"], 1);
        assert_eq!(exec["ok"], false);
        let analysis = nodes.iter().find(|n| n["label"] == "analysis").unwrap();
        assert!(analysis["measure"].as_str().unwrap().contains("98000"));
        assert_eq!(g["edges"].as_array().unwrap().len(), 2);
    }

    #[test]
    fn pipeline_tolerates_other_key_names() {
        let entries = vec![
            json!({"turnId":"a","event":"plan","duration":120}),
            json!({"turnId":"a","event":"exec","duration":300}),
        ];
        let g = super::pipeline_graph(&entries);
        assert_eq!(g["nodes"].as_array().unwrap().len(), 2);
        assert_eq!(g["edges"].as_array().unwrap().len(), 1);
    }

    #[test]
    fn empty_journal_invents_nothing() {
        let g = super::pipeline_graph(&[]);
        assert_eq!(g["nodes"].as_array().unwrap().len(), 0);
        assert_eq!(g["auditSize"], 0);
    }
"@
  $t=[System.IO.File]::ReadAllText($gr)
  if($t -match 'fn pipeline_measures_stages_and_errors'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $gr ($t.Substring(0,$i)+$tests+"`n}"+$t.Substring($i+1))
    Say "  3 теста добавлены"
  }
}

Say ""
Say "--- 6 ГРАФ СТАНОВИТСЯ УНИВЕРСАЛЬНЫМ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($tg)
  $t=$t.Replace("export default function TrustGraph() {","export default function TrustGraph({ kind = 'trust', title = 'Границы доверия', subtitle = 'Зелёный узел — подтверждённый замер. Красная связь — фактический отказ шлюза. Нажми узел, чтобы увидеть замер и права.', entries = null }) {")
  $t=$t.Replace("setGraph(await invoke('core_graph', { kind: 'trust' }));","setGraph(await invoke('core_graph', { kind, entries }));")
  $t=$t.Replace("}, []);","}, [kind]);")
  $old=@"
const COLS = [
  { kind: 'layer', x: 16, cap: 'СЛОИ ЗАЩИТЫ' },
  { kind: 'actor', x: 246, cap: 'АКТОРЫ' },
  { kind: 'capability', x: 476, cap: 'РЕШЕНИЯ ШЛЮЗА' },
];
"@
  if($t -match 'const COLS'){
    $t=[regex]::Replace($t,'(?s)const COLS = \[.*?\];','')
    Say "  фиксированные колонки убраны"
  }
  $anchor='  const layout = useMemo(() => {'
  $n=([regex]::Matches($t,[regex]::Escape($anchor))).Count
  Say ("  якорь layout: " + $n)
  if($n -eq 1){
    $cols=@"
  const cols = useMemo(() => {
    const seen = [];
    ((graph && graph.nodes) || []).forEach((n) => { if (seen.indexOf(n.kind) < 0) seen.push(n.kind); });
    return seen.map((k, i) => ({ kind: k, x: 16 + i * 230, cap: String(k).toUpperCase() }));
  }, [graph]);

  const layout = useMemo(() => {
"@
    $t=$t.Replace($anchor,$cols.TrimEnd())
    $t=$t.Replace('    COLS.forEach((col) => {','    cols.forEach((col) => {')
    $t=$t.Replace('  }, [graph]);','  }, [graph, cols]);')
    $t=$t.Replace('{COLS.map((c) =>','{cols.map((c) =>')
    $t=$t.Replace("viewBox={'0 0 700 ' + layout.height}","viewBox={'0 0 ' + (32 + Math.max(1, cols.length) * 230) + ' ' + layout.height}")
    $t=$t.Replace('<div className="sx-tg-title">Границы доверия</div>','<div className="sx-tg-title">{title}</div>')
    $t=$t.Replace('<div className="sx-tg-sub">Зелёный узел — подтверждённый замер. Красная связь — фактический отказ шлюза. Нажми узел, чтобы увидеть замер и права.</div>','<div className="sx-tg-sub">{subtitle}</div>')
    Wr $tg $t
    Say ("  колонок из данных: " + ($t -match 'const cols = useMemo'))
    Say ("  COLS больше нет: " + (-not ($t -match 'COLS')))
    Say ("  kind передаётся: " + ($t -match "invoke\('core_graph', \{ kind, entries \}\)"))
  } else { Say "STOP: якорь layout"; $ok=$false }
}

Say ""
Say "--- 7 ГРАФЫ В ЯДРЕ СТРИМ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($sc)
  $m=[regex]::Match($t,'(?m)^([ \t]*)return \(\r?\n[ \t]*<')
  Say ("  якорь return: " + $m.Success)
  if($t -match '<TrustGraph'){ Say "  уже вставлено" }
  elseif($m.Success){
    $lineEnd=$t.IndexOf("`n",$m.Index)
    $indent=$m.Groups[1].Value+'  '
    $ins="`n"+$indent+"<TrustGraph />`n"+$indent+"<TrustGraph kind='pipeline' title='Пайплайн поручения' subtitle='Этапы и переходы из журнала хода. Среднее время показывает, где стоят секунды.' />"
    $t=$t.Substring(0,$lineEnd)+$ins+$t.Substring($lineEnd)
    $mi=[regex]::Match($t,'(?m)^import ')
    if($mi.Success){ $t=$t.Substring(0,$mi.Index)+"import TrustGraph from './TrustGraph.jsx';`n"+$t.Substring($mi.Index) }
    Wr $sc $t
    Say ("  вставлено в ядро: " + ($t -match '<TrustGraph'))
    $p=[System.IO.File]::ReadAllText($pj)
    if($p -match '<TrustGraph'){
      $p=[regex]::Replace($p,'(?m)^[ \t]*<TrustGraph[^\r\n]*\r?\n','')
      $p=[regex]::Replace($p,"(?m)^import TrustGraph[^\r\n]*\r?\n",'')
      Wr $pj $p
      Say "  из плагинов убрано — дубля нет"
    }
  } else { Say "  якорь не найден — графы остаются в плагинах" }
}

Say ""
Say "--- 8 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -eq 0){
    Push-Location frontend\src-tauri
    $r=& cargo test --offline --lib 2>&1
    $tc=$LASTEXITCODE
    Pop-Location
    if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
    if($tc -eq 0){ $r | Select-String -Pattern 'graph_tests|test result' | ForEach-Object { Say ("  " + $_) } }
    Say ("  тесты exit: " + $tc)
    if($tc -ne 0){ $ok=$false }
  } else { $ok=$false }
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
$o = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$o | Select-String -Pattern 'core:|controller:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 11 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe'); Start-Sleep 14 }
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.0: request pipeline graph from journal timings, graph renderer derives columns from data, graphs live in core panel" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
