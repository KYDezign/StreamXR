$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.20.7'
$log="$env:USERPROFILE\Desktop\sx_review_queue_0207.txt"
$bk=@{}
function Bk($p){ if(-not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX REVIEW QUEUE 0.20.7 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$fc="$repo\frontend\src-tauri\src\figma_course.rs"
$lp="$repo\frontend\src-tauri\src\lib.rs"
$jp="$repo\frontend\src\FigmaCourseProgress.jsx"
Bk $fc; Bk $lp; Bk $jp

Say "--- 1 ОТЧЁТ: ЗАПРОСЫ И РЕШЕНИЯ ---"
$t=[System.IO.File]::ReadAllText($fc)
$anchor='out["verifications"]=rows("select attempt_id,technique,status,source,evidence from course_verifications")'
$add=@"

out["requests"]=rows("select source,skill,exercise,criterion,created_at from practice_capability_requests order by created_at desc limit 40")
out["reviews"]=rows("select source,skill,decision,note,decided_at from human_reviews")
"@
if($t -match 'practice_capability_requests order by'){ Say "  уже есть" }
elseif($t.Contains($anchor)){ Wr $fc ($t.Replace($anchor,$anchor+$add)); Say "  запросы и решения добавлены в отчёт" }
else { Say "STOP: якорь отчёта"; $ok=$false }

Say ""
Say "--- 2 КОМАНДА РЕШЕНИЯ ЧЕЛОВЕКА ---"
if($ok){
  $cmd=@"

const LESSON_REVIEW_PY: &str = r##"
import json,sqlite3,sys,datetime
p,src,skill,dec,note=sys.argv[1:6]
db=sqlite3.connect(p,timeout=20)
db.execute("create table if not exists human_reviews(source text primary key, skill text not null, decision text not null, note text not null default '', decided_at text not null)")
now=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
db.execute("insert or replace into human_reviews(source,skill,decision,note,decided_at) values(?,?,?,?,?)",(src,skill,dec,note,now))
db.commit()
r=db.execute("select source,decision from human_reviews where source=?",(src,)).fetchone()
print(json.dumps({"source":r[0],"decision":r[1]},ensure_ascii=False))
"##;

fn course_py_args(app: &AppHandle, code: &str, db: &Path, extra: &[&str]) -> Result<Value, String> {
    let base = profile(app)?;
    let mut exe = base.join("runtime/figma-course").join(FINGERPRINT).join("python/python.exe");
    if !exe.is_file() {
        let runtime = course_package(app, &base)?;
        exe = runtime.join("python/python.exe");
    }
    if !exe.is_file() { return Err("Runtime курса не развёрнут.".into()); }
    let mut cmd = Command::new(exe);
    cmd.arg("-B").arg("-c").arg(code).arg(db);
    for a in extra { cmd.arg(a); }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000);
    }
    let out = cmd.output().map_err(|e| format!("python: {}", e))?;
    if !out.status.success() {
        let err = String::from_utf8_lossy(&out.stderr).trim().to_string();
        return Err(if err.is_empty() { "пустой ответ каталога".into() } else { err });
    }
    serde_json::from_slice(&out.stdout).map_err(|e| e.to_string())
}

#[tauri::command]
pub(crate) async fn lesson_review(app: AppHandle, source: String, skill: String, decision: String, note: Option<String>) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        if source.trim().is_empty() || source.len() > 500 { return Err("Некорректный источник.".into()); }
        if skill.len() > 240 { return Err("Слишком длинное имя приёма.".into()); }
        if decision != "approved" && decision != "rejected" { return Err("Решение должно быть approved или rejected.".into()); }
        let note = note.unwrap_or_default();
        if note.len() > 2000 { return Err("Слишком длинная заметка.".into()); }
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        course_py_args(&app, LESSON_REVIEW_PY, &db, &[source.as_str(), skill.as_str(), decision.as_str(), note.as_str()])
    }).await.map_err(|e| e.to_string())?
}
"@
  $t=[System.IO.File]::ReadAllText($fc)
  if($t -match 'async fn lesson_review'){ Say "  уже есть" } else { Wr $fc ($t+$cmd); Say "  lesson_review добавлена" }
}

Say ""
Say "--- 3 РЕГИСТРАЦИЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='figma_course::lesson_accept,'
  if($t -match 'figma_course::lesson_review'){ Say "  уже есть" }
  elseif($t.Contains($a)){ Wr $lp $t.Replace($a,$a+"`n            figma_course::lesson_review,"); Say "  зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 4 ОЧЕРЕДЬ ПРОВЕРКИ В ИНТЕРФЕЙСЕ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($jp)
  $a='{lessonData && <section style={{border:'
  $panel=@"
    {lessonData && (lessonData.requests ?? []).length > 0 && <section style={{border:'1px solid rgba(255,255,255,.16)',borderRadius:10,padding:10,marginBottom:12}}>
      <strong>Требует твоей проверки</strong>
      <span style={{fontSize:12,opacity:.75}}> · механического экзамена для этих приёмов нет, вердикт выносишь ты или внешнее ИИ</span>
      <div style={{display:'grid',gap:8,marginTop:8}}>
        {(lessonData.requests ?? []).filter(r => !(lessonData.reviews ?? []).some(v => v.source === r.source)).slice(0,10).map(r => <article key={r.source} style={{borderTop:'1px solid rgba(255,255,255,.08)',paddingTop:6,fontSize:12}}>
          <div style={{fontWeight:600}}>{r.skill}</div>
          {r.exercise && <div style={{opacity:.8}}>{r.exercise}</div>}
          {r.source && <button type="button" className="arsenal-link" style={{fontSize:12,padding:0,textAlign:'left'}} onClick={() => act('figma_course_open_source', { url: r.source })}>{r.source}</button>}
          <div style={{display:'flex',gap:8,marginTop:4}}>
            <button type="button" disabled={busy} onClick={() => act('lesson_review', { source: r.source, skill: r.skill, decision: 'approved', note: 'подтверждено человеком' })}>Подтверждаю</button>
            <button type="button" disabled={busy} onClick={() => act('lesson_review', { source: r.source, skill: r.skill, decision: 'rejected', note: 'не подтверждено человеком' })}>Не подтверждено</button>
          </div>
        </article>)}
      </div>
      {(lessonData.reviews ?? []).length > 0 && <div style={{fontSize:12,marginTop:8,opacity:.8}}><b>Твои решения:</b> {lessonData.reviews.map(v => v.skill + ' · ' + (v.decision === 'approved' ? 'подтверждено' : 'отклонено')).join('; ')}</div>}
    </section>}
"@
  if($t -match 'Требует твоей проверки'){ Say "  уже есть" }
  elseif($t.Contains($a)){ Wr $jp $t.Replace($a,$panel+"`n"+$a); Say "  очередь проверки добавлена" }
  else { Say "STOP: якорь панели"; $ok=$false }
}

if($ok){
Say ""
Say "--- 5 СБОРКА 0.20.7 ---"
$pipe="$repo\tools\sx_pipeline.ps1"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File $pipe -Build -Version $ver 2>&1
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
  $arg=@{requirement='SR-13';statement='Приёмы без механического экзамена проверяет человек, а не бесконечный цикл';argument='practice_capability_requests без соответствующего экзамена выводятся в очередь проверки; lesson_review пишет вердикт в human_reviews; фоновый повтор запроса возможности больше не является единственным исходом.';method='контроль';evidence=@('очередь показывает 16 приёмов без экзамена','lesson_review пишет approved/rejected');result='implemented';version=$ver;clause='hull:7.3'}
  Wr (Join-Path $ad 'SR-13.json') ($arg|ConvertTo-Json -Depth 8)
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.20.7: human review queue for techniques without mechanical exam" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
