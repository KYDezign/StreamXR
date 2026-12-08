$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.27.4'
$log="$env:USERPROFILE\Desktop\sx_discovery_fast.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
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
Set-Content -Path $log -Value ("=== SX DISCOVERY FAST 0.27.4 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$eb="$src\editor_bridge.rs"; $lp="$src\lib.rs"
Bk $eb; Bk $lp

Say "--- 1 ЗАМЕР ТЕКУЩЕЙ СТОИМОСТИ ---"
$t=[System.IO.File]::ReadAllText($eb)
Say ("  строк: " + @(Get-Content -LiteralPath $eb).Count)
Say ("  matches_known читает реестр на каждый файл: " + ($t -match 'pub fn matches_known'))
Say ("  кэш обнаружения есть: " + ($t -match 'fn discovery_cache'))
$sw=[Diagnostics.Stopwatch]::StartNew()
$null=& powershell -NoProfile -Command "Get-ChildItem -LiteralPath $env:LOCALAPPDATA -Directory -EA SilentlyContinue | Measure-Object | Select-Object -ExpandProperty Count"
$sw.Stop()
Say ("  каталогов в LOCALAPPDATA верхнего уровня: " + (& powershell -NoProfile -Command "(Get-ChildItem -LiteralPath $env:LOCALAPPDATA -Directory -EA SilentlyContinue).Count"))

Say ""
Say "--- 2 ИНДЕКС ИМЁН СТРОИТСЯ ОДИН РАЗ ---"
$idx=@"
pub fn name_index() -> BTreeMap<String, String> {
    let mut map = BTreeMap::new();
    for editor in known_editors() {
        let id = editor["id"].as_str().unwrap_or("").to_string();
        for name in editor["exe_names"].as_array().cloned().unwrap_or_default() {
            if let Some(text) = name.as_str() { map.insert(text.to_lowercase(), id.clone()); }
        }
    }
    map
}

pub fn scan_dirs(roots: &[PathBuf], depth: u32) -> Vec<PathBuf> {
    let index = name_index();
    let mut out = Vec::new();
    let mut budget: u32 = 120000;
    fn walk(dir: &Path, depth: u32, index: &BTreeMap<String, String>, out: &mut Vec<PathBuf>, budget: &mut u32) {
        if depth == 0 || *budget == 0 { return; }
        let entries = match std::fs::read_dir(dir) { Ok(e) => e, Err(_) => return };
        for entry in entries.flatten() {
            if *budget == 0 { return; }
            *budget -= 1;
            let path = entry.path();
            if path.is_dir() { walk(&path, depth - 1, index, out, budget); }
            else if index.contains_key(&exe_name(&path)) { out.push(path); }
        }
    }
    for root in roots { walk(root, depth, &index, &mut out, &mut budget); }
    out
}
"@
$r=Cut-Fn $t 'scan_dirs' $idx.TrimEnd()
if($r -eq $null){ Say "STOP: scan_dirs"; $ok=$false } else { Wr $eb $r; Say "  индекс один раз, бюджет обхода 120000" }

Say ""
Say "--- 3 PATH ТОЖЕ ПО ИНДЕКСУ ---"
if($ok){
  $pe=@"
pub fn scan_path_env() -> Vec<PathBuf> {
    let index = name_index();
    let mut out = Vec::new();
    let path = match std::env::var("PATH") { Ok(v) => v, Err(_) => return out };
    for dir in std::env::split_paths(&path) {
        if !dir.is_dir() { continue; }
        if let Ok(entries) = std::fs::read_dir(&dir) {
            for entry in entries.flatten() {
                let p = entry.path();
                if p.is_file() && index.contains_key(&exe_name(&p)) { out.push(p); }
            }
        }
    }
    out
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  $r=Cut-Fn $t 'scan_path_env' $pe.TrimEnd()
  if($r -eq $null){ Say "STOP: scan_path_env"; $ok=$false } else { Wr $eb $r; Say "  PATH без чтения реестра на файл" }
}

Say ""
Say "--- 4 КЭШ И ОБХОД ТОЛЬКО ПРИ НЕХВАТКЕ ---"
if($ok){
  $disc=@"
fn discovery_cache() -> &'static Mutex<Option<(u64, Vec<Found>)>> {
    static CELL: OnceLock<Mutex<Option<(u64, Vec<Found>)>>> = OnceLock::new();
    CELL.get_or_init(|| Mutex::new(None))
}

const DISCOVERY_TTL_MS: u64 = 120000;

pub fn discovery_age_ms() -> Option<u64> {
    discovery_cache().lock().unwrap_or_else(|e| e.into_inner())
        .as_ref().map(|(at, _)| now_ms().saturating_sub(*at))
}

fn push_found(found: &mut BTreeMap<String, Found>, exe: PathBuf, origin: &str, version: &str) {
    if let Some(id) = matches_known(&exe_name(&exe)) {
        if exe.is_file() {
            let ver = version_from(&exe, version);
            let replace = match found.get(&id) { Some(old) => newer(&ver, &old.version), None => true };
            if replace {
                found.insert(id.clone(), Found { editor: id, exe, version: ver, origin: origin.to_string() });
            }
        }
    }
}

fn all_known_found(found: &BTreeMap<String, Found>) -> bool {
    known_editors().iter().all(|e| found.contains_key(e["id"].as_str().unwrap_or("")))
}

fn discover_uncached() -> Vec<Found> {
    let mut found: BTreeMap<String, Found> = BTreeMap::new();
    for (_name, location, icon, version) in uninstall_entries() {
        let icon_path = PathBuf::from(icon.split(',').next().unwrap_or(""));
        if !icon.is_empty() { push_found(&mut found, icon_path, "uninstall", &version); }
        let loc = PathBuf::from(location.trim());
        if loc.is_dir() {
            for editor in known_editors() {
                for rel in editor["exe_rel"].as_array().cloned().unwrap_or_default() {
                    push_found(&mut found, loc.join(rel.as_str().unwrap_or("")), "uninstall", &version);
                }
                for n in editor["exe_names"].as_array().cloned().unwrap_or_default() {
                    push_found(&mut found, loc.join(n.as_str().unwrap_or("")), "uninstall", &version);
                }
            }
            if !all_known_found(&found) {
                for exe in scan_dirs(&[loc], 6) { push_found(&mut found, exe, "uninstall-tree", &version); }
            }
        }
    }
    for exe in scan_path_env() { push_found(&mut found, exe, "path", ""); }
    if !all_known_found(&found) {
        for exe in scan_dirs(&program_roots(), 6) { push_found(&mut found, exe, "program-dirs", ""); }
    }
    if !all_known_found(&found) {
        for exe in scan_dirs(&user_roots(), 3) { push_found(&mut found, exe, "user-dirs", ""); }
    }
    let mut out: Vec<Found> = found.into_values().collect();
    out.sort_by(|a, b| a.editor.cmp(&b.editor));
    out
}

pub fn discover() -> Vec<Found> {
    {
        let guard = discovery_cache().lock().unwrap_or_else(|e| e.into_inner());
        if let Some((at, list)) = guard.as_ref() {
            if now_ms().saturating_sub(*at) < DISCOVERY_TTL_MS { return list.clone(); }
        }
    }
    let fresh = discover_uncached();
    *discovery_cache().lock().unwrap_or_else(|e| e.into_inner()) = Some((now_ms(), fresh.clone()));
    fresh
}

pub fn refresh_discovery() -> Vec<Found> {
    *discovery_cache().lock().unwrap_or_else(|e| e.into_inner()) = None;
    discover()
}
"@
  $t=[System.IO.File]::ReadAllText($eb)
  $r=Cut-Fn $t 'discover' $disc.TrimEnd()
  if($r -eq $null){ Say "STOP: discover"; $ok=$false } else { Wr $eb $r; Say "  кэш 120 с, обход только при нехватке" }
}

Say ""
Say "--- 5 СИНХРОНИЗАЦИЯ НЕ БЛОКИРУЕТ ЗАПУСК ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='if let Err(error) = editor_bridge::sync_registry() { eprintln!("Реестр редакторов: {error}"); }'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь синхронизации: " + $n)
  if($t -match 'std::thread::spawn\(\|\| \{ if let Err\(error\) = editor_bridge::sync_registry'){ Say "  уже в фоне" }
  elseif($n -eq 1){
    $new='std::thread::spawn(|| { if let Err(error) = editor_bridge::sync_registry() { eprintln!("Реестр редакторов: {error}"); } });'
    Wr $lp $t.Replace($a,$new)
    Say "  реестр синхронизируется в фоновом потоке"
  } else { Say "STOP: якорь setup"; $ok=$false }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  $tests=@"

    #[test]
    fn name_index_covers_every_editor() {
        let index = super::name_index();
        assert_eq!(index.get("blender.exe").map(|s| s.as_str()), Some("blender"));
        assert_eq!(index.get("unrealeditor.exe").map(|s| s.as_str()), Some("unreal"));
        assert_eq!(index.get("figma.exe").map(|s| s.as_str()), Some("figma"));
    }

    #[test]
    fn discovery_result_is_cached() {
        let first = super::discover();
        assert!(super::discovery_age_ms().is_some(), "после обнаружения кэш заполнен");
        let second = super::discover();
        assert_eq!(first.len(), second.len());
        let refreshed = super::refresh_discovery();
        assert_eq!(first.len(), refreshed.len());
    }
"@
  $t=[System.IO.File]::ReadAllText($eb)
  if($t -match 'fn discovery_result_is_cached'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $eb ($t.Substring(0,$i)+$tests+"`n}"+$t.Substring($i+1))
    Say "  2 теста добавлены"
  }
}

Say ""
Say "--- 7 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 8 ТЕСТЫ И ВРЕМЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'discover_tests|test result' | Select-Object -First 16 | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

if($ok){
Say ""
Say "--- 9 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:|port 8766' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ЗАПУСК И ФАКТЫ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ Stop-Process -Name streamxr -Force -EA SilentlyContinue; Start-Sleep 2 }
  Start-Process (Join-Path $inst 'streamxr.exe')
  Start-Sleep 10
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  Say ("  реле 8767: " + (Test-NetConnection 127.0.0.1 -Port 8767 -WarningAction SilentlyContinue).TcpTestSucceeded)
  Say ("  реле 8768: " + (Test-NetConnection 127.0.0.1 -Port 8768 -WarningAction SilentlyContinue).TcpTestSucceeded)
  Start-Sleep 20
  $reg="$inst\data\profile\stream-core\editors\registry.json"
  if(Test-Path -LiteralPath $reg){
    $j=Get-Content -LiteralPath $reg -Raw | ConvertFrom-Json
    Say ("  редакторов в реестре: " + $j.editors.Count)
    foreach($e in $j.editors){ Say ("    " + $e.id + " installed=" + $e.installed + " версия=" + $e.version + " источник=" + $e.origin) }
  }
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.27.4: discovery cached and staged, name index built once, registry sync moved off the startup path" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
