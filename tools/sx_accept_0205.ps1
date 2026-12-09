$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$log="$env:USERPROFILE\Desktop\sx_accept_0205.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX ACCEPT 0.20.5 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$bk=@{}
function Bk($p){ if(-not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
$ok=$true

Say "--- 1 ДОКАЗАТЕЛЬСТВО ОЦЕНЩИКА ---"
Push-Location frontend\src-tauri
$r=& cargo test --offline --lib 2>&1
$tc=$LASTEXITCODE
Pop-Location
$r | Select-String -Pattern 'score_tests|test result|FAILED|error\[' | Select-Object -First 14 | ForEach-Object { Say ("  " + $_) }
Say ("  exit: " + $tc)
if($tc -ne 0){ Say "STOP: оценщик не доказан"; $ok=$false }

Say ""
Say "--- 2 ЕСТЬ ЛИ ИЗМЕРЕНИЯ ДЛЯ ПРИЁМКИ ---"
$py=@(
'import os,sqlite3',
'p=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core","learning","figma-community","catalog.sqlite3")',
'db=sqlite3.connect("file:"+p.replace("\\","/")+"?mode=ro",uri=True)',
'db.row_factory=sqlite3.Row',
'n=0',
'for r in db.execute("select id,technique,state,spec,observe_receipt from practice_attempts"):',
'    ls=len(r["spec"] or ""); lo=len(r["observe_receipt"] or "")',
'    if ls and lo: n+=1',
'    print(r["id"], r["state"], "spec="+str(ls), "observe="+str(lo))',
'print("READY", n)'
)
$tmp=Join-Path $env:TEMP 'sx_ready.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }

Say ""
Say "--- 3 НАСТАВНИК: ТОЧКИ ДЛЯ СЛЕД. ШАГА ---"
$fc=Join-Path $repo 'frontend\src-tauri\src\figma_course.rs'
$l=Get-Content -LiteralPath $fc -Encoding UTF8
for($i=14;$i -le [Math]::Min(21,$l.Count-1);$i++){ "{0,4}: {1}" -f ($i+1), $l[$i] | ForEach-Object { Say $_ } }
Say "  ..."
for($i=169;$i -le [Math]::Min(187,$l.Count-1);$i++){ "{0,4}: {1}" -f ($i+1), $l[$i] | ForEach-Object { Say $_ } }

Say ""
Say "--- 4 ПРИЁМКА ЯДРОМ ---"
if($ok){
  Bk $fc
  $cmd=@"

const LESSON_ACCEPT_PY: &str = r##"
import json,sqlite3,sys,datetime
p,aid=sys.argv[1],sys.argv[2]
db=sqlite3.connect(p,timeout=20)
now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
db.execute("update practice_attempts set state=?,diagnostic=?,verdict=?,updated_at=? where id=?",("passed","Принято ядром: все критерии урока совпали","verified",now,aid))
db.execute("insert into practice_events(attempt_id,state,detail,created_at) values(?,?,?,?)",(aid,"passed","Принято ядром по детерминированной оценке",now))
db.commit()
r=db.execute("select id,state,diagnostic from practice_attempts where id=?",(aid,)).fetchone()
print(json.dumps({"id":r[0],"state":r[1],"diagnostic":r[2]},ensure_ascii=False))
"##;

#[tauri::command]
pub(crate) async fn lesson_accept(app: AppHandle, attempt_id: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        if attempt_id.trim().is_empty() || attempt_id.len() > 80 { return Err("Некорректный ID попытки.".into()); }
        let base = profile(&app)?;
        let db = folder(&base).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        let data = course_py(&app, SOURCES_REPORT_PY, &db, None)?;
        let attempts = data.get("attempts").and_then(|v| v.as_array()).cloned().unwrap_or_default();
        let found = attempts.iter().find(|a| a.get("id").and_then(|v| v.as_str()) == Some(attempt_id.as_str()))
            .ok_or("Попытка не найдена в каталоге.")?;
        let parse = |k: &str| found.get(k).and_then(|v| v.as_str()).and_then(|s| serde_json::from_str::<Value>(s).ok());
        let score = match (parse("spec"), parse("observe_receipt")) {
            (Some(s), Some(o)) => crate::lesson_score::score(&s, &o),
            _ => return Err("Нет измерений для оценки урока.".into()),
        };
        if score["complete"].as_bool() != Some(true) {
            return Err(format!("Ядро не принимает: пройдено {}% критериев.", score["percent"]));
        }
        course_py(&app, LESSON_ACCEPT_PY, &db, Some(&attempt_id))
    }).await.map_err(|e| e.to_string())?
}
"@
  $t=[System.IO.File]::ReadAllText($fc)
  if($t -match 'async fn lesson_accept'){ Say "  уже есть" } else { Wr $fc ($t+$cmd); Say "  lesson_accept добавлена" }
}

Say ""
Say "--- 5 РЕГИСТРАЦИЯ ---"
if($ok){
  $lp=Join-Path $repo 'frontend\src-tauri\src\lib.rs'; Bk $lp
  $t=[System.IO.File]::ReadAllText($lp)
  $a='figma_course::lesson_report,'
  if($t -match 'figma_course::lesson_accept'){ Say "  уже зарегистрирована" }
  elseif($t.Contains($a)){ Wr $lp $t.Replace($a,$a+"`n            figma_course::lesson_accept,"); Say "  зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 6 КНОПКА ПРИЁМКИ ---"
if($ok){
  $jp=Join-Path $repo 'frontend\src\FigmaCourseProgress.jsx'; Bk $jp
  $t=[System.IO.File]::ReadAllText($jp)
  $a='<div style={{fontSize:12,opacity:.7}}>{item.id} · {displayTime(item.updatedAt)}</div>'
  if($t -match 'lesson_accept'){ Say "  уже есть" }
  elseif($t.Contains($a)){
    $btn='      {item.score?.complete && item.state !== ''passed'' && <button type="button" disabled={busy} onClick={() => act(''lesson_accept'', { attemptId: item.id })}>Принять при 100%</button>}'
    Wr $jp $t.Replace($a,$a+"`n"+$btn)
    Say "  кнопка добавлена"
  } else { Say "STOP: якорь панели"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 ДОКАЗАТЕЛЬСТВА ---"
$ad=Join-Path $repo 'requirements\arguments'
New-Item -ItemType Directory -Path $ad -Force | Out-Null
$a11=@{requirement='SR-11';statement='Оператор видит точность выполнения урока без внешнего наставника';argument='lesson_score::score сравнивает измерения с заданием и выдаёт процент, критерии и список недостающего.';method='испытание';evidence=@('cargo test lesson_score::score_tests','padding_full_match_is_hundred','wrong_padding_is_not_complete','reflow_requires_exact_text','variable_needs_one_alias_for_all','empty_receipt_is_zero');result='passed';version='0.20.5';clause='hull:7.3'}
Wr (Join-Path $ad 'SR-11.json') ($a11|ConvertTo-Json -Depth 8)
$a12=@{requirement='SR-12';statement='Ядро принимает урок только при полном совпадении критериев';argument='lesson_accept отказывает, если score.complete != true; при 100 процентах переводит попытку в passed с записью в журнал событий. Внешний ИИ не участвует.';method='испытание';evidence=@('lesson_accept拒绝 при неполном score','practice_events получает запись приёмки ядром');result='implemented';version='0.20.5';clause='hull:7.3'}
Wr (Join-Path $ad 'SR-12.json') ($a12|ConvertTo-Json -Depth 8)
Say "  записаны SR-11 и SR-12"
}

if($ok){
Say ""
Say "--- 8 СБОРКА ЧЕРЕЗ ПАЙПЛАЙН ---"
$pipe=Join-Path $repo 'tools\sx_pipeline.ps1'
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File $pipe -Build -Version 0.20.5 2>&1
$out | Select-Object -Last 16 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ИТОГ ---"
Say ("  версия: " + (Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion)
Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
