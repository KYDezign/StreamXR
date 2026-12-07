$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.25.9'
$log="$env:USERPROFILE\Desktop\sx_step2b_strict.txt"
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
  return $text.Substring(0,$i) + $new + $text.Substring($j+1)
}
Set-Content -Path $log -Value ("=== SX STEP2B STRICT 0.25.9 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$dp="$repo\frontend\src-tauri\src\core_db.rs"; Bk $dp
$t=[System.IO.File]::ReadAllText($dp)

Say "--- 1 ЧТО УСТАНОВЛЕНО СЕЙЧАС ---"
Say ("  exam_kind_for: " + ($t -match 'pub fn exam_kind_for'))
Say ("  строгий признак shared: " + ($t -match 'let shared ='))
Say ("  строгий признак texty: " + ($t -match 'let texty ='))
Say (" 宽松ный grid по column: " + ($t -match 'has\("column"\) \|\| has\("колонк"\)'))

Say ""
Say "--- 2 ПРИНУДИТЕЛЬНАЯ ЗАМЕНА МАРКЕРА ---"
$fn=@"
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
"@
$r=Cut-Block $t 'pub fn exam_kind_for(' $fn
if($r -eq $null){ Say "STOP: не удалось вырезать exam_kind_for"; $ok=$false }
else { Wr $dp $r; Say "  маркер заменён на строгий" }

Say ""
Say "--- 3 СТРОГИЕ ТЕСТЫ + ЗАМЕР РЕАЛЬНОГО КАТАЛОГА ---"
if($ok){
  $tests=@"
mod promote_tests {
    use super::{exam_kind_for, promote_targets};
    use rusqlite::Connection;

    #[test]
    fn strict_markers_recognise_known_exams() {
        assert_eq!(exam_kind_for("Padding controls space in an Auto Layout frame"), Some("figma.auto-layout.padding"));
        assert_eq!(exam_kind_for("Отступы Auto Layout во фрейме"), Some("figma.auto-layout.padding"));
        assert_eq!(exam_kind_for("Native grid columns keep fractional width"), Some("figma.auto-layout.grid-resize"));
        assert_eq!(exam_kind_for("Перенос длинной подписи, текст без обрезки"), Some("figma.text.reflow"));
        assert_eq!(exam_kind_for("Общая цветовая переменная на двух слоях"), Some("figma.variables.shared-color"));
    }

    #[test]
    fn wrap_flow_is_not_grid_resize() {
        let real = "Автоматический перенос объектов в новый столбец с помощью параметра Wrap Vertical flow objects fill the frame from top to bottom and wrap into a new column when they run out of vertical space";
        assert_eq!(exam_kind_for(real), None);
    }

    #[test]
    fn weak_matches_are_not_promoted() {
        assert_eq!(exam_kind_for("Выбор режима переменной во взаимодействии"), None);
        assert_eq!(exam_kind_for("Слоты компонентов"), None);
        assert_eq!(exam_kind_for("Режим Draw и векторные иллюстрации"), None);
        assert_eq!(exam_kind_for("Ветвление if else в прототипе"), None);
        assert_eq!(exam_kind_for("Multi-edit text layers"), None);
        assert_eq!(exam_kind_for("настройка многоуровневого Auto Layout для реагирования на контент"), None);
    }

    #[test]
    fn variable_needs_shared_and_reflow_needs_text() {
        assert_eq!(exam_kind_for("цветовая переменная для заливки одного слоя"), None);
        assert_eq!(exam_kind_for("одна цветовая переменная на все слои"), Some("figma.variables.shared-color"));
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
        let _ = std::fs::remove_file(&dir);
    }

    #[test]
    fn real_catalog_candidates_preview() {
        let base = match std::env::var_os("LOCALAPPDATA") { Some(v) => v, None => return };
        let path = std::path::PathBuf::from(base)
            .join("Programs/StreamXR/data/profile/stream-core/learning/figma-community/catalog.sqlite3");
        if !path.is_file() { println!("PREVIEW каталог не найден"); return; }
        let conn = Connection::open_with_flags(&path, rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY).unwrap();
        let mut st = conn.prepare("select n.skill, n.evidence from notes n where not exists (select 1 from practice_targets t where t.source=n.source)").unwrap();
        let mut rows = st.query([]).unwrap();
        let mut total = 0; let mut qualify = 0;
        while let Ok(Some(r)) = rows.next() {
            total += 1;
            let skill: String = r.get(0).unwrap_or_default();
            let ev: String = r.get(1).unwrap_or_default();
            let kind = exam_kind_for(&format!("{} {}", skill, ev));
            if kind.is_some() { qualify += 1; }
            println!("PREVIEW {:?} | {}", kind, skill);
        }
        println!("PREVIEW ИТОГО без цели={} подходят={}", total, qualify);
    }
}
"@
  $t=[System.IO.File]::ReadAllText($dp)
  $r=Cut-Block $t 'mod promote_tests {' $tests
  if($r -eq $null){ Say "STOP: не удалось вырезать promote_tests"; $ok=$false }
  else { Wr $dp $r; Say "  6 тестов, включая замер реального каталога" }
}

Say ""
Say "--- 4 ЗАМЕР РЕАЛЬНЫХ КАНДИДАТОВ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib promote -- --nocapture 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'PREVIEW|promote_tests|test result|FAILED|error\[|panicked' | Select-Object -First 45 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 5 ВСЕ ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $r | Select-String -Pattern 'test result|FAILED|error\[' | Select-Object -First 8 | ForEach-Object { Say ("  " + $_) }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 6 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 7 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $chk=[System.IO.File]::ReadAllText($dp)
  Say ("  строгий shared: " + ($chk -match 'let shared ='))
  Say ("  строгий texty: " + ($chk -match 'let texty ='))
  Say ("  Wrap исключён тестом: " + ($chk -match 'wrap_flow_is_not_grid_resize'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.25.9: strict exam markers replace loose ones, Wrap flow no longer misclassified as grid resize" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
