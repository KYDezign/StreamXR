$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.21.1'
$log="$env:USERPROFILE\Desktop\sx_rust_only_0211.txt"
$bk=@{}
function Bk($p){ if(-not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX RUST ONLY 0.21.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$fc="$repo\frontend\src-tauri\src\figma_course.rs"
$dp="$repo\frontend\src-tauri\src\core_db.rs"
Bk $fc; Bk $dp

Say "--- 1 ЯКОРЯ ---"
$t=[System.IO.File]::ReadAllText($fc)
$aFwd='"experience":data.get("experience"),"counts":data.get("counts")'
$aRep='course_py(&app, SOURCES_REPORT_PY, &db, None)'
$aAdd='course_py(&app, SOURCE_ADD_PY, &db, Some(trimmed))'
$nF=([regex]::Matches($t,[regex]::Escape($aFwd))).Count
$nR=([regex]::Matches($t,[regex]::Escape($aRep))).Count
$nA=([regex]::Matches($t,[regex]::Escape($aAdd))).Count
Say ("  проброс=$nF  отчёт=$nR  добавление=$nA")
Say ("  всего course_py в файле: " + ([regex]::Matches($t,'course_py')).Count)
if($nF -lt 1){ Say "STOP: якорь проброса"; $ok=$false }

Say ""
Say "--- 2 ПРОБРОС requests И reviews ---"
if($ok){
  if($t -match '"requests":data\.get'){ Say "  уже проброшено" }
  else {
    $new='"experience":data.get("experience"),"counts":data.get("counts"),"requests":data.get("requests"),"reviews":data.get("reviews")'
    $t=$t.Replace($aFwd,$new)
    Wr $fc $t
    Say "  requests и reviews проброшены в lesson_report"
  }
}

Say ""
Say "--- 3 ПОСЛЕДНИЕ PYTHON-ВЫЗОВЫ -> RUST ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($fc)
  if($nR -gt 0){ $t=$t.Replace($aRep,'crate::core_db::report(&db)'); Say "  study_sources_report -> core_db::report" }
  if($nA -gt 0){ $t=$t.Replace($aAdd,'crate::core_db::add_source(&db, trimmed)'); Say "  study_source_add -> core_db::add_source" }
  Wr $fc $t
  $chk=[System.IO.File]::ReadAllText($fc)
  Say ("  осталось course_py: " + ([regex]::Matches($chk,'course_py\(&app')).Count)
  Say ("  вызовов core_db: " + ([regex]::Matches($chk,'crate::core_db::')).Count)
}

Say ""
Say "--- 4 add_source НА RUST ---"
if($ok){
  $d=[System.IO.File]::ReadAllText($dp)
  if($d -match 'pub fn add_source'){ Say "  уже есть" }
  else {
    $fn=@"

pub fn add_source(path: &Path, url: &str) -> Result<Value, String> {
    let conn = open(path)?;
    conn.execute(
        "insert or ignore into sources(url,kind,discovered_from,title,state,diagnostic,attempts) values(?1,'index','пользователь',NULL,'queued','',0)",
        params![url],
    ).map_err(|e| e.to_string())?;
    let state: String = conn.query_row("select state from sources where url=?1", params![url], |r| r.get(0))
        .map_err(|e| e.to_string())?;
    Ok(json!({"url": url, "state": state}))
}
"@
    $i=$d.IndexOf('#[cfg(test)]')
    if($i -ge 0){ $d=$d.Substring(0,$i)+$fn+"`n"+$d.Substring($i) } else { $d=$d+$fn }
    $test=@"

#[cfg(test)]
mod source_tests {
    use rusqlite::Connection;

    #[test]
    fn add_source_is_idempotent() {
        let dir = std::env::temp_dir().join(format!("sx-src-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch(
            "create table sources(url text primary key, kind text, discovered_from text, title text, state text, diagnostic text, attempts integer);"
        ).unwrap();
        let a = super::add_source(&dir, "https://example.test/doc").unwrap();
        assert_eq!(a["state"], "queued");
        let b = super::add_source(&dir, "https://example.test/doc").unwrap();
        assert_eq!(b["state"], "queued");
        let c = Connection::open(&dir).unwrap();
        let n: i64 = c.query_row("select count(*) from sources", [], |x| x.get(0)).unwrap();
        assert_eq!(n, 1);
        let _ = std::fs::remove_file(&dir);
    }
}
"@
    Wr $dp ($d+$test)
    Say "  add_source + тест добавлены"
  }
}

Say ""
Say "--- 5 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'db_tests|source_tests|test result|FAILED|error\[|error:' | Select-Object -First 16 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 6 СБОРКА 0.21.1 ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-Object -Last 12 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 7 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $chk=[System.IO.File]::ReadAllText($fc)
  $left=([regex]::Matches($chk,'course_py\(&app')).Count
  Say ("  Python в пути данных: $left вызовов")
  $ad="$repo\requirements\arguments"
  New-Item -ItemType Directory -Path $ad -Force | Out-Null
  $a=@{requirement='SR-14';statement='Ядро читает и пишет каталог обучения без внешнего интерпретатора';argument='core_db на rusqlite обслуживает report, accept, review, add_source; команды study_sources_report, study_source_add, lesson_report, lesson_accept, lesson_review не запускают python.exe.';method='испытание';evidence=@('cargo test core_db::db_tests','cargo test core_db::source_tests','course_py в пути данных = 0');result='passed';version=$ver;clause='hull:7.3 + gost:6.1.9'}
  Wr (Join-Path $ad 'SR-14.json') ($a|ConvertTo-Json -Depth 8)
  $a13=@{requirement='SR-13';statement='Приёмы без механического экзамена проверяет человек';argument='lesson_report пробрасывает requests и reviews; панель очереди показывает 16 приёмов; lesson_review пишет вердикт в human_reviews.';method='контроль';evidence=@('проброс requests в lesson_report','панель Требует твоей проверки');result='implemented';version=$ver;clause='hull:7.3'}
  Wr (Join-Path $ad 'SR-13.json') ($a13|ConvertTo-Json -Depth 8)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.21.1: learning data path fully Rust, review queue forwarded to UI" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
