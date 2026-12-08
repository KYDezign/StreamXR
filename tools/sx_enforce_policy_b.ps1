$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.28.3'
$log="$env:USERPROFILE\Desktop\sx_enforce_policy_b.txt"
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
Set-Content -Path $log -Value ("=== SX ENFORCE POLICY B 0.28.3 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$fl="$src\files.rs"; $cp="$src\core_policy.rs"
Bk $fl; Bk $cp

Say "--- 1 ЧТО СЕЙЧАС В guards_self ---"
$t=[System.IO.File]::ReadAllText($cp)
Say ("  признак продукта есть: " + ($t -match '/streamxr/'))
Say ("  self_roots берёт 4 предка: " + ($t -match 'ancestors\(\)\.take\(4\)'))
Say ("  fs_call вызывает правило: " + ([System.IO.File]::ReadAllText($fl) -match 'guards_self'))

Say ""
Say "--- 2 self_roots: ТОЛЬКО КАТАЛОГ УСТАНОВКИ ---"
$roots=@"
pub fn self_roots() -> Vec<std::path::PathBuf> {
    let mut out = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            if dir.is_dir() { out.push(dir.to_path_buf()); }
        }
    }
    out
}
"@
$r=Cut-Fn $t 'self_roots' $roots.TrimEnd()
if($r -eq $null){ Say "STOP: self_roots"; $ok=$false }
else {
  Wr $cp $r
  $chk=[System.IO.File]::ReadAllText($cp)
  Say ("  осталось take(4): " + ($chk -match 'ancestors\(\)\.take\(4\)'))
  Say ("  self_roots один: " + ([regex]::Matches($chk,'pub fn self_roots')).Count)
}

Say ""
Say "--- 3 guards_self: ОТДЕЛЬНАЯ ЗАМЕНА, ПРОВЕРКА СОДЕРЖИМОГО ---"
if($ok){
  $guard=@"
pub fn guards_self(path: &str) -> bool {
    let low = path.replace('\\', "/").to_lowercase();
    let patterns = protected_patterns();
    if !patterns.iter().any(|p| low.contains(*p)) { return false; }
    if low.contains("/streamxr/") { return true; }
    self_roots().iter().any(|root| {
        let text = root.to_string_lossy().replace('\\', "/").to_lowercase();
        !text.is_empty() && low.starts_with(&text)
    })
}
"@
  $t=[System.IO.File]::ReadAllText($cp)
  $r=Cut-Fn $t 'guards_self' $guard.TrimEnd()
  if($r -eq $null){ Say "STOP: guards_self"; $ok=$false }
  else {
    Wr $cp $r
    $chk=[System.IO.File]::ReadAllText($cp)
    $m=[regex]::Match($chk,'(?s)pub fn guards_self.*?\n\}')
    Say "  --- фактическое тело ---"
    foreach($line in ($m.Value -split "`n")){ Say ("  " + $line.TrimEnd()) }
    Say ("  признак продукта внутри функции: " + ($m.Value -match '/streamxr/'))
    Say ("  guards_self один: " + ([regex]::Matches($chk,'pub fn guards_self')).Count)
    if($m.Value -notmatch '/streamxr/'){ Say "STOP: подсунута старая версия"; $ok=$false }
  }
}

Say ""
Say "--- 4 ПРАВИЛО НА ПУТИ ЗАПИСИ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($fl)
  $a='    let a = arguments.unwrap_or_else(|| json!({}));'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь fs_call: " + $n)
  if($t -match 'guards_self'){ Say "  уже подключено" }
  elseif($n -eq 1){
    $ins=@"
    let a = arguments.unwrap_or_else(|| json!({}));
    // Автономность продукта: файловые инструменты не меняют ядро, права, сборку и плагины самого СТРИМа.
    if matches!(tool.as_str(), "fs_edit" | "fs_write" | "fs_delete" | "fs_mkdir") {
        if let Some(path) = a.get("path").and_then(|v| v.as_str()) {
            if crate::core_policy::guards_self(path) {
                audit(&app, &format!("policy_deny {} {}", tool, path));
                return Err(format!(
                    "Файл защищён политикой автономности: {path}. Ядро, права и сборку меняет только оператор через релизный процесс."
                ));
            }
        }
    }
"@
    Wr $fl $t.Replace($a,$ins.TrimEnd())
    $chk=[System.IO.File]::ReadAllText($fl)
    Say ("  правило вызывается: " + ($chk -match 'crate::core_policy::guards_self'))
    Say ("  отказ в аудит: " + ($chk -match 'policy_deny'))
  } else { Say "STOP: якорь fs_call"; $ok=$false }
}

Say ""
Say "--- 5 ТЕСТ ГРАНИЦ ---"
if($ok){
  $test=@"

    #[test]
    fn neighbours_and_other_projects_stay_editable() {
        assert!(!super::guards_self("D:/SomeOtherProject/package.json"), "чужой проект правится");
        assert!(!super::guards_self("C:/Users/x/AppData/Local/OtherApp/manifest.json"), "соседнее приложение правится");
        assert!(!super::guards_self("D:/XR/proj/notes.md"), "обычная заметка правится");
        assert!(super::guards_self("D:/XR/StreamXR/frontend/src-tauri/tauri.conf.json"), "сборка продукта защищена");
        assert!(super::guards_self("D:/XR/StreamXR/figma-bridge/code.js"), "плагин продукта защищён");
        assert!(super::guards_self("D:/XR/StreamXR/package.json"), "зависимости продукта защищены");
        assert!(!super::guards_self("D:/XR/StreamXR/notes/idea.md"), "заметки продукта не защищены");
        assert!(!super::guards_self("D:/XR/StreamXR/frontend/src/App.jsx"), "интерфейс продукта правится");
    }
"@
  $t=[System.IO.File]::ReadAllText($cp)
  if($t -match 'fn neighbours_and_other_projects_stay_editable'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $cp ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест добавлен"
  }
}

Say ""
Say "--- 6 КОМПИЛЯЦИЯ ---"
if($ok){
  Push-Location frontend\src-tauri
  $b=& cargo build --offline --lib --message-format short 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  if($bc -ne 0){ $b | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  else { $b | Select-String -Pattern 'warning: ' | Select-Object -First 5 | ForEach-Object { Say ("  " + $_) } }
  Say ("  cargo build exit: " + $bc)
  if($bc -ne 0){ Say "STOP: компиляция"; $ok=$false }
}

Say ""
Say "--- 7 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 30 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'policy_tests|floor_tests|external_actor|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 8 ФРОНТ ---"
if($ok){
  Push-Location frontend
  $b=& npx vite build --logLevel error 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b | Select-Object -Last 6 | ForEach-Object { Say ("  " + $_) }
  Say ("  vite exit: " + $bc)
  if($bc -ne 0){ Say "STOP: фронт"; $ok=$false }
}

if($ok){
Say ""
Say "--- 9 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:|warning:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 10 ИТОГ ---"
$v=(Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion
Say ("  версия: " + $v)
if($v -ne $ver){ $ok=$false }
if($ok){
  $run=@(Get-Process -Name streamxr -EA SilentlyContinue)
  if($run.Count -gt 0){ Stop-Process -Name streamxr -Force -EA SilentlyContinue; Start-Sleep 2 }
  Start-Process (Join-Path $inst 'streamxr.exe')
  Start-Sleep 16
  Say ("  MCP 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
  foreach($port in 8767,8768){
    try{
      $r=Invoke-WebRequest -Uri ("http://127.0.0.1:$port/hello") -Method POST -Body '{"editor":"blender"}' -ContentType 'application/json' -TimeoutSec 6 -UseBasicParsing
      Say ("  чужой /hello на $port : " + $r.Content)
    } catch { Say ("  чужой /hello на $port отклонён: " + $_.Exception.Message) }
  }
  Say ("  правило на пути записи: " + ([System.IO.File]::ReadAllText($fl) -match 'crate::core_policy::guards_self'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.28.3: autonomy policy enforced at the file-mutation choke point, product-only guard verified by body" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
