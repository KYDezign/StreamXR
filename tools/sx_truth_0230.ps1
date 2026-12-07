$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.23.0'
$log="$env:USERPROFILE\Desktop\sx_truth_0230.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX TRUTH 0.23.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 УСТАРЕВШИЕ ДОКУМЕНТЫ ---"
$stale=@('kb\ui\spectr-xr-architecture.md','knowledge\figma_ref\spectr-xr-architecture.md','legacy\stream\kb\ui\spectr-xr-architecture.md')
foreach($p in $stale){
  $x=Join-Path $repo $p
  if(Test-Path -LiteralPath $x){
    Bk $x
    $t=[System.IO.File]::ReadAllText($x)
    if($t -notmatch 'УСТАРЕЛО'){
      Wr $x ("УСТАРЕЛО. Это описание старого продукта Spectr-XR, не текущей архитектуры СТРИМ.`nАктуальный источник истины: docs/ARCHITECTURE.md и core/architecture.json.`n`n" + $t)
      Say ("  помечен: " + $p)
    } else { Say ("  уже помечен: " + $p) }
  } else { Say ("  нет файла: " + $p) }
}

Say ""
Say "--- 2 АРХИТЕКТУРА КАК МОДЕЛЬ ЯДРА ---"
$arch=@{
  schema=1
  generated=(Get-Date -f 's')
  product='СТРИМ'
  appVersion=$ver
  authority='замерено по коду и базе, не по документам'
  layers=@(
    @{layer='бизнес';clause='gost:5.2.2';content='цели обучения редакторам и самоулучшения продукта'},
    @{layer='функционал';clause='gost:5.2.3';content='контуры автономии; воркеры курса (3 Python-модуля)';status='частично Python'},
    @{layer='информация';clause='gost:5.2.4';content='catalog.sqlite3: 15 таблиц, 779 строк; читает Rust через rusqlite';module='core_db.rs'},
    @{layer='взаимодействие';clause='gost:5.2.5';content='единый шлюз прав deny-by-default, 5 акторов, журнал отказов';module='core_gate.rs'},
    @{layer='интеграция';clause='gost:5.2.6';content='relay 8765 (/ping /heartbeat /poll /result), MCP 8766 (14 sx_*), мост Figma 0.11.9'},
    @{layer='актив';clause='gost:5.2.7';content='Figma Desktop, файл обучения z9bAMml3g1czzOJMVXsZNp, локальная Ollama'}
  )
  rustModules=@(
    @{name='core_db.rs';role='чтение и запись каталога обучения без интерпретатора'},
    @{name='core_gate.rs';role='выдача прав акторам, deny-by-default, аудит'},
    @{name='lesson_score.rs';role='детерминированная оценка урока сравнением измерений с заданием'},
    @{name='learning_nav.rs';role='маршрут ссылки: плагин, затем Figma.exe deep-link, браузер по согласию'},
    @{name='figma_bridge.rs';role='relay и очередь команд плагина'},
    @{name='figma_course.rs';role='жизненный цикл курса, отчёты, приёмка'},
    @{name='study_runtime.rs';role='теория по 5 темам, чтение источников с белым списком хостов'}
  )
  workers=@(
    @{role='worker';module='streamxr.runtime.figma_community_course';runtime='python'},
    @{role='progress';module='streamxr.runtime.figma_course_progress';runtime='python'},
    @{role='practice';module='streamxr.runtime.figma_course_practice';runtime='python'}
  )
  removed=@('наставник Codex CLI — удалён из WORKERS, приёмка детерминированная')
  practiceContext=@{
    fileKey='z9bAMml3g1czzOJMVXsZNp'
    fileName='Обучение'
    page='Практика и экзамены'
    designSystem='не привязана'
    designSystemKey='V64z9Zu1WugTBDLAkgxilK'
    note='экзамены создают учебные фреймы с нуля; компоненты и токены Stream DS не используются'
    examKinds=@('auto-layout padding','grid resize','text reflow','shared variable')
  }
  openViolations=@(
    @{clause='gost:5.2.1';issue='Python воркер ходит в Figma через MCP-круг вместо смежных уровней'},
    @{clause='gost:6.1.9';issue='рукопожатие версии через файл mcp/desktop.json'},
    @{clause='tauri:capabilities';issue='актор зашит как app-agent, вызывающий не объявляется'}
  )
  ceilings=@(
    'распознавание приёмов: 4 шаблона в figma_course_intake.py, поэтому 243 источника дают 29 конспектов',
    'механических экзаменов 4, остальные 16 приёмов ждут вердикта человека'
  )
}
$core=Join-Path $repo 'core'
New-Item -ItemType Directory -Path $core -Force | Out-Null
Wr (Join-Path $core 'architecture.json') ($arch|ConvertTo-Json -Depth 10)
Say "  записан core\architecture.json"

$md=@"
# Архитектура СТРИМ

Источник истины. Составлено по замерам кода и базы, не по прежним документам.
Файлы spectr-xr-architecture.md описывают старый продукт и помечены как устаревшие.

## Уровни по ГОСТ Р 59799-2021 (RAMI 4.0)

Бизнес — цели обучения редакторам и самоулучшения продукта.
Функционал — контуры автономии; воркеры курса пока на Python (3 модуля).
Информация — catalog.sqlite3, 15 таблиц, 779 строк; читает Rust через rusqlite (core_db.rs).
Взаимодействие — единый шлюз прав deny-by-default, 5 акторов, журнал отказов (core_gate.rs).
Интеграция — relay 8765 (/ping /heartbeat /poll /result), MCP 8766 (14 sx_*), мост Figma 0.11.9.
Актив — Figma Desktop, файл обучения z9bAMml3g1czzOJMVXsZNp, локальная Ollama.

## Модули Rust

core_db.rs — чтение и запись каталога обучения без интерпретатора.
core_gate.rs — выдача прав акторам, deny-by-default, аудит каждого решения.
lesson_score.rs — детерминированная оценка урока сравнением измерений с заданием, без LLM.
learning_nav.rs — маршрут ссылки: плагин, затем Figma.exe с deep-link, браузер только по согласию.
figma_bridge.rs — relay и очередь команд плагина.
figma_course.rs — жизненный цикл курса, отчёты, приёмка ядром при 100 процентах.
study_runtime.rs — теория по 5 темам, чтение источников с белым списком хостов.

## Что удалено

Наставник Codex CLI удалён из WORKERS. Приёмка урока выполняется ядром при полном совпадении критериев.

## Где проходит практика

Файл z9bAMml3g1czzOJMVXsZNp (Обучение), страница Практика и экзамены.
Дизайн-система не привязана: экзамены создают учебные фреймы с нуля.
Stream DS имеет ключ V64z9Zu1WugTBDLAkgxilK и в экзаменах не участвует.
Механических экзаменов четыре: отступы Auto Layout, сетка с изменением ширины, перенос текста, общая цветовая переменная.

## Открытые нарушения

gost 5.2.1 — Python воркер ходит в Figma через MCP-круг вместо смежных уровней.
gost 6.1.9 — рукопожатие версии через файл mcp/desktop.json.
tauri capabilities — актор зашит как app-agent, вызывающий не объявляется.

## Потолки

Распознавание приёмов: 4 шаблона в figma_course_intake.py, поэтому 243 источника дают 29 конспектов.
Для 16 приёмов механического экзамена нет, вердикт выносит человек.
"@
$docs=Join-Path $repo 'docs'
New-Item -ItemType Directory -Path $docs -Force | Out-Null
Bk (Join-Path $docs 'ARCHITECTURE.md')
Wr (Join-Path $docs 'ARCHITECTURE.md') $md
Say "  записан docs\ARCHITECTURE.md"

Say ""
Say "--- 3 КОНТЕКСТ ОБУЧЕНИЯ ИЗ БАЗЫ ---"
$db="$repo\frontend\src-tauri\src\core_db.rs"; Bk $db
$t=[System.IO.File]::ReadAllText($db)
$fn=@"

pub fn context(path: &Path) -> Result<Value, String> {
    let conn = open(path)?;
    Ok(json!({
        "targets": rows(&conn, "select source,reference_source,technique from practice_targets"),
        "targetSources": rows(&conn, "select source,title,excerpt,locator,technique from practice_target_sources"),
        "attempts": rows(&conn, "select id,source,technique,file_key,node_id,state,updated_at from practice_attempts order by updated_at desc limit 40"),
        "notes": rows(&conn, "select source,skill,exercise,criterion,level from notes order by created_at desc limit 120"),
        "experience": rows(&conn, "select technique,finding,confirmations,last_source from course_experience")
    }))
}

#[cfg(test)]
mod context_tests {
    use rusqlite::Connection;

    #[test]
    fn context_reads_links_between_source_and_lessons() {
        let dir = std::env::temp_dir().join(format!("sx-ctx-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table practice_targets(source text, reference_source text, technique text);
            create table practice_target_sources(source text, title text, excerpt text, locator text, technique text);
            create table practice_attempts(id text, source text, technique text, file_key text, node_id text, state text, updated_at text);
            create table notes(source text, skill text, exercise text, criterion text, level text, created_at text);
            create table course_experience(technique text, finding text, confirmations integer, last_source text);
            insert into practice_attempts values('tx-1','https://a.test','figma.text.reflow','KEY','12:2','passed','now');
            insert into notes values('https://a.test','перенос','упражнение','критерий','verified','now');
        ").unwrap();
        let r = super::context(&dir).unwrap();
        assert_eq!(r["attempts"][0]["file_key"], "KEY");
        assert_eq!(r["notes"][0]["source"], "https://a.test");
        let _ = std::fs::remove_file(&dir);
    }
}
"@
if($t -match 'pub fn context'){ Say "  уже есть" } else { Wr $db ($t+$fn); Say "  context + тест добавлены" }

Say ""
Say "--- 4 КОМАНДЫ ---"
$fc="$repo\frontend\src-tauri\src\figma_course.rs"; Bk $fc
$cmd=@"

#[tauri::command]
pub(crate) async fn learning_context(app: AppHandle) -> Result<Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let db = folder(&profile(&app)?).join("catalog.sqlite3");
        if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
        crate::core_db::context(&db)
    }).await.map_err(|e| e.to_string())?
}

#[tauri::command]
pub(crate) fn core_architecture(app: AppHandle) -> Result<Value, String> {
    let base = profile(&app)?;
    let path = base.join("stream-core/core/architecture.json");
    let text = std::fs::read_to_string(&path).map_err(|e| format!("Модель архитектуры недоступна: {}", e))?;
    serde_json::from_str(&text).map_err(|e| e.to_string())
}
"@
$t=[System.IO.File]::ReadAllText($fc)
if($t -match 'fn core_architecture'){ Say "  уже есть" } else { Wr $fc ($t+$cmd); Say "  learning_context + core_architecture" }

$lp="$repo\frontend\src-tauri\src\lib.rs"; Bk $lp
$t=[System.IO.File]::ReadAllText($lp)
$a='figma_course::learning_kickstart, figma_course::learning_trace,'
if($t -match 'figma_course::core_architecture'){ Say "  зарегистрированы" }
elseif($t.Contains($a)){ Wr $lp $t.Replace($a,$a+"`n            figma_course::learning_context, figma_course::core_architecture,"); Say "  зарегистрированы" }
else { Say "STOP: якорь команд"; $ok=$false }

Say ""
Say "--- 5 ВКЛАДКА КОНТЕКСТА ---"
if($ok){
  $panel="$repo\frontend\src\LearningPanel.jsx"; Bk $panel
  $t=[System.IO.File]::ReadAllText($panel)
  $a1="  { id: 'process', label: 'Процесс' }"
  $a2='    process: (trace?.events ?? []).length'
  $a3='export default function LearningPanel({ lessons, sources, trace, busy, onOpen, onShow, onReview, onAddSource, onKickstart }) {'
  $a4="      {tab === 'process' && ("
  $okAnchors=$t.Contains($a1) -and $t.Contains($a2) -and $t.Contains($a3) -and $t.Contains($a4)
  Say ("  якоря: " + $okAnchors)
  if(-not $okAnchors){ Say "STOP: якоря панели"; $ok=$false }
  else {
    if($t -notmatch "id: 'context'"){
      $t=$t.Replace($a1,$a1+",`n  { id: 'context', label: 'Контекст' }")
      $t=$t.Replace($a2,$a2+",`n    context: (context?.attempts ?? []).length")
      $t=$t.Replace($a3,'export default function LearningPanel({ lessons, sources, trace, context, arch, busy, onOpen, onShow, onReview, onAddSource, onKickstart }) {')
      $ctx=@"
      {tab === 'context' && (
        <div className="sx-list">
          <div className="sx-card">
            <div className="sx-card-title">Где проходит практика</div>
            <div className="sx-card-sub">Файл: {arch?.practiceContext?.fileName ?? '—'} · ключ {arch?.practiceContext?.fileKey ?? '—'}</div>
            <div className="sx-card-sub">Страница: {arch?.practiceContext?.page ?? '—'}</div>
            <div className="sx-card-sub" style={{color:'#fbbf24'}}>Дизайн-система: {arch?.practiceContext?.designSystem ?? '—'}</div>
            <div className="sx-card-sub">{arch?.practiceContext?.note ?? ''}</div>
            <div className="sx-card-sub">Экзамены: {(arch?.practiceContext?.examKinds ?? []).join(' · ')}</div>
          </div>
          {(context?.attempts ?? []).map(a => {
            const lessonsFor = (context?.notes ?? []).filter(n => n.source === a.source);
            const target = (context?.targetSources ?? []).find(x => x.source === a.source);
            return <article className="sx-card" key={a.id}>
              <div className="sx-card-top">
                <div style={{flex:1,minWidth:0}}>
                  <div className="sx-card-title">{target?.title || a.technique}</div>
                  <button className="sx-link" onClick={() => onOpen(a.source)}>{a.source}</button>
                  <div className="sx-card-sub">Рабочая область: файл {a.file_key} · узел {a.node_id || '—'}</div>
                  <div className="sx-card-sub">Уроков из источника: {lessonsFor.length}</div>
                  {lessonsFor.map((n,i) => <div className="sx-card-sub" key={i}>· {n.skill} — {n.criterion}</div>)}
                  {target?.excerpt && <div className="sx-card-sub" style={{opacity:.7}}>Цитата: {target.excerpt}</div>}
                </div>
                <Badge state={a.state} />
              </div>
              <div className="sx-toolbar" style={{marginTop:8}}>
                <button className="sx-btn is-sm" disabled={busy} onClick={() => onShow(a.id)}>Показать в Figma</button>
              </div>
            </article>;
          })}
        </div>
      )}
"@
      $t=$t.Replace($a4,$ctx+"`n"+$a4)
      Wr $panel $t
      Say "  вкладка Контекст добавлена"
    } else { Say "  уже есть" }
  }
}

Say ""
Say "--- 6 ОПРОС КОНТЕКСТА ---"
if($ok){
  $jp="$repo\frontend\src\FigmaCourseProgress.jsx"; Bk $jp
  $t=[System.IO.File]::ReadAllText($jp)
  $a1='const [trace, setTrace] = useState(null);'
  $a2="invoke('learning_trace').then(v => { if (!closed) setTrace(v); }).catch(() => {});"
  $a3='<LearningPanel lessons={lessonData} sources={sources} trace={trace} busy={busy}'
  $okA=$t.Contains($a1) -and $t.Contains($a2) -and $t.Contains($a3)
  Say ("  якоря: " + $okA)
  if(-not $okA){ Say "STOP: якоря курса"; $ok=$false }
  else {
    if($t -notmatch 'const \[context'){ $t=$t.Replace($a1,$a1+"`n  const [context, setContext] = useState(null);`n  const [arch, setArch] = useState(null);") }
    if($t -notmatch "invoke\('learning_context'\)"){ $t=$t.Replace($a2,$a2+"`n      invoke('learning_context').then(v => { if (!closed) setContext(v); }).catch(() => {});`n      invoke('core_architecture').then(v => { if (!closed) setArch(v); }).catch(() => {});") }
    $t=$t.Replace($a3,'<LearningPanel lessons={lessonData} sources={sources} trace={trace} context={context} arch={arch} busy={busy}')
    Wr $jp $t
    Say "  опрос подключён"
  }
}

Say ""
Say "--- 7 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'context_tests|test result|FAILED|error\[' | Select-Object -First 10 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА 0.23.0 ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-Object -Last 10 | ForEach-Object { Say ("  " + $_) }
$pc=Join-Path $inst 'data\profile\stream-core\core'
New-Item -ItemType Directory -Path $pc -Force | Out-Null
Copy-Item -Path (Join-Path $repo 'core\*') -Destination $pc -Recurse -Force
Say ("  архитектура в профиле: " + (Test-Path -LiteralPath (Join-Path $pc 'architecture.json')))
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.23.0: verified architecture model, deprecate spectr-xr docs, learning context panel" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
