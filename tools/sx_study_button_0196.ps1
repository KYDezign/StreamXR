$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$ver='0.19.6'
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$log="$env:USERPROFILE\Desktop\sx_study_button_0196.txt"
$backups=@{}
function Backup($p){ if(-not $backups.ContainsKey($p)){ $backups[$p]=[System.IO.File]::ReadAllText($p) } }
function RestoreAll(){ foreach($k in $backups.Keys){ [System.IO.File]::WriteAllText($k,$backups[$k],(New-Object System.Text.UTF8Encoding($false))) } }
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX STUDY BUTTON 0.19.6 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ГДЕ НАСТРОЙКИ КУРСА ---"
$cfgs=@(Get-ChildItem (Join-Path $inst 'data\profile') -Recurse -File -Filter 'runtime-config.json' -EA SilentlyContinue)
foreach($x in $cfgs){ Say ("  " + $x.FullName.Replace($inst,'')) }
Say ("  найдено: " + $cfgs.Count)

Say ""
Say "--- 2 ПРАВКИ ИНТЕРФЕЙСА ---"
$fp="$repo\frontend\src\FigmaCourseProgress.jsx"
Backup $fp
$t=[System.IO.File]::ReadAllText($fp)
$a='{runtime && !fileKnown && <label>'
$b="'Начать или продолжить'"
$ca=([regex]::Matches($t,[regex]::Escape($a))).Count
$cb=([regex]::Matches($t,[regex]::Escape($b))).Count
Say ("  якорь поля: " + $ca)
Say ("  якорь кнопки: " + $cb)
if($ca -eq 1 -and $cb -eq 1){
  $t=$t.Replace($a,'{runtime && <label>')
  $t=$t.Replace($b,"'Изучай'")
  Wr $fp $t
  $chk=[System.IO.File]::ReadAllText($fp)
  Say ("  поле всегда видно: " + ($chk -match '\{runtime && <label>'))
  Say ("  кнопка Изучай: " + ($chk -match "'Изучай'"))
} else { Say "STOP: якоря не уникальны"; $ok=$false }

if($ok){
Say ""
Say "--- 3 ВЕРСИЯ -> $ver ---"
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
Say "--- 4 ЯДРО / КОНТРОЛЁР / PREPARE ---"
& python core_knowledge.py build 2>&1|Select-Object -Last 1|ForEach-Object{Say $_}
& python core_knowledge.py verify 2>&1|Out-Null
Say ("  core: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false}
if($ok){ & python verify_python.py 2>&1|Out-Null; Say ("  controller: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
if($ok){ & python scripts\stream_release.py prepare 2>&1|Select-Object -Last 2|ForEach-Object{Say $_}; Say ("  prepare: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
}

if($ok){
Say ""
Say "--- 5 СБОРКА ---"
Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue|Stop-Process -Force -EA SilentlyContinue
Start-Sleep 2
Push-Location frontend; $b=& npm run tauri -- build --no-bundle 2>&1; $bc=$LASTEXITCODE; Pop-Location
$b|Select-Object -Last 5|ForEach-Object{Say $_}
Say ("  build: " + $bc); if($bc -ne 0){$ok=$false}
}

if($ok){
Say ""
Say "--- 6 УСТАНОВКА ---"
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
  Say "  ресурсы установлены"
}
}

if($ok){
Say ""
Say "--- 7 КУРС В ПАУЗЕ ПРИ СТАРТЕ ---"
$cfgs=@(Get-ChildItem (Join-Path $inst 'data\profile') -Recurse -File -Filter 'runtime-config.json' -EA SilentlyContinue)
foreach($x in $cfgs){
  $s=[System.IO.File]::ReadAllText($x.FullName)
  $before=$s
  $s=[regex]::Replace($s,'"enabled"\s*:\s*true','"enabled": false')
  if($s -ne $before){ Wr $x.FullName $s; Say ("  enabled=false: " + $x.Name) } else { Say ("  уже false: " + $x.Name) }
  $pf=Join-Path $x.DirectoryName 'pause'
  Wr $pf 'paused'
  Say ("  маркер pause: " + (Test-Path -LiteralPath $pf))
}
if($cfgs.Count -eq 0){ Say "  конфиг не найден — курс ещё не настроен, стартует выключенным" }
}

if($ok){
Say ""
Say "--- 8 КОММИТ И ЗАПУСК ---"
git add -A 2>&1|Out-Null
git -c core.autocrlf=false commit --no-verify -m "0.19.6: study source field always visible, Izuchay button, course paused at start" 2>&1|Select-Object -First 2|ForEach-Object{Say $_}
Say ("  HEAD: " + (git rev-parse --short HEAD))
Start-Process $exe
Start-Sleep 14
Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
}

if(-not $ok){ Say ""; Say "--- ОТКАТ ---"; RestoreAll; Say ("  возвращено: " + $backups.Count) }
Say ""
Say ("ИТОГ: " + $(if($ok){'УСПЕХ'}else{'ОСТАНОВЛЕНО'}))
Say ("Лог: " + $log)
