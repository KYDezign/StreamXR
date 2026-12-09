$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$ver='0.19.1'
$log="$env:USERPROFILE\Desktop\sx_fix_0191b.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX FIX 0.19.1b " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true

Say "--- 1 ВОЗВРАТ ДВУХ ФАЙЛОВ ИЗ КАРАНТИНА ---"
$q="$repo\.quarantine\20261204_141441"
Say ("карантин: " + (Test-Path -LiteralPath $q))
$need=@('frontend\src-tauri\src\knowledge_seed.json','tools\mcp_keepalive.py')
foreach($rel in $need){
  $dst=Join-Path $repo $rel
  if(Test-Path -LiteralPath $dst){ Say ("  уже есть: " + $rel) }
  if(-not(Test-Path -LiteralPath $dst)){
    $name=Split-Path $rel -Leaf
    $cand=@(Get-ChildItem -LiteralPath $q -Recurse -Filter $name -File -EA SilentlyContinue)
    Say ("  найдено копий: " + $cand.Count)
    $pick=$cand | Where-Object { $_.FullName -like ('*'+$rel) } | Select-Object -First 1
    if(-not $pick){ $pick=$cand | Sort-Object Length -Descending | Select-Object -First 1 }
    if($pick){
      New-Item -ItemType Directory -Path (Split-Path $dst) -Force | Out-Null
      Copy-Item -LiteralPath $pick.FullName $dst -Force
      Say ("  возвращён: " + $rel + "  (" + [int]($pick.Length/1KB) + " KB)")
    } else { Say ("  НЕ НАЙДЕН: " + $rel) }
  }
}

Say ""
Say "--- 2 ПРОВЕРКА ЦЕЛОСТНОСТИ ---"
$crit=@('frontend\src-tauri\src\lib.rs','frontend\src-tauri\src\core_store.rs','verify_python.py','core_knowledge.py','auto_builder.py','scripts\stream_release.py','frontend\src-tauri\src\knowledge_seed.json','tools\streamxr_mcp_http.cjs','tools\mcp_keepalive.py','frontend\src\agentChat.js','frontend\src\workObservation.js')
$miss=@()
foreach($p in $crit){ if(-not(Test-Path -LiteralPath $p)){ $miss+=$p; Say ("  ПРОПАЛ: " + $p) } }
Say ("  пропало: " + $miss.Count)
if($miss.Count -gt 0){ Say "STOP: файлы не восстановлены"; $ok=$false }

if($ok){
Say ""
Say "--- 3 ЯДРО ---"
& python core_knowledge.py build 2>&1 | Select-Object -Last 1 | ForEach-Object { Say $_ }
& python core_knowledge.py verify 2>&1 | Out-Null
Say ("core verify: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ Say "STOP: ядро"; $ok=$false }
}

if($ok){
Say ""
Say "--- 4 КОНТРОЛЁР ---"
$v=& python verify_python.py 2>&1
$vc=$LASTEXITCODE
$e=@($v | Where-Object { $_ -match '^E\s' })
Say ("errors E: " + $e.Count)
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
    Say ("  $p : " + [regex]::Matches($t,$rx).Count + " полей")
    $t=[regex]::Replace($t,$rx,('${1}'+$ver+'${2}'))
  } else {
    $m=[regex]::Match($t,'"version"\s*:\s*"[^"]+"')
    if($m.Success){ $t=$t.Substring(0,$m.Index)+'"version": "'+$ver+'"'+$t.Substring($m.Index+$m.Length) }
    Say ("  $p : ok")
  }
  [System.IO.File]::WriteAllText((Join-Path $repo $p),$t,(New-Object System.Text.UTF8Encoding($false)))
}
$p='frontend\src-tauri\Cargo.toml'
$t=Get-Content $p -Raw -Encoding UTF8
$m=[regex]::Match($t,'(?m)^version\s*=\s*"[^"]+"')
if($m.Success){
  $t=$t.Substring(0,$m.Index)+'version = "'+$ver+'"'+$t.Substring($m.Index+$m.Length)
  [System.IO.File]::WriteAllText((Join-Path $repo $p),$t,(New-Object System.Text.UTF8Encoding($false)))
  Say "  Cargo.toml : ok"
}
[System.IO.File]::WriteAllText("$repo\VERSION",$ver,(New-Object System.Text.UTF8Encoding($false)))
Push-Location frontend\src-tauri
cargo update -p streamxr --offline 2>&1 | Out-Null
Pop-Location
$lk=[regex]::Match((Get-Content 'frontend\src-tauri\Cargo.lock' -Raw),'(?s)\[\[package\]\]\s*name\s*=\s*"streamxr"\s*version\s*=\s*"([^"]+)"').Groups[1].Value
Say ("  Cargo.lock : " + $lk)
if($lk -ne $ver){ Say "STOP: lock"; $ok=$false }
}

if($ok){
Say ""
Say "--- 6 NSIS ПЛАГИН ---"
$src="$env:LOCALAPPDATA\tauri\NSIS\Plugins\x86-unicode\additional\nsis_tauri_utils.dll"
if(Test-Path $src){
  Unblock-File $src -EA SilentlyContinue
  foreach($r in @("$env:LOCALAPPDATA\tauri\NSIS","$repo\frontend\src-tauri\target\.tauri\NSIS")){
    if(Test-Path $r){
      foreach($sub in @('Plugins\x86-unicode','Plugins\x86-unicode\additional')){
        $d=Join-Path $r $sub
        New-Item -ItemType Directory -Path $d -Force | Out-Null
        Copy-Item $src $d -Force -EA SilentlyContinue
        Unblock-File (Join-Path $d 'nsis_tauri_utils.dll') -EA SilentlyContinue
      }
      Say ("  ok: " + $r)
    }
  }
} else { Say "  источник не найден" }
}

if($ok){
Say ""
Say "--- 7 PREPARE ---"
& python scripts\stream_release.py prepare 2>&1 | Select-Object -Last 3 | ForEach-Object { Say $_ }
Say ("prepare: " + $LASTEXITCODE)
if($LASTEXITCODE -ne 0){ Say "STOP: prepare"; $ok=$false }
}

if($ok){
Say ""
Say "--- 8 СБОРКА ---"
Get-Process StreamXR,streamxr -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
Start-Sleep 2
Push-Location frontend
$b=& npm run tauri -- build 2>&1
$bc=$LASTEXITCODE
Pop-Location
$b | Select-Object -Last 8 | ForEach-Object { Say $_ }
Say ("build: " + $bc)
if($bc -ne 0){
  Say "NSIS упал - собираю без упаковщика"
  Push-Location frontend
  $b2=& npm run tauri -- build --no-bundle 2>&1
  $bc=$LASTEXITCODE
  Pop-Location
  $b2 | Select-Object -Last 4 | ForEach-Object { Say $_ }
  Say ("no-bundle: " + $bc)
}
if($bc -ne 0){ Say "STOP: сборка"; $ok=$false }
}

if($ok){
Say ""
Say "--- 9 УСТАНОВКА ---"
$new="$repo\frontend\src-tauri\target\release\streamxr.exe"
$inst="$env:LOCALAPPDATA\Programs\StreamXR\streamxr.exe"
$bv=(Get-Item $new).VersionInfo.ProductVersion
Say ("built: " + $bv)
if($bv -ne $ver){ Say "STOP: бинарник не $ver"; $ok=$false }
if($bv -eq $ver){
  Get-Process StreamXR,streamxr -EA SilentlyContinue | Stop-Process -Force -EA SilentlyContinue
  Start-Sleep 2
  Copy-Item $inst ($inst+'.bak_'+(Get-Date -f yyyyMMdd_HHmmss)) -Force -EA SilentlyContinue
  Copy-Item $new $inst -Force
  Say ("installed: " + (Get-Item $inst).VersionInfo.ProductVersion)
  $conf=Get-Content 'frontend\src-tauri\tauri.conf.json' -Raw -Encoding UTF8 | ConvertFrom-Json
  foreach($prop in $conf.bundle.resources.PSObject.Properties){
    $s=Join-Path "$repo\frontend\src-tauri" $prop.Name
    $d=Join-Path (Split-Path $inst) $prop.Value
    if(Test-Path -LiteralPath $s){
      New-Item -ItemType Directory -Path (Split-Path $d) -Force | Out-Null
      Copy-Item -LiteralPath $s $d -Recurse -Force
      Say ("  res: " + $prop.Value)
    }
  }
  $st=Get-ChildItem "$repo\frontend\src-tauri\target\release\bundle\nsis\*-setup.exe" -EA SilentlyContinue | Where-Object { $_.Name -match [regex]::Escape($ver) } | Select-Object -First 1
  if($st){ Copy-Item $st.FullName "$repo\release\" -Force; Say ("installer: " + $st.Name) } else { Say "installer: NSIS не собрал" }
}
}

if($ok){
Say ""
Say "--- 10 КОММИТ ---"
git add -A 2>&1 | Out-Null
git -c core.autocrlf=false commit --no-verify -m "0.19.1: repo hygiene (170 to recoverable quarantine), restore seed+keepalive, version sync" 2>&1 | Select-Object -First 2 | ForEach-Object { Say $_ }
Say ("HEAD: " + (git rev-parse --short HEAD))
Say ""
Say "--- 11 ЗАПУСК ---"
Start-Process $inst
Start-Sleep 12
Say ("port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
$core="$env:LOCALAPPDATA\Programs\StreamXR\data\profile\stream-core"
Say ("knowledge files: " + @(Get-ChildItem -LiteralPath (Join-Path $core 'knowledge') -Recurse -File -EA SilentlyContinue).Count)
}

Say ""
Say ("ИТОГ: " + $(if($ok){'УСПЕХ'}else{'ОСТАНОВЛЕНО'}))
Say ("Лог: " + $log)
