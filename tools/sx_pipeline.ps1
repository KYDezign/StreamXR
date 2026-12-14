param([string]$Version='', [switch]$Build, [int]$KeepSnapshots=3,
  [switch]$NoAI
)
$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo='D:\XR\StreamXR'; Set-Location $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$core=Join-Path $inst 'data\profile\stream-core'
$editors=Join-Path $core 'editors'
$mcp='http://127.0.0.1:8766/mcp'
$log="$env:USERPROFILE\Desktop\sx_pipeline.txt"
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function MB($b){ [math]::Round($b/1MB,1) }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX PIPELINE " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8
$H=@{Accept='application/json, text/event-stream'}
function Rpc($m,$p,$id){
  $b=@{jsonrpc='2.0';id=$id;method=$m;params=$p}|ConvertTo-Json -Depth 12 -Compress
  try{
    $r=Invoke-WebRequest -Uri $mcp -Method Post -Body ([Text.Encoding]::UTF8.GetBytes($b)) -ContentType 'application/json; charset=utf-8' -Headers $H -UseBasicParsing -TimeoutSec 120
    $t=if($r.RawContentStream){[System.Text.Encoding]::UTF8.GetString($r.RawContentStream.ToArray())}else{$r.Content}; if($t -match '(?m)^data:\s*(\{.*)$'){ $t=$Matches[1] }
    return ($t|ConvertFrom-Json)
  }catch{ Say ("  RPC: " + $_.Exception.Message); return $null }
}

Say "--- 1 РЕЕСТР РЕДАКТОРОВ (единственный писатель — ядро) ---"
New-Item -ItemType Directory -Path $editors -Force | Out-Null
$regPath=Join-Path $editors 'registry.json'
if(Test-Path -LiteralPath $regPath){
  try { $rj=Get-Content -LiteralPath $regPath -Raw | ConvertFrom-Json; Say ("  редакторов в реестре ядра: " + $rj.editors.Count) }
  catch { Say "  реестр ядра не читается" }
} else { Say "  реестр создастся при запуске приложения" }
Say ""
Say "--- 2 ЗАБОР ЗНАНИЙ ИЗ РЕДАКТОРА В ЯДРО ---"
Rpc 'initialize' @{protocolVersion='2024-11-05';capabilities=@{};clientInfo=@{name='sx-pipeline';version='1.0'}} 0 | Out-Null
$figDir=Join-Path $editors 'figma'
New-Item -ItemType Directory -Path $figDir -Force | Out-Null
  $obsPath=(Get-ChildItem -LiteralPath $editors -Recurse -Filter "observations.json" -EA SilentlyContinue | Select-Object -First 1).FullName
$req='Прочитай наблюдения моста Figma инструментом figma_study_notes и верни их полным JSON без сокращений. Ничего не создавай в бэклоге, задачи не ставь.'
$sub=if($NoAI){ Say "  ИИ пропущен: сборка автономна"; $null } else { Rpc 'tools/call' @{name='sx_submit';arguments=@{request=$req;project='StreamXR'}} 1 }
$jid=$null
if($sub -and $sub.result){
  $txt=($sub.result.content | Where-Object { $_.type -eq 'text' } | Select-Object -First 1).text
  if(-not $txt){ $txt=($sub.result|ConvertTo-Json -Depth 10) }
  Say ("  submit: " + $txt.Substring(0,[Math]::Min(200,$txt.Length)))
  $m=[regex]::Match($txt,'"id"\s*:\s*"([^"]+)"')
  if($m.Success){ $jid=$m.Groups[1].Value }
}
if($jid){
  Say ("  поручение: " + $jid)
  $res=Rpc 'tools/call' @{name='sx_result';arguments=@{id=$jid;wait_seconds=90}} 2
  if($res -and $res.result){
    $rt=($res.result.content | Where-Object { $_.type -eq 'text' } | Select-Object -First 1).text
    if(-not $rt){ $rt=($res.result|ConvertTo-Json -Depth 12) }
    Say ("  получено: " + $rt.Length + " символов")
    $recCount=0
    try{ $j=$rt|ConvertFrom-Json; if($j -and $j.PSObject.Properties['records'] -and $null -ne $j.records){ $recCount=@($j.records).Count } }catch{}
    if($recCount -gt 0){
      if(Test-Path -LiteralPath $obsPath){ Copy-Item -LiteralPath $obsPath ($obsPath+'.bak_'+(Get-Date -f yyyyMMdd_HHmmss)) -Force }
      Wr $obsPath $rt
      Say ("  ЗНАНИЯ В ЯДРЕ: " + $obsPath)
    } else { Say "  наблюдений пока нет — мост не подключён или разбор не выполнялся" }
  }
} else { Say "  id поручения не получен — зеркалирование пропущено" }

Say ""
Say "--- 3 РОТАЦИЯ СНИМКОВ (против роста 14 ГБ) ---"
$exp=Join-Path $core 'exports'
$arch='D:\XR\_sx_snapshots_archive'
$snaps=@(Get-ChildItem -LiteralPath $exp -File -Filter 'before-update-*.json' -EA SilentlyContinue | Sort-Object LastWriteTime -Descending)
$tot=0; foreach($x in $snaps){ $tot+=$x.Length }
Say ("  снимков: " + $snaps.Count + ", " + (MB $tot) + " MB")
$move=@($snaps | Select-Object -Skip $KeepSnapshots)
if($move.Count -gt 0){
  New-Item -ItemType Directory -Path $arch -Force | Out-Null
  $freed=0; $n=0
  foreach($x in $move){
    $sz=$x.Length
    Move-Item -LiteralPath $x.FullName (Join-Path $arch $x.Name) -Force -EA SilentlyContinue
    if(-not(Test-Path -LiteralPath $x.FullName)){ $freed+=$sz; $n++ }
    if($n % 25 -eq 0){ Say ("    " + $n + "/" + $move.Count + "  " + (MB $freed) + " MB") }
  }
  Say ("  перенесено: " + $n + ", освобождено " + (MB $freed) + " MB")
  Say ("  архив: " + $arch)
} else { Say "  ротация не нужна" }

Say ""
Say "--- 4 КОНТРАКТ В КАРТУ ---"
$map=Join-Path $repo 'AI_MAP.md'
$doc=@()
$doc+=''
$doc+='## Архитектура знаний (обязательно для всех ИИ)'
$doc+=''
$doc+='**Редакторный плагин = инструмент. Ядро StreamXR = единственное хранилище знаний.**'
$doc+=''
$doc+='- Реестр редакторов: `stream-core/editors/registry.json`'
$doc+='- Знания редактора: `stream-core/editors/<editor>/observations.json`'
$doc+='- Плагин НЕ является источником истины. Его локальное хранилище — только кэш.'
$doc+='- Приём состояния из ядра: `figma_study_notes` с аргументом `records` (мост >= 0.11.8).'
$doc+='- Новый редактор добавляется записью в registry.json + своим плагином-инструментом; схема хранения та же.'
$doc+=''
$doc+='## Обслуживание'
$doc+='- `tools/sx_pipeline.ps1` — зеркалирование знаний + ротация снимков'
$doc+='- `tools/sx_pipeline.ps1 -Build -Version 0.19.6` — полный цикл сборки и установки'
$doc+=('- Ротация: держать ' + $KeepSnapshots + ' свежих `exports/before-update-*.json`, остальные в архив')
Add-Content -Path $map -Value $doc -Encoding UTF8
Say ("  дописано: " + $map)

if($Build -and $Version){
  Say ""
  Say "--- 5 СБОРКА $Version ---"
  $ok=$true
  foreach($p in @('frontend\src-tauri\tauri.conf.json','frontend\package.json','frontend\package-lock.json')){
    $x=Join-Path $repo $p; $s=[System.IO.File]::ReadAllText($x)
    if($p -like '*package-lock.json'){ $s=[regex]::Replace($s,'("name":\s*"streamxr-frontend",\s*"version":\s*")[^"]+(")',('${1}'+$Version+'${2}')) }
    else { $m=[regex]::Match($s,'"version"\s*:\s*"[^"]+"'); if($m.Success){ $s=$s.Substring(0,$m.Index)+'"version": "'+$Version+'"'+$s.Substring($m.Index+$m.Length) } }
    Wr $x $s
  }
  $x="$repo\frontend\src-tauri\Cargo.toml"; $s=[System.IO.File]::ReadAllText($x)
  $m=[regex]::Match($s,'(?m)^version\s*=\s*"[^"]+"')
  if($m.Success){ $s=$s.Substring(0,$m.Index)+'version = "'+$Version+'"'+$s.Substring($m.Index+$m.Length); Wr $x $s }
  Wr "$repo\VERSION" $Version
  Push-Location frontend\src-tauri; cargo update -p streamxr --offline 2>&1|Out-Null; Pop-Location
  & python core_knowledge.py build 2>&1|Select-Object -Last 1|ForEach-Object{Say $_}
  & python core_knowledge.py verify 2>&1|Out-Null
  Say ("  core: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false}
  if($ok){ $v=& python verify_python.py 2>&1; Say ("  controller: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
  if($ok){ & python scripts\stream_release.py prepare 2>&1|Select-Object -Last 2|ForEach-Object{Say $_}; Say ("  prepare: " + $LASTEXITCODE); if($LASTEXITCODE -ne 0){$ok=$false} }
  if($ok){
    Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue|Stop-Process -Force -EA SilentlyContinue
    Start-Sleep 2
    Push-Location frontend; $b=& npm run tauri -- build --no-bundle 2>&1; $bc=$LASTEXITCODE; Pop-Location
    $b|Select-Object -Last 4|ForEach-Object{Say $_}
    Say ("  build: " + $bc); if($bc -ne 0){$ok=$false}
  }
  if($ok){
    $new="$repo\frontend\src-tauri\target\release\streamxr.exe"
    $exe=Join-Path $inst 'streamxr.exe'
    Get-Process -Name @('streamxr','streamxr-figma-startup') -EA SilentlyContinue|Stop-Process -Force -EA SilentlyContinue
    Start-Sleep 3
    Copy-Item $exe ($exe+'.bak_'+(Get-Date -f yyyyMMdd_HHmmss)) -Force -EA SilentlyContinue
    Copy-Item $new $exe -Force
    Say ("  installed: " + (Get-Item $exe).VersionInfo.ProductVersion)
  $rr=Join-Path $inst "data"; New-Item -ItemType Directory -Path $rr -Force | Out-Null; [System.IO.File]::WriteAllText((Join-Path $rr "repo-root.txt"),$repo,(New-Object System.Text.UTF8Encoding($false)))
    $conf=Get-Content 'frontend\src-tauri\tauri.conf.json' -Raw -Encoding UTF8|ConvertFrom-Json
    foreach($p in $conf.bundle.resources.PSObject.Properties){
      $s=Join-Path "$repo\frontend\src-tauri" $p.Name; $d=Join-Path $inst $p.Value
      if(Test-Path -LiteralPath $s){
        if((Get-Item -LiteralPath $s).PSIsContainer){ New-Item -ItemType Directory -Path $d -Force|Out-Null; Copy-Item -Path (Join-Path $s '*') -Destination $d -Recurse -Force }
        else { New-Item -ItemType Directory -Path (Split-Path $d) -Force|Out-Null; Copy-Item -LiteralPath $s $d -Force }
      }
    }
    git add -A 2>&1|Out-Null
    git -c core.autocrlf=false commit --no-verify -m "$Version via sx_pipeline" 2>&1|Select-Object -First 1|ForEach-Object{Say $_}
    Start-Process $exe; Start-Sleep 14
  }
}

Say ""
Say "--- ИТОГ ---"
Say ("  версия: " + (Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion)
Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
Say ("  знания редакторов: " + (Test-Path -LiteralPath $obsPath))
$sum=0; foreach($x in @(Get-ChildItem -LiteralPath $inst -Recurse -File -Force -EA SilentlyContinue)){ $sum+=$x.Length }
Say ("  установка: " + (MB $sum) + " MB")
Say ("Лог: " + $log)
Say "=== END ==="