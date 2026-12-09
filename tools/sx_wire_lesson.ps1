$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'
$log="$env:USERPROFILE\Desktop\sx_wire_lesson.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== WIRE LESSON " + (Get-Date -f 'HH:mm:ss') + " ===") -Encoding UTF8
$bk=@{}
function Bk($p){ if(-not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
$ok=$true
$fc="$repo\frontend\src-tauri\src\figma_course.rs"
$lp="$repo\frontend\src-tauri\src\lib.rs"
$jp="$repo\frontend\src\FigmaCourseProgress.jsx"
$sp="$repo\frontend\src-tauri\src\lesson_score.rs"
Say ("lesson_score.rs: " + (Test-Path -LiteralPath $sp))
if(-not (Test-Path -LiteralPath $sp)){ Say "STOP: нет оценщика"; $ok=$false }
if($ok){ Bk $fc; Bk $lp; Bk $jp }
if($ok){
  $t=[System.IO.File]::ReadAllText($fc)
  $o='updated_at,revision,node_id from practice_attempts'
  $n='updated_at,revision,node_id,spec,observe_receipt,explanation from practice_attempts'
  if($t -match 'observe_receipt'){ Say "отчёт уже расширен" } else { Wr $fc $t.Replace($o,$n); Say "поля оценки добавлены" }
}
if($ok){
  $cmd=@"

#[tauri::command]
pub(crate) async fn lesson_report(app: AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        let data = course_py(&app, SOURCES_REPORT_PY, &db, None)?;
        let mut lessons = Vec::new();
        for a in data.get("attempts").and_then(|v| v.as_array()).cloned().unwrap_or_default() {
            let p = |k: &str| a.get(k).and_then(|v| v.as_str()).and_then(|s| serde_json::from_str::<Value>(s).ok());
            let sc = match (p("spec"), p("observe_receipt")) {
                (Some(s), Some(o)) => crate::lesson_score::score(&s, &o),
                _ => json!({"percent":0,"complete":false,"criteria":[],"todo":[],"total":0,"passed":0}),
            };
            lessons.push(json!({"id":a.get("id"),"technique":a.get("technique"),"state":a.get("state"),"source":a.get("source"),"updatedAt":a.get("updated_at"),"score":sc}));
        }
        let accepted = lessons.iter().filter(|l| l["score"]["complete"].as_bool() == Some(true)).count();
        Ok(json!({"lessons":lessons,"accepted":accepted,"total":lessons.len(),"experience":data.get("experience"),"counts":data.get("counts")}))
    }).await.map_err(|e| e.to_string())?
}
"@
  $t=[System.IO.File]::ReadAllText($fc)
  if($t -match 'async fn lesson_report'){ Say "lesson_report уже есть" } else { Wr $fc ($t+$cmd); Say "lesson_report добавлена" }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  if($t -notmatch '(?m)^mod lesson_score;'){
    $m=[regex]::Match($t,'(?m)^mod core_gate;')
    if($m.Success){ $t=$t.Substring(0,$m.Index+$m.Length)+"`nmod lesson_score;"+$t.Substring($m.Index+$m.Length); Wr $lp $t; Say "mod добавлен" } else { Say "STOP: якорь mod"; $ok=$false }
  }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='core_gate::core_gate_check, core_gate::core_gate_registry,'
  if($t -match 'figma_course::lesson_report'){ Say "команда уже есть" }
  elseif($t.Contains($a)){ Wr $lp $t.Replace($a,$a+"`n            figma_course::lesson_report,"); Say "команда зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($jp)
  $a1="const [srcUrl, setSrcUrl] = useState('');"
  $a2="invoke('study_sources_report').then(setSources).catch(() => {});"
  $a3='{sources && (() => {'
  if(-not $t.Contains($a1) -or -not $t.Contains($a2) -or -not $t.Contains($a3)){ Say "STOP: якоря панели"; $ok=$false }
  else {
    $add=''
    if($t -notmatch 'const \[srcLimit'){ $add+="`n  const [srcLimit, setSrcLimit] = useState(6);"; Say "srcLimit объявлен (дефект 0.19.9)" }
    if($t -notmatch 'const \[lessonData'){ $add+="`n  const [lessonData, setLessonData] = useState(null);" }
    if($add.Length -gt 0){ $t=$t.Replace($a1,$a1+$add) }
    if($t -notmatch "invoke\('lesson_report'\)"){ $t=$t.Replace($a2,$a2+"`n      invoke('lesson_report').then(setLessonData).catch(() => {});") }
    if($t -notmatch 'Урок · изучение'){
      $panel=@"
    {lessonData && <section style={{border:'1px solid rgba(255,255,255,.16)',borderRadius:10,padding:10,marginBottom:12}}>
      <strong>Урок · изучение и результат</strong>
      <span style={{fontSize:12,opacity:.75}}> · принято при 100%: {lessonData.accepted} из {lessonData.total}</span>
      {(lessonData.lessons ?? []).slice(0,6).map(item => <article key={item.id} style={{borderTop:'1px solid rgba(255,255,255,.08)',marginTop:8,paddingTop:6,fontSize:12}}>
        <div><b>{item.technique}</b> · {item.score?.percent ?? 0}% ({item.score?.passed ?? 0}/{item.score?.total ?? 0}) · {item.id}</div>
        {item.source && <button type="button" className="arsenal-link" style={{fontSize:12,padding:0}} onClick={() => act('figma_course_open_source',{url:item.source})}>{item.source}</button>}
        {(item.score?.todo ?? []).length > 0 && <div><b>Что нужно сделать:</b> {item.score.todo.map(r => r.title + ': нужно ' + r.expected + ', сейчас ' + r.actual).join('; ')}</div>}
        {(item.score?.criteria ?? []).length > 0 && <details><summary style={{cursor:'pointer'}}>Критерии урока</summary><ul style={{margin:'4px 0 0 16px',padding:0}}>{item.score.criteria.map(r => <li key={r.id}>{r.ok ? '✓' : '✗'} {r.title}: {r.expected} → {r.actual}</li>)}</ul></details>}
      </article>)}
      {(lessonData.experience ?? []).length > 0 && <div style={{fontSize:12,marginTop:8}}><b>Что узнано:</b> {lessonData.experience.map(r => r.technique + ' · ' + r.finding + ' (' + r.confirmations + ')').join('; ')}</div>}
    </section>}
"@
      $t=$t.Replace($a3,$panel+"`n"+$a3); Say "панель урока добавлена"
    }
    Wr $jp $t
  }
}
if($ok){
  $j=[System.IO.File]::ReadAllText($jp)
  Say ("srcLimit объявлен: " + ($j -match 'const \[srcLimit'))
  Say ("lessonData объявлен: " + ($j -match 'const \[lessonData'))
  Say ("lesson_report вызывается: " + ($j -match "invoke\('lesson_report'\)"))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("откат: " + $bk.Count) }
Say ("ИТОГ: " + $(if($ok){'ПАТЧ ГОТОВ'}else{'ОСТАНОВЛЕНО'}))
Say ("Лог: " + $log)
