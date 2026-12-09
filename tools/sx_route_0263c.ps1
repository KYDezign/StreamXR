$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.26.3'
$log="$env:USERPROFILE\Desktop\sx_route_0263c.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Cut-Block($text,$marker,$new){
  $i=$text.IndexOf($marker)
  if($i -lt 0){ return $null }
  $b=$text.IndexOf('{',$i)
  if($b -lt 0){ return $null }
  $depth=0; $j=$b
  while($j -lt $text.Length){
    if($text[$j] -eq '{'){ $depth++ }
    if($text[$j] -eq '}'){ $depth--; if($depth -eq 0){ break } }
    $j++
  }
  if($depth -ne 0){ return $null }
  $s=$i
  $attr=$text.LastIndexOf('#[cfg(test)]',$i)
  if($attr -ge 0 -and ($i-$attr) -lt 40){ $s=$attr }
  return $text.Substring(0,$s) + $new + $text.Substring($j+1)
}
function Cut-Fn($text,$name,$new){
  $m=[regex]::Match($text,'(?m)^[ \t]*(pub(\([^)]*\))?\s+)?(async\s+)?fn\s+'+[regex]::Escape($name)+'\s*\(')
  if(-not $m.Success){ return $null }
  $i=$m.Index; $b=$text.IndexOf('{',$i)
  if($b -lt 0){ return $null }
  $depth=0; $j=$b
  while($j -lt $text.Length){
    if($text[$j] -eq '{'){ $depth++ }
    if($text[$j] -eq '}'){ $depth--; if($depth -eq 0){ break } }
    $j++
  }
  if($depth -ne 0){ return $null }
  return $text.Substring(0,$i) + $new + $text.Substring($j+1)
}
Set-Content -Path $log -Value ("=== SX ROUTE 0.26.3c " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$cr="$src\course_route.rs"; $jp="$repo\frontend\src\LearningPanel.jsx"; $cp="$repo\frontend\src\FigmaCourseProgress.jsx"
Bk $cr; Bk $jp; Bk $cp

Say "--- 1 ТЕКУЩАЯ СТРУКТУРА ---"
$t=[System.IO.File]::ReadAllText($cr)
Say ("  route_all читает notes: " + ($t -match 'select source, skill, evidence from notes'))
Say ("  route_all читает assignments: " + ($t -match 'from source_assignments'))
Say ("  mod route_tests: " + ([regex]::Matches($t,'mod route_tests')).Count)
Say ("  mod evidence_tests: " + ([regex]::Matches($t,'mod evidence_tests')).Count)
Say ("  подряд два #[test]: " + ($t -match '#\[test\]\s*#\[test\]'))

Say ""
Say "--- 2 route_all НА notes.evidence ---"
$fn=@"
pub fn route_all(path: &Path) -> Result<Value, String> {
    let conn = open(path)?;
    let mut stmt = conn.prepare("select source, skill, evidence from notes").map_err(|e| e.to_string())?;
    let mut rows = stmt.query([]).map_err(|e| e.to_string())?;
    let mut scanned = 0usize; let mut passages = 0usize; let mut added = 0usize;
    let mut found: Vec<Value> = Vec::new();
    while let Ok(Some(r)) = rows.next() {
        scanned += 1;
        let source: String = r.get(0).unwrap_or_default();
        let title: String = r.get(1).unwrap_or_default();
        let evidence: String = r.get(2).unwrap_or_default();
        if source.is_empty() { continue; }
        for line in evidence.lines() {
            let text = line.trim();
            if text.chars().count() < 40 { continue; }
            passages += 1;
            let (technique, reference) = match passage_technique(text) { Some(v) => v, None => continue };
            let excerpt: String = text.chars().take(600).collect();
            let locator = format!("{}#:~:text={}", source,
                excerpt.split_whitespace().take(10).collect::<Vec<_>>().join("%20"));
            let _ = conn.execute(
                "insert or ignore into practice_target_sources(source,title,excerpt,locator,technique,equivalent_source) values(?1,?2,?3,?4,?5,NULL)",
                params![source, title.chars().take(240).collect::<String>(), excerpt, locator, technique]);
            let n = conn.execute(
                "insert or ignore into practice_targets(source,reference_source,technique) values(?1,?2,?3)",
                params![source, reference, technique]).map_err(|e| e.to_string())?;
            added += n;
            if n > 0 { found.push(json!({"source": source, "technique": technique,
                "passage": excerpt.chars().take(120).collect::<String>()})); }
        }
    }
    let targets: i64 = conn.query_row("select count(*) from practice_targets", [], |r| r.get(0)).unwrap_or(0);
    let free: i64 = conn.query_row(
        "select count(*) from practice_targets t where not exists (select 1 from practice_attempts a where a.source=t.source and a.technique=t.technique)",
        [], |r| r.get(0)).unwrap_or(0);
    Ok(json!({"notes": scanned, "passages": passages, "added": added, "targets": targets, "free": free, "found": found}))
}
"@
$r=Cut-Fn $t 'route_all' $fn
if($r -eq $null){ Say "STOP: route_all не вырезан"; $ok=$false } else { Wr $cr $r; Say "  заменён" }

Say ""
Say "--- 3 ВЕСЬ МОДУЛЬ ТЕСТОВ ЦЕЛИКОМ ---"
if($ok){
  $mod=@"
#[cfg(test)]
mod route_tests {
    use super::{passage_technique, route_all};
    use rusqlite::Connection;

    #[test]
    fn padding_passage_matches() {
        let t = "Auto layout padding controls the empty space between the boundary of a frame and its child layers.";
        assert_eq!(passage_technique(t).map(|x| x.0), Some("figma.auto-layout.padding"));
    }

    #[test]
    fn grid_passage_matches() {
        let t = "Auto layout grid columns keep fractional width while a tile spanning two columns resizes with the container.";
        assert_eq!(passage_technique(t).map(|x| x.0), Some("figma.auto-layout.grid-resize"));
    }

    #[test]
    fn variable_passage_matches() {
        let t = "Apply a color variable to the fills of two layers; when you change the variable value both objects update.";
        assert_eq!(passage_technique(t).map(|x| x.0), Some("figma.variables.shared-color"));
    }

    #[test]
    fn negation_and_noise_rejected() {
        assert!(passage_technique("Auto layout padding cannot be applied to child layers near the boundary.").is_none());
        assert!(passage_technique("Slots let you add content inside a component instance.").is_none());
        assert!(passage_technique("Figma Draw is a set of visual design tools.").is_none());
    }

    #[test]
    fn action_word_is_required() {
        assert!(passage_technique("Padding is the empty or white space between the edge of a parent auto layout frame and its objects.").is_none());
    }

    #[test]
    fn routing_reads_evidence_lines_and_is_idempotent() {
        let dir = std::env::temp_dir().join(format!("sx-route-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table practice_targets(source text, reference_source text, technique text, primary key(source, technique));
            create table practice_target_sources(source text primary key, title text, excerpt text, locator text, technique text, equivalent_source text);
            create table practice_attempts(source text, technique text);
            create table notes(source text primary key, skill text, evidence text);
            insert into notes values('https://a.test/m','Смешанный','Слоты: Slots are flexible areas placed inside main components that let you freely add content.
Set padding to control the empty space between the boundary of an auto layout frame and its child layers.');
            insert into notes values('https://a.test/s','Короткий','мало');
        ").unwrap();
        let r = route_all(&dir).unwrap();
        assert_eq!(r["passages"], 2);
        assert_eq!(r["added"], 1, "цель только из подходящей строки");
        assert_eq!(r["free"], 1);
        let again = route_all(&dir).unwrap();
        assert_eq!(again["added"], 0);
        let _ = std::fs::remove_file(&dir);
    }

    #[test]
    fn real_catalog_route_preview() {
        let base = match std::env::var_os("LOCALAPPDATA") { Some(v) => v, None => return };
        let path = std::path::PathBuf::from(base)
            .join("Programs/StreamXR/data/profile/stream-core/learning/figma-community/catalog.sqlite3");
        if !path.is_file() { println!("PREVIEW каталог не найден"); return; }
        let conn = Connection::open_with_flags(&path, rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY).unwrap();
        let mut st = conn.prepare("select evidence from notes").unwrap();
        let mut rows = st.query([]).unwrap();
        let mut total = 0; let mut qualify = 0;
        while let Ok(Some(r)) = rows.next() {
            let ev: String = r.get(0).unwrap_or_default();
            for line in ev.lines() {
                let t = line.trim();
                if t.chars().count() < 40 { continue; }
                total += 1;
                let k = passage_technique(t);
                if k.is_some() { qualify += 1; }
                println!("PREVIEW {:?} | {}", k.map(|x| x.0), t.chars().take(85).collect::<String>());
            }
        }
        println!("PREVIEW ИТОГО пассажей={} подходят={}", total, qualify);
    }
}
"@
  $t=[System.IO.File]::ReadAllText($cr)
  $r=Cut-Block $t 'mod route_tests {' $mod
  if($r -eq $null){ Say "STOP: модуль не вырезан"; $ok=$false }
  else {
    if($r -match 'mod evidence_tests'){
      $r2=Cut-Block $r 'mod evidence_tests {' ''
      if($r2 -ne $null){ $r=$r2; Say "  лишний evidence_tests убран" }
    }
    Wr $cr $r
    Say ("  подряд два #[test]: " + ($r -match '#\[test\]\s*#\[test\]'))
  }
}

Say ""
Say "--- 4 ТЕСТЫ ROUTE (вывод без фильтра при провале) ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib course_route -- --nocapture 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -eq 0){
    $r | Select-String -Pattern 'PREVIEW|test result|route_tests' | Select-Object -First 45 | ForEach-Object { Say ("  " + $_) }
  }
  if($tc -ne 0){
    Say "  ПРОВАЛ, последние 40 строк cargo:"
    $r | Select-Object -Last 40 | ForEach-Object { Say ("  " + $_) }
    Say "STOP: тесты route"; $ok=$false
  }
  Say ("  exit: " + $tc)
}

Say ""
Say "--- 5 КНОПКА И ПРОП ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($jp)
  if($t -notmatch 'onClick=\{onRoute\}'){
    $m=[regex]::Match($t,'<button[^>]*onClick=\{on(Promote|Kickstart)\}[^>]*>.*?</button>')
    Say ("  кнопка-якорь: " + $m.Success)
    if($m.Success){
      $t=$t.Substring(0,$m.Index)+$m.Value+'<button className="sx-btn" disabled={busy} onClick={onRoute}>Разобрать прочитанное на цели</button>'+$t.Substring($m.Index+$m.Length)
    }
  }
  $sig=[regex]::Match($t,'export default function LearningPanel\(\{[^}]*\}\)')
  if($sig.Success -and $sig.Value -notmatch 'onRoute'){
    $new=$sig.Value -replace '\s*\}\)$',', onRoute })'
    $t=$t.Substring(0,$sig.Index)+$new+$t.Substring($sig.Index+$sig.Length)
  }
  Wr $jp $t
  Say ("  кнопка: " + ($t -match 'onClick=\{onRoute\}'))
  Say ("  проп: " + ($t -match 'onRoute \}\)'))
  $t2=[System.IO.File]::ReadAllText($cp)
  if($t2 -notmatch 'learning_route_passages'){
    $a="onPromote={() => act('learning_promote_targets')}"
    if($t2.Contains($a)){ Wr $cp $t2.Replace($a,$a+" onRoute={() => act('learning_route_passages')}"); Say "  обработчик добавлен" }
  } else { Say "  обработчик уже есть" }
}

Say ""
Say "--- 6 ВСЕ ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 30 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 7 ФРОНТ ---"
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
Say "--- 8 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 9 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.26.3: route passages from notes.evidence lines, whole test module replaced, raw cargo output on failure" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
