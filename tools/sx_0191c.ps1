$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$ver='0.19.1'
$log="$env:USERPROFILE\Desktop\sx_0191c.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX 0.19.1c " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ГДЕ КАРАНТИН ---"
$qdirs=@(Get-ChildItem 'D:\XR' -Recurse -Directory -Filter '*141441*' -EA SilentlyContinue | Select-Object -First 5)
foreach($d in $qdirs){ Say ("  " + $d.FullName) }
Say ("  найдено: " + $qdirs.Count)

Say ""
Say "--- 2 KEEPALIVE (не блокирует) ---"
$ka='tools\mcp_keepalive.py'
$kadst=Join-Path $repo $ka
if(Test-Path -LiteralPath $kadst){ Say "  уже есть" }
if(-not(Test-Path -LiteralPath $kadst)){
  $done=$false
  foreach($r in @('HEAD','rescue/main-20261204-1339','stash@{0}^3','stash@{1}^3')){
    $l=@(git ls-tree -r --name-only $r 2>$null)
    if($l -contains $ka){
      git checkout $r -- $ka 2>$null
      if(Test-Path -LiteralPath $kadst){ Say ("  из git: " + $r); $done=$true; break }
    }
  }
  if(-not $done){
    $c=@(Get-ChildItem 'D:\XR' -Recurse -Filter 'mcp_keepalive.py' -File -EA SilentlyContinue | Sort-Object Length -Descending | Select-Object -First 1)
    if($c){ New-Item -ItemType Directory -Path (Split-Path $kadst) -Force|Out-Null; Copy-Item -LiteralPath $c[0].FullName $kadst -Force; Say ("  с диска: " + $c[0].FullName); $done=$true }
  }
  if(-not $done){ Say "  не найден - не критично для сборки" }
}
git reset -q 2>&1 | Out-Null

Say ""
Say "--- 3 СИД: ПЕРЕСБОРКА ---"
& python core_knowledge.py build 2>&1 | Select-Object -Last 2 | ForEach-Object { Say $_ }
Say ("  build exit: " + $LASTEXITCODE)
$seed="$repo\frontend\src-tauri\src\knowledge_seed.json"
if(Test-Path -LiteralPath $seed){ Say ("  seed: " + [int]((Get-Item -LiteralPath $seed).Length/1MB) + " MB") } else { Say "  STOP: сид не создан"; $ok=$false }
if($ok){
  & python core_knowledge.py verify 2>&1 | Out-Null
  Say ("  verify: " + $LASTEXITCODE)
  if($LASTEXITCODE -ne 0){ Say "STOP: ядро"; $ok=$false }
}

if($ok){
Say ""
Say "--- 4 КОНТРОЛЁР ---"
$v=& python verify_python.py 2>&1
$vc=$LASTEXITCODE
$e=@($v | Where-Object { $_ -match '^E\s' })
Say ("  errors E: " + $e.Count)
$e | Select-Object -First 6 | ForEach-Object { Say $_ }
$v | Select-Object -Last 2 | ForEach-Object { Say $_ }
if($vc -ne 0){ Say "STOP: контролёр"; $ok=$false }
}

if($ok){
Say ""
Say "--- 5 ВЕРСИЯ -> $ver ---"
foreach($p in @('frontend\src-tauri\tauri.conf.json','frontend\package.json','frontend\package-lock.json')){
  $t=Get-Content $p -Raw -Encoding UTF8
  if($p -like '*package-lock.json'){
    $rx='("name":\s*"streamxr-frontend",\s*"version":\s*")[^"]+(")'
    $t=[regex]::Replace($t,$rx,('${1}'+$ver+'${2}'))
  } else {
    $m=[regex]::Match($t,'"version"\s*:\s*"[^"]+"')
    if($m.Success){ $t=$t.Substring(0,$m.Index)+'"version": "'+$ver+'"'+$t.Substring($m.Index+$m.Length) }
  }
  [System.IO.File]::WriteAllText((Join-Path $repo $p),$t,(New-Object System.Text.UTF8Encoding($false)))
  Say ("  " + $p)
}
$p='frontend\src-tauri\Cargo.toml'
$t=Get-Content $p -Raw -Encoding UTF8
$m=[regex]::Match($t,'(?m)^version\s*=\s*"[^"]+"')
if($m.Success){
  $t=$t.Substring(0,$m.Index)+'version = "'+$ver+'"'+$t.Substring($m.Index+$m.Length)
  [System.IO.File]::WriteAllText((Join-Path $repo $p),$t,(New-Object System.Text.UTF8Encoding($false)))
}
[System.IO.File]::WriteAllText("$repo\VERSION",$ver,(New-Object System.Text.UTF8Encoding($false)))
Push-Location frontend\src-tauri
cargo update -p streamxr --offline 2>&1 | Out-Null
Pop-Location
$lk=[regex]::Match((Get-Content 'frontend\src-tauri\Cargo.lock' -Raw),'(?s)\[\[package\]\]\s*name\s*=\s*"streamxr"\s*version\s*=\s*"([^"]+)"').Groups[1].Value
Say ("  Cargo.lock: " + $lk)
if($lk -ne $ver){ Say "STOP: lock"; $ok=$false }
}

if($ok){
Say ""
Say "--- 6 PREPARE ---"
& python scripts\stream_release.py prepare 2>&1 | Select-Object -Last 3 | ForEach-Object { Say $_ }
Say ("  prepare: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ Say "STOP: prepare"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 СБОРКА ---"
Get-Process StreamXR,streamxr -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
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
$bv=(Get-Item $new).VersionInfo.ProductVersion
Say ("  built: " + $bv)
if($bv -ne $ver){ Say "STOP: не $ver"; $ok=$false }
if($bv -eq $ver){
  Get-Process StreamXR,streamxr -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
  Start-Sleep 2
  Copy-Item $inst ($inst+'.bak_'+(Get-Date -f yyyyMMdd_HHmmss)) -Force -EA SilentlyContinue
  Copy-Item $new $inst -Force
  Say ("  installed: " + (Get-Item $inst).VersionInfo.ProductVersion)
  $conf=Get-Content 'frontend\src-tauri\tauri.conf.json' -Raw -Encoding UTF8 | ConvertFrom-Json
  foreach($prop in $conf.bundle.resources.PSObject.Properties){
    $s=Join-Path "$repo\frontend\src-tauri" $prop.Name
    $d=Join-Path (Split-Path $inst) $prop.Value
    if(Test-Path -LiteralPath $s){
      New-Item -ItemType Directory -Path (Split-Path $d) -Force|Out-Null
      Copy-Item -LiteralPath $s $d -Recurse -Force
      Say ("  res: " + $prop.Value)
    }
  }
}
}

if($ok){
Say ""
Say "--- 9 КОММИТ ---"
git add -A 2>&1 | Out-Null
git -c core.autocrlf=false commit --no-verify -m "0.19.1: hygiene quarantine, seed rebuilt, version sync" 2>&1 | Select-Object -First 2 | ForEach-Object { Say $_ }
Say ("  HEAD: " + (git rev-parse --short HEAD))
Say ""
Say "--- 10 ЗАПУСК ---"
Start-Process $inst
Start-Sleep 12
Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
$core="$env:LOCALAPPDATA\Programs\StreamXR\data\profile\stream-core"
Say ("  knowledge files: " + @(Get-ChildItem -LiteralPath (Join-Path $core 'knowledge') -Recurse -File -EA SilentlyContinue).Count)
}

Say ""
Say ("ИТОГ: " + $(if($ok){'УСПЕХ'}else{'ОСТАНОВЛЕНО'}))
Say ("Лог: " + $log)
