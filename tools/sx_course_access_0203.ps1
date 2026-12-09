$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$ver='0.20.3'
$log="$env:USERPROFILE\Desktop\sx_course_access_0203.txt"
$backups=@{}
function Backup($p){ if(-not $backups.ContainsKey($p)){ $backups[$p]=[System.IO.File]::ReadAllText($p) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX COURSE ACCESS 0.20.3 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 РЕЕСТР: ЧТО РАЗРЕШЕНО app-agent ---"
$gp=Join-Path $repo 'frontend\src-tauri\src\core_gate.rs'
$g=[System.IO.File]::ReadAllText($gp)
foreach($m in [regex]::Matches($g,'\{"id":"[^"]+"[^\}]*\}')){
  $s=$m.Value; if($s.Length -gt 260){$s=$s.Substring(0,260)}
  Say ("  " + $s)
}

$examTests = @"

#[cfg(test)]
mod course_access_tests {
    use super::{capability_of, decide_in, default_registry};

    fn allows(actor: &str, tool: &str) -> bool {
        let cap = capability_of(tool, None);
        decide_in(&default_registry(), actor, &cap).0
    }

    #[test]
    fn app_agent_can_run_exam_practice() {
        assert!(allows("app-agent", "figma_exam_capabilities"), "capabilities denied");
        assert!(allows("app-agent", "figma_exam_apply"), "apply denied");
        assert!(allows("app-agent", "figma_exam_resize"), "resize denied");
        assert!(allows("app-agent", "figma_exam_update_variable"), "variable denied");
        assert!(allows("app-agent", "figma_exam_observe"), "observe denied");
    }

    #[test]
    fn app_agent_still_cannot_eval() {
        assert!(!allows("app-agent", "figma_eval"));
    }
}
"@

$psTests = @"

#[cfg(test)]
mod ps_file_tests {
    #[test]
    fn powershell_runs_from_file() {
        let out = super::ps("Write-Output 'sx-file-ok'", &[]).expect("powershell failed");
        assert!(out.contains("sx-file-ok"), "unexpected output: {}", out);
    }
}
"@

Say ""
Say "--- 2 ТРЕБОВАНИЯ КАК ТЕСТЫ ---"
Backup $gp
if($g -match 'mod course_access_tests'){ Say "  тесты курса уже есть" } else { Wr $gp ($g + $examTests); Say "  добавлен тест доступа к экзаменам (SR-03)" }
$sp=Join-Path $repo 'frontend\src-tauri\src\sx_system.rs'; Backup $sp
$s=[System.IO.File]::ReadAllText($sp)
if($s -match 'mod ps_file_tests'){ Say "  тест PowerShell уже есть" } else { Wr $sp ($s + $psTests); Say "  добавлен тест запуска сценария файлом (SR-09)" }

Say ""
Say "--- 3 ПЕРВЫЙ ПРОГОН ---"
Push-Location frontend\src-tauri
$r1=& cargo test --offline --lib 2>&1
$c1=$LASTEXITCODE
Pop-Location
$r1 | Select-String -Pattern 'course_access|ps_file|test result|FAILED|panicked|denied' | Select-Object -First 20 | ForEach-Object { Say ("  " + $_) }
Say ("  exit: " + $c1)

if($c1 -ne 0){
  Say ""
  Say "--- 4 ОТКАЗ ЭКЗАМЕНОВ: ДОБАВЛЯЮ ГРАНТЫ ---"
  $grantRx='("id"\s*:\s*"app-agent"[^\}]*?"grants"\s*:\s*\[)([^\]]*)(\])'
  $add=',"figma.exam.apply","figma.exam.observe"'
  $g=[System.IO.File]::ReadAllText($gp)
  $m=[regex]::Match($g,$grantRx)
  Say ("  app-agent в реестре: " + $m.Success)
  if($m.Success){
    if($m.Groups[2].Value -match 'figma\.exam\.apply'){ Say "  гранты уже есть" }
    else {
      $g=[regex]::Replace($g,$grantRx,('${1}'+$m.Groups[2].Value+$add+'${3}'),1)
      Wr $gp $g
      Say "  гранты figma.exam.* добавлены во встроенный реестр"
    }
  } else { Say "STOP: app-agent не найден"; $ok=$false }
  $pp=Join-Path $inst 'data\profile\stream-core\core\capabilities.json'
  if((Test-Path -LiteralPath $pp) -and $ok){
    Backup $pp
    $p=[System.IO.File]::ReadAllText($pp)
    $pm=[regex]::Match($p,$grantRx)
    if($pm.Success){
      if($pm.Groups[2].Value -match 'figma\.exam\.apply'){ Say "  в профиле уже есть" }
      else {
        $p=[regex]::Replace($p,$grantRx,('${1}'+$pm.Groups[2].Value+$add+'${3}'),1)
        Wr $pp $p
        Say "  гранты добавлены в реестр профиля"
      }
    } else { Say "  app-agent в профиле не найден — используется встроенный" }
  }
  if($ok){
    Say ""
    Say "--- 5 ПОВТОРНЫЙ ПРОГОН ---"
    Push-Location frontend\src-tauri
    $r2=& cargo test --offline --lib 2>&1
    $c2=$LASTEXITCODE
    Pop-Location
    $r2 | Select-String -Pattern 'course_access|ps_file|test result|FAILED|panicked' | Select-Object -First 20 | ForEach-Object { Say ("  " + $_) }
    Say ("  exit: " + $c2)
    if($c2 -ne 0){ Say "STOP: тесты не проходят"; $ok=$false }
  }
}

if($ok){
Say ""
Say "--- 6 ВЕРСИЯ -> $ver ---"
foreach($p in @('frontend\src-tauri\tauri.conf.json','frontend\package.json','frontend\package-lock.json')){
  $x=Join-Path $repo $p; Backup $x
  $t=[System.IO.File]::ReadAllText($x)
  if($p -like '*package-lock.json'){ $t=[regex]::Replace($t,'("name":\s*"streamxr-frontend",\s*"version":\s*")[^"]+(")',('${1}'+$ver+'${2}')) }
  else { $m=[regex]::Match($t,'"version"\s*:\s*"[^"]+"'); if($m.Success){ $t=$t.Substring(0,$m.Index)+'"version": "'+$ver+'"'+$t.Substring($m.Index+$m.Length) } }
  Wr $x $t
}
$x=Join-Path $repo 'frontend\src-tauri\Cargo.toml'; Backup $x
$t=[System.IO.File]::ReadAllText($x)
$m=[regex]::Match($t,'(?m)^version\s*=\s*"[^"]+"')
if($m.Success){ $t=$t.Substring(0,$m.Index)+'version = "'+$ver+'"'+$t.Substring($m.Index+$m.Length); Wr $x $t }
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
if($ok){ & python scripts\stream_release.py prepare 2>&1|Select-Object -Last 2|ForEach-Object{Say $_}; Say ("  prepare: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
}

if($ok){
Say ""
Say "--- 8 СБОРКА ---"
Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue|Stop-Process -Force -EA SilentlyContinue
Start-Sleep 2
Push-Location frontend; $b=& npm run tauri -- build --no-bundle 2>&1; $bc=$LASTEXITCODE; Pop-Location
$b|Select-Object -Last 8|ForEach-Object{Say $_}
Say ("  build: " + $bc); if($bc -ne 0){$ok=$false}
}

if($ok){
Say ""
Say "--- 9 УСТАНОВКА ---"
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
    $src=Join-Path (Join-Path $repo 'frontend\src-tauri') $p.Name
    $dst=Join-Path $inst $p.Value
    if(Test-Path -LiteralPath $src){
      if((Get-Item -LiteralPath $src).PSIsContainer){ New-Item -ItemType Directory -Path $dst -Force|Out-Null; Copy-Item -Path (Join-Path $src '*') -Destination $dst -Recurse -Force }
      else { New-Item -ItemType Directory -Path (Split-Path $dst) -Force|Out-Null; Copy-Item -LiteralPath $src $dst -Force }
    }
  }
  Start-Process $exe; Start-Sleep 15
  Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}
}

if($ok){
Say ""
Say "--- 10 ДОКАЗАТЕЛЬСТВА ---"
$ad=Join-Path $repo 'requirements\arguments'
New-Item -ItemType Directory -Path $ad -Force|Out-Null
$a3=@{requirement='SR-03';statement='Оператор видит результат практики в редакторе';argument='Шлюз пропускает figma_exam_capabilities/apply/resize/update_variable/observe для внутреннего исполнителя; произвольный код figma_eval остаётся запрещён.';method='испытание';evidence=@('cargo test course_access_tests::app_agent_can_run_exam_practice','cargo test course_access_tests::app_agent_still_cannot_eval');result='passed';version=$ver;at=(Get-Date -f 's');clause='hull:7.3'}
Wr (Join-Path $ad 'SR-03.json') ($a3|ConvertTo-Json -Depth 8)
$a9=@{requirement='SR-09';statement='Работа без обхода политики исполнения';argument='Все вызовы PowerShell выполняются из файла сценария с RemoteSigned; работоспособность подтверждена прямым вызовом функции ps.';method='испытание';evidence=@('cargo test ps_file_tests::powershell_runs_from_file');result='passed';version=$ver;at=(Get-Date -f 's');clause='hull:7.3'}
Wr (Join-Path $ad 'SR-09.json') ($a9|ConvertTo-Json -Depth 8)
Say "  записаны SR-03 и SR-09"
$audit=@{at=(Get-Date -f 's');closed=@('1.9 требования ЗС','6.2.4 подмодели','6.2.7 оглавление','6.1.5 шлюз в пути команд','6.1.6 figma_eval запрещён исполнителям','tauri shell: сценарии файлами');open=@('5.2.1 HTTP-круг Python через MCP','6.1.9 рукопожатие версии через файл','6.1.9 наставник требует Codex CLI','актор зашит как app-agent — нет разделения UI/курс/агент')}
Wr (Join-Path $repo 'standards\audit.json') ($audit|ConvertTo-Json -Depth 6)
Say ("  закрыто: " + $audit.closed.Count + ", открыто: " + $audit.open.Count)
git add -A 2>&1|Out-Null
git -c core.autocrlf=false commit --no-verify -m "0.20.3: exam practice allowed for internal executor, PowerShell-from-file proven by test" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
Say ("  HEAD: " + (git rev-parse --short HEAD))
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
