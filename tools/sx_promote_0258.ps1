$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.8'
$log="$env:USERPROFILE\Desktop\sx_promote_0258.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX PROMOTE 0.25.8 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ШАБЛОНЫ И ЦЕЛИ ---"
$ip="$repo\streamxr\runtime\figma_course_intake.py"
$l=Get-Content -LiteralPath $ip -Encoding UTF8
for($i=10;$i -le [Math]::Min(37,$l.Count-1);$i++){ "{0,4}: {1}" -f ($i+1), $l[$i] | ForEach-Object { Say $_ } }

Say ""
Say "--- 2 КОНСПЕКТЫ БЕЗ ЦЕЛЕЙ ---"
$py=@(
'import os,sqlite3',
'p=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core","learning","figma-community","catalog.sqlite3")',
'db=sqlite3.connect("file:"+p.replace("\\","/")+"?mode=ro",uri=True)',
'db.row_factory=sqlite3.Row',
'print("targets",db.execute("select count(*) from practice_targets").fetchone()[0])',
'print("notes",db.execute("select count(*) from notes").fetchone()[0])',
'print("requests",db.execute("select count(*) from practice_capability_requests").fetchone()[0])',
'print("--- конспекты без цели ---")',
'q="select n.source,n.skill,substr(n.evidence,1,110) e from notes n where not exists (select 1 from practice_targets t where t.source=n.source) limit 24"',
'for r in db.execute(q): print(r["skill"],"|",r["e"])'
)
$tmp=Join-Path $env:TEMP 'sx_notes.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 3 RUST: ПРИЗНАК ИЗВЕСТНОГО ЭКЗАМЕНА ---"
$dp="$repo\frontend\src-tauri\src\core_db.rs"; Bk $dp
$add=@"

pub fn exam_kind_for(text: &str) -> Option<&'static str> {
    let t = text.to_lowercase();
    let has = |w: &str| t.contains(w);
    if (has("variable") || has("переменн")) && (has("color") || has("цвет") || has("fill") || has("заливк")) {
        return Some("figma.variables.shared-color");
    }
    if has("grid") || has("сетк") || has("column") || has("колонк") {
        return Some("figma.auto-layout.grid-resize");
    }
    if has("reflow") || has("перенос") || has("wrap") || has("auto resize") || has("text resize") || has("обрез") {
        return Some("figma.text.reflow");
    }
    if has("padding") || has("отступ") || has("item spacing") || has("spacing") || has("промежут") {
        return Some("figma.auto-layout.padding");
    }
    None
}

pub fn promote_targets(path: &Path) -> Result<Value, String> {
    let conn = open(path)?;
    let notes = rows(&conn, "select source, skill, evidence, exercise, criterion from notes");
    let mut added = 0usize;
    let mut skipped = 0usize;
    let mut kinds: std::collections::BTreeMap<String, usize> = std::collections::BTreeMap::new();
    for n in &notes {
        let source = n.get("source").and_then(|v| v.as_str()).unwrap_or("");
        let evidence = n.get("evidence").and_then(|v| v.as_str()).unwrap_or("");
        if source.is_empty() || evidence.trim().len() < 40 { skipped += 1; continue; }
        let joined = format!("{} {} {} {}",
            n.get("skill").and_then(|v| v.as_str()).unwrap_or(""),
            evidence,
            n.get("exercise").and_then(|v| v.as_str()).unwrap_or(""),
            n.get("criterion").and_then(|v| v.as_str()).unwrap_or(""));
        let kind = match exam_kind_for(&joined) { Some(k) => k, None => { skipped += 1; continue; } };
        let n_added = conn.execute(
            "insert or ignore into practice_targets(source, reference_source, technique) values(?1, ?1, ?2)",
            params![source, kind],
        ).map_err(|e| e.to_string())?;
        added += n_added;
        if n_added > 0 { *kinds.entry(kind.to_string()).or_default() += 1; }
    }
    let total: i64 = conn.query_row("select count(*) from practice_targets", [], |r| r.get(0)).unwrap_or(0);
    let free: i64 = conn.query_row(
        "select count(*) from practice_targets t where not exists (select 1 from practice_attempts a where a.source=t.source and a.technique=t.technique)",
        [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({"added": added, "skipped": skipped, "targets": total, "free": free, "byKind": kinds}))
}

#[cfg(test)]
mod promote_tests {
    use super::{exam_kind_for, promote_targets};
    use rusqlite::Connection;

    #[test]
    fn known_exam_kinds_recognised() {
        assert_eq!(exam_kind_for("Padding controls empty space"), Some("figma.auto-layout.padding"));
        assert_eq!(exam_kind_for("Отступы Auto Layout"), Some("figma.auto-layout.padding"));
        assert_eq!(exam_kind_for("Native grid columns resize"), Some("figma.auto-layout.grid-resize"));
        assert_eq!(exam_kind_for("Перенос длинной подписи"), Some("figma.text.reflow"));
        assert_eq!(exam_kind_for("Shared color variable"), Some("figma.variables.shared-color"));
        assert_eq!(exam_kind_for("Общая цветовая переменная"), Some("figma.variables.shared-color"));
    }

    #[test]
    fn unrelated_topic_is_not_promoted() {
        assert_eq!(exam_kind_for("Ветвление if else в прототипе"), None);
        assert_eq!(exam_kind_for("Режим Draw и векторные иллюстрации"), None);
        assert_eq!(exam_kind_for("Слоты компонентов"), None);
    }

    #[test]
    fn variable_wins_over_generic_color() {
        assert_eq!(exam_kind_for("цветовая переменная для заливки"), Some("figma.variables.shared-color"));
    }

    #[test]
    fn promotion_needs_evidence_and_is_idempotent() {
        let dir = std::env::temp_dir().join(format!("sx-promo-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table practice_targets(source text, reference_source text, technique text, primary key(source, technique));
            create table practice_attempts(source text, technique text);
            create table notes(source text primary key, skill text, evidence text, exercise text, criterion text);
            insert into notes values('https://a.test/p','Отступы','Padding controls the empty space between the boundary and children','','');
            insert into notes values('https://a.test/x','Слоты','Слоты позволяют менять содержимое экземпляра без разъединения','','');
            insert into notes values('https://a.test/s','Короткий','мало','','');
        ").unwrap();
        let r = promote_targets(&dir).unwrap();
        assert_eq!(r["added"], 1);
        assert_eq!(r["targets"], 1);
        assert_eq!(r["free"], 1);
        let again = promote_targets(&dir).unwrap();
        assert_eq!(again["added"], 0);
        assert_eq!(again["targets"], 1);
        let _ = std::fs::remove_file(&dir);
    }
}
"@
$t=[System.IO.File]::ReadAllText($dp)
if($t -match 'pub fn promote_targets'){ Say "  уже есть" } else { Wr $dp ($t+$add); Say "  exam_kind_for + promote_targets + 4 теста" }

Say ""
Say "--- 4 КОМАНДА ---"
$fc="$repo\frontend\src-tauri\src\figma_course.rs"; Bk $fc
$cmd=@"

#[tauri::command]
pub(crate) async fn learning_promote_targets(app: AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        crate::core_db::promote_targets(&db)
    }).await.map_err(|e| e.to_string())?
}
"@
$t=[System.IO.File]::ReadAllText($fc)
if($t -match 'async fn learning_promote_targets'){ Say "  уже есть" } else { Wr $fc ($t+$cmd); Say "  команда добавлена" }

Say ""
Say "--- 5 РЕГИСТРАЦИЯ ---"
$lp="$repo\frontend\src-tauri\src\lib.rs"; Bk $lp
$t=[System.IO.File]::ReadAllText($lp)
$a='figma_course::learning_kickstart, figma_course::learning_trace,'
if($t -match 'learning_promote_targets'){ Say "  уже есть" }
elseif($t.Contains($a)){ Wr $lp $t.Replace($a,$a+"`n            figma_course::learning_promote_targets,"); Say "  зарегистрирована" }
else { Say "STOP: якорь команд"; $ok=$false }

Say ""
Say "--- 6 КНОПКА НА ВКЛАДКЕ ПРОЦЕСС ---"
if($ok){
  $jp="$repo\frontend\src\LearningPanel.jsx"; Bk $jp
  $t=[System.IO.File]::ReadAllText($jp)
  $a='<button className="sx-btn is-primary" disabled={busy} onClick={onKickstart}>Возобновить поиск источников</button>'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь кнопки: " + $n)
  if($t -match 'onPromote'){ Say "  уже есть" }
  elseif($n -eq 1){
    $t=$t.Replace($a,$a+"`n            <button className=""sx-btn"" disabled={busy} onClick={onPromote}>Дополнить цели практики из конспектов</button>")
    $sig='onAddSource, onKickstart }'
    if($t.Contains($sig)){ $t=$t.Replace($sig,'onAddSource, onKickstart, onPromote }') }
    else {
      $m=[regex]::Match($t,'export default function LearningPanel\(\{[^}]*\}\)')
      if($m.Success){ $t=$t.Substring(0,$m.Index)+$m.Value.Replace(' })',', onPromote })')+$t.Substring($m.Index+$m.Length) }
    }
    Wr $jp $t
    Say ("  onPromote в пропсах: " + ($t -match 'onPromote \}') )
  } else { Say "  якорь не найден — кнопка пропускается" }
  $cp="$repo\frontend\src\FigmaCourseProgress.jsx"; Bk $cp
  $t2=[System.IO.File]::ReadAllText($cp)
  $a2="onKickstart={() => act('learning_kickstart')}"
  if($t2.Contains($a2) -and $t2 -notmatch 'learning_promote_targets'){
    Wr $cp $t2.Replace($a2,$a2+" onPromote={() => act('learning_promote_targets')}")
    Say "  обработчик подключён"
  }
}

Say ""
Say "--- 7 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'promote_tests|test result|FAILED|error\[' | Select-Object -First 14 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 8 ПРОВЕРКА ФРОНТА ---"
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
Say "--- 9 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.8: promote notes with known exam markers into practice targets, unblocking the practice queue" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
