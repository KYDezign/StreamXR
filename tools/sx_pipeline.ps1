param([string]$Version='', [switch]$Build, [int]$KeepSnapshots=3,
  [switch]$NoAI, [string]$LogPath='', [switch]$PlanOnly
)
$ErrorActionPreference='Continue'
[Console]::OutputEncoding=[System.Text.Encoding]::UTF8
$env:PYTHONUTF8='1'; $env:PYTHONIOENCODING='utf-8'
$repo=(Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$current=(Get-Content -LiteralPath (Join-Path $repo 'VERSION') -Raw -Encoding UTF8 -ErrorAction Stop).Trim()
if ($Version -and $Version -ne $current) {throw "Version mismatch. Expected $current from VERSION"}
if ($Build -and !$PlanOnly) {
  & python -I -B -X utf8 (Join-Path $repo 'scripts/version_sync.py') --check
  if ($LASTEXITCODE -ne 0) {throw 'Release metadata differs from VERSION'}
}
if ($NoAI) {
  # Independent route with no maintenance, live models, install, process termination or Git operations.
  $ErrorActionPreference='Stop'
  $steps=@('manifest','knowledge','test-ui','test-core')
  if ($Build) {$steps+='build-local'}
  if ($PlanOnly) {
    [pscustomobject]@{version=$current; mode='local-build'; models=$false; stages=$steps; install=$false; publish=$false} | ConvertTo-Json -Compress
    return
  }
  $prior=$env:CARGO_NET_OFFLINE
  $env:CARGO_NET_OFFLINE='true'
  Push-Location -LiteralPath $repo
  try {
    foreach ($step in $steps) {
      switch ($step) {
        'manifest' { & python -I -B -X utf8 scripts/source_metrics.py --check }
        'knowledge' { & python -I -B -X utf8 core_knowledge.py verify }
        'test-ui' { & npm.cmd --prefix frontend test }
        'test-core' { & cargo test --locked --offline --lib --manifest-path frontend/src-tauri/Cargo.toml }
        'build-local' { & npm.cmd --prefix frontend run tauri -- build --no-bundle }
        default {throw "Unexpected build step $step"}
      }
      if ($LASTEXITCODE -ne 0) {throw "Step failed $step ($LASTEXITCODE)"}
    }
  } finally {
    Pop-Location
    $env:CARGO_NET_OFFLINE=$prior
  }
  return
}
if ($PlanOnly) {throw 'Use -PlanOnly with -NoAI'}
Set-Location -LiteralPath $repo
$inst="$env:LOCALAPPDATA\Programs\StreamXR"
$core=Join-Path $inst 'data\profile\stream-core'
$editors=Join-Path $core 'editors'
$log=if($LogPath){ $LogPath } else { Join-Path $repo ('docs\acceptance\' + (Get-Date -f yyyyMMdd) + '\sx_pipeline.txt') }
New-Item -ItemType Directory -Path (Split-Path $log) -Force | Out-Null
function Say($s){ $t=[string]$s; Write-Host $t; Add-Content -Path $log -Value $t -Encoding UTF8 }
function MB($b){ [math]::Round($b/1MB,1) }
function Wr($p,$t){ [System.IO.File]::WriteAllText($p,$t,(New-Object System.Text.UTF8Encoding($false))) }
Set-Content -Path $log -Value ("=== SX PIPELINE " + (Get-Date -f 'dd.MM HH:mm:ss') + " ===") -Encoding UTF8

Say "--- 1 РЕЕСТР РЕДАКТОРОВ (единственный писатель — ядро) ---"
New-Item -ItemType Directory -Path $editors -Force | Out-Null
$regPath=Join-Path $editors 'registry.json'
if(Test-Path -LiteralPath $regPath){
  try { $rj=Get-Content -LiteralPath $regPath -Raw | ConvertFrom-Json; Say ("  редакторов в реестре ядра: " + $rj.editors.Count) }
  catch { Say "  реестр ядра не читается" }
} else { Say "  реестр создастся при запуске приложения" }
Say ""
Say "--- 2 ИТОГ ЯДРА ПО РЕДАКТОРАМ (писатель — ядро; пайплайн только читает) ---"
$regEditors=@()
if(Test-Path -LiteralPath $regPath){ try{ $regEditors=@((Get-Content -LiteralPath $regPath -Raw | ConvertFrom-Json).editors) }catch{ Say '  реестр ядра не читается — итог недоступен' } }
foreach($ed in $regEditors){
  $id=[string]$ed.id
  $p=Join-Path (Join-Path $editors $id) 'observations.json'
  if(-not (Test-Path -LiteralPath $p)){ Say ('  ' + $id + ': наблюдений нет — файл ядра отсутствует'); continue }
  try{
    $j=Get-Content -LiteralPath $p -Raw | ConvertFrom-Json
    $obs=@($j.observations)
    $last=''
    if($obs.Count -gt 0){ $max=($obs | ForEach-Object { [long]$_.at } | Measure-Object -Maximum).Maximum; $last=[DateTimeOffset]::FromUnixTimeMilliseconds($max).LocalDateTime.ToString('dd.MM.yyyy HH:mm:ss') }
    Say ('  ' + $id + ': ' + $obs.Count + ' наблюдений, ' + (Get-Item -LiteralPath $p).Length + ' Б' + $(if($last){', последнее ' + $last}else{''}))
  }catch{ Say ('  ' + $id + ': файл ядра не разобран — ' + $_.Exception.Message) }
}
if($regEditors.Count -eq 0){ Say '  редакторов в реестре нет — итог пуст' }

Say ""
Say "--- 3 РОТАЦИЯ СНИМКОВ (против роста 14 ГБ) ---"
$exp=Join-Path $core 'exports'
$arch=Join-Path (Split-Path $repo -Parent) '_sx_snapshots_archive'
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
$mb='<!-- SX_CONTRACT_BEGIN -->'
$me='<!-- SX_CONTRACT_END -->'
$doc=@()
$doc+=$mb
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
$doc+='- `tools/sx_pipeline.ps1` — итог знаний ядра (только чтение) + ротация снимков'
$doc+='- `tools/sx_pipeline.ps1 -Build -Version <номер>` — полный цикл сборки и установки'
$doc+=('- Ротация: держать ' + $KeepSnapshots + ' свежих `exports/before-update-*.json`, остальные в архив')
$doc+=$me
$block=($doc -join "`r`n")
$text=[System.IO.File]::ReadAllText($map)
$bi=$text.IndexOf($mb); $ei=$text.IndexOf($me)
if($bi -ge 0 -and $ei -gt $bi){
  $text=$text.Substring(0,$bi)+$block+$text.Substring($ei+$me.Length)
  Say ("  блок контракта заменён между маркерами: " + $map)
} else {
  $legacy='## Архитектура знаний (обязательно для всех ИИ)'
  $li=$text.IndexOf($legacy)
  if($li -ge 0){ $text=$text.Substring(0,$li); Say '  накопленные дубли контракта убраны (однократная миграция)' }
  $text=$text.TrimEnd()+"`r`n`r`n"+$block+"`r`n"
  Say ("  блок контракта записан с маркерами: " + $map)
}
Wr $map $text

if($Build -and $Version){
  Say ""
  Say "--- 5 СБОРКА $Version ---"
  $ok=$true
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
    Start-Process $exe; Start-Sleep 14
  }
}

Say ""
Say "--- ИТОГ ---"
Say ("  версия: " + (Get-Item (Join-Path $inst 'streamxr.exe')).VersionInfo.ProductVersion)
Say ("  port 8766: " + (Test-NetConnection 127.0.0.1 -Port 8766 -WarningAction SilentlyContinue).TcpTestSucceeded)
$obsFiles=@(Get-ChildItem -LiteralPath $editors -Recurse -Filter 'observations.json' -EA SilentlyContinue)
Say ("  знания редакторов: " + $obsFiles.Count + ' файл(ов)')
foreach($x in $obsFiles){ Say ('    ' + $x.Directory.Name + ': ' + $x.Length + ' Б') }
$sum=0; foreach($x in @(Get-ChildItem -LiteralPath $inst -Recurse -File -Force -EA SilentlyContinue)){ $sum+=$x.Length }
Say ("  установка: " + (MB $sum) + " MB")
Say ("Лог: " + $log)
Say "=== END ==="
