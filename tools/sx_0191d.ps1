$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$ver='0.19.1'
$q='D:\XR\_StreamXR_quarantine\20261204_141441'
$log="$env:USERPROFILE\Desktop\sx_0191d.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX 0.19.1d " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ВОЗВРАТ ИЗ КАРАНТИНА ---"
foreach($rel in @('tools\mcp_keepalive.py','frontend\src-tauri\src\knowledge_seed.json')){
  $dst=Join-Path $repo $rel
  if(Test-Path -LiteralPath $dst){ Say ("  есть: " + $rel) }
  if(-not(Test-Path -LiteralPath $dst)){
    $src=Join-Path $q $rel
    if(Test-Path -LiteralPath $src){
      New-Item -ItemType Directory -Path (Split-Path $dst) -Force|Out-Null
      Copy-Item -LiteralPath $src $dst -Force
      Say ("  возвращён: " + $rel + " (" + [int]((Get-Item -LiteralPath $src).Length/1KB) + " KB)")
    } else { Say ("  нет в карантине: " + $rel) }
  }
}

Say ""
Say "--- 2 ГДЕ СИД ---"
$sf=@(Get-ChildItem $repo -Recurse -Filter 'knowledge_seed*.json' -File -EA SilentlyContinue | Sort-Object Length -Descending | Select-Object -First 4)
foreach($x in $sf){ Say ("  " + $x.FullName.Replace($repo,'') + "  " + [int]($x.Length/1MB) + " MB  " + $x.LastWriteTime) }
Say ("  найдено: " + $sf.Count)

Say ""
Say "--- 3 ЯДРО: VERIFY (главный шлюз) ---"
& python core_knowledge.py verify 2>&1 | Select-Object -Last 3 | ForEach-Object { Say $_ }
$cv=$LASTEXITCODE
Say ("  verify: " + $cv)
if($cv -ne 0){
  Say "  пробую build ещё раз"
  & python core_knowledge.py build 2>&1 | Select-Object -Last 2 | ForEach-Object { Say $_ }
  & python core_knowledge.py verify 2>&1 | Select-Object -Last 3 | ForEach-Object { Say $_ }
  $cv=$LASTEXITCODE
  Say ("  verify после build: " + $cv)
}
if($cv -ne 0){ Say "STOP: ядро"; $ok=$false }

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
