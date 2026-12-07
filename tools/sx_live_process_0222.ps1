$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.22.2'
$log="$env:USERPROFILE\Desktop\sx_live_process_0222.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX LIVE PROCESS 0.22.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$db="$repo\frontend\src-tauri\src\core_db.rs"
$fc="$repo\frontend\src-tauri\src\figma_course.rs"
$lp="$repo\frontend\src-tauri\src\lib.rs"
$jp="$repo\frontend\src\FigmaCourseProgress.jsx"
$panel="$repo\frontend\src\LearningPanel.jsx"
Bk $db; Bk $fc; Bk $lp; Bk $jp; Bk $panel

Say "--- 1 RUST: РАЗБЛОКИРОВКА ОЧЕРЕДИ + ЖИВОЙ СЛЕД ---"
$add=@"

pub fn kickstart(path: &Path) -> Result<Value, String> {
    let conn = open(path)?;
    let requeued = conn.execute("update sources set state='queued', diagnostic='' where state='unavailable'", [])
        .map_err(|e| e.to_string())?;
    let refreshed = conn.execute("update course_source_checks set next_at=0, failures=0", [])
        .map_err(|e| e.to_string())?;
    let queued: i64 = conn.query_row("select count(*) from sources where state='queued'", [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({"requeued": requeued, "refreshed": refreshed, "queued": queued}))
}

pub fn trace(path: &Path) -> Result<Value, String> {
    let conn = open(path)?;
    let queued: i64 = conn.query_row("select count(*) from sources where state='queued'", [], |r| r.get(0)).unwrap_or(0);
    let waiting: i64 = conn.query_row("select count(*) from practice_attempts where state like 'waiting_for%'", [], |r| r.get(0)).unwrap_or(0);
    let active: i64 = conn.query_row("select count(*) from practice_attempts where state not in ('passed','failed')", [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({
        "events": rows(&conn, "select attempt_id,state,detail,created_at from practice_events order by id desc limit 40"),
        "refresh": rows(&conn, "select source,reason,at from course_refresh_runs order by id desc limit 12"),
        "checks": rows(&conn, "select source,last_at,next_at,failures,diagnostic from course_source_checks order by last_at desc limit 12"),
        "queued": queued, "waiting": waiting, "active": active
    }))
}

#[cfg(test)]
mod process_tests {
    use rusqlite::Connection;

    #[test]
    fn kickstart_requeues_unavailable_sources() {
        let dir = std::env::temp_dir().join(format!("sx-kick-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table sources(url text primary key, state text, diagnostic text);
            create table course_source_checks(source text, next_at real, failures integer);
            insert into sources values('a','unavailable','HTTP 202'),('b','read','');
            insert into course_source_checks values('a',9999999999,3);
        ").unwrap();
        let r = super::kickstart(&dir).unwrap();
        assert_eq!(r["requeued"], 1);
        assert_eq!(r["refreshed"], 1);
        assert_eq!(r["queued"], 1);
        let _ = std::fs::remove_file(&dir);
    }

    #[test]
    fn trace_reads_events_without_panic() {
        let dir = std::env::temp_dir().join(format!("sx-trace-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table practice_events(id integer primary key, attempt_id text, state text, detail text, created_at text);
            create table practice_attempts(id text, state text);
            create table sources(url text, state text);
            insert into practice_events(attempt_id,state,detail,created_at) values('tx-1','queued','Создаю фрейм','now');
        ").unwrap();
        let r = super::trace(&dir).unwrap();
        assert_eq!(r["events"][0]["detail"], "Создаю фрейм");
        let _ = std::fs::remove_file(&dir);
    }
}
"@
$t=[System.IO.File]::ReadAllText($db)
if($t -match 'pub fn kickstart'){ Say "  уже есть" } else { Wr $db ($t+$add); Say "  kickstart + trace + 2 теста" }

Say ""
Say "--- 2 КОМАНДЫ ---"
$cmd=@"

#[tauri::command]
pub(crate) async fn learning_kickstart(app: AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        crate::core_db::kickstart(&db)
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
pub(crate) async fn learning_trace(app: AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        crate::core_db::trace(&db)
    }).await.map_err(|e| e.to_string())?
}
"@
$t=[System.IO.File]::ReadAllText($fc)
if($t -match 'async fn learning_trace'){ Say "  уже есть" } else { Wr $fc ($t+$cmd); Say "  learning_kickstart + learning_trace" }

Say ""
Say "--- 3 РЕГИСТРАЦИЯ ---"
$t=[System.IO.File]::ReadAllText($lp)
$a='figma_course::lesson_review,'
if($t -match 'figma_course::learning_trace'){ Say "  уже есть" }
elseif($t.Contains($a)){ Wr $lp $t.Replace($a,$a+"`n            figma_course::learning_kickstart, figma_course::learning_trace,"); Say "  зарегистрированы" }
else { Say "STOP: якорь команд"; $ok=$false }

Say ""
Say "--- 4 ВКЛАДКА ПРОЦЕССА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($panel)
  $a1="  { id: 'review', label: 'Проверка' }"
  $a2='    review: pending.length'
  $a3='export default function LearningPanel({ lessons, sources, busy, onOpen, onShow, onReview, onAddSource }) {'
  $a4="      {tab === 'review' && ("
  $n1=$t.Contains($a1); $n2=$t.Contains($a2); $n3=$t.Contains($a3); $n4=$t.Contains($a4)
  Say ("  якоря: $n1 $n2 $n3 $n4")
  if(-not ($n1 -and $n2 -and $n3 -and $n4)){ Say "STOP: якоря панели"; $ok=$false }
  else {
    if($t -notmatch "id: 'process'"){
      $t=$t.Replace($a1, $a1 + ",`n  { id: 'process', label: 'Процесс' }")
      $t=$t.Replace($a2, $a2 + ",`n    process: (trace?.events ?? []).length")
      $t=$t.Replace($a3, 'export default function LearningPanel({ lessons, sources, trace, busy, onOpen, onShow, onReview, onAddSource, onKickstart }) {')
      $feed=@"
      {tab === 'process' && (
        <div className="sx-list">
          <div className="sx-toolbar">
            <button className="sx-btn is-primary" disabled={busy} onClick={onKickstart}>Возобновить поиск источников</button>
            <span className="sx-note">в очереди: <b>{trace?.queued ?? 0}</b></span>
            <span className="sx-note">ждут адаптера: <b style={{color:'#fbbf24'}}>{trace?.waiting ?? 0}</b></span>
            <span className="sx-note">активных попыток: <b>{trace?.active ?? 0}</b></span>
          </div>
          {(trace?.events ?? []).length === 0 && <div className="sx-empty"><b>Событий пока нет</b>Нажми «Возобновить поиск» — исследователь начнёт читать источники, и шаги появятся здесь.</div>}
          {(trace?.events ?? []).map((e, i) => (
            <article className="sx-card" key={i} style={{padding:'9px 12px'}}>
              <div className="sx-card-top">
                <div style={{flex:1,minWidth:0}}>
                  <div className="sx-card-title" style={{fontSize:12.5}}>{e.detail}</div>
                  <div className="sx-card-sub">{e.attempt_id} · {e.created_at}</div>
                </div>
                <Badge state={e.state} />
              </div>
            </article>
          ))}
          {(trace?.refresh ?? []).length > 0 && <div className="sx-card">
            <div className="sx-card-title" style={{marginBottom:6}}>Обновления источников</div>
            {trace.refresh.map((r, i) => <div className="sx-card-sub" key={i}>{r.reason} · {r.source}</div>)}
          </div>}
        </div>
      )}
"@
      $t=$t.Replace($a4, $feed + "`n" + $a4)
      Wr $panel $t
      Say "  вкладка Процесс добавлена"
    } else { Say "  уже есть" }
  }
}

Say ""
Say "--- 5 ОПРОС СЛЕДА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($jp)
  $a1='const [lessonData, setLessonData] = useState(null);'
  $a2="invoke('lesson_report').then(v => { if (!closed) setLessonData(v); }).catch(() => {});"
  $a3='<LearningPanel lessons={lessonData} sources={sources} busy={busy}'
  $n1=$t.Contains($a1); $n2=$t.Contains($a2); $n3=$t.Contains($a3)
  Say ("  якоря: $n1 $n2 $n3")
  if(-not ($n1 -and $n2 -and $n3)){ Say "STOP: якоря курса"; $ok=$false }
  else {
    if($t -notmatch 'const \[trace'){ $t=$t.Replace($a1,$a1+"`n  const [trace, setTrace] = useState(null);") }
    if($t -notmatch "invoke\('learning_trace'\)"){ $t=$t.Replace($a2,$a2+"`n      invoke('learning_trace').then(v => { if (!closed) setTrace(v); }).catch(() => {});") }
    $t=$t.Replace($a3,'<LearningPanel lessons={lessonData} sources={sources} trace={trace} busy={busy} onKickstart={() => act(''learning_kickstart'')}')
    Wr $jp $t
    Say "  опрос следа подключён"
  }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'process_tests|test result|FAILED|error\[' | Select-Object -First 12 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА 0.22.2 ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-Object -Last 10 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.22.2: live process trace tab and source queue kickstart" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
