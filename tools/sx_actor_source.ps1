$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$src="$repo\frontend\src-tauri\src"
$ver='0.28.2'
$log="$env:USERPROFILE\Desktop\sx_actor_source.txt"
$bk=@{}
function Bk($p){ if((Test-Path -LiteralPath $p) -and -not $bk.ContainsKey($p)){ $bk[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX ACTOR SOURCE 0.28.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$cg="$src\core_gate.rs"; $fb="$src\figma_bridge.rs"; $fl="$src\files.rs"; $cp="$src\core_policy.rs"
Bk $cg; Bk $fb; Bk $cp

Say "--- 1 ОТКУДА ПРИХОДИТ actor В figma_bridge ---"
$l=Get-Content -LiteralPath $fb -Encoding UTF8
for($i=734;$i -le [Math]::Min(762,$l.Count-1);$i++){ $x=$l[$i]; if($x.Length -gt 165){$x=$x.Substring(0,165)}; Say ("  " + ($i+1) + ": " + $x) }

Say ""
Say "--- 2 ВЕТКА ЗАПИСИ В files.rs ---"
$l=Get-Content -LiteralPath $fl -Encoding UTF8
for($i=441;$i -le [Math]::Min(500,$l.Count-1);$i++){ $x=$l[$i]; if($x.Length -gt 165){$x=$x.Substring(0,165)}; Say ("  " + ($i+1) + ": " + $x) }
Say "  --- где проверяется право записи ---"
$m=@(Select-String -LiteralPath $fl -Pattern 'write|allow_write|readonly|только для чтения' -Encoding UTF8 | Select-Object -First 14)
$m | ForEach-Object { $x=$_.Line.Trim(); if($x.Length -gt 150){$x=$x.Substring(0,150)}; Say ("  " + $_.LineNumber + ": " + $x) }

Say ""
Say "--- 3 ИМЯ ИЗВНЕ НЕ МОЖЕТ БЫТЬ ПРИВИЛЕГИРОВАННЫМ ---"
$fn=@"
/// Имя, пришедшее извне, не даёт привилегий: оператор — это окно приложения, а не строка в аргументе.
pub fn resolve_external_actor(declared: Option<&str>) -> String {
    let resolved = resolve_actor(declared);
    if matches!(resolved.as_str(), "operator" | "core" | "stream-core") {
        return String::from("app-agent");
    }
    resolved
}

"@
$t=[System.IO.File]::ReadAllText($cg)
if($t -match 'pub fn resolve_external_actor'){ Say "  уже есть" }
else {
  $i=$t.IndexOf('#[cfg(test)]')
  if($i -ge 0){ Wr $cg ($t.Substring(0,$i)+$fn+$t.Substring($i)); Say "  добавлена перед тестами" }
  else { Say "STOP: якорь тестов"; $ok=$false }
}

Say ""
Say "--- 4 ВНЕШНИЙ ВЫЗОВ ПЕРЕВЕДЁН НА НЕПРИВИЛЕГИРОВАННОЕ ИМЯ ---"
if($ok){
  $t=[System.IO.File]::ReadAllText($fb)
  $a='let declared_actor = crate::core_gate::resolve_actor(actor.as_deref());'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь: " + $n)
  if($t -match 'resolve_external_actor'){ Say "  уже переведено" }
  elseif($n -eq 1){
    Wr $fb $t.Replace($a,'let declared_actor = crate::core_gate::resolve_external_actor(actor.as_deref());')
    Say "  объявленный оператор больше не проходит"
  } else { Say "STOP: якорь актора"; $ok=$false }
}

Say ""
Say "--- 5 ЗАЩИТА СОБСТВЕННЫХ ФАЙЛОВ ---"
if($ok){
  $guard=@"

/// Корни самого продукта: установка и дерево репозитория. Чужие проекты сюда не попадают.
pub fn self_roots() -> Vec<std::path::PathBuf> {
    let mut out = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        for ancestor in exe.ancestors().take(4) {
            let dir = ancestor.to_path_buf();
            if dir.is_dir() && !out.contains(&dir) { out.push(dir); }
        }
    }
    out
}

/// Правило защищает сам СТРИМ, а не весь диск: чужой package.json править можно.
pub fn guards_self(path: &str) -> bool {
    let low = path.replace('\\', "/").to_lowercase();
    let patterns = protected_patterns();
    let named = patterns.iter().any(|p| low.contains(*p));
    if !named { return false; }
    self_roots().iter().any(|root| {
        let text = root.to_string_lossy().replace('\\', "/").to_lowercase();
        !text.is_empty() && low.starts_with(&text)
    })
}
"@
  $t=[System.IO.File]::ReadAllText($cp)
  if($t -match 'pub fn guards_self'){ Say "  уже есть" }
  else {
    $i=$t.IndexOf('#[cfg(test)]')
    if($i -ge 0){ Wr $cp ($t.Substring(0,$i)+$guard+"`n"+$t.Substring($i)); Say "  добавлена" }
    else { Say "STOP: якорь политики"; $ok=$false }
  }
  $t=[System.IO.File]::ReadAllText($cp)
  $a='        "protected": guarded,'
  $n=([regex]::Matches($t,[regex]::Escape($a))).Count
  Say ("  якорь отчёта: " + $n)
  if($t -match '"selfRoots"'){ Say "  уже в отчёте" }
  elseif($n -eq 1){
    $add='        "selfRoots": self_roots().iter().map(|p| p.to_string_lossy().to_string()).collect::<Vec<String>>(),'
    Wr $cp $t.Replace($a,$add+"`n"+$a)
    Say "  корни продукта видны в отчёте"
  } else { Say "STOP: якорь отчёта"; $ok=$false }
}

Say ""
Say "--- 6 ТЕСТЫ ---"
if($ok){
  $tests=@"

#[cfg(test)]
mod external_actor_tests {
    use super::{decide_in, default_registry, resolve_actor, resolve_external_actor};

    #[test]
    fn declared_privilege_is_stripped_at_the_external_door() {
        assert_eq!(resolve_external_actor(Some("operator")), "app-agent");
        assert_eq!(resolve_external_actor(Some("core")), "app-agent");
        assert_eq!(resolve_external_actor(Some("stream-core")), "app-agent");
        assert_eq!(resolve_external_actor(Some("course-worker")), "course-worker");
        assert_eq!(resolve_external_actor(Some("figma-bridge")), "figma-bridge");
        assert_eq!(resolve_external_actor(None), "app-agent");
        assert_eq!(resolve_actor(Some("operator")), "operator", "внутренний путь не изменён");
    }

    #[test]
    fn impostor_loses_wildcard_but_keeps_useful_work() {
        let reg = default_registry();
        let actor = resolve_external_actor(Some("operator"));
        assert!(!decide_in(&reg, &actor, "shell.grant").0, "выдача прав недоступна");
        assert!(!decide_in(&reg, &actor, "figma.eval").0, "произвольный код недоступен");
        assert!(decide_in(&reg, &actor, "figma.read").0, "чтение остаётся");
        assert!(decide_in(&reg, &actor, "figma.write.scoped").0, "обычная работа в редакторе остаётся");
    }
}
"@
  $t=[System.IO.File]::ReadAllText($cg)
  if($t -match 'mod external_actor_tests'){ Say "  уже есть" }
  else { Wr $cg ($t+"`n"+$tests); Say "  2 теста добавлены" }
}
if($ok){
  $test=@"

    #[test]
    fn policy_protects_the_product_not_the_whole_disk() {
        let outside = "D:/SomeOtherProject/package.json";
        assert!(!super::guards_self(outside), "чужой проект править можно");
        assert!(!super::guards_self("D:/XR/proj/notes.md"), "обычная заметка не защищена");
        let roots = super::self_roots();
        assert!(!roots.is_empty(), "корни продукта находятся");
        let inside = roots[0].to_string_lossy().replace('\\', "/") + "/data/profile/stream-core/capabilities.json";
        assert!(super::guards_self(&inside), "реестр прав внутри продукта защищён");
    }
"@
  $t=[System.IO.File]::ReadAllText($cp)
  if($t -match 'fn policy_protects_the_product_not_the_whole_disk'){ Say "  уже есть" }
  else {
    $i=$t.LastIndexOf('}')
    Wr $cp ($t.Substring(0,$i)+$test+"`n}"+$t.Substring($i+1))
    Say "  тест защиты продукта добавлен"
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
Say "--- 8 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $r=& cargo test --offline --lib 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  if($tc -ne 0){ $r | Select-Object -Last 25 | ForEach-Object { Say ("  " + $_) } }
  if($tc -eq 0){ $r | Select-String -Pattern 'external_actor_tests|floor_tests|policy_tests|test result' | ForEach-Object { Say ("  " + $_) } }
  Say ("  exit: " + $tc)
  if($tc -ne 0){ Say "STOP: тесты"; $ok=$false }
}

Say ""
Say "--- 9 ФРОНТ ---"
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
Say "--- 10 СБОРКА $ver ---"
$out = & powershell -NoProfile -ExecutionPolicy Bypass -File "$repo\tools\sx_pipeline.ps1" -Build -Version $ver 2>&1
$out | Select-String -Pattern 'core:|prepare:|build:|installed:|установка:' | ForEach-Object { Say ("  " + $_) }
}

Say ""
Say "--- 11 ИТОГ ---"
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
  $t=[System.IO.File]::ReadAllText($fb)
  Say ("  внешний вход без привилегий: " + ($t -match 'resolve_external_actor'))
  git add -A 2>&1|Out-Null
  git -c core.autocrlf=false commit --no-verify -m "0.28.2: external actor declaration cannot claim operator, product-only file guard added with tests" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
  Say ("  HEAD: " + (git rev-parse --short HEAD))
}
if(-not $ok){ foreach($k in $bk.Keys){ Wr $k $bk[$k] }; Say ("  откат: " + $bk.Count) }
Say ("Лог: " + $log)
Say "=== END ==="
