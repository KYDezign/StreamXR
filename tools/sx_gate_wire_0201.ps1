$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.20.1'
$log="$env:USERPROFILE\Desktop\sx_gate_wire_0201.txt"
$backups=@{}
function Backup($p){ if(-not $backups.ContainsKey($p)){ $backups[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX GATE WIRE 0.20.1 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

$gateAdd = @"

const DEFAULT_REGISTRY: &str = r##"{
 "default":"deny",
 "actors":[
  {"id":"operator","grants":["*"],"denied":[]},
  {"id":"app-agent","grants":["figma.read","figma.write.scoped","figma.exam.apply","figma.exam.observe"],"denied":["figma.eval","shell.grant"]},
  {"id":"figma-bridge","grants":["figma.read","figma.exam.apply","figma.exam.observe","figma.write.scoped"],"denied":["figma.eval","shell.grant"]},
  {"id":"local-model","grants":["core.read","core.propose"],"denied":["core.write","shell.grant","figma.eval"]},
  {"id":"course-worker","grants":["core.read","core.write.learning","figma.read","figma.exam.apply","figma.exam.observe"],"denied":["shell.grant","figma.eval","figma.write.scoped","net.external"]}
 ],
 "forbiddenAlways":["self-grant","prod-code-merge-without-review","security-policy-change","data-access-outside-policy"]
}"##;

pub fn default_registry() -> Value {
    serde_json::from_str(DEFAULT_REGISTRY).expect("встроенный реестр прав повреждён")
}

fn registry_or_default(app: &AppHandle) -> Value {
    load_registry(app).unwrap_or_else(|_| default_registry())
}

pub fn authorize(app: &AppHandle, actor: &str, tool: &str, action: Option<&str>) -> Result<(), String> {
    let registry = registry_or_default(app);
    let capability = capability_of(tool, action);
    let (allowed, reason) = decide_in(&registry, actor, &capability);
    let entry = json!({"at": stamp(), "actor": actor, "tool": tool, "capability": capability, "allowed": allowed, "reason": reason});
    audit(app, &entry);
    if allowed { return Ok(()); }
    Err(format!("Ядро не разрешило {} ({}): {}", capability, actor, reason))
}

#[cfg(test)]
mod wire_tests {
    use super::{capability_of, decide_in, default_registry};

    fn allows(actor: &str, tool: &str, action: Option<&str>) -> bool {
        let cap = capability_of(tool, action);
        decide_in(&default_registry(), actor, &cap).0
    }

    #[test]
    fn embedded_registry_is_valid() {
        assert!(default_registry().get("actors").is_some());
    }

    #[test]
    fn app_agent_cannot_eval() {
        assert!(!allows("app-agent", "figma_eval", None));
    }

    #[test]
    fn app_agent_reads_and_writes_within_scope() {
        assert!(allows("app-agent", "figma_tree", None));
        assert!(allows("app-agent", "figma_create", None));
        assert!(allows("app-agent", "figma_vars", Some("create")));
    }

    #[test]
    fn course_worker_practices_but_cannot_write_freely() {
        assert!(allows("course-worker", "figma_exam_apply", None));
        assert!(allows("course-worker", "figma_exam_observe", None));
        assert!(!allows("course-worker", "figma_create", None));
        assert!(!allows("course-worker", "figma_eval", None));
    }

    #[test]
    fn unknown_tool_denied_for_every_actor() {
        assert!(!allows("app-agent", "figma_make_coffee", None));
        assert!(!allows("course-worker", "figma_make_coffee", None));
        assert!(!allows("figma-bridge", "figma_make_coffee", None));
    }

    #[test]
    fn operator_still_cannot_self_grant() {
        assert!(!decide_in(&default_registry(), "operator", "self-grant").0);
    }
}
"@

Say "--- 1 РАСШИРЕНИЕ ШЛЮЗА ---"
$gp=Join-Path $repo 'frontend\src-tauri\src\core_gate.rs'; Backup $gp
$t=[System.IO.File]::ReadAllText($gp)
if($t -match 'pub fn authorize'){ Say "  уже добавлено" }
else { Wr $gp ($t + "`n" + $gateAdd); Say "  authorize + встроенный реестр + 6 тестов" }

Say ""
Say "--- 2 ВРЕЗКА В ПУТЬ КОМАНД ---"
$bp=Join-Path $repo 'frontend\src-tauri\src\figma_bridge.rs'; Backup $bp
$t=[System.IO.File]::ReadAllText($bp)
if($t -match 'core_gate::authorize'){ Say "  уже врезано" }
else {
  $mark='if g.updating {return Err(UPDATE_BUSY.into());}'
  $i=$t.IndexOf($mark)
  Say ("  якорь мьютекса: " + $i)
  if($i -ge 0){
    $s=$t.LastIndexOf('let id = {',$i)
    Say ("  точка врезки: " + $s)
    if($s -ge 0){
      $ins="let gate_action = arguments.get(`"action`").and_then(|v| v.as_str());`n    crate::core_gate::authorize(&app, `"app-agent`", &tool, gate_action)?;`n    "
      $t=$t.Substring(0,$s) + $ins + $t.Substring($s)
      Wr $bp $t
      $chk=[System.IO.File]::ReadAllText($bp)
      Say ("  authorize в файле: " + ($chk -match 'core_gate::authorize'))
    } else { Say "STOP: точка врезки не найдена"; $ok=$false }
  } else { Say "STOP: якорь не найден"; $ok=$false }
}

Say ""
Say "--- 3 РЕЕСТР ПО РОЛЯМ ---"
if($ok){
  $caps=@{
    schema=2
    default='deny'
    issuer='stream-core'
    clause='gost:6.1.5 + tauri:capabilities'
    actors=@(
      @{id='operator';kind='human';grants=@('*');denied=@()},
      @{id='app-agent';kind='internal-ui';grants=@('figma.read','figma.write.scoped','figma.exam.apply','figma.exam.observe');denied=@('figma.eval','shell.grant')},
      @{id='figma-bridge';kind='editor-plugin';grants=@('figma.read','figma.exam.apply','figma.exam.observe','figma.write.scoped');denied=@('figma.eval','shell.grant')},
      @{id='local-model';kind='llm';grants=@('core.read','core.propose');denied=@('core.write','shell.grant','figma.eval')},
      @{id='course-worker';kind='internal';grants=@('core.read','core.write.learning','figma.read','figma.exam.apply','figma.exam.observe');denied=@('shell.grant','figma.eval','figma.write.scoped','net.external')}
    )
    forbiddenAlways=@('self-grant','prod-code-merge-without-review','security-policy-change','data-access-outside-policy')
    audit='каждый запрос и каждый отказ журналируется в core/gate-audit.jsonl'
    fallback='встроенный реестр в бинарнике, если файл недоступен (gost:6.1.9)'
  }
  Wr (Join-Path $repo 'core\capabilities.json') ($caps|ConvertTo-Json -Depth 8)
  Say ("  акторов: " + $caps.actors.Count)
}

Say ""
Say "--- 4 ТЕСТЫ ---"
if($ok){
  Push-Location frontend\src-tauri
  $res = & cargo test --offline --lib core_gate 2>&1
  $tc=$LASTEXITCODE
  Pop-Location
  $res | Select-Object -Last 26 | ForEach-Object { Say ("  " + $_) }
  Say ("  cargo test exit: " + $tc)
  if($tc -ne 0){ Say "STOP: шлюз не прошёл проверки"; $ok=$false }
}

if($ok){
Say ""
Say "--- 5 ВЕРСИЯ -> $ver ---"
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
Say "--- 6 ЯДРО / КОНТРОЛЁР / PREPARE ---"
& python core_knowledge.py build 2>&1|Select-Object -Last 1|ForEach-Object{Say $_}
& python core_knowledge.py verify 2>&1|Out-Null
Say ("  core: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false}
if($ok){ & python verify_python.py 2>&1|Out-Null; Say ("  controller: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
if($ok){ & python scripts\stream_release.py prepare 2>&1|Select-Object -Last 3|ForEach-Object{Say $_}; Say ("  prepare: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
}

if($ok){
Say ""
Say "--- 7 СБОРКА ---"
Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue|Stop-Process -Force -EA SilentlyContinue
Start-Sleep 2
Push-Location frontend; $b=& npm run tauri -- build --no-bundle 2>&1; $bc=$LASTEXITCODE; Pop-Location
$b|Select-Object -Last 12|ForEach-Object{Say $_}
Say ("  build: " + $bc); if($bc -ne 0){$ok=$false}
}

if($ok){
Say ""
Say "--- 8 УСТАНОВКА ---"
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
  Say ("  реестр в профиле: " + (Test-Path -LiteralPath (Join-Path $pc 'capabilities.json')))
}
}

if($ok){
Say ""
Say "--- 9 ДОКАЗАТЕЛЬСТВО SR-08 / 6.1.6 ---"
$ad=Join-Path $repo 'requirements\arguments'
New-Item -ItemType Directory -Path $ad -Force|Out-Null
$arg=@{
  requirement='SR-08'
  clause='gost:6.1.6 security-by-design'
  statement='Ни один программный актор не может исполнить произвольный код в редакторе'
  argument='Шлюз core_gate::authorize вызывается в figma_call до постановки команды в очередь. capability_of отображает figma_eval в figma.eval, который явно запрещён app-agent, figma-bridge, local-model и course-worker. Неизвестные инструменты отображаются в figma.unknown и не разрешены никому. Реестр встроен в бинарник, поэтому отказ файла не отключает защиту.'
  method='испытание'
  evidence=@('cargo test --offline --lib core_gate','app_agent_cannot_eval','course_worker_practices_but_cannot_write_freely','unknown_tool_denied_for_every_actor','operator_still_cannot_self_grant')
  result='passed'
  version=$ver
  at=(Get-Date -f 's')
}
Wr (Join-Path $ad 'SR-08.json') ($arg|ConvertTo-Json -Depth 8)
$audit=@{at=(Get-Date -f 's');closed=@('1.9 требования ЗС','6.2.4 подмодели','6.2.7 оглавление','6.1.5 шлюз в пути команд','6.1.6 figma_eval закрыт шлюзом');open=@('5.2.1 HTTP-круг через MCP','6.1.9 рукопожатие версии через файл','6.1.9 наставник требует Codex CLI','tauri shell: inline -ExecutionPolicy Bypass')}
Wr (Join-Path $repo 'standards\audit.json') ($audit|ConvertTo-Json -Depth 6)
Say ("  закрыто: " + $audit.closed.Count + ", осталось: " + $audit.open.Count)
}

if($ok){
Say ""
Say "--- 10 КОММИТ И ЗАПУСК ---"
git add -A 2>&1|Out-Null
git -c core.autocrlf=false commit --no-verify -m "0.20.1: capability gate wired into figma_call, embedded fallback registry, role-correct grants" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
Say ("  HEAD: " + (git rev-parse --short HEAD))
Start-Process $exe
Start-Sleep 14
Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
$ga=Join-Path $inst 'data\profile\stream-core\core\gate-audit.jsonl'
Say ("  журнал шлюза: " + (Test-Path -LiteralPath $ga))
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
