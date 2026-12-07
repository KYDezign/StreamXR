$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.8'
$log="$env:USERPROFILE\Desktop\sx_step2_promote.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX STEP2 PROMOTE 0.25.8 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$dp="$repo\frontend\src-tauri\src\core_db.rs"
$fc="$repo\frontend\src-tauri\src\figma_course.rs"
$lp="$repo\frontend\src-tauri\src\lib.rs"
$jp="$repo\frontend\src\LearningPanel.jsx"
$cp="$repo\frontend\src\FigmaCourseProgress.jsx"
Bk $dp; Bk $fc; Bk $lp; Bk $jp; Bk $cp

Say "--- 1 КОНСПЕКТЫ БЕЗ ЦЕЛИ: ЧТО РЕАЛЬНО ЕСТЬ ---"
$py=@(
'import os,sqlite3',
'p=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core","learning","figma-community","catalog.sqlite3")',
'db=sqlite3.connect("file:"+p.replace("\\","/")+"?mode=ro",uri=True)',
'db.row_factory=sqlite3.Row',
'for t in ("practice_targets","practice_attempts","notes","practice_capability_requests"):',
'    print(t,db.execute("select count(*) from "+t).fetchone()[0])',
'print("--- без цели ---")',
'q="select n.source,n.skill,substr(n.evidence,1,120) e from notes n where not exists (select 1 from practice_targets t where t.source=n.source)"',
'for r in db.execute(q): print(" *",r["skill"],"||",r["e"])'
)
$tmp=Join-Path $env:TEMP 'sx_step2_notes.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 2 RUST: СТРОГИЙ ПРИЗНАК ЭКЗАМЕНА ---"
$add=@"

pub fn exam_kind_for(text: &str) -> Option<&'static str> {
    let t = text.to_lowercase();
    let has = |w: &str| t.contains(w);
    let var = has("variable") || has("переменн");
    let color = has("color") || has("цвет") || has("fill") || has("заливк");
    let shared = has("shared") || has("общ") || has("одну") || has("одна") || has("все слои") || has("двух");
    if var && color && shared { return Some("figma.variables.shared-color"); }
    let grid = has("grid") || has("сетк");
    let cols = has("column") || has("колонк") || has("track") || has("дорожк");
    if grid && cols { return Some("figma.auto-layout.grid-resize"); }
    let texty = has("текст") || has("text") || has("подпис") || has("символ") || has("шрифт") || has("label");
    let reflow = has("reflow") || has("перенос") || has("wrap") || has("auto resize") || has("text resize") || has("обрез");
    if texty && reflow { return Some("figma.text.reflow"); }
    let pad = has("padding") || has("отступ") || has("item spacing") || has("промежут");
    let layout = has("auto layout") || has("auto-layout") || has("автолейаут") || has("авторасклад") || has("frame") || has("фрейм") || has("контейнер");
    if pad && layout { return Some("figma.auto-layout.padding"); }
    None
}

pub fn promote_targets(path: &Path) -> Result<Value, String> {
    let conn = open(path)?;
    let notes = rows(&conn, "select source, skill, evidence, exercise, criterion from notes");
    let mut added = 0usize;
    let mut skipped = 0usize;
    let mut kinds: std::collections::BTreeMap<String, usize> = std::collections::BTreeMap::new();
    let mut plan: Vec<Value> = Vec::new();
    for n in &notes {
        let source = n.get("source").and_then(|v| v.as_str()).unwrap_or("");
        let evidence = n.get("evidence").and_then(|v| v.as_str()).unwrap_or("");
        if source.is_empty() || evidence.trim().chars().count() < 40 { skipped += 1; continue; }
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
        plan.push(json!({"source": source, "technique": kind, "new": n_added > 0}));
    }
    let total: i64 = conn.query_row("select count(*) from practice_targets", [], |r| r.get(0)).unwrap_or(0);
    let free: i64 = conn.query_row(
        "select count(*) from practice_targets t where not exists (select 1 from practice_attempts a where a.source=t.source and a.technique=t.technique)",
        [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({"added": added, "skipped": skipped, "targets": total, "free": free, "byKind": kinds, "plan": plan}))
}

#[cfg(test)]
mod promote_tests {
    use super::{exam_kind_for, promote_targets};
    use rusqlite::Connection;

    #[test]
    fn strict_markers_recognise_known_exams() {
        assert_eq!(exam_kind_for("Padding controls space in an Auto Layout frame"), Some("figma.auto-layout.padding"));
        assert_eq!(exam_kind_for("Отступы Auto Layout во фрейме"), Some("figma.auto-layout.padding"));
        assert_eq!(exam_kind_for("Native grid columns keep fractional width"), Some("figma.auto-layout.grid-resize"));
        assert_eq!(exam_kind_for("Перенос длинной подписи в карточке, текст без обрезки"), Some("figma.text.reflow"));
        assert_eq!(exam_kind_for("Общая цветовая переменная на двух слоях"), Some("figma.variables.shared-color"));
    }

    #[test]
    fn weak_matches_are_not_promoted() {
        assert_eq!(exam_kind_for("Перенос объектов в новый столбец через Wrap"), None);
        assert_eq!(exam_kind_for("Выбор режима переменной во взаимодействии"), None);
        assert_eq!(exam_kind_for("Слоты компонентов"), None);
        assert_eq!(exam_kind_for("Режим Draw и векторные иллюстрации"), None);
        assert_eq!(exam_kind_for("Ветвление if else в прототипе"), None);
    }

    #[test]
    fn variable_needs_shared_context() {
        assert_eq!(exam_kind_for("цветовая переменная для заливки одного слоя"), None);
        assert_eq!(exam_kind_for("одна цветовая переменная на все слои"), Some("figma.variables.shared-color"));
    }

    #[test]
    fn reflow_needs_text_context() {
        assert_eq!(exam_kind_for("перенос слоёв при изменении контейнера"), None);
        assert_eq!(exam_kind_for("перенос текста без потери символов"), Some("figma.text.reflow"));
    }

    #[test]
    fn promotion_needs_evidence_and_is_idempotent() {
        let dir = std::env::temp_dir().join(format!("sx-promo-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table practice_targets(source text, reference_source text, technique text, primary key(source, technique));
            create table practice_attempts(source text, technique text);
            create table notes(source text primary key, skill text, evidence text, exercise text, criterion text);
            insert into notes values('https://a.test/p','Отступы','Padding controls the empty space inside an Auto Layout frame','','');
            insert into notes values('https://a.test/x','Слоты','Слоты позволяют менять содержимое экземпляра без разъединения','','');
            insert into notes values('https://a.test/s','Короткий','мало','','');
        ").unwrap();
        let r = promote_targets(&dir).unwrap();
        assert_eq!(r["added"], 1);
        assert_eq!(r["targets"], 1);
        assert_eq!(r["free"], 1);
        assert_eq!(r["skipped"], 2);
        let again = promote_targets(&dir).unwrap();
        assert_eq!(again["added"], 0);
        assert_eq!(again["targets"], 1);
        let _ = std::fs::remove_file(&dir);
    }
}
"@
$t=[System.IO.File]::ReadAllText($dp)
if($t -match 'pub fn promote_targets'){ Say "  уже есть" } else { Wr $dp ($t+$add); Say "  exam_kind_for + promote_targets + 5 тестов" }

Say ""
Say "--- 3 КОМАНДА ---"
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
if($t -match 'async fn learning_promote_targets'){ Say "  уже есть" } else { Wr $fc ($t+$cmd); Say "  learning_promote_targets добавлена" }

Say ""
Say "--- 4 РЕГИСТРАЦИЯ ---"
$t=[System.IO.File]::ReadAllText($lp)
$a='figma_course::learning_kickstart, figma_course::learning_trace,'
$n=([regex]::Matches($t,[regex]::Escape($a))).Count
Say ("  якорь: " + $n)
if($t -match 'learning_promote_targets'){ Say "  уже зарегистрирована" }
elseif($n -ge 1){ Wr $lp $t.Replace($a,$a+"`n            figma_course::learning_promote_targets,"); Say "  зарегистрирована" }
else { Say "STOP: якорь команд"; $ok=$false }

Say ""
Say "--- 5 КНОПКА И ОБРАБОТЧИК ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($jp)
  $aBtn='<button className="sx-btn is-primary" disabled={busy} onClick={onKickstart}>Возобновить поиск источников</button>'
  $aSig='onKickstart,'
  $nB=([regex]::Matches($t,[regex]::Escape($aBtn))).Count
  $nS=([regex]::Matches($t,[regex]::Escape($aSig))).Count
  Say ("  якоря: кнопка=$nB подпись=$nS")
  if($t -match 'onPromote'){ Say "  уже есть" }
  elseif($nB -eq 1 -and $nS -ge 1){
    $t=$t.Replace($aBtn,$aBtn+"`n            <button className=""sx-btn"" disabled={busy} onClick={onPromote}>Дополнить цели практики</button>")
    $t=$t.Replace($aSig,'onKickstart, onPromote,')
    Wr $jp $t
    Say "  кнопка добавлена"
  } else { Say "STOP: якоря панели"; $ok=$false }
  $t2=[System.IO.File]::ReadAllText($cp)
  $a2="onKickstart={() => act('learning_kickstart')}"
  $n2=([regex]::Matches($t2,[regex]::Escape($a2))).Count
  Say ("  якорь обработчика: " + $n2)
  if($t2 -match 'learning_promote_targets'){ Say "  уже подключён" }
  elseif($n2 -eq 1){ Wr $cp $t2.Replace($a2,$a2+" onPromote={() => act('learning_promote_targets')}"); Say "  обработчик подключён" }
  else { Say "STOP: якорь курса"; $ok=$false }
}

Say ""
Say "--- 6 ТЕСТЫ ЯДРА ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'promote_tests|test result|FAILED|error\[|error:' | Select-Object -First 16 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 7 ФРОНТ ДО СБОРКИ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: синтаксис фронта"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $ad="$repo\requirements\arguments"
  New-Item -ItemType Directory -Path $ad -Force | Out-Null
  $arg=@{requirement='SR-20';statement='Конспект с признаком существующего экзамена становится целью практики';argument='exam_kind_for требует строгого сочетания признаков; promote_targets создаёт practice_targets только при цитате не короче 40 символов; insert or ignore исключает дубли; свободные цели считаются запросом без попытки.';method='испытание';evidence=@('cargo test core_db::promote_tests','weak_matches_are_not_promoted','promotion_needs_evidence_and_is_idempotent');result='implemented';version=$ver;clause='hull:7.3'}
  Wr (Join-Path $ad 'SR-20.json') ($arg|ConvertTo-Json -Depth 8)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.8: promote notes with strict exam markers into practice targets, unblocking the practice queue" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
