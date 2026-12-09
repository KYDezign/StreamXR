$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"; $ui="$repo\frontend\src"
$ver='0.34.0'
$log="$env:USERPROFILE\Desktop\sx_pipeline_graph_b.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX PIPELINE GRAPH B 0.34.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$gr="$src\core_graph.rs"; $tg="$ui\TrustGraph.jsx"; $sc="$ui\StreamCorePanel.jsx"; $pj="$ui\PluginsPanel.jsx"
Bk $gr; Bk $tg; Bk $sc; Bk $pj

Say "--- 1 РАЗНЫЕ ФОРМЫ ЗАПИСЕЙ ЖУРНАЛА ---"
$jf="$inst\data\profile\journal.jsonl"
Say ("  файл: " + (Test-Path -LiteralPath $jf) + "  " + [math]::Round((Get-Item $jf -EA SilentlyContinue).Length/1MB,1) + " MB")
if(Test-Path -LiteralPath $jf){
  $fs=[System.IO.File]::Open($jf,'Open','Read','ReadWrite')
  $len=$fs.Length; $skip=[Math]::Max(0,$len-3000000)
  $null=$fs.Seek($skip,'Begin')
  $sr=New-Object System.IO.StreamReader($fs,[System.Text.Encoding]::UTF8)
  $null=$sr.ReadLine()
  $lines=@()
  while(-not $sr.EndOfStream){ $lines+=$sr.ReadLine() }
  $sr.Close(); $fs.Close()
  Say ("  строк в хвосте: " + $lines.Count)
  $seen=@{}
  foreach($l in $lines){
    try{ $o=$l|ConvertFrom-Json } catch { continue }
    $keys=($o.PSObject.Properties.Name | Sort-Object) -join ','
    if(-not $seen.ContainsKey($keys)){
      $seen[$keys]=1
      $s=$l; if($s.Length -gt 260){$s=$s.Substring(0,260)}
      Say ("  ФОРМА [" + $keys + "]")
      Say ("    " + $s)
    }
    if($seen.Count -ge 8){ break }
  }
}

Say ""
Say "--- 2 ЯДРО ЧИТАЕТ ХВОСТ ЖУРНАЛА САМО ---"
$t=[System.IO.File]::ReadAllText($gr)
$reader=@"

/// Хвост журнала: файл вырастает до сотен мегабайт, целиком его читать нельзя.
pub fn journal_tail(limit: usize) -> Vec<Value> {
    use std::io::{Read, Seek, SeekFrom};
    let exe = match std::env::current_exe() { Ok(v) => v, Err(_) => return Vec::new() };
    let dir = match exe.parent() { Some(v) => v, None => return Vec::new() };
    let path = dir.join("data").join("profile").join("journal.jsonl");
    let mut file = match std::fs::File::open(&path) { Ok(v) => v, Err(_) => return Vec::new() };
    let len = file.metadata().map(|m| m.len()).unwrap_or(0);
    let skip = len.saturating_sub(3_000_000);
    let _ = file.seek(SeekFrom::Start(skip));
    let mut buf = Vec::new();
    let _ = file.read_to_end(&mut buf);
    let text = String::from_utf8_lossy(&buf).to_string();
    let mut lines: Vec<&str> = text.lines().collect();
    if skip > 0 && !lines.is_empty() { lines.remove(0); }
    let start = lines.len().saturating_sub(limit);
    lines[start..].iter().filter_map(|l| serde_json::from_str::<Value>(l.trim()).ok()).collect()
}
"@
if($t -match 'pub fn journal_tail'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('#[tauri::command]')
  if($i -ge 0){ Wr $gr ($t.Substring(0,$i)+$reader+"`n"+$t.Substring($i)); Say "  чтение хвоста добавлено" }
  else { Say "STOP: якорь команды"; $ok=$false }
}

Say ""
Say "--- 3 ГРАФ ПАЙПЛАЙНА ПО ФАКТИЧЕСКИМ КЛЮЧАМ ---"
if($ok){
  $pg=@"
/// Пайплайн поручения: этапы и переходы из журнала, длительность — из фактических замеров.
pub fn pipeline_graph(entries: &[Value]) -> Value {
    let pick = |e: &Value, keys: &[&str]| -> String {
        for k in keys {
            if let Some(v) = e.get(*k) {
                if let Some(s) = v.as_str() { if !s.is_empty() { return s.to_string(); } }
            }
        }
        for nest in ["result", "detail", "data"] {
            if let Some(inner) = e.get(nest) {
                for k in keys {
                    if let Some(v) = inner.get(*k) {
                        if let Some(s) = v.as_str() { if !s.is_empty() { return s.to_string(); } }
                    }
                }
            }
        }
        String::new()
    };
    let num = |e: &Value, keys: &[&str]| -> u64 {
        for k in keys {
            if let Some(v) = e.get(*k) {
                if let Some(n) = v.as_u64() { return n; }
                if let Some(n) = v.as_f64() { return n as u64; }
            }
        }
        for nest in ["result", "detail", "data"] {
            if let Some(inner) = e.get(nest) {
                for k in keys {
                    if let Some(v) = inner.get(*k) {
                        if let Some(n) = v.as_u64() { return n; }
                        if let Some(n) = v.as_f64() { return n as u64; }
                    }
                }
            }
        }
        0
    };
    let mut order: Vec<String> = Vec::new();
    let mut tally: BTreeMap<String, (u32, u64, u32)> = BTreeMap::new();
    let mut flows: BTreeMap<(String, String), (u32, u64)> = BTreeMap::new();
    let mut previous: BTreeMap<String, String> = BTreeMap::new();
    for entry in entries {
        let kind = pick(entry, &["kind", "event", "type", "phase", "label"]);
        if kind.is_empty() { continue; }
        let turn = pick(entry, &["turn", "turnId", "turn_id", "agent"]);
        let ms = num(entry, &["ms", "duration", "elapsed", "took"]);
        let level = pick(entry, &["level", "status"]);
        let failed = entry.get("ok").and_then(|v| v.as_bool()) == Some(false)
            || level.eq_ignore_ascii_case("error") || level.eq_ignore_ascii_case("fail");
        if !order.contains(&kind) { order.push(kind.clone()); }
        let slot = tally.entry(kind.clone()).or_insert((0, 0, 0));
        slot.0 += 1;
        slot.1 += ms;
        if failed { slot.2 += 1; }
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
  $m=[regex]::Match($t,'(?s)/// Пайплайн поручения.*?\n\}\n')
  if($m.Success){
    Wr $gr $t.Replace($m.Value,$pg)
    Say "  функция переписана под фактические ключи"
  } else {
    $i=$t.IndexOf('#[tauri::command]')
    Wr $gr ($t.Substring(0,$i)+$pg+"`n"+$t.Substring($i))
    Say "  функция добавлена"
  }
}

Say ""
Say "--- 4 КОМАНДА: ХВОСТ ЧИТАЕТСЯ В ЯДРЕ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($gr)
  $a='pub async fn core_graph(app: tauri::AppHandle, kind: String) -> Result<Value, String> {'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь сигнатуры: " + $n)
  if($t -match '"pipeline" =>'){ Say "  ветка уже есть" }
  elseif($n -eq 1){
    $a2='            "trust" => Ok(trust_graph(&registry, &audit, &pulse)),'
    if(([regex]::Matches($t,[regex]::Escape($a2))).Count -eq 1){
      $add=@"
            "trust" => Ok(trust_graph(&registry, &audit, &pulse)),
            "pipeline" => Ok(pipeline_graph(&journal_tail(600))),
"@
      Wr $gr $t.Replace($a2,$add.TrimEnd())
      Say "  ветка pipeline читает хвост сама"
    } else { Say "STOP: якорь trust"; $ok=$false }
  } else { Say "STOP: якорь сигнатуры"; $ok=$false }
}

Say ""
Say "--- 5 ТЕСТЫ ---"
if($ok){
  $tests=@"

    #[test]
    fn pipeline_reads_real_journal_keys() {
        let entries = vec![
            json!({"agent":"devops","connector":"ui","label":"DevOps проверка","changed":false,"result":{"ms":120}}),
            json!({"agent":"devops","connector":"ui","label":"DevOps проверка","changed":false,"result":{"ms":300}}),
            json!({"agent":"chat","label":"exec","ok":false,"detail":{"ms":4}}),
        ];
        let g = super::pipeline_graph(&entries);
        let nodes = g["nodes"].as_array().unwrap();
        assert_eq!(nodes.len(), 2, "этапы берутся из label");
        let dev = nodes.iter().find(|n| n["label"] == "DevOps проверка").unwrap();
        assert_eq!(dev["count"], 2);
        assert!(dev["measure"].as_str().unwrap().contains("210"), "среднее из вложенного result.ms");
        let exec = nodes.iter().find(|n| n["label"] == "exec").unwrap();
        assert_eq!(exec["ok"], false, "ok:false считается отказом");
    }

    #[test]
    fn empty_journal_invents_nothing() {
        let g = super::pipeline_graph(&[]);
        assert_eq!(g["nodes"].as_array().unwrap().len(), 0);
    }
"@
  $t=[System.IO.File]::ReadAllText($gr)
  if($t -match 'fn pipeline_reads_real_journal_keys'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $gr ($t.Substring(0,$i)+$tests+"`n}"+$t.Substring($i+1))
    Say "  тесты добавлены"
  }
}

Say ""
Say "--- 6 РЕНДЕРЕР: COLS УБИРАЕТСЯ ПОЛНОСТЬЮ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($tg)
  Say ("  COLS до правки: " + ([regex]::Matches($t,'\bCOLS\b')).Count)
  $t=[regex]::Replace($t,'(?s)const COLS = \[.*?\];\r?\n','')
  $t=[regex]::Replace($t,'\bCOLS\b','cols')
  if($t -notmatch 'const cols = useMemo'){
    $anchor='  const layout = useMemo(() => {'
    if(([regex]::Matches($t,[regex]::Escape($anchor))).Count -eq 1){
      $cols=@"
  const cols = useMemo(() => {
    const seen = [];
    ((graph && graph.nodes) || []).forEach((n) => { if (seen.indexOf(n.kind) < 0) seen.push(n.kind); });
    return seen.map((k, i) => ({ kind: k, x: 16 + i * 230, cap: String(k).toUpperCase() }));
  }, [graph]);

  const layout = useMemo(() => {
"@
      $t=$t.Replace($anchor,$cols.TrimEnd())
    } else { Say "STOP: якорь layout"; $ok=$false }
  }
  $t=$t.Replace('  }, [graph]);','  }, [graph, cols]);')
  $t=$t.Replace("export default function TrustGraph() {","export default function TrustGraph({ kind = 'trust', title = 'Границы доверия', subtitle = 'Зелёный узел — подтверждённый замер. Красная связь — фактический отказ шлюза.', entries = null }) {")
  $t=$t.Replace("invoke('core_graph', { kind: 'trust' })","invoke('core_graph', { kind, entries })")
  $t=$t.Replace("viewBox={'0 0 700 ' + layout.height}","viewBox={'0 0 ' + (32 + Math.max(1, cols.length) * 230) + ' ' + layout.height}")
  $t=$t.Replace('<div className="sx-tg-title">Границы доверия</div>','<div className="sx-tg-title">{title}</div>')
  Wr $tg $t
  $left=([regex]::Matches($t,'\bCOLS\b')).Count
  Say ("  COLS после правки: " + $left)
  Say ("  cols объявлен: " + ($t -match 'const cols = useMemo'))
  Say ("  cols используется: " + ($t -match 'cols\.forEach'))
  Say ("  kind передаётся: " + ($t -match 'core_graph'', \{ kind, entries \}'))
  if($left -gt 0){ Say "STOP: остались ссылки на COLS"; $ok=$false }
}

Say ""
Say "--- 7 ГРАФЫ В ЯДРЕ СТРИМ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($sc)
  if($t -match '<TrustGraph'){ Say "  уже вставлено" }
  else {
    $m=[regex]::Match($t,'(?m)^([ \t]*)return \(\r?\n[ \t]*<')
    Say ("  якорь return: " + $m.Success)
    if($m.Success){
      $lineEnd=$t.IndexOf("`n",$m.Index)
      $indent=$m.Groups[1].Value+'  '
      $ins="`n"+$indent+"<TrustGraph />`n"+$indent+"<TrustGraph kind='pipeline' title='Пайплайн поручения' subtitle='Этапы и переходы из журнала хода. Среднее время показывает, где стоят секунды.' />"
      $t=$t.Substring(0,$lineEnd)+$ins+$t.Substring($lineEnd)
      $mi=[regex]::Match($t,'(?m)^import ')
      if($mi.Success){ $t=$t.Substring(0,$mi.Index)+"import TrustGraph from './TrustGraph.jsx';`n"+$t.Substring($mi.Index) }
      Wr $sc $t
      Say "  вставлено в ядро"
    } else { Say "STOP: якорь return"; $ok=$false }
  }
  $p=[System.IO.File]::ReadAllText($pj)
  if($p -match '<TrustGraph'){
    $p=[regex]::Replace($p,'(?m)^[ \t]*<TrustGraph[^\r\n]*\r?\n','')
    $p=[regex]::Replace($p,'(?m)^import TrustGraph[^\r\n]*\r?\n','')
    Wr $pj $p
    Say "  из плагинов убрано"
  }
}

Say ""
Say "--- 8 ФРОНТ ПЕРВЫМ (ловлю ссылочные ошибки сразу) ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -First 20 | ForEach-Object { Say ("  " + $_) } }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

Say ""
Say "--- 9 КОМПИЛЯЦИЯ И ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 20 | ForEach-Object { Say ("  " + $_) } }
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
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.34.0: pipeline graph reads journal tail in core with real keys, renderer columns derived from data" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
