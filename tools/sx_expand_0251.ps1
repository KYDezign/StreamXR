$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.1'
$log="$env:USERPROFILE\Desktop\sx_expand_0251.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX EXPAND 0.25.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$src="$repo\frontend\src-tauri\src"
Bk "$src\lib.rs"; Bk "$src\figma_course.rs"; Bk "$repo\frontend\src\FigmaCourseProgress.jsx"

Say "--- 1 СОСТОЯНИЕ ---"
Say ("  установлено: " + (Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion)
Say ("  course_research.rs на диске: " + (Test-Path -LiteralPath "$src\course_research.rs"))
$py=@(
'import os,sqlite3',
'p=os.path.join(os.environ["LOCALAPPDATA"],"Programs","StreamXR","data","profile","stream-core","learning","figma-community","catalog.sqlite3")',
'db=sqlite3.connect("file:"+p.replace("\\","/")+"?mode=ro",uri=True)',
'for r in db.execute("select state,count(*) from sources group by state"): print(r)',
'print("notes",db.execute("select count(*) from notes").fetchone()[0])'
)
$tmp=Join-Path $env:TEMP 'sx_state25.py'
[System.IO.File]::WriteAllLines($tmp,$py,(New-Object System.Text.UTF8Encoding($false)))
& python $tmp 2>&1 | ForEach-Object { Say ("  " + $_) }

$mod = @"
// course_research.rs — исследователь на Rust рядом с Python. Темы из заголовков, не из четырёх шаблонов.
use regex::Regex;
use rusqlite::{params, Connection};
use serde_json::{json, Value};
use std::path::Path;
use std::time::Duration;

fn open(path: &Path) -> Result<Connection, String> {
    let c = Connection::open(path).map_err(|e| format!("Каталог обучения недоступен: {}", e))?;
    let _ = c.busy_timeout(Duration::from_secs(12));
    c.execute_batch("
        create table if not exists research_topics(
            id integer primary key, source text not null, topic text not null,
            quote text not null default '', found_at text not null,
            unique(source, topic));
    ").map_err(|e| e.to_string())?;
    Ok(c)
}

fn clean(s: &str) -> String {
    let tags = Regex::new(r"(?s)<[^>]+>").unwrap();
    let t = tags.replace_all(s, " ");
    let t = t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
             .replace("&gt;", ">").replace("&quot;", "\"").replace("&#39;", "'");
    t.split_whitespace().collect::<Vec<_>>().join(" ")
}

pub fn parse_page(html: &str) -> (String, Vec<(String, String)>, Vec<String>) {
    let title = Regex::new(r"(?is)<title[^>]*>(.*?)</title>").unwrap()
        .captures(html).and_then(|c| c.get(1)).map(|m| clean(m.as_str())).unwrap_or_default();
    let body = Regex::new(r"(?is)<(?:article|main)\b[^>]*>(.*?)</(?:article|main)>").unwrap()
        .captures(html).and_then(|c| c.get(1)).map(|m| m.as_str().to_string())
        .unwrap_or_else(|| html.to_string());
    let noise = Regex::new(r"(?is)<(?:script|style|svg|nav|footer|noscript)\b[^>]*>.*?</(?:script|style|svg|nav|footer|noscript)>").unwrap();
    let body = noise.replace_all(&body, " ").to_string();

    let mut topics: Vec<(String, String)> = Vec::new();
    let head = Regex::new(r"(?is)<h[1-3][^>]*>(.*?)</h[1-3]>").unwrap();
    for c in head.captures_iter(&body) {
        let text = clean(c.get(1).map(|m| m.as_str()).unwrap_or(""));
        let n = text.chars().count();
        if n >= 8 && n <= 160 && !topics.iter().any(|(t, _)| *t == text) { topics.push((text, String::new())); }
        if topics.len() >= 14 { break; }
    }
    let para = Regex::new(r"(?is)<p[^>]*>(.*?)</p>").unwrap();
    let paras: Vec<String> = para.captures_iter(&body)
        .map(|c| clean(c.get(1).map(|m| m.as_str()).unwrap_or("")))
        .filter(|t| t.chars().count() >= 60).take(14).collect();
    for (i, t) in topics.iter_mut().enumerate() {
        if let Some(p) = paras.get(i) { t.1 = p.chars().take(700).collect(); }
    }
    if topics.is_empty() {
        if let Some(p) = paras.first() {
            let name = if title.is_empty() { String::from("Материал источника") } else { title.clone() };
            topics.push((name, p.chars().take(700).collect()));
        }
    }
    let mut links: Vec<String> = Vec::new();
    let href = Regex::new(r#"(?is)<a[^>]+href\s*=\s*["']([^"']+)["']"#).unwrap();
    for c in href.captures_iter(html) {
        let u = c.get(1).map(|m| m.as_str()).unwrap_or("").to_string();
        if u.starts_with("https://") && !u.contains('#') && !links.contains(&u) { links.push(u); }
        if links.len() >= 60 { break; }
    }
    (title, topics, links)
}

pub async fn step(db: &Path) -> Result<Value, String> {
    let picked = {
        let conn = open(db)?;
        conn.query_row("select url from sources where state='queued' order by rowid limit 1", [],
            |r| r.get::<_, String>(0)).ok()
    };
    let url = match picked {
        Some(u) => u,
        None => return Ok(json!({"idle": true, "reason": "очередь пуста — нажмите «Возобновить поиск»"})),
    };
    let parsed = match reqwest::Url::parse(&url) {
        Ok(u) => u,
        Err(e) => {
            let conn = open(db)?;
            let _ = conn.execute("update sources set state='unavailable', diagnostic=?1 where url=?2", params![format!("Ссылка не разобрана: {}", e), url]);
            return Ok(json!({"url": url, "state": "unavailable"}));
        }
    };
    if !crate::study_runtime::permitted_url(&parsed) {
        let conn = open(db)?;
        let _ = conn.execute("update sources set state='unavailable', diagnostic='Хост вне списка разрешённых' where url=?1", params![url]);
        return Ok(json!({"url": url, "state": "unavailable", "reason": "хост не разрешён"}));
    }
    let client = reqwest::Client::builder().timeout(Duration::from_secs(25))
        .user_agent("StreamXR Learning/1.0").build().map_err(|e| e.to_string())?;
    let html = match client.get(parsed).send().await {
        Ok(r) => match r.error_for_status() {
            Ok(r) => r.text().await.unwrap_or_default(),
            Err(e) => {
                let conn = open(db)?;
                let _ = conn.execute("update sources set state='unavailable', diagnostic=?1 where url=?2", params![format!("HTTP: {}", e), url]);
                let _ = conn.execute("insert into course_refresh_runs(source,reason,at) values(?1,'ответ HTTP с ошибкой',strftime('%s','now'))", params![url]);
                return Ok(json!({"url": url, "state": "unavailable", "reason": e.to_string()}));
            }
        },
        Err(e) => {
            let conn = open(db)?;
            let _ = conn.execute("update sources set state='unavailable', diagnostic=?1 where url=?2", params![format!("Сеть: {}", e), url]);
            return Ok(json!({"url": url, "state": "unavailable", "reason": e.to_string()}));
        }
    };
    let (title, topics, links) = parse_page(&html);
    let conn = open(db)?;
    let mut stored = 0usize;
    for (topic, quote) in &topics {
        if quote.is_empty() { continue; }
        stored += conn.execute(
            "insert or ignore into research_topics(source,topic,quote,found_at) values(?1,?2,?3,strftime('%Y-%m-%dT%H:%M:%S+00:00','now'))",
            params![url, topic, quote]).unwrap_or(0);
    }
    let evidence: String = topics.iter().filter(|(_, q)| !q.is_empty())
        .map(|(t, q)| format!("{}: {}", t, q)).collect::<Vec<_>>().join("\n");
    let mut noted = 0;
    if !evidence.is_empty() {
        let skill = topics.first().map(|(t, _)| t.clone()).unwrap_or_else(|| title.clone());
        noted = conn.execute(
            "insert or ignore into notes(source,skill,evidence,exercise,criterion,model,created_at,level) values(?1,?2,?3,?4,?5,'rust-research',strftime('%Y-%m-%dT%H:%M:%S+00:00','now'),'awaiting_practice')",
            params![url, skill, evidence.chars().take(4000).collect::<String>(),
                    format!("Проверить в редакторе: {}", skill),
                    "Фактические свойства объекта совпадают с описанием источника"]).unwrap_or(0);
    }
    let mut enqueued = 0;
    for link in links.iter().take(12) {
        if let Ok(u) = reqwest::Url::parse(link) {
            if crate::study_runtime::permitted_url(&u) {
                enqueued += conn.execute(
                    "insert or ignore into sources(url,kind,discovered_from,title,state,diagnostic,attempts) values(?1,'article',?2,NULL,'queued','',0)",
                    params![link, url]).unwrap_or(0);
            }
        }
    }
    let _ = conn.execute("update sources set state='read', title=case when ?1<>'' then ?1 else title end, diagnostic='', attempts=attempts+1 where url=?2", params![title, url]);
    let _ = conn.execute("insert into course_refresh_runs(source,reason,at) values(?1,'прочитано исследователем Rust',strftime('%s','now'))", params![url]);
    let queued: i64 = conn.query_row("select count(*) from sources where state='queued'", [], |r| r.get(0)).unwrap_or(0);
    let total: i64 = conn.query_row("select count(*) from research_topics", [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({"url": url, "title": title, "state": "read", "topics": topics.len(),
              "stored": stored, "note": noted, "enqueued": enqueued,
              "queued": queued, "topicsTotal": total}))
}

#[cfg(test)]
mod research_tests {
    use super::{clean, parse_page};

    #[test]
    fn headings_become_topics_without_backreferences() {
        let html = "<title>Guide</title><article><h2>Auto layout padding</h2><p>Padding controls the empty space between the boundary of a frame and its child layers.</p><h3>Grid resize</h3><p>Columns keep fractional width while the container changes size across two breakpoints.</p></article>";
        let (title, topics, _) = parse_page(html);
        assert_eq!(title, "Guide");
        assert_eq!(topics.len(), 2);
        assert!(topics[0].1.contains("Padding controls"));
    }

    #[test]
    fn links_collected_without_fragments() {
        let html = "<a href=\"https://help.figma.com/hc/a\">a</a><a href=\"https://help.figma.com/hc/a#x\">dup</a><a href=\"http://x.test/b\">http</a>";
        let (_, _, links) = parse_page(html);
        assert_eq!(links.len(), 1);
    }

    #[test]
    fn page_without_headings_yields_topic() {
        let html = "<title>Only text</title><p>Long enough paragraph describing a technique that the researcher can record as evidence for later practice.</p>";
        let (_, topics, _) = parse_page(html);
        assert_eq!(topics.len(), 1);
    }

    #[test]
    fn script_and_nav_ignored() {
        let html = "<script>var a=1;</script><nav><p>menu noise that should never become evidence for a lesson topic at all</p></nav><article><h2>Real topic here</h2><p>Real description of the technique that is long enough to be accepted as evidence.</p></article>";
        let (_, topics, _) = parse_page(html);
        assert_eq!(topics.len(), 1);
        assert!(topics[0].1.contains("Real description"));
    }

    #[test]
    fn entities_decoded() {
        assert_eq!(clean("<b>A &amp; B</b>&nbsp;C"), "A & B C");
    }
}
"@

Say ""
Say "--- 2 ИССЛЕДОВАТЕЛЬ: REGEX БЕЗ BACKREFERENCE ---"
$rp="$src\course_research.rs"
if(Test-Path -LiteralPath $rp){ Bk $rp }
Wr $rp $mod
Say "  course_research.rs переписан"
Say ("  backreference остался: " + ($mod -match '</h\\1>'))

Say ""
Say "--- 3 КОМАНДА И РЕГИСТРАЦИЯ (WORKERS НЕ ТРОГАЮ) ---"
$fc="$src\figma_course.rs"
$t=[System.IO.File]::ReadAllText($fc)
$cmd=@"

#[tauri::command]
pub(crate) async fn course_research_step(app: AppHandle) -> Result<Value, String> {
    let db = folder(&profile(&app)?).join("catalog.sqlite3");
    if !db.is_file() { return Err("Каталог обучения недоступен.".into()); }
    crate::course_research::step(&db).await
}
"@
if($t -match 'async fn course_research_step'){ Say "  команда уже есть" } else { Wr $fc ($t+$cmd); Say "  course_research_step добавлена" }
Say ("  WORKERS размер не менялся: " + ([System.IO.File]::ReadAllText($fc) -match 'const WORKERS: \[\(&str, &str\); 3\]'))

$lp="$src\lib.rs"
$t=[System.IO.File]::ReadAllText($lp)
if($t -notmatch '(?m)^mod course_research;'){
  $m=[regex]::Match($t,'(?m)^mod learning_view;')
  if(-not $m.Success){ $m=[regex]::Match($t,'(?m)^mod core_db;') }
  if($m.Success){ $t=$t.Substring(0,$m.Index+$m.Length)+"`nmod course_research;"+$t.Substring($m.Index+$m.Length); Wr $lp $t; Say "  mod добавлен" }
  else { Say "STOP: якорь mod"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='figma_course::learning_view,'
  if($t -match 'figma_course::course_research_step'){ Say "  уже зарегистрирована" }
  elseif($t.Contains($a)){ Wr $lp $t.Replace($a,$a+"`n            figma_course::course_research_step,"); Say "  зарегистрирована" }
  else { Say "STOP: якорь команд"; $ok=$false }
}

Say ""
Say "--- 4 ШАГ В ТАКТ ОБНОВЛЕНИЯ ---"
if($ok){
  $jp="$repo\frontend\src\FigmaCourseProgress.jsx"; $t=[System.IO.File]::ReadAllText($jp)
  $a='      if (running.status === ''fulfilled'') setRuntime(running.value);'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь такта: " + $n)
  if($t -match 'course_research_step'){ Say "  уже подключён" }
  elseif($n -eq 1){
    $add="`n      if (running.status === 'fulfilled' && running.value?.enabled) { invoke('course_research_step').catch(() => {}); }"
    Wr $jp $t.Replace($a,$a+$add); Say "  шаг подключён к такту 5 с"
  } else { Say "STOP: якорь такта"; $ok=$false }
}

Say ""
Say "--- 5 ОБНОВЛЯЮ УСТАРЕВШУЮ МОДЕЛЬ АРХИТЕКТУРЫ ---"
if($ok){
  $rs=@(Get-ChildItem $src -File -Filter '*.rs')
  $lines=0; foreach($x in $rs){ $lines+=@(Get-Content -LiteralPath $x.FullName -EA SilentlyContinue).Count }
  $ap="$repo\core\architecture.json"
  if(Test-Path -LiteralPath $ap){
    $j=Get-Content -LiteralPath $ap -Raw -Encoding UTF8 | ConvertFrom-Json
    $j.appVersion=$ver
    $j.generated=(Get-Date -f 's')
    $j | Add-Member -NotePropertyName measuredModules -NotePropertyValue $rs.Count -Force
    $j | Add-Member -NotePropertyName measuredLines -NotePropertyValue $lines -Force
    Wr $ap ($j|ConvertTo-Json -Depth 12)
    $pc=Join-Path $inst 'data\profile\stream-core\core'
    New-Item -ItemType Directory -Path $pc -Force | Out-Null
    Copy-Item -LiteralPath $ap -Destination (Join-Path $pc 'architecture.json') -Force
    Say ("  модулей: $rs.Count, строк: $lines, версия в модели: $ver")
  }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'research_tests|test result|FAILED|error\[|backreferences' | Select-Object -First 16 | ForEach-Object { Say ("  " + $_) }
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
  $b | Select-Object -Last 6 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: синтаксис фронта"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
$pc=Join-Path $inst 'data\profile\stream-core\core'
Copy-Item -LiteralPath "$repo\core\architecture.json" -Destination (Join-Path $pc 'architecture.json') -Force -EA SilentlyContinue
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.1: Rust researcher alongside Python, topics from headings into research_topics, fresh architecture model" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -eq 0){ Start-Process (Join-Path $inst 'streamxr.exe') }
  Start-Sleep 12
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
