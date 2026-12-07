$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$ver='0.19.7'; $bv='0.11.9'
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$log="$env:USERPROFILE\Desktop\sx_url_expand_0197b.txt"
$backups=@{}
function Backup($p){ if(-not $backups.ContainsKey($p)){ $backups[$p]=[System.IO.File]::ReadAllText($p) } }
function RestoreAll(){ foreach($k in $backups.Keys){ [System.IO.File]::WriteAllText($k,$backups[$k],(New-Object System.Text.UTF8Encoding($false))) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX URL EXPAND 0.19.7b " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ПАУЗА КУРСА ---"
Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
Start-Sleep 3
$cfgs=@(Get-ChildItem (Join-Path $inst 'data\profile') -Recurse -File -Filter 'runtime-config.json' -EA SilentlyContinue)
foreach($x in $cfgs){
  $s=[System.IO.File]::ReadAllText($x.FullName)
  $n=[regex]::Replace($s,'"enabled"\s*:\s*true','"enabled": false')
  if($n -ne $s){ Wr $x.FullName $n; Say ("  enabled->false: " + $x.Name) } else { Say ("  уже false: " + $x.Name) }
  Wr (Join-Path $x.DirectoryName 'pause') 'paused'
  Say ("  pause: " + (Test-Path -LiteralPath (Join-Path $x.DirectoryName 'pause')))
}
if($cfgs.Count -eq 0){ Say "  runtime-config.json не найден" }

Say ""
Say "--- 2 ТРИ ПРАВКИ ПЛАГИНА ---"
$cj="$repo\figma-bridge\code.js"
$uj="$repo\figma-bridge\ui.html"
Backup $cj; Backup $uj
$t=[System.IO.File]::ReadAllText($cj)
$u=[System.IO.File]::ReadAllText($uj)

$oldA='if(!/^https:\/\/(?:www\.)?figma\.com\/community\/file\/\d+(?:\/[^?#\s]*)?(?:[?#][^\s]*)?$/iu.test(url))throw new Error(''Нужна ссылка на карточку файла Community.'');'
$newA='if(!/^https:\/\/(?:www\.)?figma\.com\/(?:community\/file\/\d+|(?:design|file)\/[A-Za-z0-9_-]+)(?:\/[^?#\s]*)?(?:[?#][^\s]*)?$/iu.test(url))throw new Error(''Нужна ссылка на Figma: community/file/<id>, design/<key> или file/<key>.'');'
$cA=([regex]::Matches($t,[regex]::Escape($oldA))).Count
Say ("  A шаблон URL: " + $cA)

$rxB='const source=url\.match\(.*?\)\[1\],key=source\+''/''\+topic;'
$mB=[regex]::Match($t,$rxB)
Say ("  B извлечение source: " + $mB.Success)
if($mB.Success){ Say ("    было: " + $mB.Value) }
$newB='const cm=url.match(/\/community\/file\/(\d+)/u),dm=url.match(/\/(?:design|file)\/([A-Za-z0-9_-]+)/u);const source=cm?cm[1]:(dm?dm[1]:'''');if(!source)throw new Error(''Не разобрана ссылка на файл Figma.'');const key=source+''/''+topic;'

$oldC='source:''https://www.figma.com/community/file/''+source,'
$cC=([regex]::Matches($t,[regex]::Escape($oldC))).Count
Say ("  C поле source: " + $cC)

if($cA -eq 1 -and $mB.Success -and $cC -eq 1){
  $t=$t.Replace($oldA,$newA)
  $t=[regex]::Replace($t,$rxB,$newB)
  $t=$t.Replace($oldC,'source:url,')
  $t=[regex]::Replace($t,"(?m)^const BRIDGE_RELEASE = '[^']+';","const BRIDGE_RELEASE = '$bv';")
  $u=[regex]::Replace($u,"(?m)^const UI_RELEASE = '[^']+';","const UI_RELEASE = '$bv';")
  Wr $cj $t
  Wr $uj $u
  $nb=[regex]::Match($t,"(?m)^const BRIDGE_RELEASE = '([^']+)';").Groups[1].Value
  $nu=[regex]::Match($u,"(?m)^const UI_RELEASE = '([^']+)';").Groups[1].Value
  Say ("  BRIDGE_RELEASE -> " + $nb)
  Say ("  UI_RELEASE     -> " + $nu)
  Say ("  design в шаблоне: " + ($t -match 'design\|file'))
  Say ("  source:url: " + ($t -match 'source:url,'))
  Say ""
  Say "  --- node --check ---"
  & node --check $cj 2>&1 | Select-Object -First 5 | ForEach-Object { Say ("  " + $_) }
  Say ("  js parse exit: " + $LASTEXITCODE)
  if($LASTEXITCODE -ne 0){ Say "STOP: JS плагина сломан"; $ok=$false }
} else { Say "STOP: не все три якоря найдены"; $ok=$false }

if($ok){
Say ""
Say "--- 3 REGISTER-BRIDGE ---"
& python scripts\stream_release.py register-bridge 2>&1 | Select-Object -Last 4 | ForEach-Object { Say $_ }
Say ("  exit: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ Say "STOP: реестр не принял версию"; $ok=$false }
}

if($ok){
Say ""
Say "--- 4 ВЕРСИЯ -> $ver ---"
foreach($p in @('frontend\src-tauri\tauri.conf.json','frontend\package.json','frontend\package-lock.json')){
  $x=Join-Path $repo $p; Backup $x
  $s=[System.IO.File]::ReadAllText($x)
  if($p -like '*package-lock.json'){ $s=[regex]::Replace($s,'("name":\s*"streamxr-frontend",\s*"version":\s*")[^"]+(")',('${1}'+$ver+'${2}')) }
  else { $m=[regex]::Match($s,'"version"\s*:\s*"[^"]+"'); if($m.Success){ $s=$s.Substring(0,$m.Index)+'"version": "'+$ver+'"'+$s.Substring($m.Index+$m.Length) } }
  Wr $x $s
}
$x="$repo\frontend\src-tauri\Cargo.toml"; Backup $x
$s=[System.IO.File]::ReadAllText($x)
$m=[regex]::Match($s,'(?m)^version\s*=\s*"[^"]+"')
if($m.Success){ $s=$s.Substring(0,$m.Index)+'version = "'+$ver+'"'+$s.Substring($m.Index+$m.Length); Wr $x $s }
Wr "$repo\VERSION" $ver
Push-Location frontend\src-tauri; cargo update -p streamxr --offline 2>&1|Out-Null; Pop-Location
$lk=[regex]::Match((Get-Content 'frontend\src-tauri\Cargo.lock' -Raw),'(?s)\[\[package\]\]\s*name\s*=\s*"streamxr"\s*version\s*=\s*"([^"]+)"').Groups[1].Value
Say ("  Cargo.lock: " + $lk)
if($lk -ne $ver){ Say "STOP: lock"; $ok=$false }
}

if($ok){
Say ""
Say "--- 5 ЯДРО / КОНТРОЛЁР / PREPARE ---"
& python core_knowledge.py build 2>&1|Select-Object -Last 1|ForEach-Object{Say $_}
& python core_knowledge.py verify 2>&1|Out-Null
Say ("  core: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false}
if($ok){ & python verify_python.py 2>&1|Out-Null; Say ("  controller: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
if($ok){ & python scripts\stream_release.py prepare 2>&1|Select-Object -Last 3|ForEach-Object{Say $_}; Say ("  prepare: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
}

if($ok){
Say ""
Say "--- 6 СБОРКА ---"
Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue|Stop-Process -Force -EA SilentlyContinue
Start-Sleep 2
Push-Location frontend; $b=& npm run tauri -- build --no-bundle 2>&1; $bc=$LASTEXITCODE; Pop-Location
$b|Select-Object -Last 5|ForEach-Object{Say $_}
Say ("  build: " + $bc); if($bc -ne 0){$ok=$false}
}

if($ok){
Say ""
Say "--- 7 УСТАНОВКА ---"
$new="$repo\frontend\src-tauri\target\release\streamxr.exe"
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
    $s=Join-Path "$repo\frontend\src-tauri" $p.Name; $d=Join-Path $inst $p.Value
    if(Test-Path -LiteralPath $s){
      if((Get-Item -LiteralPath $s).PSIsContainer){ New-Item -ItemType Directory -Path $d -Force|Out-Null; Copy-Item -Path (Join-Path $s '*') -Destination $d -Recurse -Force }
      else { New-Item -ItemType Directory -Path (Split-Path $d) -Force|Out-Null; Copy-Item -LiteralPath $s $d -Force }
    }
  }
  $pc=Join-Path $inst 'resources\plugins\figma\code.js'
  if(Test-Path -LiteralPath $pc){
    $pt=[System.IO.File]::ReadAllText($pc)
    $pv=[regex]::Match($pt,"BRIDGE_RELEASE\s*=\s*'([^']+)'").Groups[1].Value
    Say ("  мост в установке: " + $pv)
  }
}
}

if($ok){
Say ""
Say "--- 8 КОММИТ И ЗАПУСК ---"
git add -A 2>&1|Out-Null
git -c core.autocrlf=false commit --no-verify -m "0.19.7 / bridge 0.11.9: accept design and file URLs, fix source extraction" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
Say ("  HEAD: " + (git rev-parse --short HEAD))
Start-Process $exe
Start-Sleep 14
Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}

if(-not $ok){ Say ""; Say "--- ОТКАТ ---"; RestoreAll; Say ("  возвращено: " + $backups.Count) }
Say ""
Say ("ИТОГ: " + $(if($ok){'УСПЕХ'}else{'ОСТАНОВЛЕНО'}))
Say ("Лог: " + $log)
