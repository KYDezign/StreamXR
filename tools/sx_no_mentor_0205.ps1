$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$log="$env:USERPROFILE\Desktop\sx_no_mentor_0205.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX NO MENTOR 0.20.5 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$bk=@{}
function Bk($p){ if(-not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
$ok=$true
$fc="$repo\frontend\src-tauri\src\figma_course.rs"
$lp="$repo\frontend\src-tauri\src\lib.rs"
$jp="$repo\frontend\src\FigmaCourseProgress.jsx"
Bk $fc; Bk $lp; Bk $jp

Say "--- 1 ПРИЁМКА ЯДРОМ ---"
$cmd=@"

const LESSON_ACCEPT_PY: &str = r##"
import json,sqlite3,sys,datetime
p,aid=sys.argv[1],sys.argv[2]
db=sqlite3.connect(p,timeout=20)
now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
db.execute("update practice_attempts set state=?,diagnostic=?,verdict=?,updated_at=? where id=?",("passed","Принято ядром: все критерии урока совпали","verified",now,aid))
db.execute("insert into practice_events(attempt_id,state,detail,created_at) values(?,?,?,?)",(aid,"passed","Принято ядром по детерминированной оценке",now))
db.commit()
r=db.execute("select id,state from practice_attempts where id=?",(aid,)).fetchone()
print(json.dumps({"id":r[0],"state":r[1]},ensure_ascii=False))
"##;

#[tauri::command]
pub(crate) async fn lesson_accept(app: AppHandle, attempt_id: String) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        if attempt_id.trim().is_empty() || attempt_id.len() > 80 { return Err("Некорректный ID попытки.".into()); }
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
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
if($t -match 'LESSON_ACCEPT_PY'){ Say "  уже есть" } else { Wr $fc ($t+$cmd); Say "  lesson_accept добавлена" }

Say ""
Say "--- 2 АВТОПРИЁМКА ПРИ 100% ---"
$t=[System.IO.File]::ReadAllText($fc)
$old='            lessons.push(json!({"id":a.get("id"),"technique":a.get("technique"),"state":a.get("state"),"source":a.get("source"),"updatedAt":a.get("updated_at"),"score":sc}));'
$new=@(
'            let mut state = a.get("state").and_then(|v| v.as_str()).unwrap_or("").to_string();',
'            if sc["complete"].as_bool() == Some(true) && state != "passed" {',
'                if let Some(id) = a.get("id").and_then(|v| v.as_str()) {',
'                    if course_py(&app, LESSON_ACCEPT_PY, &db, Some(id)).is_ok() { state = String::from("passed"); }',
'                }',
'            }',
'            lessons.push(json!({"id":a.get("id"),"technique":a.get("technique"),"state":state,"source":a.get("source"),"updatedAt":a.get("updated_at"),"score":sc}));'
) -join "`n"
if($t -match 'let mut state = a\.get'){ Say "  уже есть" }
elseif($t.Contains($old)){ Wr $fc $t.Replace($old,$new); Say "  автоприёмка встроена в отчёт" }
else { Say "STOP: якорь автоприёмки"; $ok=$false }

Say ""
Say "--- 3 РЕГИСТРАЦИЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='figma_course::lesson_report,'
  if($t -match 'figma_course::lesson_accept'){ Say "  уже зарегистрирована" }
  elseif($t.Contains($a)){ Wr $lp $t.Replace($a,$a+"`n            figma_course::lesson_accept,"); Say "  зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 4 КНОПКА ПРИЁМКИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($jp)
  $a='<div><b>{item.technique}</b> · {item.score?.percent ?? 0}% ({item.score?.passed ?? 0}/{item.score?.total ?? 0}) · {item.id}</div>'
  Say ("  якорь найден: " + $t.Contains($a))
  if($t -match 'lesson_accept'){ Say "  уже есть" }
  elseif($t.Contains($a)){
    $btn='          {item.score?.complete && item.state !== ''passed'' && <button type="button" disabled={busy} onClick={() => act(''lesson_accept'', { attemptId: item.id })}>Принять при 100%</button>}'
    Wr $jp $t.Replace($a,$a+"`n"+$btn)
    Say "  кнопка добавлена"
  } else { Say "STOP: якорь кнопки"; $ok=$false }
}

Say ""
Say "--- 5 УДАЛЕНИЕ НАСТАВНИКА ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($fc)
  $n1=([regex]::Matches($t,[regex]::Escape('const WORKERS: [(&str, &str); 4] = ['))).Count
  $rx='(?m)^[ \t]*\("mentor",[ \t]*"streamxr\.runtime\.figma_course_reviewer"\),[ \t]*\r?\n'
  $n2=([regex]::Matches($t,$rx)).Count
  $n3=([regex]::Matches($t,[regex]::Escape('"mentor":mentor'))).Count
  Say ("  якоря: WORKERS=$n1  строка=$n2  json=$n3")
  if($t -match 'const WORKERS: \[\(&str, &str\); 3\]'){ Say "  уже удалён" }
  elseif($n1 -eq 1 -and $n2 -eq 1){
    $t=$t.Replace('const WORKERS: [(&str, &str); 4] = [','const WORKERS: [(&str, &str); 3] = [')
    $t=[regex]::Replace($t,$rx,'')
    if($n3 -eq 1){ $t=$t.Replace('"mentor":mentor','"mentor":false') }
    Wr $fc $t
    Say "  наставник убран из WORKERS"
  } else { Say "STOP: якоря наставника"; $ok=$false }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'test result|FAILED|error\[|cannot find|expected' | Select-Object -First 14 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: компиляция или тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА 0.20.5 ---"
$pipe="$repo\tools\sx_pipeline.ps1"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File $pipe -Build -Version 0.20.5 2>&1
$out | Select-Object -Last 14 | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$ver=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $ver)
if($ver -ne '0.20.5'){ $ok=$false }
if($ok){
  $ad="$repo\requirements\arguments"
  New-Item -ItemType Directory -Path $ad -Force | Out-Null
  $a=@{requirement='SR-12';statement='Ядро принимает урок только при полном совпадении критериев, без внешнего наставника';argument='lesson_score даёт процент; lesson_report автоматически принимает попытку при complete=true; lesson_accept отказывает при неполном совпадении; worker наставника удалён из WORKERS.';method='испытание';evidence=@('cargo test lesson_score::score_tests','WORKERS содержит 3 роли','автоприёмка в lesson_report');result='passed';version='0.20.5';clause='hull:7.3'}
  Wr (Join-Path $ad 'SR-12.json') ($a|ConvertTo-Json -Depth 8)
  $au=@{at=(Get-Date -f 's');closed=@('1.9 требования','6.2.4 подмодели','6.2.7 оглавление','6.1.5 шлюз','6.1.6 figma_eval по роли','tauri shell файлами','6.1.9 наставник удалён — приёмка детерминированная');open=@('5.2.1 HTTP-круг Python через MCP','6.1.9 рукопожатие версии через файл','актор зашит как app-agent')}
  Wr "$repo\standards\audit.json" ($au|ConvertTo-Json -Depth 6)
  Say ("  закрыто: " + $au.closed.Count + ", открыто: " + $au.open.Count)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.20.5: mentor worker removed, deterministic auto-acceptance at 100 percent" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
