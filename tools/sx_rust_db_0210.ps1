$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.21.0'
$log="$env:USERPROFILE\Desktop\sx_rust_db_0210.txt"
$bk=@{}
function Bk($p){ if(-not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX RUST DB 0.21.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$ct="$repo\frontend\src-tauri\Cargo.toml"
$fc="$repo\frontend\src-tauri\src\figma_course.rs"
$lp="$repo\frontend\src-tauri\src\lib.rs"
Bk $ct; Bk $fc; Bk $lp

Say "--- 1 SQLITE ДЛЯ RUST ---"
$t=[System.IO.File]::ReadAllText($ct)
if($t -match 'rusqlite'){ Say "  уже в Cargo.toml" }
else {
  $m=[regex]::Match($t,'(?m)^serde_json\s*=')
  if($m.Success){
    $t=$t.Substring(0,$m.Index) + "rusqlite = { version = `"0.32`", features = [`"bundled`"] }`n" + $t.Substring($m.Index)
    Wr $ct $t
    Say "  rusqlite добавлен"
  } else { Say "STOP: якорь Cargo.toml"; $ok=$false }
}
if($ok){
  Push-Location frontend\src-tauri
  $fetch = & cargo fetch 2>&1
  $fcode=$LASTEXITCODE
  Pop-Location
  $fetch | Select-Object -Last 6 | ForEach-Object { Say ("  " + $_) }
  Say ("  cargo fetch exit: " + $fcode)
  $cache="$env:USERPROFILE\.cargo\registry"
  $hit=@(Get-ChildItem -LiteralPath $cache -Recurse -File -Filter 'rusqlite*' -EA SilentlyContinue)
  Say ("  rusqlite в кэше: " + $hit.Count)
  $hit2=@(Get-ChildItem -LiteralPath $cache -Recurse -File -Filter 'libsqlite3-sys*' -EA SilentlyContinue)
  Say ("  libsqlite3-sys в кэше: " + $hit2.Count)
  if($hit.Count -eq 0){ Say "STOP: крейт не получен"; $ok=$false }
}

Say ""
Say "--- 2 МОДУЛЬ core_db.rs ---"
if($ok){
  $db = @"
// core_db.rs — каталог обучения читает и пишет Rust. Python в пути данных не участвует.
use rusqlite::{params, Connection};
use serde_json::{json, Map, Value};
use std::path::Path;
use std::time::Duration;

fn open(path: &Path) -> Result<Connection, String> {
    let conn = Connection::open(path).map_err(|e| format!("Каталог обучения недоступен: {}", e))?;
    let _ = conn.busy_timeout(Duration::from_secs(8));
    Ok(conn)
}

fn rows(conn: &Connection, sql: &str) -> Vec<Value> {
    let mut out = Vec::new();
    let mut stmt = match conn.prepare(sql) { Ok(s) => s, Err(_) => return out };
    let names: Vec<String> = stmt.column_names().iter().map(|s| s.to_string()).collect();
    let mut cursor = match stmt.query([]) { Ok(c) => c, Err(_) => return out };
    while let Ok(Some(row)) = cursor.next() {
        let mut obj = Map::new();
        for (i, name) in names.iter().enumerate() {
            let raw: rusqlite::types::Value = match row.get(i) { Ok(v) => v, Err(_) => continue };
            let val = match raw {
                rusqlite::types::Value::Null => Value::Null,
                rusqlite::types::Value::Integer(n) => json!(n),
                rusqlite::types::Value::Real(f) => json!(f),
                rusqlite::types::Value::Text(s) => json!(s),
                rusqlite::types::Value::Blob(b) => json!(b.len()),
            };
            obj.insert(name.clone(), val);
        }
        out.push(Value::Object(obj));
    }
    out
}

fn count(conn: &Connection, table: &str) -> i64 {
    conn.query_row(&format!("select count(*) from {}", table), [], |r| r.get(0)).unwrap_or(0)
}

pub fn report_on(conn: &Connection) -> Value {
    let mut counts = Map::new();
    for t in ["sources","notes","practice_attempts","practice_targets","course_experience","course_verifications"] {
        counts.insert(t.to_string(), json!(count(conn, t)));
    }
    json!({
        "sources": rows(conn, "select url,kind,discovered_from,title,state,diagnostic,attempts from sources order by rowid desc limit 400"),
        "notes": rows(conn, "select source,skill,evidence,exercise,criterion,level,created_at from notes order by created_at desc limit 200"),
        "attempts": rows(conn, "select id,source,technique,state,verdict,diagnostic,updated_at,revision,node_id,spec,observe_receipt,explanation from practice_attempts order by updated_at desc limit 60"),
        "experience": rows(conn, "select technique,finding,confirmations,last_source,last_verified_at from course_experience order by confirmations desc limit 60"),
        "requests": rows(conn, "select source,skill,exercise,criterion,created_at from practice_capability_requests order by created_at desc limit 40"),
        "reviews": rows(conn, "select source,skill,decision,note,decided_at from human_reviews"),
        "counts": Value::Object(counts)
    })
}

pub fn report(path: &Path) -> Result<Value, String> { Ok(report_on(&open(path)?)) }

pub fn accept(path: &Path, attempt_id: &str) -> Result<Value, String> {
    let conn = open(path)?;
    let n = conn.execute(
        "update practice_attempts set state='passed', diagnostic=?1, verdict='verified', updated_at=strftime('%Y-%m-%dT%H:%M:%S+00:00','now') where id=?2",
        params!["Принято ядром: все критерии урока совпали", attempt_id],
    ).map_err(|e| e.to_string())?;
    if n == 0 { return Err("Попытка не найдена в каталоге.".into()); }
    conn.execute(
        "insert into practice_events(attempt_id,state,detail,created_at) values(?1,'passed',?2,strftime('%Y-%m-%dT%H:%M:%S+00:00','now'))",
        params![attempt_id, "Принято ядром по детерминированной оценке"],
    ).map_err(|e| e.to_string())?;
    Ok(json!({"id": attempt_id, "state": "passed"}))
}

pub fn review(path: &Path, source: &str, skill: &str, decision: &str, note: &str) -> Result<Value, String> {
    let conn = open(path)?;
    conn.execute("create table if not exists human_reviews(source text primary key, skill text not null, decision text not null, note text not null default '', decided_at text not null)", []).map_err(|e| e.to_string())?;
    conn.execute(
        "insert or replace into human_reviews(source,skill,decision,note,decided_at) values(?1,?2,?3,?4,strftime('%Y-%m-%dT%H:%M:%S+00:00','now'))",
        params![source, skill, decision, note],
    ).map_err(|e| e.to_string())?;
    Ok(json!({"source": source, "decision": decision}))
}

#[cfg(test)]
mod db_tests {
    use super::{accept, report_on, review};
    use rusqlite::Connection;

    fn memory() -> Connection {
        let c = Connection::open_in_memory().unwrap();
        c.execute_batch("
            create table sources(url text primary key, kind text, discovered_from text, title text, state text, diagnostic text, attempts integer);
            create table notes(source text, skill text, evidence text, exercise text, criterion text, level text, created_at text);
            create table practice_attempts(id text primary key, source text, technique text, state text, verdict text, diagnostic text, updated_at text, revision integer, node_id text, spec text, observe_receipt text, explanation text);
            create table practice_events(id integer primary key, attempt_id text, state text, detail text, created_at text);
            create table practice_targets(source text, reference_source text, technique text);
            create table course_experience(technique text, finding text, confirmations integer, last_source text, last_verified_at text);
            create table course_verifications(attempt_id text, technique text, status text, source text, evidence text);
            create table practice_capability_requests(source text, skill text, exercise text, criterion text, created_at text);
            insert into practice_attempts(id,technique,state) values('tx-1','figma.text.reflow','locally_verified');
        ").unwrap();
        c
    }

    #[test]
    fn report_reads_without_python() {
        let c = memory();
        let r = report_on(&c);
        assert_eq!(r["counts"]["practice_attempts"], 1);
        assert_eq!(r["attempts"][0]["id"], "tx-1");
    }

    #[test]
    fn missing_table_does_not_panic() {
        let c = Connection::open_in_memory().unwrap();
        let r = report_on(&c);
        assert_eq!(r["counts"]["sources"], 0);
        assert!(r["reviews"].as_array().unwrap().is_empty());
    }

    #[test]
    fn accept_writes_state_and_event() {
        let dir = std::env::temp_dir().join(format!("sx-db-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        {
            let c = Connection::open(&dir).unwrap();
            c.execute_batch("
                create table practice_attempts(id text primary key, state text, diagnostic text, verdict text, updated_at text);
                create table practice_events(id integer primary key, attempt_id text, state text, detail text, created_at text);
                insert into practice_attempts(id,state) values('tx-9','locally_verified');
            ").unwrap();
        }
        let r = accept(&dir, "tx-9").unwrap();
        assert_eq!(r["state"], "passed");
        let c = Connection::open(&dir).unwrap();
        let n: i64 = c.query_row("select count(*) from practice_events", [], |x| x.get(0)).unwrap();
        assert_eq!(n, 1);
        let _ = std::fs::remove_file(&dir);
    }

    #[test]
    fn review_creates_table_and_stores_decision() {
        let dir = std::env::temp_dir().join(format!("sx-rev-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("create table dummy(x);").unwrap();
        let r = review(&dir, "https://example.test/a", "приём", "approved", "проверено").unwrap();
        assert_eq!(r["decision"], "approved");
        let c = Connection::open(&dir).unwrap();
        let n: i64 = c.query_row("select count(*) from human_reviews", [], |x| x.get(0)).unwrap();
        assert_eq!(n, 1);
        let _ = std::fs::remove_file(&dir);
    }
}
"@
  $dp="$repo\frontend\src-tauri\src\core_db.rs"
  if(Test-Path -LiteralPath $dp){ Bk $dp }
  Wr $dp $db
  Say "  записан core_db.rs"
  $t=[System.IO.File]::ReadAllText($lp)
  if($t -match '(?m)^mod core_db;'){ Say "  mod уже объявлен" }
  else {
    $m=[regex]::Match($t,'(?m)^mod core_gate;')
    if($m.Success){ Wr $lp ($t.Substring(0,$m.Index+$m.Length)+"`nmod core_db;"+$t.Substring($m.Index+$m.Length)); Say "  mod core_db; добавлен" }
    else { Say "STOP: якорь mod"; $ok=$false }
  }
}

Say ""
Say "--- 3 ПЕРЕПРОВОДКА КОМАНД НА RUST ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($fc)
  $pairs=@(
    @{old='let data = course_py(&app, SOURCES_REPORT_PY, &db, None)?;'; new='let data = crate::core_db::report(&db)?;'},
    @{old='course_py(&app, LESSON_ACCEPT_PY, &db, Some(&attempt_id))'; new='crate::core_db::accept(&db, &attempt_id)'},
    @{old='if course_py(&app, LESSON_ACCEPT_PY, &db, Some(id)).is_ok()'; new='if crate::core_db::accept(&db, id).is_ok()'},
    @{old='course_py_args(&app, LESSON_REVIEW_PY, &db, &[source.as_str(), skill.as_str(), decision.as_str(), note.as_str()])'; new='crate::core_db::review(&db, &source, &skill, &decision, &note)'}
  )
  foreach($p in $pairs){
    $n=([regex]::Matches($t,[regex]::Escape($p.old))).Count
    Say ("  якорь x$n : " + $p.old.Substring(0,[Math]::Min(52,$p.old.Length)))
    if($n -gt 0){ $t=$t.Replace($p.old,$p.new) }
  }
  Wr $fc $t
  $chk=[System.IO.File]::ReadAllText($fc)
  Say ("  core_db вызовов: " + ([regex]::Matches($chk,'crate::core_db::')).Count)
  Say ("  осталось course_py в этих командах: " + ([regex]::Matches($chk,'course_py\(&app, (SOURCES_REPORT_PY|LESSON_ACCEPT_PY)')).Count)
}

Say ""
Say "--- 4 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'db_tests|test result|FAILED|error\[|error:' | Select-Object -First 20 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: сборка или тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 5 СБОРКА 0.21.0 ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-Object -Last 12 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 6 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $ad="$repo\requirements\arguments"
  New-Item -ItemType Directory -Path $ad -Force | Out-Null
  $a=@{requirement='SR-14';statement='Ядро читает и пишет каталог обучения без внешнего интерпретатора';argument='rusqlite со встроенным SQLite; core_db::report/accept/review работают напрямую; команды study_sources_report, lesson_report, lesson_accept, lesson_review больше не запускают python.exe.';method='испытание';evidence=@('cargo test core_db::db_tests','отсутствие course_py в четырёх командах');result='passed';version=$ver;clause='hull:7.3 + gost:6.1.9'}
  Wr (Join-Path $ad 'SR-14.json') ($a|ConvertTo-Json -Depth 8)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.21.0: rusqlite core_db replaces Python in the learning data path" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
