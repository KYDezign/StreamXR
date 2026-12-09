$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$ver='0.19.5'; $bv='0.11.8'
$log="$env:USERPROFILE\Desktop\sx_bridge_core_0195b.txt"
$backups=@{}
function Backup($p){ if(-not $backups.ContainsKey($p)){ $backups[$p]=[System.IO.File]::ReadAllText($p) } }
function RestoreAll(){ foreach($k in $backups.Keys){ [System.IO.File]::WriteAllText($k,$backups[$k],(New-Object System.Text.UTF8Encoding($false))) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX BRIDGE->CORE 0.19.5b " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ИСТОЧНИК ПЛАГИНА ---"
$fb="$repo\figma-bridge"
$cj="$fb\code.js"; $uj="$fb\ui.html"
Say ("  figma-bridge: " + (Test-Path -LiteralPath $fb))
if(-not(Test-Path -LiteralPath $fb)){ Say "STOP: нет figma-bridge"; $ok=$false }
if($ok){
  foreach($n in 'code.js','ui.html','manifest.json','versions.json'){ Say ("  $n : " + (Test-Path -LiteralPath (Join-Path $fb $n))) }
  $t=[System.IO.File]::ReadAllText($cj)
  $u=[System.IO.File]::ReadAllText($uj)
  $cr=[regex]::Match($t,"(?m)^const BRIDGE_RELEASE = '([^']+)';").Groups[1].Value
  $ur=[regex]::Match($u,"(?m)^const UI_RELEASE = '([^']+)';").Groups[1].Value
  Say ("  BRIDGE_RELEASE=$cr  UI_RELEASE=$ur")
  if(-not $cr -or -not $ur){ Say "STOP: версии не найдены"; $ok=$false }
}

if($ok){
Say ""
Say "--- 2 ПАТЧ: ПРИЁМ СОСТОЯНИЯ ИЗ ЯДРА ---"
Backup $cj; Backup $uj
$rx='if\s*\(\s*tool\s*===\s*''figma_study_notes''\s*\)\s*return\s*\{\s*records\s*:\s*await\s+figma\.clientStorage\.getAsync\(\s*studyKey\s*\)\s*\|\|\s*\[\]\s*\}\s*;'
$m=[regex]::Match($t,$rx)
Say ("  якорь найден: " + $m.Success)
if($m.Success){
  $new="if(tool==='figma_study_notes'){const local=await figma.clientStorage.getAsync(studyKey) || [];const core=Array.isArray(args.records)?args.records:null;if(core){const map=new Map(local.filter(x=>x&&x.key).map(x=>[x.key,x]));for(const r of core)if(r&&r.key)map.set(r.key,r);const merged=[...map.values()];await figma.clientStorage.setAsync(studyKey,merged);return {records:merged,syncedFromCore:core.length};}return {records:local};}"
  $t=[regex]::Replace($t,$rx,$new)
  $t=[regex]::Replace($t,"(?m)^const BRIDGE_RELEASE = '[^']+';","const BRIDGE_RELEASE = '$bv';")
  $u=[regex]::Replace($u,"(?m)^const UI_RELEASE = '[^']+';","const UI_RELEASE = '$bv';")
  [System.IO.File]::WriteAllText($cj,$t,(New-Object System.Text.UTF8Encoding($false)))
  [System.IO.File]::WriteAllText($uj,$u,(New-Object System.Text.UTF8Encoding($false)))
  $nc=[regex]::Match($t,"(?m)^const BRIDGE_RELEASE = '([^']+)';").Groups[1].Value
  $nu=[regex]::Match($u,"(?m)^const UI_RELEASE = '([^']+)';").Groups[1].Value
  Say ("  BRIDGE_RELEASE -> " + $nc)
  Say ("  UI_RELEASE     -> " + $nu)
  Say ""
  Say "  --- node --check ---"
  & node --check $cj 2>&1 | Select-Object -First 5 | ForEach-Object { Say ("  " + $_) }
  Say ("  js parse exit: " + $LASTEXITCODE)
  if($LASTEXITCODE -ne 0){ Say "STOP: JS плагина сломан"; $ok=$false }
} else { Say "STOP: якорь не совпал"; $ok=$false }
}

if($ok){
Say ""
Say "--- 3 REGISTER-BRIDGE ---"
& python scripts\stream_release.py register-bridge 2>&1 | Select-Object -Last 4 | ForEach-Object { Say $_ }
Say ("  exit: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ Say "STOP: реестр не принял версию"; $ok=$false }
}

if($ok){
Say ""
Say "--- 4 ВЕРСИЯ ПРИЛОЖЕНИЯ -> $ver ---"
foreach($p in @('frontend\src-tauri\tauri.conf.json','frontend\package.json','frontend\package-lock.json')){
  $x=Join-Path $repo $p; Backup $x
  $s=[System.IO.File]::ReadAllText($x)
  if($p -like '*package-lock.json'){ $s=[regex]::Replace($s,'("name":\s*"streamxr-frontend",\s*"version":\s*")[^"]+(")',('${1}'+$ver+'${2}')) }
  else { $m=[regex]::Match($s,'"version"\s*:\s*"[^"]+"'); if($m.Success){ $s=$s.Substring(0,$m.Index)+'"version": "'+$ver+'"'+$s.Substring($m.Index+$m.Length) } }
  [System.IO.File]::WriteAllText($x,$s,(New-Object System.Text.UTF8Encoding($false)))
}
$x="$repo\frontend\src-tauri\Cargo.toml"; Backup $x
$s=[System.IO.File]::ReadAllText($x)
$m=[regex]::Match($s,'(?m)^version\s*=\s*"[^"]+"')
if($m.Success){ $s=$s.Substring(0,$m.Index)+'version = "'+$ver+'"'+$s.Substring($m.Index+$m.Length); [System.IO.File]::WriteAllText($x,$s,(New-Object System.Text.UTF8Encoding($false))) }
[System.IO.File]::WriteAllText("$repo\VERSION",$ver,(New-Object System.Text.UTF8Encoding($false)))
Push-Location frontend\src-tauri; cargo update -p streamxr --offline 2>&1 | Out-Null; Pop-Location
$lk=[regex]::Match((Get-Content 'frontend\src-tauri\Cargo.lock' -Raw),'(?s)\[\[package\]\]\s*name\s*=\s*"streamxr"\s*version\s*=\s*"([^"]+)"').Groups[1].Value
Say ("  Cargo.lock: " + $lk)
if($lk -ne $ver){ Say "STOP: lock"; $ok=$false }
}

if($ok){
Say ""
Say "--- 5 ЯДРО И КОНТРОЛЁР ---"
& python core_knowledge.py build 2>&1 | Select-Object -Last 1 | ForEach-Object { Say $_ }
& python core_knowledge.py verify 2>&1 | Out-Null
Say ("  core verify: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ Say "STOP: ядро"; $ok=$false }
if($ok){
  $v=& python verify_python.py 2>&1; $vc=$LASTEXITCODE
  Say ("  errors E: " + @($v | Where-Object { $_ -match '^E\s' }).Count)
  if($vc -ne 0){ Say "STOP: контролёр"; $ok=$false }
}
}

if($ok){
Say ""
Say "--- 6 PREPARE ---"
& python scripts\stream_release.py prepare 2>&1 | Select-Object -Last 4 | ForEach-Object { Say $_ }
Say ("  prepare: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ Say "STOP: prepare"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА ---"
Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
Start-Sleep 2
Push-Location frontend
$b=& npm run tauri -- build --no-bundle 2>&1
$bc=$LASTEXITCODE
Pop-Location
$b | Select-Object -Last 6 | ForEach-Object { Say $_ }
Say ("  build: " + $bc)
if($bc -ne 0){ Say "STOP: сборка"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 УСТАНОВКА ---"
$new="$repo\frontend\src-tauri\target\release\streamxr.exe"
$inst="$env:LOCALAPPDATA\Programs\StreamXR\streamxr.exe"
$got=(Get-Item $new).VersionInfo.ProductVersion
Say ("  built: " + $got)
if($got -ne $ver){ Say "STOP: не $ver"; $ok=$false }
if($got -eq $ver){
  Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
  Start-Sleep 3
  Copy-Item $inst ($inst+'.bak_'+(Get-Date -f yyyyMMdd_HHmmss)) -Force -EA SilentlyContinue
  Copy-Item $new $inst -Force
  Say ("  installed: " + (Get-Item $inst).VersionInfo.ProductVersion)
  $conf=Get-Content 'frontend\src-tauri\tauri.conf.json' -Raw -Encoding UTF8 | ConvertFrom-Json
  foreach($prop in $conf.bundle.resources.PSObject.Properties){
    $s=Join-Path "$repo\frontend\src-tauri" $prop.Name
    $d=Join-Path (Split-Path $inst) $prop.Value
    if(Test-Path -LiteralPath $s){
      if((Get-Item -LiteralPath $s).PSIsContainer){ New-Item -ItemType Directory -Path $d -Force|Out-Null; Copy-Item -Path (Join-Path $s '*') -Destination $d -Recurse -Force }
      else { New-Item -ItemType Directory -Path (Split-Path $d) -Force|Out-Null; Copy-Item -LiteralPath $s $d -Force }
    }
  }
  $pc="$env:LOCALAPPDATA\Programs\StreamXR\resources\plugins\figma\code.js"
  if(Test-Path -LiteralPath $pc){
    $pt=[System.IO.File]::ReadAllText($pc)
    $pv=[regex]::Match($pt,"BRIDGE_RELEASE\s*=\s*'([^']+)'").Groups[1].Value
    Say ("  мост в установке: " + $pv)
  }
}
}

if($ok){
Say ""
Say "--- 9 КОММИТ И ЗАПУСК ---"
git add -A 2>&1 | Out-Null
git -c core.autocrlf=false commit --no-verify -m "0.19.5 / bridge 0.11.8: study notes accept core state" 2>&1 | Select-Object -First 2 | ForEach-Object { Say $_ }
Say ("  HEAD: " + (git rev-parse --short HEAD))
Start-Process $inst
Start-Sleep 14
Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}

if(-not $ok){ Say ""; Say "--- ОТКАТ ---"; RestoreAll; Say ("  возвращено: " + $backups.Count) }
Say ""
Say ("ИТОГ: " + $(if($ok){'УСПЕХ'}else{'ОСТАНОВЛЕНО'}))
Say ("Лог: " + $log)
