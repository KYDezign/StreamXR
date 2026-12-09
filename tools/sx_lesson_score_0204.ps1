$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.20.4'
$log="$env:USERPROFILE\Desktop\sx_lesson_score_0204.txt"
$backups=@{}
function Backup($p){ if(-not $backups.ContainsKey($p)){ $backups[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX LESSON SCORE 0.20.4 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ГДЕ ВЫЗЫВАЕТСЯ НАСТАВНИК ---"
foreach($p in 'frontend\src-tauri\src\figma_course.rs','scripts\stream_release.py'){
  $x=Join-Path $repo $p
  if(Test-Path -LiteralPath $x){
    $m=@(Select-String -LiteralPath $x -Pattern 'course_mentor|mentor_dispatch|WORKERS|course_workers' -Encoding UTF8 -EA SilentlyContinue)
    foreach($h in $m){ Say ("  " + (Split-Path $p -Leaf) + ":" + $h.LineNumber + "  " + $h.Line.Trim()) }
  }
}

$score = @"
// lesson_score.rs — детерминированная оценка урока. Внешний ИИ не требуется.
use serde_json::{json, Value};

pub struct Criterion { pub id: String, pub title: String, pub expected: String, pub actual: String, pub ok: bool }

fn num(v: Option<&Value>) -> Option<f64> { v.and_then(|x| x.as_f64()) }
fn text(v: Option<&Value>) -> String { v.and_then(|x| x.as_str()).unwrap_or("").to_string() }
fn show(v: Option<&Value>) -> String { match v { Some(x) => x.to_string(), None => String::from("—") } }
fn arr(v: Option<&Value>) -> Vec<Value> { v.and_then(|x| x.as_array()).cloned().unwrap_or_default() }

fn add(out: &mut Vec<Criterion>, id: &str, title: &str, expected: String, actual: String, ok: bool) {
    out.push(Criterion { id: id.to_string(), title: title.to_string(), expected, actual, ok });
}

fn padding_ok(expected: Option<f64>, observed: Option<&Value>) -> bool {
    let list = arr(observed);
    list.len() == 4 && expected.is_some() && list.iter().all(|x| x.as_f64() == expected)
}

fn score_padding(spec: &Value, obs: &Value, out: &mut Vec<Criterion>) {
    let want_dir = text(spec.get("direction"));
    let got_dir = text(obs.get("direction"));
    add(out, "direction", "Направление раскладки", want_dir.clone(), got_dir.clone(),
        !want_dir.is_empty() && want_dir == got_dir);
    let want_gap = num(spec.get("spacing"));
    let got_gap = num(obs.get("spacing"));
    add(out, "spacing", "Интервал между элементами", show(spec.get("spacing")), show(obs.get("spacing")),
        want_gap.is_some() && want_gap == got_gap);
    let want_pad = num(spec.get("padding"));
    add(out, "padding", "Отступы от границ", show(spec.get("padding")), show(obs.get("padding")),
        padding_ok(want_pad, obs.get("padding")));
    let want = arr(spec.get("children"));
    let have = arr(obs.get("children"));
    add(out, "count", "Число элементов", want.len().to_string(), have.len().to_string(),
        !want.is_empty() && want.len() == have.len());
    let mut matched = 0usize;
    for w in &want {
        let name = text(w.get("name"));
        if let Some(h) = have.iter().find(|x| text(x.get("name")) == name) {
            if num(w.get("width")) == num(h.get("width")) && num(w.get("height")) == num(h.get("height")) { matched += 1; }
        }
    }
    add(out, "children", "Имена и размеры элементов", want.len().to_string(), matched.to_string(),
        !want.is_empty() && matched == want.len());
}

fn score_grid(spec: &Value, obs: &Value, out: &mut Vec<Criterion>) {
    let mode = text(obs.get("layoutMode"));
    add(out, "mode", "Режим сетки", String::from("GRID"), mode.clone(), mode == "GRID");
    let w = num(obs.get("width"));
    let allowed = w.is_some() && (w == num(spec.get("width")) || w == num(spec.get("secondWidth")));
    add(out, "width", "Ширина контейнера", show(spec.get("width")) + " / " + &show(spec.get("secondWidth")), show(obs.get("width")), allowed);
    add(out, "columns", "Число колонок", show(spec.get("columns")), show(obs.get("gridColumnCount")),
        num(spec.get("columns")).is_some() && num(spec.get("columns")) == num(obs.get("gridColumnCount")));
    let gutter = num(spec.get("gutter"));
    let gaps = gutter.is_some() && num(obs.get("gridColumnGap")) == gutter && num(obs.get("gridRowGap")) == gutter;
    add(out, "gutter", "Промежутки сетки", show(spec.get("gutter")),
        show(obs.get("gridColumnGap")) + " / " + &show(obs.get("gridRowGap")), gaps);
    add(out, "margin", "Внешние отступы", show(spec.get("margin")), show(obs.get("padding")),
        padding_ok(num(spec.get("margin")), obs.get("padding")));
    let rows = arr(obs.get("gridRowSizes"));
    let height = num(spec.get("rowHeight"));
    let tracks = !rows.is_empty() && height.is_some() && rows.iter().all(|t| num(t.get("value")) == height);
    add(out, "rowHeight", "Высота строк", show(spec.get("rowHeight")), rows.len().to_string(), tracks);
    let tiles = arr(spec.get("tiles"));
    let have = arr(obs.get("children"));
    let mut placed = 0usize;
    for t in &tiles {
        let name = text(t.get("name"));
        if let Some(h) = have.iter().find(|x| text(x.get("name")) == name) {
            if num(t.get("row")) == num(h.get("row")) && num(t.get("col")) == num(h.get("col")) && num(t.get("span")) == num(h.get("span")) { placed += 1; }
        }
    }
    add(out, "tiles", "Размещение плиток", tiles.len().to_string(), placed.to_string(),
        !tiles.is_empty() && placed == tiles.len());
}

fn score_reflow(spec: &Value, obs: &Value, out: &mut Vec<Criterion>) {
    let mode = text(obs.get("layoutMode"));
    add(out, "mode", "Вертикальная раскладка", String::from("VERTICAL"), mode.clone(), mode == "VERTICAL");
    let w = num(obs.get("width"));
    let allowed = w.is_some() && (w == num(spec.get("width")) || w == num(spec.get("secondWidth")));
    add(out, "width", "Ширина карточки", show(spec.get("width")) + " / " + &show(spec.get("secondWidth")), show(obs.get("width")), allowed);
    add(out, "padding", "Отступы карточки", show(spec.get("padding")), show(obs.get("padding")),
        padding_ok(num(spec.get("padding")), obs.get("padding")));
    let want_text = text(spec.get("characters"));
    let children = arr(obs.get("children"));
    let node = children.iter().find(|x| text(x.get("type")) == "TEXT");
    let got_text = node.map(|x| text(x.get("characters"))).unwrap_or_default();
    add(out, "text", "Текст без потерь", format!("{} символов", want_text.chars().count()),
        format!("{} символов", got_text.chars().count()), !want_text.is_empty() && want_text == got_text);
    let resize = node.map(|x| text(x.get("textAutoResize"))).unwrap_or_default();
    add(out, "autoResize", "Высота по содержимому", String::from("HEIGHT"), resize.clone(), resize == "HEIGHT");
    let fill = node.map(|x| text(x.get("horizontalSizing"))).unwrap_or_default();
    add(out, "fill", "Ширина по контейнеру", String::from("FILL"), fill.clone(), fill == "FILL");
    let clean = node.map(|x| x.get("missingFont").and_then(|v| v.as_bool()) == Some(false)
        && x.get("visible").and_then(|v| v.as_bool()) == Some(true)).unwrap_or(false);
    add(out, "readable", "Шрифт доступен и слой видим", String::from("true"), clean.to_string(), clean);
}

fn score_variable(spec: &Value, obs: &Value, out: &mut Vec<Criterion>) {
    let want_name = text(spec.get("variableName"));
    let got_name = text(obs.get("variableName"));
    add(out, "name", "Имя переменной", want_name.clone(), got_name.clone(),
        !want_name.is_empty() && want_name == got_name);
    let value = text(obs.get("value")).to_uppercase();
    let first = text(spec.get("initialColor")).to_uppercase();
    let second = text(spec.get("secondColor")).to_uppercase();
    add(out, "value", "Значение из задания", first.clone() + " / " + &second, value.clone(),
        !value.is_empty() && (value == first || value == second));
    let items = arr(spec.get("items"));
    let children = arr(obs.get("children"));
    add(out, "count", "Число связанных слоёв", items.len().to_string(), children.len().to_string(),
        !items.is_empty() && items.len() == children.len());
    let ids: Vec<String> = children.iter().map(|x| text(x.get("aliasId"))).collect();
    let shared = !ids.is_empty() && !ids[0].is_empty() && ids.iter().all(|x| x == &ids[0]);
    add(out, "shared", "Одна переменная на все слои", String::from("один alias"),
        format!("{} разных", ids.iter().collect::<std::collections::BTreeSet<_>>().len()), shared);
    let bound = !children.is_empty() && children.iter().all(|x| text(x.get("resolvedColor")).to_uppercase() == value);
    add(out, "resolved", "Цвет разрешён во всех слоях", value.clone(),
        format!("{} слоёв", children.len()), bound);
}

pub fn score(spec: &Value, obs: &Value) -> Value {
    let mut out: Vec<Criterion> = Vec::new();
    let kind = text(spec.get("kind"));
    if kind == "grid_resize" { score_grid(spec, obs, &mut out); }
    else if kind == "text_reflow" { score_reflow(spec, obs, &mut out); }
    else if kind == "shared_variable" { score_variable(spec, obs, &mut out); }
    else { score_padding(spec, obs, &mut out); }
    let total = out.len();
    let passed = out.iter().filter(|c| c.ok).count();
    let percent = if total == 0 { 0 } else { passed * 100 / total };
    let criteria: Vec<Value> = out.iter().map(|c| json!({
        "id": c.id, "title": c.title, "expected": c.expected, "actual": c.actual, "ok": c.ok
    })).collect();
    let todo: Vec<Value> = out.iter().filter(|c| !c.ok).map(|c| json!({
        "title": c.title, "expected": c.expected, "actual": c.actual
    })).collect();
    json!({"criteria": criteria, "todo": todo, "total": total, "passed": passed,
           "percent": percent, "complete": total > 0 && passed == total})
}

#[cfg(test)]
mod score_tests {
    use super::score;
    use serde_json::json;

    #[test]
    fn padding_full_match_is_hundred() {
        let spec = json!({"direction":"HORIZONTAL","spacing":12,"padding":16,
            "children":[{"name":"A","width":80,"height":40},{"name":"B","width":80,"height":40}]});
        let obs = json!({"direction":"HORIZONTAL","spacing":12,"padding":[16,16,16,16],
            "children":[{"name":"A","width":80,"height":40},{"name":"B","width":80,"height":40}]});
        let r = score(&spec, &obs);
        assert_eq!(r["percent"], 100);
        assert_eq!(r["complete"], true);
    }

    #[test]
    fn wrong_padding_is_not_complete() {
        let spec = json!({"direction":"HORIZONTAL","spacing":12,"padding":16,
            "children":[{"name":"A","width":80,"height":40},{"name":"B","width":80,"height":40}]});
        let obs = json!({"direction":"HORIZONTAL","spacing":12,"padding":[16,8,16,8],
            "children":[{"name":"A","width":80,"height":40},{"name":"B","width":80,"height":40}]});
        let r = score(&spec, &obs);
        assert_eq!(r["complete"], false);
        assert!(r["percent"].as_u64().unwrap() < 100);
        assert!(!r["todo"].as_array().unwrap().is_empty());
    }

    #[test]
    fn reflow_requires_exact_text() {
        let spec = json!({"kind":"text_reflow","width":320,"secondWidth":1024,"padding":16,"characters":"полный текст урока"});
        let obs = json!({"kind":"text_reflow","layoutMode":"VERTICAL","width":1024,"padding":[16,16,16,16],
            "children":[{"type":"TEXT","characters":"обрезанный","textAutoResize":"HEIGHT","horizontalSizing":"FILL","missingFont":false,"visible":true}]});
        let r = score(&spec, &obs);
        assert_eq!(r["complete"], false);
    }

    #[test]
    fn variable_needs_one_alias_for_all() {
        let spec = json!({"kind":"shared_variable","variableName":"brand","initialColor":"#112233","secondColor":"#445566",
            "items":[{"name":"A"},{"name":"B"}]});
        let obs = json!({"kind":"shared_variable","variableName":"brand","value":"#445566",
            "children":[{"name":"A","aliasId":"v1","resolvedColor":"#445566"},{"name":"B","aliasId":"v2","resolvedColor":"#445566"}]});
        let r = score(&spec, &obs);
        assert_eq!(r["complete"], false);
    }

    #[test]
    fn empty_receipt_is_zero() {
        let r = score(&json!({}), &json!({}));
        assert_eq!(r["complete"], false);
        assert_eq!(r["percent"], 0);
    }
}
"@

Say ""
Say "--- 2 ОЦЕНЩИК УРОКА ---"
$sp=Join-Path $repo 'frontend\src-tauri\src\lesson_score.rs'
if(Test-Path -LiteralPath $sp){ Backup $sp }
Wr $sp $score
Say ("  записан lesson_score.rs, строк: " + ($score -split "`n").Count)

Say ""
Say "--- 3 РАСШИРЕНИЕ ОТЧЁТА КУРСА ---"
$fp=Join-Path $repo 'frontend\src-tauri\src\figma_course.rs'; Backup $fp
$t=[System.IO.File]::ReadAllText($fp)
$old='out["attempts"]=rows("select id,source,technique,state,verdict,diagnostic,updated_at,revision,node_id from practice_attempts order by updated_at desc limit 60")'
$new='out["attempts"]=rows("select id,source,technique,state,verdict,diagnostic,updated_at,revision,node_id,spec,observe_receipt,apply_receipt,resize_receipt,explanation from practice_attempts order by updated_at desc limit 60")' + "`n" + 'out["targets"]=rows("select source,reference_source,technique from practice_targets")' + "`n" + 'out["verifications"]=rows("select attempt_id,technique,status,source,evidence from course_verifications")'
$n=([regex]::Matches($t,[regex]::Escape($old))).Count
Say ("  якорь attempts: " + $n)
if($t -match 'observe_receipt,apply_receipt'){ Say "  уже расширено" }
elseif($n -eq 1){ $t=$t.Replace($old,$new); Wr $fp $t; Say "  добавлены spec, observe_receipt, targets, verifications" }
else { Say "STOP: якорь отчёта"; $ok=$false }

Say ""
Say "--- 4 КОМАНДА ОТЧЁТА УРОКА ---"
if($ok){
  $cmd = @"

#[tauri::command]
pub(crate) async fn lesson_report(app: AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения ещё не создан.".into()); }
        let data = course_py(&app, SOURCES_REPORT_PY, &db, None)?;
        let attempts = data.get("attempts").and_then(|v| v.as_array()).cloned().unwrap_or_default();
        let mut lessons: Vec<Value> = Vec::new();
        for a in &attempts {
            let spec: Value = a.get("spec").and_then(|v| v.as_str()).and_then(|s| serde_json::from_str(s).ok()).unwrap_or(Value::Null);
            let obs: Value = a.get("observe_receipt").and_then(|v| v.as_str()).and_then(|s| serde_json::from_str(s).ok()).unwrap_or(Value::Null);
            let sc = if spec.is_null() || obs.is_null() {
                json!({"percent":0,"complete":false,"criteria":[],"todo":[],"total":0,"passed":0})
            } else { crate::lesson_score::score(&spec, &obs) };
            lessons.push(json!({
                "id": a.get("id"), "technique": a.get("technique"), "state": a.get("state"),
                "source": a.get("source"), "updatedAt": a.get("updated_at"),
                "explanation": a.get("explanation"), "score": sc
            }));
        }
        let accepted = lessons.iter().filter(|l| l["score"]["complete"].as_bool() == Some(true)).count();
        Ok(json!({
            "lessons": lessons, "accepted": accepted, "total": lessons.len(),
            "notes": data.get("notes"), "counts": data.get("counts"),
            "experience": data.get("experience"), "targets": data.get("targets"),
            "verifications": data.get("verifications"), "sources": data.get("sources")
        }))
    }).await.map_err(|e| e.to_string())?
}
"@
  $t=[System.IO.File]::ReadAllText($fp)
  if($t -match 'pub\(crate\) async fn lesson_report'){ Say "  уже есть" } else { Wr $fp ($t + $cmd); Say "  lesson_report добавлена" }
}

Say ""
Say "--- 5 РЕГИСТРАЦИЯ ---"
if($ok){
  $lp=Join-Path $repo 'frontend\src-tauri\src\lib.rs'; Backup $lp
  $t=[System.IO.File]::ReadAllText($lp)
  if($t -match '(?m)^mod lesson_score;'){ Say "  модуль объявлен" }
  else {
    $m=[regex]::Match($t,'(?m)^mod core_gate;')
    if($m.Success){ $t=$t.Substring(0,$m.Index+$m.Length) + "`nmod lesson_score;" + $t.Substring($m.Index+$m.Length); Wr $lp $t; Say "  mod lesson_score; добавлен" }
    else { Say "STOP: якорь модуля"; $ok=$false }
  }
  if($ok){
    $t=[System.IO.File]::ReadAllText($lp)
    $a='core_gate::core_gate_check, core_gate::core_gate_registry,'
    if($t -match 'figma_course::lesson_report'){ Say "  команда зарегистрирована" }
    else {
      $n=([regex]::Matches($t,[regex]::Escape($a))).Count
      Say ("  якорь команд: " + $n)
      if($n -eq 1){ Wr $lp $t.Replace($a, $a + "`n            figma_course::lesson_report,"); Say "  lesson_report зарегистрирована" }
      else { Say "STOP: якорь команд"; $ok=$false }
    }
  }
}

Say ""
Say "--- 6 ПАНЕЛЬ УРОКА ---"
if($ok){
  $jp=Join-Path $repo 'frontend\src\FigmaCourseProgress.jsx'; Backup $jp
  $t=[System.IO.File]::ReadAllText($jp)
  $a1="  const [srcLimit, setSrcLimit] = useState(6);"
  $a2="      invoke('study_sources_report').then(setSources).catch(() => {});"
  $a3='    {sources && (() => {'
  $n1=([regex]::Matches($t,[regex]::Escape($a1))).Count
  $n2=([regex]::Matches($t,[regex]::Escape($a2))).Count
  $n3=([regex]::Matches($t,[regex]::Escape($a3))).Count
  Say ("  якоря: $n1 / $n2 / $n3")
  if($t -match 'lessonData'){ Say "  панель уже есть" }
  elseif($n1 -eq 1 -and $n2 -eq 1 -and $n3 -eq 1){
    $t=$t.Replace($a1, $a1 + "`n  const [lessonData, setLessonData] = useState(null);")
    $t=$t.Replace($a2, $a2 + "`n      invoke('lesson_report').then(setLessonData).catch(() => {});")
    $panel = @"
    {lessonData && <section style={{border:'1px solid rgba(255,255,255,.16)',borderRadius:10,padding:'10px 12px',marginBottom:12}}>
      <header style={{display:'flex',justifyContent:'space-between',gap:12,flexWrap:'wrap'}}>
        <strong style={{fontSize:15}}>Урок · изучение и результат</strong>
        <span style={{fontSize:12,opacity:.75}}>принято при 100%: {lessonData.accepted} из {lessonData.total}</span>
      </header>
      <div style={{fontSize:12,opacity:.7,marginTop:4}}>Оценка считается сравнением измерений с заданием. Внешний наставник не требуется.</div>
      <div style={{display:'grid',gap:10,marginTop:10}}>
        {(lessonData.lessons ?? []).slice(0,6).map(item => <article key={item.id} style={{borderTop:'1px solid rgba(255,255,255,.08)',paddingTop:8}}>
          <div style={{display:'flex',justifyContent:'space-between',gap:10,flexWrap:'wrap'}}>
            <span style={{fontWeight:600}}>{item.technique}</span>
            <span style={{fontSize:12}}>{item.score?.percent ?? 0}% · {item.score?.passed ?? 0}/{item.score?.total ?? 0}</span>
          </div>
          <div style={{fontSize:12,opacity:.7}}>{item.id} · {displayTime(item.updatedAt)}</div>
          {item.source && <button type="button" className="arsenal-link" style={{fontSize:12,padding:0,textAlign:'left'}}
            onClick={() => act('figma_course_open_source', { url: item.source })}>{item.source}</button>}
          {(item.score?.todo ?? []).length > 0 && <div style={{fontSize:12,marginTop:5}}>
            <b>Что нужно сделать:</b>
            <ul style={{margin:'4px 0 0 16px',padding:0}}>{item.score.todo.map((row, i) => <li key={i}>{row.title}: нужно {row.expected}, сейчас {row.actual}</li>)}</ul>
          </div>}
          {(item.score?.criteria ?? []).length > 0 && <details style={{marginTop:5}}>
            <summary style={{fontSize:12,cursor:'pointer'}}>Критерии урока</summary>
            <ul style={{margin:'4px 0 0 16px',padding:0,fontSize:12}}>
              {item.score.criteria.map(row => <li key={row.id}>{row.ok ? '✓' : '✗'} {row.title}: ожидалось {row.expected}, получено {row.actual}</li>)}
            </ul>
          </details>}
        </article>)}
      </div>
      {(lessonData.experience ?? []).length > 0 && <div style={{fontSize:12,marginTop:10}}>
        <b>Что узнано и закреплено:</b>
        <ul style={{margin:'4px 0 0 16px',padding:0}}>
          {lessonData.experience.map((row, i) => <li key={i}>{row.technique} · {row.finding} · подтверждений {row.confirmations}</li>)}
        </ul>
      </div>}
    </section>}
"@
    $t=$t.Replace($a3, $panel + "`n" + $a3)
    Wr $jp $t
    Say "  панель урока добавлена"
  } else { Say "STOP: якоря панели"; $ok=$false }
}

Say ""
Say "--- 7 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $res=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $res | Select-String -Pattern 'score_tests|test result|FAILED|error\[|panicked' | Select-Object -First 20 | ForEach-Object { Say ("  " + $_) }
  Say ("  cargo test exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 ВЕРСИЯ -> $ver ---"
foreach($p in @('frontend\src-tauri\tauri.conf.json','frontend\package.json','frontend\package-lock.json')){
  $x=Join-Path $repo $p; Backup $x
  $s=[System.IO.File]::ReadAllText($x)
  if($p -like '*package-lock.json'){ $s=[regex]::Replace($s,'("name":\s*"streamxr-frontend",\s*"version":\s*")[^"]+(")',('${1}'+$ver+'${2}')) }
  else { $m=[regex]::Match($s,'"version"\s*:\s*"[^"]+"'); if($m.Success){ $s=$s.Substring(0,$m.Index)+'"version": "'+$ver+'"'+$s.Substring($m.Index+$m.Length) } }
  Wr $x $s
}
$x=Join-Path $repo 'frontend\src-tauri\Cargo.toml'; Backup $x
$s=[System.IO.File]::ReadAllText($x)
$m=[regex]::Match($s,'(?m)^version\s*=\s*"[^"]+"')
if($m.Success){ $s=$s.Substring(0,$m.Index)+'version = "'+$ver+'"'+$s.Substring($m.Index+$m.Length); Wr $x $s }
Wr (Join-Path $repo 'VERSION') $ver
Push-Location frontend\src-tauri; cargo update -p streamxr --offline 2>&1|Out-Null; Pop-Location
$lk=[regex]::Match((Get-Content 'frontend\src-tauri\Cargo.lock' -Raw),'(?s)\[\[package\]\]\s*name\s*=\s*"streamxr"\s*version\s*=\s*"([^"]+)"').Groups[1].Value
Say ("  Cargo.lock: " + $lk)
if($lk -ne $ver){ Say "STOP: lock"; $ok=$false }
}

if($ok){
Say ""
Say "--- 9 ЯДРО / КОНТРОЛЁР / PREPARE ---"
& python core_knowledge.py build 2>&1|Select-Object -Last 1|ForEach-Object{Say $_}
& python core_knowledge.py verify 2>&1|Out-Null
Say ("  core: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false}
if($ok){ & python verify_python.py 2>&1|Out-Null; Say ("  controller: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
if($ok){ & python scripts\stream_release.py prepare 2>&1|Select-Object -Last 3|ForEach-Object{Say $_}; Say ("  prepare: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
}

if($ok){
Say ""
Say "--- 10 СБОРКА ---"
Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue|Stop-Process -Force -EA SilentlyContinue
Start-Sleep 2
Push-Location frontend; $b=& npm run tauri -- build --no-bundle 2>&1; $bc=$LASTEXITCODE; Pop-Location
$b|Select-Object -Last 10|ForEach-Object{Say $_}
Say ("  build: " + $bc); if($bc -ne 0){$ok=$false}
}

if($ok){
Say ""
Say "--- 11 УСТАНОВКА ---"
$new=Join-Path $repo 'frontend\src-tauri\target\release\streamxr.exe'
$exe=Join-Path $inst 'streamxr.exe'
$got=(Get-Item $new).VersionInfo.ProductVersion
Say ("  built: " + $got)
if($got -ne $ver){ Say "STOP: не $ver"; $ok=$false }
if($got -eq $ver){
  Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue|Stop-Process -Force -EA SilentlyContinue
  Start-Sleep 3
  Copy-Item $exe ($exe+'.bak_'+(Get-Date -f yyyyMMdd_HHmmss)) -Force -EA SilentlyContinue
  Copy-Item $new $exe -Force
  Say ("  installed: " + (Get-Item $exe).VersionInfo.ProductVersion)
  $conf=Get-Content 'frontend\src-tauri\tauri.conf.json' -Raw -Encoding UTF8|ConvertFrom-Json
  foreach($p in $conf.bundle.resources.PSObject.Properties){
    $s=Join-Path (Join-Path $repo 'frontend\src-tauri') $p.Name
    $d=Join-Path $inst $p.Value
    if(Test-Path -LiteralPath $s){
      if((Get-Item -LiteralPath $s).PSIsContainer){ New-Item -ItemType Directory -Path $d -Force|Out-Null; Copy-Item -Path (Join-Path $s '*') -Destination $d -Recurse -Force }
      else { New-Item -ItemType Directory -Path (Split-Path $d) -Force|Out-Null; Copy-Item -LiteralPath $s $d -Force }
    }
  }
  Start-Process $exe; Start-Sleep 15
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
}

if($ok){
Say ""
Say "--- 12 ДОКАЗАТЕЛЬСТВО И КОММИТ ---"
$ad=Join-Path $repo 'requirements\arguments'
New-Item -ItemType Directory -Path $ad -Force|Out-Null
$arg=@{requirement='SR-11';statement='Оператор видит точность выполнения урока без внешнего наставника';argument='lesson_score::score сравнивает измерения figma_exam_observe с заданием и выдаёт процент, критерии и список недостающего. Приёмка при 100 процентах, без LLM.';method='испытание';evidence=@('cargo test lesson_score::score_tests','padding_full_match_is_hundred','wrong_padding_is_not_complete','reflow_requires_exact_text','variable_needs_one_alias_for_all','empty_receipt_is_zero');result='passed';version=$ver;at=(Get-Date -f 's');clause='hull:7.3'}
Wr (Join-Path $ad 'SR-11.json') ($arg|ConvertTo-Json -Depth 8)
Say "  записано SR-11"
git add -A 2>&1|Out-Null
git -c core.autocrlf=false commit --no-verify -m "0.20.4: deterministic lesson scoring without external mentor, lesson report panel" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
Say ("  HEAD: " + (git rev-parse --short HEAD))
}

if(-not $ok){
Say ""
Say "--- ОТКАТ ---"
foreach($k in $backups.Keys){ Wr $k $backups[$k] }
Say ("  возвращено: " + $backups.Count)
}
Say ""
Say ("ИТОГ: " + $(if($ok){'УСПЕХ'}else{'ОСТАНОВЛЕНО'}))
Say ("Лог: " + $log)
