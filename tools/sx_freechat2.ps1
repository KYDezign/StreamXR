$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$ver='0.19.2'
$log="$env:USERPROFILE\Desktop\sx_freechat2.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX FREECHAT2 0.19.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$backups=@{}
function Backup($p){ if(-not $backups.ContainsKey($p)){ $backups[$p]=[System.IO.File]::ReadAllText($p) } }
function RestoreAll(){ foreach($k in $backups.Keys){ [System.IO.File]::WriteAllText($k,$backups[$k],(New-Object System.Text.UTF8Encoding($false))) } }

Say "--- 1 ПАТЧ СВОБОДНОГО ЧАТА ---"
$fp="$repo\frontend\src\agentChat.js"
Backup $fp
$t=[System.IO.File]::ReadAllText($fp)
$rxBlock='(?s)if\s*\(planRequired\s*&&\s*!backlogRoot\)\s*\{\s*append\(\{[^}]*\}\);\s*return;\s*\}'
$mB=[regex]::Match($t,$rxBlock)
Say ("  блок найден: " + $mB.Success)
$cConst=([regex]::Matches($t,'const planRequired = !comparison')).Count
Say ("  const planRequired: " + $cConst)
if($mB.Success -and $cConst -eq 1){
  $repl="if (planRequired && !backlogRoot) {`r`n      planRequired = false;`r`n    }"
  $t=[regex]::Replace($t,$rxBlock,$repl)
  $t=$t.Replace('const planRequired = !comparison','let planRequired = !comparison')
  [System.IO.File]::WriteAllText($fp,$t,(New-Object System.Text.UTF8Encoding($false)))
  Say "  патч применён"
  $chk=[System.IO.File]::ReadAllText($fp)
  Say ("  let planRequired: " + ($chk -match 'let planRequired = !comparison'))
  Say ("  planRequired = false: " + ($chk -match 'planRequired = false;'))
  Say ("  старый текст ушёл: " + (-not ($chk -match 'Выберите проект, чтобы сохранить поручение')))
} else { Say "STOP: якоря не совпали"; $ok=$false }

if($ok){
Say ""
Say "--- 2 ВЕРСИЯ -> $ver ---"
foreach($p in @('frontend\src-tauri\tauri.conf.json','frontend\package.json','frontend\package-lock.json')){
  $x=Join-Path $repo $p
  Backup $x
  $s=[System.IO.File]::ReadAllText($x)
  if($p -like '*package-lock.json'){
    $s=[regex]::Replace($s,'("name":\s*"streamxr-frontend",\s*"version":\s*")[^"]+(")',('${1}'+$ver+'${2}'))
  } else {
    $m=[regex]::Match($s,'"version"\s*:\s*"[^"]+"')
    if($m.Success){ $s=$s.Substring(0,$m.Index)+'"version": "'+$ver+'"'+$s.Substring($m.Index+$m.Length) }
  }
  [System.IO.File]::WriteAllText($x,$s,(New-Object System.Text.UTF8Encoding($false)))
  Say ("  " + $p)
}
$x="$repo\frontend\src-tauri\Cargo.toml"
Backup $x
$s=[System.IO.File]::ReadAllText($x)
$m=[regex]::Match($s,'(?m)^version\s*=\s*"[^"]+"')
if($m.Success){ $s=$s.Substring(0,$m.Index)+'version = "'+$ver+'"'+$s.Substring($m.Index+$m.Length); [System.IO.File]::WriteAllText($x,$s,(New-Object System.Text.UTF8Encoding($false))) }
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
Say "--- 3 ЯДРО ---"
& python core_knowledge.py build 2>&1 | Select-Object -Last 1 | ForEach-Object { Say $_ }
& python core_knowledge.py verify 2>&1 | Out-Null
Say ("  verify: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ Say "STOP: ядро"; $ok=$false }
}

if($ok){
Say ""
Say "--- 4 КОНТРОЛЁР ---"
$v=& python verify_python.py 2>&1
$vc=$LASTEXITCODE
Say ("  errors E: " + @($v | Where-Object { $_ -match '^E\s' }).Count)
$v | Select-Object -Last 2 | ForEach-Object { Say $_ }
if($vc -ne 0){ Say "STOP: контролёр"; $ok=$false }
}

if($ok){
Say ""
Say "--- 5 PREPARE ---"
& python scripts\stream_release.py prepare 2>&1 | Select-Object -Last 3 | ForEach-Object { Say $_ }
Say ("  prepare: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ Say "STOP: prepare"; $ok=$false }
}

if($ok){
Say ""
Say "--- 6 СБОРКА ---"
Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
Start-Sleep 2
Push-Location frontend
$b=& npm run tauri -- build --no-bundle 2>&1
$bc=$LASTEXITCODE
Pop-Location
$b | Select-Object -Last 8 | ForEach-Object { Say $_ }
Say ("  build: " + $bc)
if($bc -ne 0){ Say "STOP: сборка"; $ok=$false }
}

if($ok){
Say ""
Say "--- 7 УСТАНОВКА ---"
$new="$repo\frontend\src-tauri\target\release\streamxr.exe"
$inst="$env:LOCALAPPDATA\Programs\StreamXR\streamxr.exe"
$bv=(Get-Item $new).VersionInfo.ProductVersion
Say ("  built: " + $bv)
if($bv -ne $ver){ Say "STOP: не $ver"; $ok=$false }
if($bv -eq $ver){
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
      New-Item -ItemType Directory -Path (Split-Path $d) -Force|Out-Null
      Copy-Item -LiteralPath $s $d -Recurse -Force -EA SilentlyContinue
      Say ("  res: " + $prop.Value)
    }
  }
}
}

if($ok){
Say ""
Say "--- 8 КОММИТ И ЗАПУСК ---"
git add -A 2>&1 | Out-Null
git -c core.autocrlf=false commit --no-verify -m "0.19.2: free chat executes tools without project/backlog requirement" 2>&1 | Select-Object -First 2 | ForEach-Object { Say $_ }
Say ("  HEAD: " + (git rev-parse --short HEAD))
Start-Process $inst
Start-Sleep 14
Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
Say ("  SHELL_ALLOW: " + ([regex]::Match((Get-Content 'frontend\src-tauri\src\lib.rs' -Raw),'const\s+SHELL_ALLOW\s*:\s*\[&str;\s*(\d+)\]').Groups[1].Value))
}

if(-not $ok){
Say ""
Say "--- ОТКАТ ---"
RestoreAll
Say ("  возвращено: " + $backups.Count)
}
Say ""
Say ("ИТОГ: " + $(if($ok){'УСПЕХ'}else{'ОСТАНОВЛЕНО'}))
Say ("Лог: " + $log)
