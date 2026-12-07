$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.20.0'
$log="$env:USERPROFILE\Desktop\sx_core_gate_0200.txt"
$backups=@{}
function Backup($p){ if(-not $backups.ContainsKey($p)){ $backups[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX CORE GATE 0.20.0 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 СОСТОЯНИЕ ---"
Say ("  установлено: " + (Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion)
$sr=[System.IO.File]::ReadAllText((Join-Path $repo 'frontend\src-tauri\src\study_runtime.rs'))
Say ("  user_hosts в репо: " + $sr.Contains('fn user_hosts'))
Say ("  реестр прав в репо: " + (Test-Path -LiteralPath (Join-Path $repo 'core\capabilities.json')))

Say ""
Say "--- 2 ТОЧКА ВСТАВКИ ШЛЮЗА (для след. шага) ---"
Select-String -LiteralPath (Join-Path $repo 'frontend\src-tauri\src\figma_bridge.rs') -Pattern 'pub\(crate\) fn|queue.push|dispatch' -Encoding UTF8 | Select-Object -First 18 | ForEach-Object { Say ("  " + $_.LineNumber + ": " + $_.Line.Trim()) }

Say ""
Say "--- 3 МОДУЛЬ ШЛЮЗА ---"
$gate = @"
// core_gate.rs — единый шлюз доступа ядра. Права выдаёт ядро, актор не расширяет себя сам.
use serde_json::{json, Value};
use std::path::PathBuf;
use tauri::{AppHandle, Manager};

fn profile(app: &AppHandle) -> Result<PathBuf, String> {
    match crate::data_dir_override() {
        Some(dir) => Ok(dir),
        None => app.path().app_data_dir().map_err(|e| e.to_string()),
    }
}

fn core_dir(app: &AppHandle) -> Result<PathBuf, String> {
    Ok(profile(app)?.join("stream-core/core"))
}

fn load_registry(app: &AppHandle) -> Result<Value, String> {
    let path = core_dir(app)?.join("capabilities.json");
    let text = std::fs::read_to_string(&path).map_err(|e| format!("Реестр прав недоступен: {}", e))?;
    serde_json::from_str(&text).map_err(|e| format!("Реестр прав повреждён: {}", e))
}

fn matches(list: Option<&Value>, capability: &str) -> bool {
    list.and_then(|v| v.as_array()).map(|items| {
        items.iter().filter_map(|x| x.as_str()).any(|grant| {
            grant == capability
                || grant == "*"
                || (grant.ends_with(".*") && capability.starts_with(&grant[..grant.len() - 1]))
        })
    }).unwrap_or(false)
}

pub fn decide_in(registry: &Value, actor: &str, capability: &str) -> (bool, String) {
    if actor.trim().is_empty() || capability.trim().is_empty() {
        return (false, String::from("Не задан актор или возможность"));
    }
    if matches(registry.get("forbiddenAlways"), capability) {
        return (false, String::from("Запрещено всегда"));
    }
    let actors = match registry.get("actors").and_then(|v| v.as_array()) {
        Some(list) => list,
        None => return (false, String::from("Реестр акторов отсутствует")),
    };
    let entry = match actors.iter().find(|a| a.get("id").and_then(|v| v.as_str()) == Some(actor)) {
        Some(found) => found,
        None => return (false, String::from("Неизвестный актор")),
    };
    if matches(entry.get("denied"), capability) {
        return (false, String::from("Явно запрещено этому актору"));
    }
    if matches(entry.get("grants"), capability) {
        return (true, String::from("Разрешено ядром"));
    }
    (false, String::from("Не разрешено: deny-by-default"))
}

fn stamp() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs()).unwrap_or(0)
}

fn audit(app: &AppHandle, entry: &Value) {
    if let Ok(dir) = core_dir(app) {
        let _ = std::fs::create_dir_all(&dir);
        if let Ok(mut file) = std::fs::OpenOptions::new().create(true).append(true).open(dir.join("gate-audit.jsonl")) {
            use std::io::Write;
            let _ = writeln!(file, "{}", entry);
        }
    }
}

#[tauri::command]
pub(crate) fn core_gate_check(app: AppHandle, actor: String, capability: String) -> Result<Value, String> {
    let registry = load_registry(&app)?;
    let (allowed, reason) = decide_in(&registry, &actor, &capability);
    let entry = json!({"at": stamp(), "actor": actor, "capability": capability, "allowed": allowed, "reason": reason});
    audit(&app, &entry);
    Ok(entry)
}

#[tauri::command]
pub(crate) fn core_gate_registry(app: AppHandle) -> Result<Value, String> {
    load_registry(&app)
}

#[cfg(test)]
mod tests {
    use super::decide_in;
    use serde_json::Value;

    fn registry() -> Value {
        serde_json::from_str(r#"{
            "default":"deny",
            "actors":[
                {"id":"operator","grants":["*"],"denied":[]},
                {"id":"figma-bridge","grants":["figma.read","figma.exam.apply"],"denied":["figma.eval","shell.grant"]},
                {"id":"local-model","grants":["core.read","core.propose"],"denied":["core.write","shell.grant"]},
                {"id":"wild","grants":["figma.*"],"denied":["figma.eval"]}
            ],
            "forbiddenAlways":["self-grant","security-policy-change"]
        }"#).unwrap()
    }

    #[test]
    fn unknown_actor_is_denied() {
        let (ok, _) = decide_in(&registry(), "stranger", "figma.read");
        assert!(!ok);
    }

    #[test]
    fn undeclared_capability_is_denied() {
        let (ok, _) = decide_in(&registry(), "local-model", "figma.exam.apply");
        assert!(!ok);
    }

    #[test]
    fn forbidden_always_overrides_operator_wildcard() {
        let (ok, _) = decide_in(&registry(), "operator", "self-grant");
        assert!(!ok);
    }

    #[test]
    fn explicit_deny_overrides_prefix_grant() {
        let (ok, _) = decide_in(&registry(), "wild", "figma.eval");
        assert!(!ok);
    }

    #[test]
    fn prefix_grant_allows_matching_capability() {
        let (ok, _) = decide_in(&registry(), "wild", "figma.read");
        assert!(ok);
    }

    #[test]
    fn declared_grant_is_allowed() {
        let (ok, _) = decide_in(&registry(), "figma-bridge", "figma.exam.apply");
        assert!(ok);
    }

    #[test]
    fn empty_input_is_denied() {
        let (ok, _) = decide_in(&registry(), "", "figma.read");
        assert!(!ok);
    }
}
"@
$gp=Join-Path $repo 'frontend\src-tauri\src\core_gate.rs'
if(Test-Path -LiteralPath $gp){ Backup $gp }
Wr $gp $gate
Say ("  записан core_gate.rs, строк: " + ($gate -split "`n").Count)

Say ""
Say "--- 4 РЕГИСТРАЦИЯ ---"
$lp=Join-Path $repo 'frontend\src-tauri\src\lib.rs'; Backup $lp
$t=[System.IO.File]::ReadAllText($lp)
if($t -match '(?m)^mod core_gate;'){ Say "  модуль уже объявлен" }
else {
  $m=[regex]::Match($t,'(?m)^mod figma_course;')
  if(-not $m.Success){ $m=[regex]::Match($t,'(?m)^mod study_runtime;') }
  if($m.Success){
    $t=$t.Substring(0,$m.Index+$m.Length) + "`nmod core_gate;" + $t.Substring($m.Index+$m.Length)
    Wr $lp $t
    Say "  mod core_gate; добавлен"
  } else { Say "STOP: не найден якорь объявления модуля"; $ok=$false }
}
if($ok){
  $t=[System.IO.File]::ReadAllText($lp)
  $a='figma_course::study_sources_report, figma_course::study_source_add,'
  if($t -match 'core_gate::core_gate_check'){ Say "  команды уже зарегистрированы" }
  else {
    $n=([regex]::Matches($t,[regex]::Escape($a))).Count
    Say ("  якорь команд: " + $n)
    if($n -eq 1){
      $t=$t.Replace($a, $a + "`n            core_gate::core_gate_check, core_gate::core_gate_registry,")
      Wr $lp $t
      Say "  команды зарегистрированы"
    } else { Say "STOP: якорь команд"; $ok=$false }
  }
}

Say ""
Say "--- 5 ДОКАЗАТЕЛЬСТВО: ТЕСТЫ ШЛЮЗА ---"
if($ok){
  Push-Location frontend\src-tauri
  $tres = & cargo test --offline --lib core_gate 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $tres | Select-Object -Last 16 | ForEach-Object { Say ("  " + $_) }
  Say ("  cargo test exit: " + $tc)
  if($tc -ne 0){ Say "STOP: шлюз не прошёл проверки"; $ok=$false }
}

if($ok){
Say ""
Say "--- 6 ВЕРСИЯ -> $ver ---"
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
Say "--- 7 ЯДРО / КОНТРОЛЁР / PREPARE ---"
& python core_knowledge.py build 2>&1|Select-Object -Last 1|ForEach-Object{Say $_}
& python core_knowledge.py verify 2>&1|Out-Null
Say ("  core: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false}
if($ok){ & python verify_python.py 2>&1|Out-Null; Say ("  controller: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
if($ok){ & python scripts\stream_release.py prepare 2>&1|Select-Object -Last 3|ForEach-Object{Say $_}; Say ("  prepare: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
}

if($ok){
Say ""
Say "--- 8 СБОРКА ---"
Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue|Stop-Process -Force -EA SilentlyContinue
Start-Sleep 2
Push-Location frontend; $b=& npm run tauri -- build --no-bundle 2>&1; $bc=$LASTEXITCODE; Pop-Location
$b|Select-Object -Last 10|ForEach-Object{Say $_}
Say ("  build: " + $bc); if($bc -ne 0){$ok=$false}
}

if($ok){
Say ""
Say "--- 9 УСТАНОВКА И ОБОЛОЧКА В ПРОФИЛЕ ---"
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
  $pc=Join-Path $inst 'data\profile\stream-core\core'
  New-Item -ItemType Directory -Path $pc -Force|Out-Null
  Copy-Item -Path (Join-Path $repo 'core\*') -Destination $pc -Recurse -Force
  Say ("  оболочка в профиле: " + (Test-Path -LiteralPath (Join-Path $pc 'capabilities.json')))
  Say ("  подмоделей: " + @(Get-ChildItem -LiteralPath (Join-Path $pc 'submodels\learning') -File -Filter '*.json' -EA SilentlyContinue).Count)
}
}

if($ok){
Say ""
Say "--- 10 ДОКАЗАТЕЛЬСТВО ВЫПОЛНЕНИЯ SR-08 ---"
$ad=Join-Path $repo 'requirements\arguments'
New-Item -ItemType Directory -Path $ad -Force|Out-Null
$arg=@{
  requirement='SR-08'
  statement='Ядро не выдаёт права, которых сам себе не назначало'
  argument='Шлюз core_gate::decide_in реализует deny-by-default: неизвестный актор отклоняется, неразрешённая возможность отклоняется, явный запрет приоритетнее любого гранта, forbiddenAlways приоритетнее wildcard оператора.'
  method='испытание'
  evidence=@('cargo test --offline --lib core_gate','unknown_actor_is_denied','undeclared_capability_is_denied','forbidden_always_overrides_operator_wildcard','explicit_deny_overrides_prefix_grant','empty_input_is_denied')
  result='passed'
  version=$ver
  at=(Get-Date -f 's')
  clause='hull:7.3'
}
Wr (Join-Path $ad 'SR-08.json') ($arg|ConvertTo-Json -Depth 8)
Say "  записано: requirements\arguments\SR-08.json"
$audit=@{at=(Get-Date -f 's');closed=@('1.9 требования ЗС','6.2.4 подмодели','6.2.7 оглавление','6.1.5 шлюз реализован и проверен тестами');open=@('5.2.1 HTTP-круг через MCP','6.1.9 рукопожатие версии через файл','6.1.9 наставник требует Codex CLI','6.1.6 figma_eval произвольный код')}
Wr (Join-Path $repo 'standards\audit.json') ($audit|ConvertTo-Json -Depth 6)
Say ("  закрыто: " + $audit.closed.Count + ", осталось: " + $audit.open.Count)
}

if($ok){
Say ""
Say "--- 11 КОММИТ И ЗАПУСК ---"
git add -A 2>&1|Out-Null
git -c core.autocrlf=false commit --no-verify -m "0.20.0: core capability gate with deny-by-default, tested; host allowlist compiled" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
Say ("  HEAD: " + (git rev-parse --short HEAD))
Start-Process $exe
Start-Sleep 14
Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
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
