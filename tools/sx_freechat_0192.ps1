$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$ver='0.19.2'
$log="$env:USERPROFILE\Desktop\sx_freechat_0192.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
Set-Content -Path $log -Value ("=== SX FREECHAT 0.19.2 " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$ok=$true
$backups=@{}
function Backup($p){ if(-not $backups.ContainsKey($p)){ $backups[$p]=[System.IO.File]::ReadAllText($p) } }
function RestoreAll(){ foreach($k in $backups.Keys){ [System.IO.File]::WriteAllText($k,$backups[$k],(New-Object System.Text.UTF8Encoding($false))) } }

Say "--- 1 ПОИСК ОХРАНЫ ПРОЕКТА ---"
$needle='Выберите проект'
$srcFiles=@(Get-ChildItem "$repo\frontend\src" -Recurse -Include *.js,*.jsx -File -EA SilentlyContinue)
$hits=@()
foreach($x in $srcFiles){
  $t=[System.IO.File]::ReadAllText($x.FullName)
  $i=$t.IndexOf($needle)
  if($i -ge 0){
    $line=($t.Substring(0,$i) -split "`n").Count
    $hits+=@{path=$x.FullName;line=$line}
    Say ("  " + $x.FullName.Replace($repo,'') + ":" + $line)
  }
}
Say ("  найдено: " + $hits.Count)

$patched=0
foreach($h in $hits){
  $p=$h.path
  $t=[System.IO.File]::ReadAllText($p)
  $idx=$t.IndexOf($needle)
  if($idx -lt 0){ continue }
  $ifIdx=[Math]::Max($t.LastIndexOf('if (',$idx),$t.LastIndexOf('if(',$idx))
  if($ifIdx -lt 0){ Say "  нет if перед строкой"; continue }
  if(($idx-$ifIdx) -gt 400){ Say "  if слишком далеко"; continue }
  $pOpen=$t.IndexOf('(',$ifIdx)
  $d=0; $pClose=-1
  for($i=$pOpen;$i -lt $t.Length;$i++){
    if($t[$i] -eq '('){$d++}
    elseif($t[$i] -eq ')'){$d--; if($d -eq 0){$pClose=$i;break}}
  }
  if($pClose -lt 0){ Say "  скобки условия не разобраны"; continue }
  $cond=$t.Substring($pOpen+1,$pClose-$pOpen-1)
  Say ("  условие: " + $cond.Trim())
  if($cond -notmatch '(?i)project|proj|проект'){ Say "  условие не про проект - пропускаю"; continue }
  $j=$pClose+1
  while($j -lt $t.Length -and [char]::IsWhiteSpace($t[$j])){$j++}
  if($j -ge $t.Length -or $t[$j] -ne '{'){ Say "  блок без фигурных скобок - пропускаю"; continue }
  $d=0; $bClose=-1
  for($i=$j;$i -lt $t.Length;$i++){
    if($t[$i] -eq '{'){$d++}
    elseif($t[$i] -eq '}'){$d--; if($d -eq 0){$bClose=$i;break}}
  }
  if($bClose -lt 0){ Say "  блок не закрыт"; continue }
  $len=$bClose-$ifIdx+1
  if($len -gt 900){ Say ("  блок слишком большой: " + $len); continue }
  $block=$t.Substring($ifIdx,$len)
  if($block -notmatch 'return'){ Say "  в блоке нет return - пропускаю"; continue }
  Backup $p
  Say "  --- УДАЛЯЮ ---"
  ($block -split "`n") | Select-Object -First 12 | ForEach-Object { Say ("  | " + $_.TrimEnd()) }
  $new=$t.Substring(0,$ifIdx)+'/* SXFREE: project guard removed */'+$t.Substring($bClose+1)
  [System.IO.File]::WriteAllText($p,$new,(New-Object System.Text.UTF8Encoding($false)))
  $patched++
  Say "  патч применён"
}
Say ("  патчей: " + $patched)
if($patched -eq 0){
  Say "STOP: охрана не найдена в безопасном виде - код не изменён"
  foreach($h in $hits){
    $L=Get-Content $h.path -Encoding UTF8
    $s=[Math]::Max(0,$h.line-16); $e=[Math]::Min($h.line+6,$L.Count-1)
    Say ("  === " + $h.path.Replace($repo,'') + " ===")
    for($i=$s;$i -le $e;$i++){ Say ("{0,5}: {1}" -f ($i+1), $L[$i]) }
  }
  $ok=$false
}

if($ok){
Say ""
Say "--- 2 ВЕРСИЯ -> $ver ---"
foreach($p in @('frontend\src-tauri\tauri.conf.json','frontend\package.json','frontend\package-lock.json')){
  $fp=Join-Path $repo $p
  Backup $fp
  $t=[System.IO.File]::ReadAllText($fp)
  if($p -like '*package-lock.json'){
    $rx='("name":\s*"streamxr-frontend",\s*"version":\s*")[^"]+(")'
    $t=[regex]::Replace($t,$rx,('${1}'+$ver+'${2}'))
  } else {
    $m=[regex]::Match($t,'"version"\s*:\s*"[^"]+"')
    if($m.Success){ $t=$t.Substring(0,$m.Index)+'"version": "'+$ver+'"'+$t.Substring($m.Index+$m.Length) }
  }
  [System.IO.File]::WriteAllText($fp,$t,(New-Object System.Text.UTF8Encoding($false)))
  Say ("  " + $p)
}
$fp="$repo\frontend\src-tauri\Cargo.toml"
Backup $fp
$t=[System.IO.File]::ReadAllText($fp)
$m=[regex]::Match($t,'(?m)^version\s*=\s*"[^"]+"')
if($m.Success){
  $t=$t.Substring(0,$m.Index)+'version = "'+$ver+'"'+$t.Substring($m.Index+$m.Length)
  [System.IO.File]::WriteAllText($fp,$t,(New-Object System.Text.UTF8Encoding($false)))
  Say "  Cargo.toml"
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
Say "--- 3 ЯДРО ---"
& python core_knowledge.py build 2>&1 | Select-Object -Last 1 | ForEach-Object { Say $_ }
& python core_knowledge.py verify 2>&1 | Select-Object -Last 2 | ForEach-Object { Say $_ }
$cv=$LASTEXITCODE
Say ("  verify: " + $cv)
if($cv -ne 0){ Say "STOP: ядро"; $ok=$false }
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
if($bc -ne 0){ Say "STOP: сборка (JS мог сломаться)"; $ok=$false }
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
git -c core.autocrlf=false commit --no-verify -m "0.19.2: free chat runs tools without project selection" 2>&1 | Select-Object -First 2 | ForEach-Object { Say $_ }
Say ("  HEAD: " + (git rev-parse --short HEAD))
Start-Process $inst
Start-Sleep 14
Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
Say ("  SHELL_ALLOW: " + ([regex]::Match((Get-Content 'frontend\src-tauri\src\lib.rs' -Raw),'const\s+SHELL_ALLOW\s*:\s*\[&str;\s*(\d+)\]').Groups[1].Value))
$core="$env:LOCALAPPDATA\Programs\StreamXR\data\profile\stream-core"
Say ("  knowledge files: " + @(Get-ChildItem -LiteralPath (Join-Path $core 'knowledge') -Recurse -File -EA SilentlyContinue).Count)
}

if(-not $ok){
Say ""
Say "--- ОТКАТ ИЗМЕНЁННЫХ ФАЙЛОВ ---"
RestoreAll
Say ("  возвращено файлов: " + $backups.Count)
}

Say ""
Say ("ИТОГ: " + $(if($ok){'УСПЕХ'}else{'ОСТАНОВЛЕНО'}))
Say ("Лог: " + $log)
