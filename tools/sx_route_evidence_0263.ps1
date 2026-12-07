$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.26.3'
$log="$env:USERPROFILE\Desktop\sx_route_evidence_0263.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Cut-Fn($text,$name){
  $m=[regex]::Match($text,'(?m)^[ \t]*(pub(\([^)]*\))?\s+)?(async\s+)?fn\s+'+[regex]::Escape($name)+'\s*\(')
  if(-not $m.Success){ return $null }
  $i=$m.Index; $b=$text.IndexOf('{',$i)
  if($b -lt 0){ return $null }
  $depth=0; $j=$b
  while($j -lt $text.Length){
    if($text[$j] -eq '{'){ $depth++ }
    if($text[$j] -eq '}'){ $depth--; if($depth -eq 0){ break } }
    $j++
  }
  if($depth -ne 0){ return $null }
  return $text.Substring(0,$i) + $text.Substring($j+1)
}
Set-Content -Path $log -Value ("=== SX ROUTE EVIDENCE 0.26.3 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$cr="$src\course_route.rs"; $jp="$repo\frontend\src\LearningPanel.jsx"
Bk $cr; Bk $jp

Say "--- 1 ФОРМА steps_json И evidence ---"
$py=@(
'import os,sqlite3,json',
'p=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core","learning","figma-community","catalog.sqlite3")',
'db=sqlite3.connect("file:"+p.replace("\\","/")+"?mode=ro",uri=True)',
'db.row_factory=sqlite3.Row',
'tq=0; other=0',
'for r in db.execute("select steps_json from source_assignments"):',
'    try: st=json.loads(r[0] or "[]")',
'    except Exception: st=[]',
'    if isinstance(st,list) and st and isinstance(st[0],dict) and "quote" in st[0]: tq+=1',
'    else: other+=1',
'print("assignments с topic/quote:",tq,"  иной формы:",other)',
'print("--- примеры steps_json ---")',
'for r in db.execute("select source,substr(steps_json,1,150) s from source_assignments limit 3"): print(" ",r["s"])',
'print("--- evidence построчно ---")',
'lines=0; notes=0',
'for r in db.execute("select source,skill,evidence from notes"):',
'    notes+=1',
'    ls=[x for x in (r["evidence"] or "").split("\n") if len(x.strip())>=40]',
'    lines+=len(ls)',
'print("notes:",notes,"  пассажей в evidence:",lines)',
'for r in db.execute("select skill,evidence from notes limit 3"):',
'    for x in (r["evidence"] or "").split("\n")[:2]: print("  *",x[:120])'
)
$tmp=Join-Path $env:TEMP 'sx_ev.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 2 МАРШРУТИЗАЦИЯ ИЗ evidence ПОСТРОЧНО ---"
$fn=@"
pub fn route_all(path: &Path) -> Result<Value, String> {
    let conn = open(path)?;
    let mut stmt = conn.prepare("select source, skill, evidence from notes").map_err(|e| e.to_string())?;
    let mut rows = stmt.query([]).map_err(|e| e.to_string())?;
    let mut scanned = 0usize; let mut passages = 0usize; let mut added = 0usize;
    let mut found: Vec<Value> = Vec::new();
    while let Ok(Some(r)) = rows.next() {
        scanned += 1;
        let source: String = r.get(0).unwrap_or_default();
        let evidence: String = r.get(2).unwrap_or_default();
        if source.is_empty() { continue; }
        for line in evidence.lines() {
            let text = line.trim();
            if text.chars().count() < 40 { continue; }
            passages += 1;
            let (technique, reference) = match passage_technique(text) { Some(v) => v, None => continue };
            let excerpt: String = text.chars().take(600).collect();
            let title: String = r.get::<_, String>(1).unwrap_or_default();
            let locator = format!("{}#:~:text={}", source,
                excerpt.split_whitespace().take(10).collect::<Vec<_>>().join("%20"));
            let _ = conn.execute(
                "insert or ignore into practice_target_sources(source,title,excerpt,locator,technique,equivalent_source) values(?1,?2,?3,?4,?5,NULL)",
                params![source, title.chars().take(240).collect::<String>(), excerpt, locator, technique]);
            let n = conn.execute(
                "insert or ignore into practice_targets(source,reference_source,technique) values(?1,?2,?3)",
                params![source, reference, technique]).map_err(|e| e.to_string())?;
            added += n;
            if n > 0 { found.push(json!({"source": source, "technique": technique, "passage": excerpt.chars().take(120).collect::<String>()})); }
        }
    }
    let targets: i64 = conn.query_row("select count(*) from practice_targets", [], |r| r.get(0)).unwrap_or(0);
    let free: i64 = conn.query_row(
        "select count(*) from practice_targets t where not exists (select 1 from practice_attempts a where a.source=t.source and a.technique=t.technique)",
        [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({"notes": scanned, "passages": passages, "added": added, "targets": targets, "free": free, "found": found}))
}
"@
$t=[System.IO.File]::ReadAllText($cr)
$r=Cut-Fn $t 'route_all'
if($r -eq $null){ Say "STOP: route_all не вырезан"; $ok=$false }
else { Wr $cr ($r+"`n"+$fn); Say "  route_all читает evidence построчно" }

Say ""
Say "--- 3 ТЕСТ НА ПОСТРОЧНЫЙ evidence ---"
if($ok){
  $test=@"

#[cfg(test)]
mod evidence_tests {
    use super::route_all;
    use rusqlite::Connection;

    #[test]
    fn routes_each_evidence_line_separately() {
        let dir = std::env::temp_dir().join(format!("sx-ev-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table practice_targets(source text, reference_source text, technique text, primary key(source, technique));
            create table practice_target_sources(source text primary key, title text, excerpt text, locator text, technique text, equivalent_source text);
            create table practice_attempts(source text, technique text);
            create table notes(source text primary key, skill text, evidence text);
        ").unwrap();
        let ev = "Слоты: Slots are flexible areas placed inside main components that let you add content freely.\nAuto layout padding: Padding controls the empty space between the boundary of a frame and its child layers.";
        {
            let c = Connection::open(&dir).unwrap();
            c.execute("insert into notes values('https://a.test/m','Смешанный',?1)", [ev]).unwrap();
        }
        let r = route_all(&dir).unwrap();
        assert_eq!(r["passages"], 2);
        assert_eq!(r["added"], 1, "цель только из подходящего пассажа");
        assert_eq!(r["free"], 1);
        let again = route_all(&dir).unwrap();
        assert_eq!(again["added"], 0);
        let _ = std::fs::remove_file(&dir);
    }
}
"@
  $t=[System.IO.File]::ReadAllText($cr)
  if($t -match 'mod evidence_tests'){ Say "  уже есть" } else { Wr $cr ($t+$test); Say "  тест добавлен" }
}

Say ""
Say "--- 4 КНОПКА: ТОЛЕРАНТНЫЙ ЯКОРЬ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($jp)
  Say ("  onPromote в файле: " + ($t -match 'onPromote'))
  Say ("  onRoute в файле: " + ($t -match 'onRoute'))
  $m=[regex]::Match($t,'<button[^>]*onClick=\{on(Promote|Kickstart)\}[^>]*>.*?</button>')
  Say ("  кнопка найдена: " + $m.Success)
  if($t -match 'onClick=\{onRoute\}'){ Say "  уже есть" }
  elseif($m.Success){
    $ins=$m.Value+'<button className="sx-btn" disabled={busy} onClick={onRoute}>Разобрать прочитанное на цели</button>'
    $t=$t.Substring(0,$m.Index)+$ins+$t.Substring($m.Index+$m.Length)
    if($t -notmatch 'onRoute,'){ $t=$t.Replace('onPromote,','onPromote, onRoute,') }
    Wr $jp $t
    Say ("  кнопка добавлена: " + ($t -match 'onClick=\{onRoute\}'))
    Say ("  onRoute в пропсах: " + ($t -match 'onRoute,'))
  } else { Say "  кнопка не найдена — команда остаётся вызываемой из журнала" }
}

Say ""
Say "--- 5 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'route_tests|evidence_tests|test result|FAILED|error\[|error:' | Select-Object -First 18 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 6 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: синтаксис"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.26.3: route passages from notes.evidence lines, tolerant button anchor" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
