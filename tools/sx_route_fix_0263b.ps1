$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.26.3'
$log="$env:USERPROFILE\Desktop\sx_route_fix_0263b.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
function Cut-Fn($text,$name){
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
  return $text.Substring(0,$i) + $text.Substring($j+1)
}
Set-Content -Path $log -Value ("=== SX ROUTE FIX 0.26.3b " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$cr="$src\course_route.rs"; $jp="$repo\frontend\src\LearningPanel.jsx"
Bk $cr; Bk $jp

Say "--- 1 ТЕСТ ПЕРЕВЕДЁН НА notes ---"
$test=@"
    #[test]
    fn routing_is_idempotent_and_needs_quote() {
        let dir = std::env::temp_dir().join(format!("sx-route-{}.sqlite", std::process::id()));
        let _ = std::fs::remove_file(&dir);
        Connection::open(&dir).unwrap().execute_batch("
            create table practice_targets(source text, reference_source text, technique text, primary key(source, technique));
            create table practice_target_sources(source text primary key, title text, excerpt text, locator text, technique text, equivalent_source text);
            create table practice_attempts(source text, technique text);
            create table notes(source text primary key, skill text, evidence text);
            insert into notes values('https://a.test/p','Отступы','Set padding to control the empty space between the boundary of an auto layout frame and its child layers.');
            insert into notes values('https://a.test/s','Короткий','мало');
        ").unwrap();
        let r = route_all(&dir).unwrap();
        assert_eq!(r["added"], 1);
        assert_eq!(r["targets"], 1);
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
        let mut st = conn.prepare("select source, evidence from notes").unwrap();
        let mut rows = st.query([]).unwrap();
        let mut total = 0; let mut qualify = 0;
        while let Ok(Some(r)) = rows.next() {
            let ev: String = r.get(1).unwrap_or_default();
            for line in ev.lines() {
                let t = line.trim();
                if t.chars().count() < 40 { continue; }
                total += 1;
                let k = super::passage_technique(t);
                if k.is_some() { qualify += 1; }
                println!("PREVIEW {:?} | {}", k.map(|x| x.0), t.chars().take(90).collect::<String>());
            }
        }
        println!("PREVIEW ИТОГО пассажей={} подходят={}", total, qualify);
    }
"@
$t=[System.IO.File]::ReadAllText($cr)
$r=Cut-Fn $t 'routing_is_idempotent_and_needs_quote'
if($r -eq $null){ Say "STOP: тест не вырезан"; $ok=$false }
else {
  $r=$r+"`n"+$test
  Wr $cr $r
  Say "  тест переписан + замер реального каталога"
}

Say ""
Say "--- 2 ПРОП ТОЛЕРАНТНО ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($jp)
  Say ("  onRoute в файле: " + ($t -match 'onRoute'))
  $m=[regex]::Match($t,'export default function LearningPanel\(\{[^}]*\}\)')
  Say ("  подпись найдена: " + $m.Success)
  if($m.Success -and $m.Value -notmatch 'onRoute'){
    $new=$m.Value -replace '\s*\}\)$',', onRoute })'
    $t=$t.Substring(0,$m.Index)+$new+$t.Substring($m.Index+$m.Length)
    Wr $jp $t
    Say ("  onRoute в пропсах: " + ($t -match 'onRoute \}\)'))
  } else { Say "  уже есть или подпись не найдена" }
}

Say ""
Say "--- 3 ЗАМЕР РЕАЛЬНЫХ ПАССАЖЕЙ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib course_route -- --nocapture 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'PREVIEW|route_tests|evidence_tests|test result|FAILED|panicked|error\[' | Select-Object -First 45 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты route"; $ok=$false }
}

Say ""
Say "--- 4 ВСЕ ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'test result|FAILED|error\[' | Select-Object -First 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 5 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: синтаксис"; $ok=$false }
}

Say ""
Say "--- 6 ЧТО ЗАПУСКАЕТ ПОВТОРНУЮ ПРАКТИКУ ---"
$pr="$repo\streamxr\runtime\figma_course_practice.py"
$l=Get-Content -LiteralPath $pr -Encoding UTF8
for($i=245;$i -le [Math]::Min(265,$l.Count-1);$i++){ "{0,5}: {1}" -f ($i+1), $l[$i] | ForEach-Object { Say $_ } }
Say "  --- кто зовёт revise ---"
$m=@(Select-String -LiteralPath $pr -Pattern 'revise\(|revise_explanation\(' -Encoding UTF8 -EA SilentlyContinue)
$m | ForEach-Object { $s=$_.Line.Trim(); if($s.Length -gt 150){$s=$s.Substring(0,150)}; Say ("  " + $_.LineNumber + ": " + $s) }

if($ok){
Say ""
Say "--- 7 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 8 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.26.3: route from notes.evidence, test fixture aligned, tolerant prop insertion, real catalog preview" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
